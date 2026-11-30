<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'

const store = useAuthStore()
const route = useRoute()
const tab = ref(route.query.tab === 'password' ? 'password' : 'profile')
const tabItems: TabItem[] = [{ key: 'profile', label: '基本资料' }, { key: 'password', label: '修改密码' }]

const user = computed(() => store.user as any)
const profile = reactive({ nickname: '', email: '', phone: '', saving: false })
const pwd = reactive({ oldPassword: '', newPassword: '', confirm: '', saving: false })

onMounted(() => Object.assign(profile, { nickname: user.value?.nickname || '', email: user.value?.email || '', phone: user.value?.phone || '' }))

const PWD_MIN = 8
/** 密码强度：长度 / 大小写 / 数字 / 符号 四项 */
const strength = computed(() => {
  const v = pwd.newPassword
  let s = 0
  if (v.length >= PWD_MIN) s++
  if (/[a-z]/.test(v) && /[A-Z]/.test(v)) s++
  if (/\d/.test(v)) s++
  if (/[^A-Za-z0-9]/.test(v)) s++
  return s
})
const STRENGTH_LABEL = ['过于简单', '弱', '一般', '强', '很强']
const STRENGTH_COLOR = ['var(--red)', 'var(--red)', 'var(--amber)', 'var(--green)', 'var(--green)']

async function saveProfile() {
  if (!profile.nickname.trim()) return toast.warn('请输入姓名')
  // 与后端 profile 校验保持一致，先在前端拦截
  if (profile.email.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(profile.email.trim())) return toast.warn('邮箱格式不正确')
  if (profile.phone.trim() && !/^\+?[\d\- ]{5,20}$/.test(profile.phone.trim())) return toast.warn('手机号格式不正确')
  profile.saving = true
  try {
    const data: any = await authApi.updateProfile({ nickname: profile.nickname, email: profile.email, phone: profile.phone })
    store.user = data
    toast.success('资料已更新', profile.nickname)
  } finally {
    profile.saving = false
  }
}
async function changePwd() {
  if (!pwd.oldPassword) return toast.warn('请输入原密码')
  if (pwd.newPassword.length < PWD_MIN) return toast.warn(`新密码至少 ${PWD_MIN} 位`)
  if (strength.value < 3) return toast.warn('新密码需包含大小写字母、数字与符号中的至少三类')
  if (pwd.newPassword !== pwd.confirm) return toast.warn('两次输入的新密码不一致')
  const ok = await confirm({ title: '修改密码', text: '修改密码后需要重新登录，是否继续？', icon: 'key', okText: '确认修改' })
  if (!ok) return
  pwd.saving = true
  try {
    await authApi.changePassword({ oldPassword: pwd.oldPassword, newPassword: pwd.newPassword })
    toast.success('密码已修改', '请使用新密码重新登录')
    await store.logout()
    location.hash = '#/login'
  } finally {
    pwd.saving = false
  }
}
</script>

