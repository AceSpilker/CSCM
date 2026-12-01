<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toast } from '@/components/ui/feedback'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { addMenuRoutes } from '@/router'

const router = useRouter()
const route = useRoute()
const store = useAuthStore()

const form = reactive({ userName: '', password: '', captchaCode: '', remember: true })
const captcha = ref({ key: '', image: '' })
const loading = ref(false)
const showPwd = ref(false)
const DEV = import.meta.env.DEV

const FEATS = [
  ['shield-check', "自动申请 · Let's Encrypt"], ['refresh', '自动续期 · Certbot'], ['send', '安全分发 · SSH'], ['activity', '到期监控 · 异常告警'],
] as const

async function loadCaptcha() {
  try {
    captcha.value = (await authApi.captcha()) as any
  } catch { /* 验证码加载失败由请求层提示 */ }
}

async function submit() {
  if (!form.userName || !form.password) return toast.warn('请输入用户名与密码')
  if (!form.captchaCode) return toast.warn('请输入验证码')
  loading.value = true
  try {
    await store.login({ ...form, captchaKey: captcha.value.key }, form.remember)
    addMenuRoutes(store.menus)
    const u: any = store.user
    toast.success('登录成功', `欢迎回来，${u?.nickname || u?.username}${u?.lastLogin ? ` · 上次登录 ${String(u.lastLogin).slice(0, 16)}` : ''}`)
    await router.push((route.query.redirect as string) || '/dashboard')
  } catch {
    await loadCaptcha()
    form.captchaCode = ''
  } finally {
    loading.value = false
  }
}
function forgot() {
  toast.info('忘记密码', '请联系系统管理员在「用户管理」中为您重置密码')
}
const canSubmit = computed(() => form.userName && form.password && form.captchaCode.length >= 4 && !loading.value)

onMounted(loadCaptcha)
</script>

<template>
  <div class="login">
    <div class="login-brand">
      <div class="login-logo"><div class="brand-logo">CS</div>CSCM</div>
      <div class="login-slogan">一个平台，管好每台服务器上的<br /><span>每一张 HTTPS 证书</span></div>
      <div class="login-feats">
        <div v-for="f in FEATS" :key="f[0]" class="login-feat"><CIcon :name="f[0]" />{{ f[1] }}</div>
      </div>
      <div class="login-foot-brand">V2.0 · Centralized SSL Certificate Management</div>
    </div>

    <div class="login-form-side">
      <div class="login-card">
        <h1>欢迎回来</h1>
        <p class="lead">登录 CSCM 证书集中管理平台</p>
        <form novalidate @submit.prevent="submit">
          <div class="form-grid" style="grid-template-columns: minmax(0, 1fr); gap: 14px">
            <div class="field">
              <label>用户名<span class="req">*</span></label>
              <input v-model="form.userName" class="finput" placeholder="请输入用户名" autocomplete="username" @keyup.enter="submit" />
            </div>
            <div class="field">
              <label>密码<span class="req">*</span></label>
              <div class="input-group">
                <input v-model="form.password" class="finput" :type="showPwd ? 'text' : 'password'" placeholder="请输入密码" autocomplete="current-password" @keyup.enter="submit" />
                <span class="suffix"><span class="link" @click="showPwd = !showPwd">{{ showPwd ? '隐藏' : '显示' }}</span></span>
              </div>
            </div>
            <div class="field">
              <label>验证码<span class="req">*</span></label>
              <div style="display: grid; grid-template-columns: minmax(0, 1fr) 110px; gap: 8px">
                <input v-model="form.captchaCode" class="finput" placeholder="请输入右侧字符" autocomplete="off" maxlength="4" @keyup.enter="submit" />
                <img v-if="captcha.image" :src="captcha.image" title="点击刷新" alt="验证码" style="height: 38px; width: 110px; border-radius: 9px; cursor: pointer; border: 1px solid var(--border)" @click="loadCaptcha" />
                <div v-else style="height: 38px; border-radius: 9px; background: linear-gradient(135deg, #edf1ff, #f3efff)" />
              </div>
            </div>
          </div>
          <div class="login-row" style="margin-top: 14px">
            <label style="display: flex; align-items: center; gap: 7px; cursor: pointer"><button class="switch sm" :class="{ on: form.remember }" type="button" @click="form.remember = !form.remember" />记住我</label>
            <a class="link" @click="forgot">忘记密码？</a>
          </div>
          <button class="btn btn-lg btn-primary btn-block" :disabled="!canSubmit" type="submit"><CIcon name="logout" />{{ loading ? '登录中…' : '登 录' }}</button>
          <div v-if="DEV" class="login-demo notice info"><CIcon name="info" /><div><b>开发环境</b><div>种子账号 admin · 初始密码 Basic@2026（首次登录后请修改）</div></div></div>
        </form>
        <div class="login-foot">生产环境请使用 HTTPS 访问 · 连续 5 次登录失败将锁定 15 分钟</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 登录页不经过 AppLayout，直接挂在 #app 下：自行占满视口；品牌面板的装饰圆（::before / ::after 定位在面板外）
   会被 hidden 裁切——不能用 auto，否则溢出的装饰圆会在左栏拉出纵向滚动条 */
.login { height: 100vh; height: 100dvh; }
.login-brand { overflow: hidden; }
</style>
