<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { addMenuRoutes } from '@/router'

const router = useRouter()
const route = useRoute()
const store = useAuthStore()

const form = reactive({ userName: '', password: '', captchaCode: '', remember: true })
const captcha = ref({ key: '', image: '' })
const loading = ref(false)

async function loadCaptcha() {
  const data: any = await authApi.captcha()
  captcha.value = data
}

async function submit() {
  if (!form.userName || !form.password) return ElMessage.warning('请输入用户名与密码')
  if (!form.captchaCode) return ElMessage.warning('请输入验证码')
  loading.value = true
  try {
    await store.login({ ...form, captchaKey: captcha.value.key })
    addMenuRoutes(store.menus)
    ElMessage.success('登录成功')
    await router.push((route.query.redirect as string) || '/dashboard')
  } catch {
    await loadCaptcha()
    form.captchaCode = ''
  } finally {
    loading.value = false
  }
}

onMounted(loadCaptcha)
</script>

<template>
  <div class="login">
    <div class="login-brand">
      <div style="display: flex; align-items: center; gap: 10px">
        <div class="brand-mark">CS</div>
        <b style="font-size: 17px">CSCM</b>
      </div>
      <div style="margin-top: auto">
        <div style="font-size: 30px; font-weight: 750; line-height: 1.45">
          一个平台，管好每台服务器上的<br />每一张 HTTPS 证书
        </div>
        <div class="brand-feats">
          <span>自动申请 · Let's Encrypt</span>
          <span>自动续期 · Certbot</span>
          <span>安全分发 · SSH</span>
          <span>到期监控 · 异常告警</span>
        </div>
        <div style="font-size: 12px; opacity: 0.8; margin-top: 34px">V2.0 · Centralized SSL Certificate Management</div>
      </div>
    </div>

    <div class="login-form-side">
      <div class="login-box">
        <h1 style="margin: 0; font-size: 26px">欢迎回来</h1>
        <div style="color: var(--t2); margin: 8px 0 26px">登录 CSCM 证书集中管理平台</div>
        <el-form @submit.prevent>
          <el-form-item label="用户名" required>
            <el-input v-model="form.userName" placeholder="用户名" size="large" />
          </el-form-item>
          <el-form-item label="密码" required>
            <el-input v-model="form.password" type="password" show-password placeholder="密码" size="large" />
          </el-form-item>
          <el-form-item label="验证码" required>
            <div style="display: flex; gap: 10px; width: 100%">
              <el-input v-model="form.captchaCode" placeholder="请输入右侧字符" size="large" @keyup.enter="submit" />
              <img
                v-if="captcha.image"
                :src="captcha.image"
                title="点击刷新"
                style="height: 40px; border-radius: 8px; cursor: pointer; border: 1px solid var(--border)"
                @click="loadCaptcha"
              />
            </div>
          </el-form-item>
          <div style="display: flex; justify-content: space-between; margin: 4px 0 18px">
            <el-checkbox v-model="form.remember">记住我</el-checkbox>
            <a style="color: var(--p); font-size: 13px; cursor: pointer">忘记密码?</a>
          </div>
          <el-button type="primary" size="large" style="width: 100%" :loading="loading" @click="submit">
            登 录
          </el-button>
        </el-form>
        <div class="login-tip">
          种子账号 admin · 初始密码 Basic@2026（首次登录后请修改）
        </div>
        <div class="login-foot">生产环境请使用 HTTPS 访问 · 连续 5 次登录失败将锁定 15 分钟</div>
      </div>
    </div>
  </div>
</template>

<style scoped src="./login.css"></style>
