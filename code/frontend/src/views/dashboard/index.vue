<script setup lang="ts">
import PageShell from '@/components/PageShell.vue'
import { useAuthStore } from '@/stores/auth'

// 阶段 0 占位仪表盘：阶段 5 接入 /api/v1/dashboard/ 真实统计
const store = useAuthStore()
const cards = [
  ['服务器', 'resource/servers'], ['域名', 'resource/domains'], ['证书', 'cert/certificates'],
  ['到期监控', 'monitor/expiry'], ['任务', 'ops/tasks'], ['告警', 'monitor/alerts'],
]
</script>

<template>
  <PageShell title="仪表盘" :desc="`欢迎回来，${store.user?.nickname || store.user?.username} · 系统概览将在阶段 5 接入真实统计`">
    <div class="card">
      <div class="card-body">
        <div class="quick">
          <div v-for="[t, p] in cards" :key="p" class="quick-item" @click="$router.push('/' + p)">
            <b>{{ t }}</b>
            <span>前往 →</span>
          </div>
        </div>
        <el-alert type="info" :closable="false" show-icon
          title="阶段 0 交付：脚手架落地" description="登录 / RBAC / 动态菜单 / 权限矩阵 / 系统配置已可用；业务模块按实施计划逐阶段接入（资源管理 → 证书申请 → 部署回滚 → 自动续期 → 监控告警 → 日志系统）。" />
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.quick {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}
.quick-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  cursor: pointer;
  color: var(--t1);
  transition: 0.15s;
}
.quick-item:hover {
  border-color: var(--p);
  box-shadow: var(--sh-md);
}
.quick-item span {
  color: var(--t3);
  font-size: 12px;
}
</style>
