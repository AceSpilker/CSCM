<script setup lang="ts">
/** 页面骨架（docs/frontend.html 布局约束 + prototype .page-head）：页头 auto / 主体 minmax(0,1fr)，主体自身不滚动。
 *  title / desc 支持插槽（详情页标题含图标与状态胶囊）。layout 为主体布局类（默认 lay-1）；noHead 用于仪表盘等无页头页面。 */
withDefaults(defineProps<{ title?: string; desc?: string; back?: boolean | string; backText?: string; layout?: string; noHead?: boolean }>(), {
  backText: '列表', layout: 'lay-1', noHead: false,
})
defineEmits<{ (e: 'back'): void }>()
</script>

<template>
  <div class="page" :class="{ 'no-head': noHead }">
    <div v-if="!noHead" class="pg-head">
      <a v-if="back" class="back-link" @click="$emit('back')"><CIcon name="arrow-left" />返回{{ backText }}</a>
      <div class="page-head">
        <div>
          <h1 class="page-title"><slot name="title">{{ title }}</slot></h1>
          <p v-if="desc || $slots.desc" class="page-desc"><slot name="desc">{{ desc }}</slot></p>
        </div>
        <div class="page-actions"><slot name="actions" /></div>
      </div>
    </div>
    <div class="pg-body" :class="layout">
      <slot />
    </div>
  </div>
</template>
