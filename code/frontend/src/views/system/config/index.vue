<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { systemApi } from '@/api/auth'

const list = ref<any[]>([])
const edits = ref<Record<number, string>>({})

async function load() {
  list.value = (await systemApi.configs()) as unknown as any[]
}

async function save(row: any) {
  await systemApi.updateConfig(row.id, edits.value[row.id] ?? row.value)
  ElMessage.success(`已保存 ${row.key}（记录到操作日志）`)
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="系统配置" desc="运行参数；ACME 环境、Host Key 策略、审计开关等敏感项保存需二次确认并记录操作日志">
    <div class="card">
      <div class="card-body flush">
        <el-table :data="list" height="100%">
          <el-table-column label="参数键" min-width="220">
            <template #default="{ row }"><span class="mono">{{ row.key }}</span> <el-tag v-if="row.isBuiltin" size="small" type="info">内置</el-tag></template>
          </el-table-column>
          <el-table-column prop="name" label="说明" min-width="220" />
          <el-table-column label="参数值" min-width="260">
            <template #default="{ row }">
              <el-input :model-value="edits[row.id] ?? row.value" size="small" @update:model-value="(v: string) => (edits[row.id] = v)" />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="100" align="right" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="save(row)">保存</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>
  </PageShell>
</template>

<style scoped>
.mono { font-family: var(--mono); }
</style>
