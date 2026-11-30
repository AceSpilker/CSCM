<script setup lang="ts">
/**
 * 全局搜索（prototype #globalSearch + P.popover）：锚定在顶栏搜索框下方的 .pop.w-xl 气泡，
 * 分组展示服务器 / 域名 / 证书 / 任务，↑↓ 选择、回车跳转、Esc 关闭；⌘K / Ctrl+K 全局唤起。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { certApi } from '@/api/cert'
import { domainApi, serverApi } from '@/api/resource'
import { taskApi } from '@/api/task'

const props = defineProps<{ modelValue: boolean; anchor: HTMLElement | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const router = useRouter()
const open = computed({ get: () => props.modelValue, set: (v: boolean) => emit('update:modelValue', v) })
const keyword = ref('')
const loading = ref(false)
const active = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)
const results = reactive<{
  server: any[]; domain: any[]; certificate: any[]; task: any[]
}>({ server: [], domain: [], certificate: [], task: [] })

type Tone = 'blue' | 'cyan' | 'violet' | 'gray'
/** 分组定义与原型一致：图标 / 底色 / 副标题 */
const groups = computed(() => [
  { label: '服务器', icon: 'server', tone: 'blue' as Tone, items: results.server.map((r) => ({ id: 'S' + r.id, title: r.serverName, sub: `${r.host}:${r.sshPort}`, path: `/resource/servers/${r.id}` })) },
  { label: '域名', icon: 'globe', tone: 'cyan' as Tone, items: results.domain.map((r) => ({ id: 'D' + r.id, title: r.domainName, sub: r.remark || '域名', path: '/resource/domains' })) },
  { label: '证书', icon: 'shield-check', tone: 'violet' as Tone, items: results.certificate.map((r) => ({ id: 'C' + r.id, title: r.certificateName, sub: r.primaryDomain, path: `/cert/certificates/${r.id}` })) },
  { label: '任务', icon: 'hash', tone: 'gray' as Tone, items: results.task.map((r) => ({ id: 'T' + r.id, title: r.taskNo, sub: r.taskName, path: `/ops/tasks/${r.id}` })) },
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
    open.value = !open.value
  }
}

watch(open, async (v) => {
  if (v) {
    active.value = 0
    await nextTick()
    inputEl.value?.focus()
  } else {
    keyword.value = ''
    results.server = []; results.domain = []; results.certificate = []; results.task = []
  }
})

onMounted(() => window.addEventListener('keydown', globalKey))
onBeforeUnmount(() => window.removeEventListener('keydown', globalKey))

defineExpose({ show: () => (open.value = true) })
</script>

<template>
  <Popover v-model="open" :anchor="anchor" width="w-xl" align="left">
    <div class="input" style="margin: 6px; width: 340px">
      <CIcon name="search" />
      <input ref="inputEl" v-model="keyword" placeholder="搜索服务器、域名、证书、任务编号…" @input="onInput" @keydown="onKeydown" />
      <kbd>Esc</kbd>
    </div>
    <div style="max-height: 360px; overflow: auto; min-height: 60px">
      <div v-if="loading" style="padding: 22px; text-align: center; color: var(--t3); font-size: 12.5px">搜索中…</div>
      <template v-else-if="groups.length">
        <template v-for="g in groups" :key="g.label">
          <div class="pop-head">{{ g.label }}</div>
          <div
            v-for="item in g.items"
            :key="item.id"
            class="pop-item"
            :class="{ active: flat[active]?.id === item.id }"
            @mouseenter="active = flat.findIndex((x) => x.id === item.id)"
            @click="go(item)"
          >
            <span class="ticon" :class="'bg-' + g.tone"><CIcon :name="g.icon" /></span>
            <span style="flex: 1; min-width: 0">
              <div class="ellipsis" style="font-weight: 600">{{ item.title }}</div>
              <div class="ellipsis muted" style="font-size: 11.5px">{{ item.sub }}</div>
            </span>
          </div>
        </template>
      </template>
      <div v-else-if="keyword" style="padding: 22px; text-align: center; color: var(--t3); font-size: 12.5px">没有匹配的结果</div>
      <div v-else style="padding: 22px; text-align: center; color: var(--t3); font-size: 12.5px">
        输入关键词，例如 <b>api</b>、<b>example.cn</b>、<b>T-20261130</b>
      </div>
    </div>
  </Popover>
</template>

<style scoped>
.pop-item.active { background: var(--p-weak); color: var(--p-strong); }
</style>
