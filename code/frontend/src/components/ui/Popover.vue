<script setup lang="ts">
/**
 * 锚定气泡（prototype P.popover）：.pop 固定定位到触发元素下方，点击外部 / Esc 关闭。
 * anchor 为触发元素；align left=左对齐锚点，right=右对齐锚点（默认）；宽度档位 w(240) / w-lg(360) / w-xl(420)。
 */
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  modelValue: boolean
  anchor: HTMLElement | null
  width?: '' | 'w' | 'w-lg' | 'w-xl'
  align?: 'left' | 'right'
}>(), { width: 'w', align: 'right' })
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const popEl = ref<HTMLElement | null>(null)

function place() {
  const pop = popEl.value
  const a = props.anchor
  if (!pop || !a) return
  const r = a.getBoundingClientRect()
  const pw = pop.offsetWidth
  const ph = pop.offsetHeight
  let left = Math.max(8, props.align === 'left' ? r.left : r.right - pw)
  if (left + pw > window.innerWidth - 8) left = window.innerWidth - pw - 8
  pop.style.left = `${left}px`
  pop.style.top = `${Math.min(r.bottom + 6, window.innerHeight - ph - 8)}px`
}

function onDoc(e: MouseEvent) {
  const t = e.target as Node
  if (popEl.value?.contains(t) || props.anchor?.contains(t)) return
  emit('update:modelValue', false)
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') emit('update:modelValue', false) }
function onResize() { place() }

watch(() => props.modelValue, async (v) => {
  if (v) {
    await nextTick()
    place()
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    window.addEventListener('resize', onResize)
  } else {
    document.removeEventListener('mousedown', onDoc)
    document.removeEventListener('keydown', onKey)
    window.removeEventListener('resize', onResize)
  }
})
onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDoc)
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', onResize)
})
defineExpose({ place })
</script>

<template>
  <Teleport to="body">
    <div v-if="modelValue" ref="popEl" class="pop" :class="width" @mousedown.stop>
      <slot />
    </div>
  </Teleport>
</template>
