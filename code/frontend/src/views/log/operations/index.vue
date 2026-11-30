<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import { logsApi } from '@/api/logs'

const list = ref<any[]>([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 20, search: '', module: '', user: '' })

const codePill = (c: number) => (c < 400 ? 'pill-green' : c < 500 ? 'pill-amber' : 'pill-red')

async function load() {
  const data: any = await logsApi.operations({ ...query, module: query.module || undefined, user: query.user || undefined })
  list.value = data.list
  total.value = data.total
}

onMounted(load)
</script>

<template>
  <PageShell title="系统操作日志" desc="记录登录、资源管理、证书申请 / 续期 / 部署、删除与系统配置变更；保留 90 天">
    <section class="card list-card">
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索路径、参数、操作人" @keyup.enter="((query.page = 1), load())" />
        </div>
        <el-input v-model="query.module" placeholder="模块（如 cscm / auth）" clearable style="width: 180px" @change="((query.page = 1), load())" />
        <el-input v-model="query.user" placeholder="操作人" clearable style="width: 140px" @change="((query.page = 1), load())" />
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr><th>时间</th><th>操作人</th><th>模块</th><th>操作</th><th>对象</th><th>IP</th><th>结果</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id">
              <td><span class="mono num" style="font-size: 12px">{{ row.time }}</span></td>
              <td><b>{{ row.user }}</b></td>
              <td><span class="tag tag-blue">{{ row.module || '—' }}</span></td>
              <td><span class="mono" style="font-size: 12px">{{ row.method }} {{ row.path }}</span></td>
              <td>
                <span class="sub" style="white-space: normal; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical">{{ row.params || '—' }}</span>
              </td>
              <td><span class="mono" style="font-size: 12px">{{ row.ip }}</span></td>
              <td><span class="pill" :class="codePill(row.code)"><span class="dot" />{{ row.code }}</span></td>
            </tr>
            <tr v-if="!list.length"><td colspan="7"><div class="tbl-empty">暂无操作日志</div></td></tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <span>共 {{ total }} 条 · 每页 {{ query.page_size }} 条</span><span class="spacer" />
        <button class="pg" :disabled="query.page <= 1" @click="((query.page--), load())"><el-icon :size="13"><ArrowLeft /></el-icon></button>
        <button class="pg active">{{ query.page }}</button>
        <button class="pg" :disabled="query.page * query.page_size >= total" @click="((query.page++), load())"><el-icon :size="13"><ArrowRight /></el-icon></button>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); }
</style>
