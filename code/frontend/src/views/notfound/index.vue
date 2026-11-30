<script setup lang="ts">
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'

const router = useRouter()
</script>

<template>
  <PageShell title="页面不存在或无访问权限" desc="请检查地址是否正确；如需访问该页面，请联系管理员分配对应角色">
    <div class="card">
      <div class="card-body" style="display: grid; place-items: center; min-height: 300px; color: var(--t3)">
        <div style="text-align: center">
          <CIcon name="alert-triangle" :size="42" style="color: var(--amber)" />
          <div style="margin-top: 10px; font-size: 15px; color: var(--t1); font-weight: 650">404 · 未找到页面</div>
          <div style="margin-top: 4px; font-size: 12.5px">当前账号未分配该菜单，或访问的地址不存在</div>
          <button class="btn btn-primary" style="margin-top: 16px" type="button" @click="router.push('/dashboard')"><CIcon name="dashboard" />返回仪表盘</button>
        </div>
      </div>
    </div>
  </PageShell>
</template>
