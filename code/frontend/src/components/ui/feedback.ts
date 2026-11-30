/**
 * 轻提示与确认弹窗（prototype P.toast / P.confirm 的 Vue 实现，DOM 结构与样式类完全一致）。
 * 全部为命令式调用，不依赖 Element Plus，保证与原型观感相同。
 */
export type ToastType = 'success' | 'info' | 'warn' | 'error'

const TOAST_ICON: Record<ToastType, string> = {
  success: 'check-circle', info: 'info', warn: 'alert-triangle', error: 'x-circle',
}

export function esc(v: unknown): string {
  return String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string))
}

export function iconEl(name: string, cls = ''): string {
  return `<svg class="ico ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`
}

function toastBox(): HTMLElement {
  let box = document.querySelector<HTMLElement>('.toasts')
  if (!box) {
    box = document.createElement('div')
    box.className = 'toasts'
    document.body.appendChild(box)
  }
  return box
}

/** 轻提示：type success|info|warn|error；title 主文案，text 副文案（可选） */
export function toast(type: ToastType, title: string, text?: string, ms = 4600) {
  const el = document.createElement('div')
  el.className = 'toast ' + type
  el.innerHTML =
    iconEl(TOAST_ICON[type]) +
    `<div style="flex:1"><b>${esc(title)}</b>${text ? `<span>${esc(text)}</span>` : ''}</div>` +
    `<button class="x-btn" type="button" aria-label="关闭">${iconEl('x')}</button>`
  toastBox().appendChild(el)
  const close = () => {
    el.style.opacity = '0'
    el.style.transform = 'translateX(20px)'
    el.style.transition = '.2s'
    setTimeout(() => el.remove(), 200)
  }
  el.querySelector('.x-btn')?.addEventListener('click', close)
  setTimeout(close, ms)
}
toast.success = (title: string, text?: string) => toast('success', title, text)
toast.info = (title: string, text?: string) => toast('info', title, text)
toast.warn = (title: string, text?: string) => toast('warn', title, text)
toast.warning = toast.warn
toast.error = (title: string, text?: string) => toast('error', title, text)

/** 带操作链接的提示（docs/frontend.html：3001 已有进行中的任务 → 提供"查看任务"链接；202 受理 → "查看任务"） */
export function toastLink(type: ToastType, title: string, text: string | undefined, linkText: string, onClick: () => void, ms = 8000) {
  const el = document.createElement('div')
  el.className = 'toast ' + type
  el.innerHTML =
    iconEl(TOAST_ICON[type]) +
    `<div style="flex:1"><b>${esc(title)}</b>${text ? `<span>${esc(text)}</span>` : ''}</div>` +
    `<a href="javascript:;" class="link" style="font-weight:600;font-size:12.5px;white-space:nowrap">${esc(linkText)}</a>` +
    `<button class="x-btn" type="button" aria-label="关闭">${iconEl('x')}</button>`
  toastBox().appendChild(el)
  let closed = false
  const close = () => {
    if (closed) return
    closed = true
    el.style.opacity = '0'
    el.style.transform = 'translateX(20px)'
    el.style.transition = '.2s'
    setTimeout(() => el.remove(), 200)
  }
  el.querySelector('.x-btn')?.addEventListener('click', close)
  el.querySelector('a.link')?.addEventListener('click', () => { onClick(); close() })
  setTimeout(close, ms)
}

/** 任务受理提示（原型 P.taskToast）：传入 taskId 时附「查看任务」链接（202 受理响应 data.taskId） */
export function taskToast(action: string, taskNo: string, taskId?: number | string) {
  const text = `${taskNo} · 已进入后台队列，可在任务管理中查看进度`
  if (taskId) {
    toastLink('info', `${action}任务已创建`, text, '查看任务', () => {
      // 动态引入避免 request → feedback → router 的静态循环依赖
      import('@/router').then(({ default: router }) => router.push(`/ops/tasks/${taskId}`))
    })
    return
  }
  toast('info', `${action}任务已创建`, text)
}

export interface ConfirmOptions {
  title?: string
  /** 正文（纯文本，自动转义）；与 html 二选一 */
  text?: string
  /** 富文本正文（已可信的 HTML，例如带 <b> 的提示）；与 text 二选一 */
  html?: string
  danger?: boolean
  okText?: string
  /** 弹窗图标（默认 danger→alert-triangle，否则 info） */
  icon?: string
  /** 图标底色（默认 blue） */
  tone?: 'blue' | 'red' | 'amber' | 'green' | 'violet'
}

/** 确认弹窗：resolve(true) 为确认 */
export function confirm(o: ConfirmOptions): Promise<boolean> {
  return new Promise((resolve) => {
    const danger = !!o.danger
    const wrap = document.createElement('div')
    wrap.className = 'modal-wrap'
    wrap.innerHTML =
      `<div class="modal w-sm"><div class="modal-head"><div style="flex:1;min-width:0"><div class="modal-title">${esc(o.title || '确认操作')}</div></div>` +
      `<button class="x-btn" type="button" data-close aria-label="关闭">${iconEl('x')}</button></div>` +
      `<div class="modal-body"><div style="display:flex;gap:14px;align-items:flex-start;padding:4px 0">` +
      `<span class="ticon bg-${o.tone || (danger ? 'red' : 'blue')}" style="width:40px;height:40px;border-radius:12px">${iconEl(o.icon || (danger ? 'alert-triangle' : 'info'))}</span>` +
      `<div style="font-size:13.5px;line-height:1.65;color:var(--t2)">${o.html ?? esc(o.text)}</div></div></div>` +
      `<div class="modal-foot"><button class="btn" type="button" data-close>取消</button>` +
      `<button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" type="button" data-ok>${esc(o.okText || '确定')}</button></div></div>`
    document.body.appendChild(wrap)
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') done(false) }
    const done = (v: boolean) => {
      wrap.remove()
      document.removeEventListener('keydown', onKey)
      resolve(v)
    }
    wrap.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => done(false)))
    wrap.querySelector('[data-ok]')?.addEventListener('click', () => done(true))
    wrap.onmousedown = (e) => { if (e.target === wrap) done(false) }
    document.addEventListener('keydown', onKey)
  })
}
