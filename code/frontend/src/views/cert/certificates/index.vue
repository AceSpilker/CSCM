<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import Tabs from '@/components/Tabs.vue'
import { fmtTime } from '@/api/request'
import { certApi } from '@/api/cert'

const router = useRouter()
const list = ref<any[]>([])
const total = ref(0)
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '' })

const tabItems = computed(() => [
  { key: 'ALL', label: '全部' },
  { key: 'ACTIVE', label: '有效' },
  { key: 'PENDING', label: '申请中' },
  { key: 'EXPIRED', label: '已过期' },
  { key: 'ARCHIVED', label: '已归档' },
])

const days = (row: any) => {
  if (!row.notAfter) return { text: '—', pill: 'pill-gray' }
  const left = Math.ceil((new Date(row.notAfter).getTime() - Date.now()) / 86400000)
  if (left < 0) return { text: `已过期 ${-left} 天`, pill: 'pill-red' }
  if (left <= 7) return { text: `剩 ${left} 天`, pill: 'pill-red' }
  if (left <= 30) return { text: `剩 ${left} 天`, pill: 'pill-amber' }
  return { text: `剩 ${left} 天`, pill: 'pill-green' }
}
const levelPill = (row: any) => ({ NORMAL: 'pill-green', REMIND: 'pill-amber', WARN: 'pill-orange', CRITICAL: 'pill-red', EXPIRED: 'pill-red' } as Record<string, string>)[row.expiryLevel] || 'pill-gray'
const levelText = (row: any) => ({ NORMAL: '正常', REMIND: '提醒', WARN: '警告', CRITICAL: '严重警告', EXPIRED: '已过期' } as Record<string, string>)[row.expiryLevel] || '正常'

async function load() {
  const data: any = await certApi.list({ ...query, tab: tab.value })
  list.value = data.list
  total.value = data.total
}

async function doDeploy(row: any) {
  await ElMessageBox.confirm(
    `将证书「${row.certificateName}」部署到目标服务器？部署会生成新版本目录、原子切换 current 并 reload。`,
    '部署确认', { type: 'warning' })
  const res: any = await certApi.deploy(row.id)
  ElMessage.success(`部署任务已创建 ${res.taskNo}（部署记录页可看进度）`)
}

async function archive(row: any) {
  await ElMessageBox.confirm(
    `归档证书「${row.certificateName}」？归档后停止续期与部署并释放其覆盖的域名；已部署的证书文件不会自动删除。`,
    '归档证书', { type: 'warning' })
  await certApi.archive(row.id)
  ElMessage.success('已归档，域名占用已释放')
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="证书列表" desc="每张证书拥有独立私钥与独立 Certbot lineage；私钥仅保存在中央服务器，不提供查看与下载">
    <template #actions>
      <button class="btn" @click="load"><el-icon :size="14"><Refresh /></el-icon> 刷新</button>
      <button class="btn btn-primary" @click="router.push('/cert/certificates/apply')">
        <el-icon :size="14"><Plus /></el-icon> 申请证书
      </button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar">
        <div class="input w-sm">
          <el-icon :size="15"><Search /></el-icon>
          <input v-model="query.search" placeholder="搜索证书名、域名、序列号" @keyup.enter="((query.page = 1), load())" />
        </div>
        <div class="spacer" />
        <span style="font-size: 12.5px; color: var(--t3)">共 {{ total }} 张</span>
      </div>
      <div class="list-scroll">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 240px">证书</th><th>域名</th><th>目标服务器</th><th>到期时间</th>
              <th>状态</th><th>自动化</th><th>最近部署</th><th style="width: 150px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in list" :key="row.id">
              <td>
                <div class="ncell">
                  <span class="ncell-ico" style="background: var(--green-weak); color: var(--green-text)"><el-icon :size="16"><Postcard /></el-icon></span>
                  <div>
                    <b>{{ row.certificateName }}</b>
                    <span class="sub mono">{{ row.lineageName }}</span>
                  </div>
                </div>
              </td>
              <td><span class="mono">{{ row.primaryDomain }}</span><span class="sub" v-if="row.domains.length > 1">+{{ row.domains.length - 1 }} SAN</span></td>
              <td><span class="mono" style="font-size: 12px">{{ row.serverId }}</span></td>
              <td>
                <span class="mono num">{{ row.notAfter || '—' }}</span>
                <span v-if="row.notAfter" class="pill" :class="days(row).pill" style="margin-left: 6px">{{ days(row).text }}</span>
              </td>
              <td>
                <span class="pill" :class="levelPill(row)"><span class="dot" />{{ levelText(row) }}</span>
                <span v-if="row.acmeEnvironment === 'production'" class="tag tag-rose" style="margin-left: 4px">Production</span>
                <span v-else class="tag tag-blue" style="margin-left: 4px">Staging</span>
              </td>
              <td>
                <span class="pill" :class="row.autoRenew ? 'pill-green' : 'pill-gray'">续期 {{ row.autoRenew ? '开' : '关' }}</span>
                <span class="pill" :class="row.autoDeploy ? 'pill-green' : 'pill-gray'" style="margin-left: 4px">部署 {{ row.autoDeploy ? '开' : '关' }}</span>
              </td>
              <td><span class="sub">{{ fmtTime(row.lastDeployTime) }}</span></td>
              <td class="r">
                <div class="actions">
                  <button class="btn btn-ghost btn-xs" @click="router.push(`/cert/certificates/${row.id}`)"><el-icon :size="12"><View /></el-icon></button>
                  <button class="btn btn-ghost btn-xs" @click="certApi.renew(row.id).then(() => ElMessage.success('续期任务已创建'))"><el-icon :size="12"><RefreshRight /></el-icon></button>
                  <button class="btn btn-ghost btn-xs" @click="doDeploy(row)"><el-icon :size="12"><Promotion /></el-icon></button>
                  <button class="btn btn-ghost btn-xs" style="color: var(--red-text)" @click="archive(row)"><el-icon :size="12"><Delete /></el-icon></button>
                </div>
              </td>
            </tr>
            <tr v-if="!list.length">
              <td colspan="8"><div class="tbl-empty"><el-icon :size="36" style="color: var(--t4)"><Postcard /></el-icon><div>暂无证书，点击右上角「申请证书」开始</div></div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <span>共 {{ total }} 条 · 每页 {{ query.page_size }} 条</span>
        <span class="spacer" />
        <button class="pg" :disabled="query.page <= 1" @click="((query.page--), load())"><el-icon :size="13"><ArrowLeft /></el-icon></button>
        <button class="pg active">{{ query.page }}</button>
        <button class="pg" :disabled="query.page * query.page_size >= total" @click="((query.page++), load())"><el-icon :size="13"><ArrowRight /></el-icon></button>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 2px; }
</style>
