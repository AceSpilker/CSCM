<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageShell from '@/components/PageShell.vue'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'

const store = useAuthStore()
const form = reactive({ oldPassword: '', newPassword: '', confirm: '' })
const loading = ref(false)

async function changePwd() {
  if (!form.oldPassword || !form.newPassword) return ElMessage.warning('请填写原密码与新密码')
  if (form.newPassword !== form.confirm) return ElMessage.warning('两次输入的新密码不一致')
  await ElMessageBox.confirm('修改密码后需要重新登录，是否继续？', '修改密码', { type: 'warning' })
  loading.value = true
  try {
    await authApi.changePassword({ oldPassword: form.oldPassword, newPassword: form.newPassword })
    ElMessage.success('密码已修改，请重新登录')
    await store.logout()
    location.hash = '#/login'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <PageShell title="个人中心" desc="账号信息与密码修改">
    <div style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px">
      <div class="card">
        <div class="card-body">
          <h3 style="margin: 0 0 14px">账号信息</h3>
          <div style="display: grid; gap: 10px; color: var(--t2); font-size: 13.5px">
            <div><b style="color: var(--t1)">用户名：</b>{{ store.user?.username }}</div>
            <div><b style="color: var(--t1)">昵称：</b>{{ store.user?.nickname || '—' }}</div>
            <div><b style="color: var(--t1)">角色：</b>{{ (store.user?.roles || []).join('、') || '—' }}</div>
          </div>
        </div>
      </div>
      <div class="card">
        <div class="card-body">
          <h3 style="margin: 0 0 14px">修改密码</h3>
          <el-form label-width="90px" @submit.prevent>
            <el-form-item label="原密码"><el-input v-model="form.oldPassword" type="password" show-password /></el-form-item>
            <el-form-item label="新密码"><el-input v-model="form.newPassword" type="password" show-password placeholder="至少 8 位" /></el-form-item>
            <el-form-item label="确认新密码"><el-input v-model="form.confirm" type="password" show-password /></el-form-item>
            <el-button type="primary" :loading="loading" @click="changePwd">保存修改</el-button>
          </el-form>
        </div>
      </div>
    </div>
  </PageShell>
</template>
