<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import { logsApi } from '@/api/logs'

const list = ref<any[]>([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 20, username: '', ok: '' })

async function load() {
  const data: any = await logsApi.login({ ...query, ok: query.ok || undefined })
  list.value = data.list
  total.value = data.total
}

onMounted(load)
</script>

<template>
  <PageShell title="登录日志" desc="登录成功 / 失败全量记录（含验证码错误与锁定事件）；保留 90 天">
    <section class="card list-card">
      <div class="toolbar">
        <el-input v-model="query.username" placeholder="用户名" clearable style="width: 180px" @change="((query.page = 1), load())" />
        <el-select v-model="query.ok" placeholder="全部结果" clearable style="width: 140px" @change="((query.page = 1), load())">
          <el-option value="true" label="成功" />
          <el-option value="false" label="失败" />
        </el-select>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 条</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead><tr><th>时间</th><th>用户名</th><th>结果</th><th>说明</th><th>IP</th><th>User-Agent</th></tr></thead>
          <tbody>
            <tr v-for="row in list" :key="row.id" :class="{ 'hl-red': !row.ok }">
              <td><span class="mono num" style="font-size: 12px">{{ row.time }}</span></td>
              <td><b>{{ row.username }}</b></td>
              <td><span class="pill" :class="row.ok ? 'pill-green' : 'pill-red'"><span class="dot" />{{ row.ok ? '成功' : '失败' }}</span></td>
              <td><span class="mono" style="font-size: 12px">{{ row.msgCode || '—' }}</span></td>
              <td><span class="mono" style="font-size: 12px">{{ row.ip }}</span></td>
              <td><span class="sub" style="white-space: normal; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical">{{ row.userAgent || '—' }}</span></td>
            </tr>
            <tr v-if="!list.length"><td colspan="6"><div class="tbl-empty">暂无登录日志</div></td></tr>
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
