<script setup lang="ts">
import { useRoute } from 'vue-router'
import PageShell from '@/components/PageShell.vue'

// 动态菜单里组件尚未实现的路由：占位页（实施计划按阶段补齐）
const route = useRoute()
</script>

<template>
  <PageShell :title="((route.meta.menu as any)?.title as string) || '建设中'" desc="该页面随对应实施阶段交付">
    <div class="card">
      <div class="card-body" style="display: grid; place-items: center; min-height: 300px; color: var(--t3)">
        <div style="text-align: center">
          <el-icon :size="42"><Box /></el-icon>
          <div style="margin-top: 10px">页面建设中</div>
        </div>
      </div>
    </div>
  </PageShell>
</template>
