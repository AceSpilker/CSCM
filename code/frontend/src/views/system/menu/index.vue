<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { systemApi } from '@/api/auth'

const tree = ref<any[]>([])
const dlg = reactive({ visible: false, id: 0, form: { name: '', title: '', menu_type: 'menu', icon: '', path: '', component: '', permission: '', visible: true, order: 1, parentId: null as number | null } })

async function load() {
  tree.value = (await systemApi.menus()) as unknown as any[]
}

function openCreate(parent?: any, type = 'menu') {
  Object.assign(dlg, { visible: true, id: 0, form: { name: '', title: '', menu_type: type, icon: '', path: '', component: '', permission: '', visible: true, order: 1, parentId: parent?.id ?? null } })
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, form: { name: row.name, title: row.title, menu_type: row.type, icon: row.icon, path: row.path, component: row.component, permission: row.permission, visible: !row.hidden, order: row.order, parentId: row.parentId } })
}
async function save() {
  if (!dlg.form.name || !dlg.form.title) return ElMessage.warning('路由名与显示名必填')
  if (dlg.id) await systemApi.updateMenu(dlg.id, { ...dlg.form })
  else await systemApi.createMenu({ ...dlg.form })
  ElMessage.success('已保存')
  dlg.visible = false
  await load()
}
async function remove(row: any) {
  await ElMessageBox.confirm(`删除「${row.title}」？（${row.children?.length ? '存在子节点，需先删除子节点' : '按钮 / 菜单删除后权限立即失效'}）`, '删除', { type: 'warning' })
  await systemApi.deleteMenu(row.id)
  ElMessage.success('已删除')
  await load()
}

onMounted(load)
</script>

<template>
  <PageShell title="权限管理" desc="菜单与按钮权限点（三段式权限串）；角色侧授权见「角色管理 · 权限矩阵」">
    <template #actions>
      <el-button type="primary" @click="openCreate(undefined, 'dir')"><el-icon><Plus /></el-icon> 新增目录</el-button>
    </template>
    <div class="card">
      <div class="card-body flush">
        <el-table :data="tree" row-key="id" default-expand-all height="100%">
          <el-table-column label="显示名" min-width="200">
            <template #default="{ row }"><b>{{ row.title }}</b> <span class="mono" style="color: var(--t3); font-size: 12px">{{ row.name }}</span></template>
          </el-table-column>
          <el-table-column label="类型" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.type === 'dir' ? 'warning' : row.type === 'button' ? 'info' : 'primary'">
                {{ row.type === 'dir' ? '目录' : row.type === 'button' ? '按钮' : '菜单' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="权限标识" min-width="220">
            <template #default="{ row }"><span v-if="row.permission" class="mono">{{ row.permission }}</span><span v-else style="color: var(--t4)">—</span></template>
          </el-table-column>
          <el-table-column prop="path" label="路径" min-width="150" />
          <el-table-column prop="component" label="组件" min-width="180" />
          <el-table-column label="操作" width="150" align="right" fixed="right">
            <template #default="{ row }">
              <el-button v-if="row.type !== 'button'" link type="primary" @click="openCreate(row, row.type === 'dir' ? 'menu' : 'button')">加子项</el-button>
              <el-button link @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" @click="remove(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑' : '新增'" width="520px">
      <el-form label-width="90px">
        <el-form-item label="类型">
          <el-radio-group v-model="dlg.form.menu_type" :disabled="!!dlg.id">
            <el-radio-button value="dir">目录</el-radio-button>
            <el-radio-button value="menu">菜单</el-radio-button>
            <el-radio-button value="button">按钮</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="路由名"><el-input v-model="dlg.form.name" placeholder="英文，唯一" /></el-form-item>
        <el-form-item label="显示名"><el-input v-model="dlg.form.title" /></el-form-item>
        <el-form-item label="权限标识"><el-input v-model="dlg.form.permission" placeholder="app:resource:action" /></el-form-item>
        <el-form-item v-if="dlg.form.menu_type !== 'button'" label="路径"><el-input v-model="dlg.form.path" /></el-form-item>
        <el-form-item v-if="dlg.form.menu_type === 'menu'" label="组件"><el-input v-model="dlg.form.component" placeholder="views 下相对路径，如 resource/servers/index" /></el-form-item>
        <el-form-item v-if="dlg.form.menu_type !== 'button'" label="图标"><el-input v-model="dlg.form.icon" placeholder="Element Plus 图标名" /></el-form-item>
        <el-form-item label="排序"><el-input-number v-model="dlg.form.order" :min="0" /></el-form-item>
        <el-form-item label="显示"><el-switch v-model="dlg.form.visible" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>

<style scoped>
.mono { font-family: var(--mono); }
</style>