<template>
  <PageShell title="个人中心" desc="账号资料与登录安全；密码修改后需重新登录">
    <section class="card" style="display: grid; grid-template-rows: auto minmax(0, 1fr)">
      <Tabs :items="tabItems" :active="tab" @change="tab = $event" />
      <div class="card-body" style="display: grid; grid-template-columns: minmax(0, 320px) minmax(0, 1fr); gap: 24px; align-items: start; overflow: auto">
        <div class="scroll-area" style="padding: 4px 2px">
          <div style="display: flex; align-items: center; gap: 14px; margin-bottom: 18px">
            <span class="avatar lg" style="background: linear-gradient(135deg, #3d63f5, #7b61ff); width: 56px; height: 56px; font-size: 19px; border-radius: 16px">{{ (user?.nickname || user?.username || '?').charAt(0).toUpperCase() }}</span>
            <div style="min-width: 0"><div style="font-weight: 750; font-size: 17px">{{ user?.nickname || user?.username }}</div><div class="muted mono" style="font-size: 12.5px">@{{ user?.username }}</div></div>
            <Pill :map="{ ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'] }" :k="user?.status ? 'ENABLED' : 'DISABLED'" style="margin-left: auto" />
          </div>
          <div class="kv" style="grid-template-columns: minmax(0, 1fr)">
            <div class="kv-item"><span>角色</span><b><span v-for="r in user?.roles || []" :key="r" class="tag tag-blue" style="margin-right: 4px">{{ r }}</span></b></div>
            <div class="kv-item"><span>最近登录</span><b class="mono">{{ user?.lastLogin || '—' }}</b></div>
            <div class="kv-item"><span>登录 IP</span><b class="mono">{{ user?.lastLoginIp || '—' }}</b></div>
            <div class="kv-item"><span>创建时间</span><b class="mono">{{ user?.createTime || '—' }}</b></div>
            <div class="kv-item"><span>权限项</span><b>{{ (user?.permissions || []).length }} 项</b></div>
          </div>
        </div>

        <div v-if="tab === 'profile'" class="scroll-area" style="padding: 4px 2px">
          <div class="setting-title" style="font-size: 14.5px; margin-bottom: 6px"><CIcon name="id-card" />基本资料</div>
          <div class="setting-desc" style="margin-bottom: 16px">姓名用于界面展示与操作日志记录；邮箱用于接收告警通知</div>
          <div class="form-grid" style="max-width: 520px">
            <div class="field"><label>用户名</label><input class="finput mono" :value="user?.username" disabled /></div>
            <div class="field"><label>姓名<span class="req">*</span></label><input v-model="profile.nickname" class="finput" placeholder="真实姓名" /></div>
            <div class="field"><label>邮箱</label><input v-model="profile.email" class="finput" type="email" placeholder="用于接收通知" /></div>
            <div class="field"><label>手机</label><input v-model="profile.phone" class="finput" placeholder="可选" /></div>
          </div>
          <div style="margin-top: 18px; max-width: 520px; display: flex; justify-content: flex-end"><button class="btn btn-primary" type="button" :disabled="profile.saving" @click="saveProfile"><CIcon name="check" />保存修改</button></div>
        </div>

        <div v-else class="scroll-area" style="padding: 4px 2px">
          <div class="setting-title" style="font-size: 14.5px; margin-bottom: 6px"><CIcon name="lock" />修改密码</div>
          <div class="setting-desc" style="margin-bottom: 16px">至少 {{ PWD_MIN }} 位，建议包含大小写字母、数字与符号；修改后当前会话将退出</div>
          <div class="form-grid" style="max-width: 520px; grid-template-columns: minmax(0, 1fr)">
            <div class="field"><label>原密码<span class="req">*</span></label><input v-model="pwd.oldPassword" class="finput" type="password" autocomplete="current-password" /></div>
            <div class="field"><label>新密码<span class="req">*</span></label>
              <input v-model="pwd.newPassword" class="finput" type="password" autocomplete="new-password" />
              <div v-if="pwd.newPassword" style="display: flex; align-items: center; gap: 8px; margin-top: 8px">
                <span class="bar" style="width: 120px; height: 6px"><i :style="{ width: (strength * 25) + '%', background: STRENGTH_COLOR[strength] }" /></span>
                <span style="font-size: 12px; color: var(--t3)">强度：<b :style="{ color: STRENGTH_COLOR[strength] }">{{ STRENGTH_LABEL[strength] }}</b></span>
              </div>
            </div>
            <div class="field"><label>确认新密码<span class="req">*</span></label><input v-model="pwd.confirm" class="finput" type="password" autocomplete="new-password" :class="{ 'is-bad': pwd.confirm && pwd.confirm !== pwd.newPassword }" /><div v-if="pwd.confirm && pwd.confirm !== pwd.newPassword" class="hint" style="color: var(--red-text)">两次输入不一致</div></div>
          </div>
          <div class="mt notice info" style="max-width: 520px"><CIcon name="info" /><div><b>安全建议</b><div>定期更换密码，不要与其他系统共用；连续 5 次登录失败账号将锁定 15 分钟。</div></div></div>
          <div style="margin-top: 18px; max-width: 520px; display: flex; justify-content: flex-end"><button class="btn btn-primary" type="button" :disabled="pwd.saving" @click="changePwd"><CIcon name="key" />修改密码</button></div>
        </div>
      </div>
    </section>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.is-bad { border-color: var(--red); }
</style>
