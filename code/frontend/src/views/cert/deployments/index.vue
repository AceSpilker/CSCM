<script setup lang="ts">
import PageShell from '@/components/PageShell.vue'

// 阶段 3 交付：部署记录 + 详情抽屉 + 回滚
</script>

<template>
  <PageShell title="部署记录" desc="每次部署生成独立的版本目录并原子切换 current；检查失败自动回滚，历史版本可用于回滚">
    <div class="card">
      <div class="card-body" style="display: grid; place-items: center; min-height: 300px; color: var(--t3)">
        <div style="text-align: center">
          <el-icon :size="42"><Promotion /></el-icon>
          <div style="margin-top: 10px">部署编排随阶段 3 交付</div>
        </div>
      </div>
    </div>
  </PageShell>
</template>
