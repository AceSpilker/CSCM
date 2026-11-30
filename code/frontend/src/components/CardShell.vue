<script setup lang="ts">
/** 卡片骨架（prototype P.card）：头 auto / 体 minmax(0,1fr)，只有卡片体滚动。
 *  icon 为原型图标名；link 为右上角「查看全部」链接文案（点击触发 go）；extra / head 插槽可完全自定义头部。 */
defineProps<{ title?: string; sub?: string; icon?: string; flush?: boolean; link?: string; bodyClass?: string }>()
defineEmits<{ (e: 'go'): void }>()
</script>

<template>
  <section class="card">
    <div v-if="title || $slots.head" class="card-head">
      <slot name="head">
        <div style="min-width: 0">
          <h3 class="card-title"><CIcon v-if="icon" :name="icon" />{{ title }}</h3>
          <div v-if="sub" class="card-sub">{{ sub }}</div>
        </div>
        <span v-if="link" class="card-link" @click="$emit('go')">{{ link }}<CIcon name="chevron-right" /></span>
        <div v-else style="flex: 1" />
        <slot name="extra" />
      </slot>
    </div>
    <div class="card-body" :class="[flush ? 'flush' : '', bodyClass || '']">
      <slot />
    </div>
  </section>
</template>
