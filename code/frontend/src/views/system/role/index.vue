<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { systemApi } from '@/api/auth'

const roles = ref<any[]>([])
const menus = ref<any[]>([])
const dlg = reactive({ visible: false, id: 0, name: '', code: '', remark: '', menuIds: [] as number[] })
const matrixDlg = reactive({ visible: false, role: null as any, checked: [] as number[] })

async function load() {
  roles.value = (await systemApi.roles()) as unknown as any[]
  const tree: any = await systemApi.menus()
  menus.value = tree
}

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, name: '', code: '', remark: '', menuIds: [] })
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, name: row.name, code: row.code, remark: row.remark, menuIds: [...row.menuIds] })
}
async function save() {
  if (!dlg.name) return ElMessage.warning('角色名称必填')
  if (dlg.id) await systemApi.updateRole(dlg.id, { name: dlg.name, remark: dlg.remark, status: true, menuIds: dlg.menuIds })
  else await systemApi.createRole({ name: dlg.name, code: dlg.code, remark: dlg.remark, menuIds: dlg.menuIds })
  ElMessage.success('已保存')
  dlg.visible = false
  await load()
}
async function remove(row: any) {
  await ElMessageBox.confirm(`删除角色「${row.name}」？`, '删除角色', { type: 'warning' })
  await systemApi.deleteRole(row.id)
  ElMessage.success('已删除')
  await load()
}
function openMatrix(row: any) {
  matrixDlg.role = row
  matrixDlg.checked = [...row.menuIds]
  matrixDlg.visible = true
}
async function saveMatrix() {
  await systemApi.updateRole(matrixDlg.role.id, { name: matrixDlg.role.name, remark: matrixDlg.role.remark, status: true, menuIds: matrixDlg.checked })
  ElMessage.success('权限矩阵已保存')
  matrixDlg.visible = false
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="角色管理" desc="五个内置角色；超级管理员固定全部权限且不可编辑">
    <template #actions>
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon> 新增角色</el-button>
    </template>
    <div style="display: grid; grid-auto-rows: min-content; gap: 12px; overflow: auto; min-height: 0">
      <div v-for="r in roles" :key="r.id" class="card" style="grid-template-rows: auto">
        <div class="card-body" style="display: grid; grid-template-columns: 44px minmax(0, 1fr) auto; gap: 14px; align-items: center">
          <el-avatar :size="40" :style="{ background: r.code === 'super_admin' ? 'var(--p-grad)' : 'var(--surface-3)', color: r.code === 'super_admin' ? '#fff' : 'var(--t2)' }">
            {{ r.name.slice(0, 1) }}
          </el-avatar>
          <div>
            <b>{{ r.name }}</b>
            <span class="mono" style="margin-left: 8px; color: var(--t3); font-size: 12px">{{ r.code }}</span>
            <div style="color: var(--t2); font-size: 12.5px; margin-top: 3px">{{ r.remark }} · {{ r.menuIds.length }} 个权限点 · {{ r.userCount }} 个用户</div>
          </div>
          <div style="display: flex; gap: 6px">
            <el-button size="small" @click="openMatrix(r)">权限矩阵</el-button>
            <el-button size="small" :disabled="r.code === 'super_admin'" @click="openEdit(r)">编辑</el-button>
            <el-button size="small" type="danger" plain :disabled="r.code === 'super_admin'" @click="remove(r)">删除</el-button>
          </div>
        </div>
      </div>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑角色' : '新增角色'" width="440px">
      <el-form label-width="80px">
        <el-form-item label="角色名称"><el-input v-model="dlg.name" /></el-form-item>
        <el-form-item v-if="!dlg.id" label="角色编码"><el-input v-model="dlg.code" placeholder="英文下划线，如 ops_admin" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="dlg.remark" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="matrixDlg.visible" :title="`权限矩阵 · ${matrixDlg.role?.name}`" width="640px">
      <el-tree
        :key="matrixDlg.role?.id"
        :data="menus"
        show-checkbox
        node-key="id"
        :default-checked-keys="matrixDlg.checked"
        :props="{ label: 'title', children: 'children' }"
        @check="(_: any, { checkedNodes, checkedKeys, halfCheckedKeys }: any) => (matrixDlg.checked = [...checkedKeys, ...halfCheckedKeys])"
        style="max-height: 50vh; overflow: auto"
      />
      <template #footer>
        <el-button @click="matrixDlg.visible = false">取消</el-button>
        <el-button type="primary" @click="saveMatrix">保存</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>

<style scoped>
.mono { font-family: var(--mono); }
</style>
