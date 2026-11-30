<script setup lang="ts">
/** 页面骨架（docs/frontend.html 布局约束 + prototype .page-head）：页头 auto / 主体 minmax(0,1fr)。 */
defineProps<{ title: string; desc?: string; back?: boolean | string }>()
defineEmits<{ (e: 'back'): void }>()
</script>

<template>
  <div class="page">
    <div class="pg-head">
      <div class="page-head">
        <div>
          <a v-if="back" class="back-link" @click="$emit('back')">
            <el-icon :size="13"><ArrowLeft /></el-icon> 返回
          </a>
          <div class="page-title">{{ title }}</div>
          <div v-if="desc" class="page-desc">{{ desc }}</div>
        </div>
        <div class="page-actions">
          <slot name="actions" />
        </div>
      </div>
    </div>
    <div class="pg-body lay-1">
      <slot />
    </div>
  </div>
</template>
