<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Lock, User } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const form = reactive({ username: '', password: '' })
const loading = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  if (!form.username.trim() || !form.password) {
    error.value = '请输入管理员账号和密码'
    return
  }
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    const redirect =
      typeof route.query.redirect === 'string' ? route.query.redirect : '/overview'
    await router.replace(redirect)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <div class="brand-mark">码</div>
        <div>
          <h1>码帮智 · 后台管理系统</h1>
          <p>教育智能体平台 · 运营管理端</p>
        </div>
      </div>

      <el-form @submit.prevent="submit">
        <el-form-item>
          <el-input
            v-model="form.username"
            size="large"
            placeholder="管理员账号"
            :prefix-icon="User"
            autocomplete="username"
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="form.password"
            size="large"
            type="password"
            show-password
            placeholder="登录密码"
            :prefix-icon="Lock"
            autocomplete="current-password"
            @keyup.enter="submit"
          />
        </el-form-item>
      </el-form>

      <div v-if="error" class="login-error">{{ error }}</div>

      <el-button
        class="login-submit"
        type="primary"
        :loading="loading"
        @click="submit"
      >
        登 录
      </el-button>

      <div class="login-hint">
        默认管理员账号为 <strong>admin</strong>，密码为 <strong>admin123</strong>。
        可在 <code>backend/.env</code> 中修改 ADMIN_USERNAME / ADMIN_PASSWORD。
      </div>
    </div>
  </div>
</template>
