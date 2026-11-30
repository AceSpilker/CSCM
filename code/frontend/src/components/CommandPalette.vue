<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { certApi } from '@/api/cert'
import { domainApi, serverApi } from '@/api/resource'
import { taskApi } from '@/api/task'

const router = useRouter()
const open = ref(false)
const keyword = ref('')
const loading = ref(false)
const active = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)
const results = reactive<{
  server: any[]; domain: any[]; certificate: any[]; task: any[]
}>({ server: [], domain: [], certificate: [], task: [] })

/** 分组结果扁平化（docs/frontend.html：搜索服务器、域名、证书、任务号，回车跳转） */
const groups = computed(() => [
  { label: '服务器', icon: 'Cpu', items: results.server.map((r) => ({ id: 'S' + r.id, title: r.serverName, sub: `${r.host}:${r.sshPort}`, path: `/resource/servers/${r.id}` })) },
  { label: '域名', icon: 'Link', items: results.domain.map((r) => ({ id: 'D' + r.id, title: r.domainName, sub: r.remark || '域名', path: '/resource/domains' })) },
  { label: '证书', icon: 'Postcard', items: results.certificate.map((r) => ({ id: 'C' + r.id, title: r.certificateName, sub: r.primaryDomain, path: `/cert/certificates/${r.id}` })) },
  { label: '任务', icon: 'List', items: results.task.map((r) => ({ id: 'T' + r.id, title: r.taskNo, sub: r.taskName, path: `/ops/tasks/${r.id}` })) },
].filter((g) => g.items.length))

const flat = computed(() => groups.value.flatMap((g) => g.items))

let debounce: number | null = null
function onInput() {
  if (debounce) clearTimeout(debounce)
  debounce = window.setTimeout(search, 300)
}

async function search() {
  const q = keyword.value.trim()
  if (!q) {
    results.server = []; results.domain = []; results.certificate = []; results.task = []
    return
  }
  loading.value = true
  active.value = 0
  try {
    const [s, d, c, t] = await Promise.all([
      serverApi.list({ search: q, page_size: 5 }),
      domainApi.list({ search: q, page_size: 5 }),
      certApi.list({ search: q, page_size: 5 }),
      taskApi.list({ search: q, page_size: 5 }),
    ])
    results.server = (s as any).list
    results.domain = (d as any).list
    results.certificate = (c as any).list
    results.task = (t as any).list
  } finally {
    loading.value = false
  }
}

function go(item: { path: string }) {
  open.value = false
  keyword.value = ''
  results.server = []; results.domain = []; results.certificate = []; results.task = []
  router.push(item.path)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'ArrowDown') { active.value = Math.min(active.value + 1, flat.value.length - 1); e.preventDefault() }
  else if (e.key === 'ArrowUp') { active.value = Math.max(active.value - 1, 0); e.preventDefault() }
  else if (e.key === 'Enter' && flat.value[active.value]) { go(flat.value[active.value]) }
  else if (e.key === 'Escape') { open.value = false }
}

function globalKey(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    open.value = true
    nextTick(() => inputEl.value?.focus())
  }
}

onMounted(() => window.addEventListener('keydown', globalKey))
onBeforeUnmount(() => window.removeEventListener('keydown', globalKey))

function show() {
  open.value = true
  nextTick(() => inputEl.value?.focus())
}

defineExpose({ show })
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="cp-mask" @click.self="open = false">
      <div class="cp">
        <div class="cp-input">
          <el-icon :size="16" style="color: var(--t3)"><Search /></el-icon>
          <input
            ref="inputEl"
            v-model="keyword"
            placeholder="搜索服务器、域名、证书、任务号…"
            @input="onInput"
            @keydown="onKeydown"
          />
          <kbd>Esc</kbd>
        </div>
        <div class="cp-body">
          <div v-if="loading" style="padding: 18px; color: var(--t3); text-align: center; font-size: 13px">搜索中…</div>
          <template v-else-if="groups.length">
            <template v-for="g in groups" :key="g.label">
              <div class="cp-label">{{ g.label }}</div>
              <div
                v-for="(item, i) in g.items"
                :key="item.id"
                class="cp-item"
                :class="{ active: flat[active]?.id === item.id }"
                @mouseenter="active = flat.findIndex((x) => x.id === item.id)"
                @click="go(item)"
              >
                <el-icon :size="15" style="color: var(--p)"><component :is="g.icon" /></el-icon>
                <span class="cp-title">{{ item.title }}</span>
                <span class="cp-sub">{{ item.sub }}</span>
              </div>
            </template>
          </template>
          <div v-else-if="keyword" style="padding: 24px; color: var(--t3); text-align: center; font-size: 13px">
            没有匹配「{{ keyword }}」的结果
          </div>
          <div v-else style="padding: 18px; color: var(--t3); font-size: 12.5px; text-align: center; line-height: 1.9">
            输入关键字搜索服务器、域名、证书与任务<br />
            <span style="font-size: 11px">↑↓ 选择 · 回车跳转 · Esc 关闭</span>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.cp-mask {
  position: fixed; inset: 0; z-index: 2000;
  background: rgba(23, 34, 59, 0.35); backdrop-filter: blur(2px);
  display: flex; justify-content: center; align-items: flex-start; padding-top: 12vh;
}
.cp {
  width: 560px; max-width: 92vw; max-height: 60vh; display: grid; grid-template-rows: auto minmax(0, 1fr);
  background: #fff; border: 1px solid var(--border); border-radius: 16px;
  box-shadow: 0 30px 70px -18px rgba(23, 34, 59, 0.3); overflow: hidden;
}
.cp-input {
  display: flex; align-items: center; gap: 10px; padding: 14px 16px;
  border-bottom: 1px solid var(--border);
}
.cp-input input { border: 0; outline: 0; flex: 1; font-size: 15px; color: var(--t1); background: transparent; }
.cp-body { overflow: auto; padding: 8px; }
.cp-label { font-size: 11px; font-weight: 700; color: var(--t3); letter-spacing: 0.6px; padding: 10px 10px 4px; }
.cp-item {
  display: grid; grid-template-columns: 20px auto minmax(0, 1fr); align-items: center; gap: 10px;
  padding: 9px 12px; border-radius: 10px; cursor: pointer; font-size: 13.5px;
}
.cp-item.active, .cp-item:hover { background: var(--p-weak); }
.cp-title { font-weight: 600; color: var(--t1); white-space: nowrap; }
.cp-sub { color: var(--t3); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
