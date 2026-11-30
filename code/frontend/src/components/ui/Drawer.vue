<script setup lang="ts">
/** 右侧抽屉（prototype P.drawer）：.overlay 遮罩 + .drawer（头 / 体滚动 / 脚）；宽度 620 / w-sm 460 / w-lg 780。title / sub 支持插槽（含状态胶囊）。 */
import { onBeforeUnmount, onMounted } from 'vue'
const props = withDefaults(defineProps<{
  modelValue: boolean
  title?: string
  sub?: string
  width?: '' | 'w-sm' | 'w-lg'
}>(), { width: '' })
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

function close() { emit('update:modelValue', false) }
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && props.modelValue) close() }
// Esc 关闭：监听挂在 window，随组件生命周期增删（仅打开时响应）
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <template v-if="modelValue">
      <div class="overlay" @click="close" />
      <aside class="drawer" :class="width" role="dialog" aria-modal="true">
        <div class="drawer-head">
          <div style="flex: 1; min-width: 0">
            <div class="drawer-title"><slot name="title">{{ title }}</slot></div>
            <div v-if="$slots.sub || sub" class="drawer-sub"><slot name="sub">{{ sub }}</slot></div>
          </div>
          <button class="x-btn" type="button" aria-label="关闭" @click="close"><CIcon name="x" /></button>
        </div>
        <div class="drawer-body"><slot /></div>
        <div v-if="$slots.foot" class="drawer-foot"><slot name="foot" /></div>
      </aside>
    </template>
  </Teleport>
</template>
