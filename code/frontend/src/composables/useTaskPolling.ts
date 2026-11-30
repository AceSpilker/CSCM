/**
 * 统一任务轮询（docs/frontend.html「轮询与实时更新」）：
 *  - 同一任务在多个组件中打开时共享一份轮询（按 taskId 去重），最后一个订阅者离开即停止；
 *  - RUNNING 每 2 秒一次，60 秒后改为 5 秒；进入终态（SUCCESS / FAILED / SKIPPED / CANCELLED）后停止；
 *  - 日志用 logs_after 增量拉取，订阅者每次收到「新产生的日志」；
 *  - 退避：连续 5 次请求失败后间隔加倍（上限 30 秒）并置 paused=true（页面顶部提示「实时更新已暂停」），
 *    恢复成功后自动清除；轮询请求失败不弹全局提示，由订阅者按 paused / error 自行呈现。
 *
 * 用法：
 *   const { task, paused, error, start, stop } = useTaskPolling({ onUpdate: (task, newLogs, initial) => {...} })
 *   start(taskId)                          // 详情页：随响应式状态渲染
 *   const final = await waitForTask(id)    // 进度弹窗：等待终态后 resolve（不会 reject）
 */
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { taskApi } from '@/api/task'
import { toast } from '@/components/ui/feedback'

export const FINAL_STATUS = ['SUCCESS', 'FAILED', 'SKIPPED', 'CANCELLED']
export const isFinal = (t: any) => !!t && FINAL_STATUS.includes(t.taskStatus)

export type TaskListener = (task: any, newLogs: any[], initial: boolean) => void

class Poller {
  task: any = null
  /** 响应式状态：paused（连续失败 ≥ 5 次）、fails（当前连续失败次数） */
  state = ref({ paused: false, fails: 0 })
  listeners = new Set<TaskListener>()
  private timer: number | null = null
  private lastSeq = -1
  private okCount = 0      // 成功轮询次数：≥30 次（约 60 秒）后放慢到 5 秒
  private started = false

  constructor(public id: number) {}

  add(listener: TaskListener, firstDelay = 0) {
    const fresh = this.listeners.size === 0
    this.listeners.add(listener)
    if (this.task) listener(this.task, [], false)
    if (!this.timer && !isFinal(this.task)) {
      if (!this.started && firstDelay) this.timer = window.setTimeout(() => this.tick(), firstDelay)
      else if (!this.started) this.tick()
      else if (fresh) this.schedule()
    }
  }

  remove(listener: TaskListener) {
    this.listeners.delete(listener)
    if (!this.listeners.size) {
      this.stop()
      pollers.delete(this.id)
    }
  }

  stop() {
    if (this.timer) clearTimeout(this.timer)
    this.timer = null
  }

  /** 强制全量重载（操作后刷新）：重新拉取全部状态与日志，订阅者收到 initial=true */
  refresh() {
    this.stop()
    if (!this.listeners.size) return
    this.started = false
    this.lastSeq = -1
    this.tick()
  }

  private schedule() {
    this.stop()
    if (isFinal(this.task) || !this.listeners.size) return
    const base = this.okCount >= 30 ? 5000 : 2000
    const fails = this.state.value.fails
    const interval = fails >= 5 ? Math.min(base * 2 ** (fails - 4), 30000) : base
    this.timer = window.setTimeout(() => this.tick(), interval)
  }

  private async tick() {
    this.timer = null
    if (!this.listeners.size) { pollers.delete(this.id); return }
    const initial = !this.started
    try {
      const data: any = await taskApi.detail(this.id, this.lastSeq, !initial)
      this.started = true
      const logs: any[] = Array.isArray(data.logs) ? data.logs : []
      if (logs.length) this.lastSeq = logs[logs.length - 1].seq
      else if (initial) this.lastSeq = 0
      this.task = data
      this.okCount++
      if (this.state.value.paused) toast.success('实时更新已恢复', '与服务的连接已恢复正常')
      this.state.value = { paused: false, fails: 0 }
      for (const l of [...this.listeners]) l(data, logs, initial)
    } catch {
      const fails = this.state.value.fails + 1
      this.state.value = { paused: fails >= 5, fails }
    }
    if (isFinal(this.task)) return // 终态停止；poller 保留给后来者直接取结果，最后一个订阅者离开时清理
    this.schedule()
  }
}

const pollers = new Map<number, Poller>()

function attach(id: number, listener: TaskListener, firstDelay = 0): Poller {
  let p = pollers.get(id)
  if (!p) { p = new Poller(id); pollers.set(id, p) }
  p.add(listener, firstDelay)
  return p
}

export interface PollOptions {
  /** 每次拿到任务状态时回调；newLogs 为本次新拉到的日志，initial 表示首次全量 */
  onUpdate?: TaskListener
}

export function useTaskPolling(options: PollOptions = {}) {
  const task = ref<any>(null)
  const poller = shallowRef<Poller | null>(null)
  const paused = computed(() => poller.value?.state.value.paused ?? false)
  /** 首次加载失败（请求层已静默，页面据此展示可重试占位） */
  const error = computed(() => !!poller.value && !poller.value.task && poller.value.state.value.fails > 0)
  let seq = 0
  const listener: TaskListener = (t, logs, initial) => {
    task.value = t
    options.onUpdate?.(t, logs, initial)
  }
  function start(id: number) {
    stop()
    const my = ++seq
    task.value = null
    const p = attach(id, listener)
    if (seq !== my) { p.remove(listener); return }
    poller.value = p
  }
  function stop() {
    seq++
    if (poller.value) poller.value.remove(listener)
    poller.value = null
  }
  /** 操作（取消 / 重试）后刷新当前任务：保留页面内容，重新全量拉取 */
  function refresh() {
    if (poller.value) poller.value.refresh()
  }
  onBeforeUnmount(stop)
  return { task, paused, error, start, stop, refresh }
}

/** 等待任务进入终态：进度弹窗 / 向导使用。超时或取消时以最后一次状态 resolve，不会 reject。 */
export function waitForTask(id: number, opts: { onUpdate?: (t: any) => void; timeoutMs?: number; cancelled?: () => boolean } = {}): Promise<any> {
  return new Promise((resolve) => {
    let done = false
    let p!: Poller
    const finish = (t: any) => {
      if (done) return
      done = true
      p.remove(listener)
      resolve(t)
    }
    let allLogs: any[] = []
    const listener: TaskListener = (t, newLogs, initial) => {
      // 增量拉取时 t.logs 只是本次新增；对外始终给出完整日志，便于定位失败步骤
      allLogs = initial ? [...newLogs] : [...allLogs, ...newLogs]
      const full = { ...t, logs: allLogs }
      opts.onUpdate?.(full)
      if (opts.cancelled?.()) finish(full)
      else if (isFinal(t)) finish(full)
    }
    p = attach(id, listener, 400)
    if (opts.timeoutMs) window.setTimeout(() => finish(p.task), opts.timeoutMs)
  })
}
