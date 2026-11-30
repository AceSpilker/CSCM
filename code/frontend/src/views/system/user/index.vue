<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { fmtTime } from '@/api/request'
import { systemApi } from '@/api/auth'

const list = ref<any[]>([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 20, search: '' })
const roles = ref<any[]>([])
const dlg = reactive({ visible: false, id: 0, username: '', nickname: '', email: '', phone: '', password: '', roleIds: [] as number[] })

async function load() {
  const data: any = await systemApi.users({ page: query.page, page_size: query.page_size, search: query.search })
  list.value = data.list
  total.value = data.total
}

async function loadRoles() {
  roles.value = (await systemApi.roles()) as unknown as any[]
}

function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, username: '', nickname: '', email: '', phone: '', password: '', roleIds: [] })
}

function openEdit(row: any) {
  Object.assign(dlg, {
    visible: true, id: row.id, username: row.username, nickname: row.nickname,
    email: row.email, phone: row.phone, password: '',
    roleIds: (roles.value || []).filter((r) => row.roles?.includes(r.name)).map((r) => r.id),
  })
}

async function save() {
  if (!dlg.username) return ElMessage.warning('用户名必填')
  if (dlg.id) {
    await systemApi.updateUser(dlg.id, { nickname: dlg.nickname, email: dlg.email, phone: dlg.phone, roles: dlg.roleIds, status: true })
  } else {
    await systemApi.createUser({ username: dlg.username, nickname: dlg.nickname, email: dlg.email, phone: dlg.phone, password: dlg.password || undefined, roles: dlg.roleIds })
  }
  ElMessage.success('已保存')
  dlg.visible = false
  await load()
}

async function toggle(row: any) {
  await systemApi.updateUser(row.id, { status: !row.status, roles: (roles.value || []).filter((r) => row.roles?.includes(r.name)).map((r) => r.id) })
  ElMessage.success(row.status ? '已停用' : '已启用')
  await load()
}

async function resetPwd(row: any) {
  await ElMessageBox.confirm(`将重置「${row.username}」的密码为初始密码，是否继续？`, '重置密码', { type: 'warning' })
  await systemApi.resetPassword(row.id)
  ElMessage.success('密码已重置为 Basic@2026')
}

async function remove(row: any) {
  await ElMessageBox.confirm(`删除用户「${row.username}」？删除后同名可重新创建。`, '删除用户', { type: 'warning', confirmButtonClass: 'el-button--danger' })
  await systemApi.deleteUser(row.id)
  ElMessage.success('已删除（逻辑删除）')
  await load()
}

onMounted(() => (load(), loadRoles()))
</script>

<template>
  <PageShell title="用户管理" desc="多用户登录与权限管理；登录连续失败 5 次锁定 15 分钟，支持记录登录 IP">
    <template #actions>
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon> 新增用户</el-button>
    </template>
    <div class="card">
      <div class="card-body flush">
        <div style="padding: 12px 18px 0">
          <el-input v-model="query.search" placeholder="搜索姓名、用户名、邮箱" clearable style="width: 260px" @change="((query.page = 1), load())" />
        </div>
        <el-table :data="list" height="100%">
          <el-table-column label="用户" min-width="180">
            <template #default="{ row }">
              <div style="display: flex; align-items: center; gap: 10px">
                <el-avatar :size="30" style="background: var(--p-grad)">{{ row.username.slice(0, 1).toUpperCase() }}</el-avatar>
                <div><b>{{ row.nickname || row.username }}</b><div class="mono sub">@{{ row.username }}</div></div>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="角色">
            <template #default="{ row }">
              <el-tag v-for="r in row.roles" :key="r" size="small" style="margin-right: 4px">{{ r }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="email" label="邮箱" min-width="160" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag :type="row.status ? 'success' : 'info'" size="small">{{ row.status ? '启用' : '已停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最后登录" width="150">
            <template #default="{ row }">{{ fmtTime(row.lastLogin) }}</template>
          </el-table-column>
          <el-table-column label="创建时间" width="150">
            <template #default="{ row }">{{ fmtTime(row.createTime) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="200" align="right" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
              <el-button link @click="toggle(row)">{{ row.status ? '停用' : '启用' }}</el-button>
              <el-button link @click="resetPwd(row)">重置密码</el-button>
              <el-button link type="danger" @click="remove(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div style="display: flex; justify-content: flex-end; padding: 12px 18px">
          <el-pagination v-model:current-page="query.page" :page-size="query.page_size" :total="total" layout="total, prev, pager, next" @current-change="load" />
        </div>
      </div>
    </div>

    <el-dialog v-model="dlg.visible" :title="dlg.id ? '编辑用户' : '新增用户'" width="480px">
      <el-form label-width="80px">
        <el-form-item label="用户名"><el-input v-model="dlg.username" :disabled="!!dlg.id" /></el-form-item>
        <el-form-item label="昵称"><el-input v-model="dlg.nickname" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="dlg.email" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model="dlg.phone" /></el-form-item>
        <el-form-item v-if="!dlg.id" label="初始密码"><el-input v-model="dlg.password" placeholder="留空使用 Basic@2026" /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="dlg.roleIds" multiple style="width: 100%">
            <el-option v-for="r in roles" :key="r.id" :value="r.id" :label="r.name" :disabled="r.code === 'super_admin'" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </PageShell>
</template>

<style scoped>
.mono {
  font-family: var(--mono);
}
.sub {
  font-size: 11.5px;
  color: var(--t3);
}
</style>
