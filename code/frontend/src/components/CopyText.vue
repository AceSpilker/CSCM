<script setup lang="ts">
/**
 * 长哈希缩略展示（docs/frontend.html 状态与错误呈现 / 详情页）：指纹、序列号、校验值默认只显示首尾若干位，
 * 悬停显示完整值（title），点击复制到剪贴板；完整值始终来自后端，不在前端二次计算。
 */
import { toast } from '@/components/ui/feedback'

const props = withDefaults(defineProps<{
  value?: string | null
  head?: number
  tail?: number
  /** 复制成功提示中的名称，例如「SHA-256 指纹」 */
  label?: string
  /** 为 true 时完整显示（不缩略），仅提供复制 */
  full?: boolean
}>(), { head: 8, tail: 6 })

const short = () => {
  const v = props.value || ''
  return !props.full && v.length > props.head + props.tail + 1 ? `${v.slice(0, props.head)}…${v.slice(-props.tail)}` : v
}

async function copy() {
  if (!props.value) return
  try {
    await navigator.clipboard.writeText(props.value)
    toast.success('已复制', props.label ? `${props.label} ${props.value.slice(0, 16)}…` : props.value.slice(0, 48))
  } catch {
    toast.error('复制失败', '当前环境不允许访问剪贴板，请手动选择文本')
  }
}
</script>

<template>
  <span v-if="value" class="copy-text mono" :title="`${label ? label + '：' : ''}${value}\n点击复制`" role="button" tabindex="0" @click="copy" @keydown.enter="copy">
    <span class="ct-text">{{ short() }}</span>
    <CIcon name="copy" class="cp" />
  </span>
  <span v-else class="muted">—</span>
</template>

<style scoped>
.copy-text { cursor: copy; display: inline-flex; align-items: center; gap: 5px; max-width: 100%; min-width: 0; vertical-align: middle; }
.copy-text :deep(.cp) { width: 12px; height: 12px; opacity: 0; color: var(--t3); flex: none; transition: opacity .15s; }
.copy-text:hover :deep(.cp), .copy-text:focus-visible :deep(.cp) { opacity: 1; }
.ct-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
