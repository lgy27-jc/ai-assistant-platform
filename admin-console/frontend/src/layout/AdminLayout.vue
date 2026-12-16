<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ChatDotRound,
  Odometer,
  Reading,
  SwitchButton,
  UserFilled
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { useMetaStore } from '../stores/meta'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const meta = useMetaStore()

onMounted(() => {
  meta.load().catch(() => undefined)
})

const activeMenu = computed(() => route.path)

const pageTitle = computed(() => {
  if (route.name === 'overview') return '概览'
  const key = String(route.params.resource || '')
  return meta.resourceMap[key]?.title || '资源管理'
})

const groupIcons: Record<string, unknown> = {
  教学内容: Reading,
  学员与学习: UserFilled,
  售前与线索: ChatDotRound
}

function groupIcon(name: string) {
  return groupIcons[name] || Odometer
}

function handleCommand(command: string) {
  if (command === 'logout') {
    auth.logout()
    ElMessage.success('已退出登录')
    router.replace('/login')
  }
}
</script>

<template>
  <div class="admin-shell">
    <aside class="admin-aside">
      <div class="admin-logo">
        <div class="brand-mark">码</div>
        <div class="brand-text">
          <strong>码帮智 · 管理后台</strong>
          <span>教育智能体平台</span>
        </div>
      </div>

      <div class="admin-menu-wrap">
        <el-menu :default-active="activeMenu" router class="admin-menu">
          <el-menu-item index="/overview">
            <el-icon><Odometer /></el-icon>
            <span>概览</span>
          </el-menu-item>

          <el-sub-menu
            v-for="group in meta.menuGroups"
            :key="group.name"
            :index="group.name"
          >
            <template #title>
              <el-icon><component :is="groupIcon(group.name)" /></el-icon>
              <span>{{ group.name }}</span>
            </template>
            <el-menu-item
              v-for="item in group.resources"
              :key="item.key"
              :index="`/resources/${item.key}`"
            >
              {{ item.title }}
            </el-menu-item>
          </el-sub-menu>
        </el-menu>
      </div>
    </aside>

    <section class="admin-main">
      <header class="admin-header">
        <div class="header-breadcrumb">
          <span>首页</span>
          <span>/</span>
          <span class="current">{{ pageTitle }}</span>
        </div>

        <el-dropdown trigger="click" @command="handleCommand">
          <div class="header-user">
            <div class="avatar">
              {{ (auth.user?.displayName || '管').slice(0, 1) }}
            </div>
            <span>{{ auth.user?.displayName || '管理员' }}</span>
            <el-icon><SwitchButton /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">
                <el-icon><SwitchButton /></el-icon>
                退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </header>

      <main class="admin-content">
        <router-view />
      </main>
    </section>
  </div>
</template>
