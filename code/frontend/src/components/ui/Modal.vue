<script setup lang="ts">
/**
 * 模态弹窗（prototype P.modal）：.modal-wrap 居中 + .modal（头 / 体滚动 / 脚）。
 * 宽度档位与原型一致：默认 660 / w-sm 460 / w-lg 860 / w-xl 1040。
 */
import { onBeforeUnmount, onMounted } from 'vue'
const props = withDefaults(defineProps<{
  modelValue: boolean
  title?: string
  sub?: string
  width?: '' | 'w-sm' | 'w-lg' | 'w-xl'
  closeOnClickOverlay?: boolean
}>(), { width: '', closeOnClickOverlay: true })
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

function close() { emit('update:modelValue', false) }
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && props.modelValue) close() }
// Esc 关闭：监听挂在 window，随组件生命周期增删（仅打开时响应）
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <div v-if="modelValue" class="modal-wrap" @mousedown="(e: MouseEvent) => e.target === e.currentTarget && closeOnClickOverlay && close()">
      <div class="modal" :class="width" role="dialog" aria-modal="true">
        <div class="modal-head">
          <div style="flex: 1; min-width: 0">
            <slot name="steps" />
            <div class="modal-title">{{ title }}</div>
            <div v-if="sub" class="modal-sub">{{ sub }}</div>
          </div>
          <button class="x-btn" type="button" aria-label="关闭" @click="close"><CIcon name="x" /></button>
        </div>
        <div class="modal-body"><slot /></div>
        <div v-if="$slots.foot" class="modal-foot"><slot name="foot" /></div>
      </div>
    </div>
  </Teleport>
</template>
