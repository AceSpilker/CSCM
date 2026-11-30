<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import { fmtTime } from '@/api/request'
import { certApi } from '@/api/cert'

const route = useRoute()
const router = useRouter()
const cert = ref<any>(null)

onMounted(async () => {
  cert.value = await certApi.detail(Number(route.params.id))
})
</script>

<template>
  <PageShell :title="cert?.certificateName || '证书详情'"
             :desc="cert ? `${cert.primaryDomain} · ${cert.acmeEnvironment} · ${cert.issuer}` : ''"
             back @back="router.push('/cert/certificates')">
    <div class="pg-body" style="grid-template-columns: minmax(0, 2.2fr) minmax(0, 1fr)" v-if="cert">
      <CardShell title="证书信息" icon="Postcard">
        <div class="kv">
          <div class="kv-item"><span>lineage</span><b class="mono">{{ cert.lineageName }}</b></div>
          <div class="kv-item"><span>主域名</span><b class="mono">{{ cert.primaryDomain }}</b></div>
          <div class="kv-item"><span>覆盖域名</span><b class="mono">{{ cert.domains.join('、') }}</b></div>
          <div class="kv-item"><span>颁发机构</span><b>{{ cert.issuer }}</b></div>
          <div class="kv-item"><span>序列号</span><b class="mono">{{ cert.serialNumber }}</b></div>
          <div class="kv-item"><span>SHA-256 指纹</span><b class="mono">{{ cert.fingerprintMasked }}</b></div>
          <div class="kv-item"><span>私钥类型</span><b>{{ cert.keyType }}</b></div>
          <div class="kv-item"><span>生效 / 到期</span><b>{{ cert.notBefore }} ~ {{ cert.notAfter }}</b></div>
        </div>
        <div class="notice-tip" style="margin-top: 14px">
          <span class="dot dot-blue" style="margin-top: 5px" />
          <div>私钥保存在中央服务器 Certbot 目录（lineage），权限 0600；平台不提供私钥查看与下载。</div>
        </div>
      </CardShell>
      <div style="display: grid; gap: 14px; grid-auto-rows: min-content">
        <CardShell title="自动化" icon="RefreshRight">
          <div style="display: flex; gap: 8px; flex-wrap: wrap">
            <span class="pill" :class="cert.autoRenew ? 'pill-green' : 'pill-gray'"><span class="dot" />自动续期 {{ cert.autoRenew ? '开' : '关' }}</span>
            <span class="pill" :class="cert.autoDeploy ? 'pill-green' : 'pill-gray'"><span class="dot" />自动部署 {{ cert.autoDeploy ? '开' : '关' }}</span>
          </div>
          <div style="display: flex; gap: 8px; margin-top: 14px">
            <el-button size="small" type="primary" plain @click="certApi.renew(cert.id).then(() => ElMessage.success('续期任务已创建'))">立即续期</el-button>
            <el-button size="small" @click="router.push(`/ops/tasks?cert_id=${cert.id}`)">任务历史</el-button>
          </div>
        </CardShell>
        <CardShell title="部署状态" icon="Promotion">
          <div class="kv-item"><span>服务器版本</span><b class="mono">{{ cert.deployedVersion || '— 未部署' }}</b></div>
          <div class="kv-item"><span>最近部署</span><b>{{ fmtTime(cert.lastDeployTime) }}</b></div>
          <div class="kv-item"><span>最近续期</span><b>{{ fmtTime(cert.lastRenewTime) }}</b></div>
          <div v-if="cert.error" class="notice-tip" style="margin-top: 10px">
            <span class="dot dot-red" style="margin-top: 5px" />
            <div>{{ cert.error }}</div>
          </div>
        </CardShell>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.kv-item {
  display: flex; justify-content: space-between; gap: 12px; padding: 8px 2px;
  border-bottom: 1px dashed var(--border); font-size: 13px;
}
.kv-item span { color: var(--t3); white-space: nowrap; }
.kv-item b { font-weight: 550; word-break: break-all; text-align: right; }
.notice-tip {
  display: flex; gap: 9px; padding: 11px 13px;
  background: var(--p-weak); border-radius: 10px; font-size: 12.5px; color: var(--t2); line-height: 1.6;
}
.mono, :deep(.mono) { font-family: var(--mono); }
</style>
