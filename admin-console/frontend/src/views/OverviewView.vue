<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChatDotRound,
  Collection,
  Document,
  EditPen,
  Reading,
  Tickets,
  User,
  VideoCamera
} from '@element-plus/icons-vue'
import { dataApi } from '../api'
import type { OverviewData } from '../types'

const router = useRouter()
const loading = ref(false)
const data = ref<OverviewData | null>(null)

const statDefs = [
  { key: 'courses', label: '课程', icon: Reading, color: '#2563eb' },
  { key: 'chapters', label: '章节', icon: Collection, color: '#7c3aed' },
  { key: 'videos', label: '视频', icon: VideoCamera, color: '#0ea5e9' },
  { key: 'students', label: '学员', icon: User, color: '#059669' },
  { key: 'practice_sessions', label: '练习会话', icon: Tickets, color: '#d97706' },
  { key: 'practice_answers', label: '答题记录', icon: EditPen, color: '#e11d48' },
  { key: 'leads', label: '售前线索', icon: ChatDotRound, color: '#0891b2' },
  { key: 'conversation_messages', label: '会话消息', icon: Document, color: '#4f46e5' }
]

const stats = computed(() =>
  statDefs.map((item) => ({
    ...item,
    value: data.value?.counts[item.key] ?? 0
  }))
)

const statusLabels: Record<string, string> = {
  new: '新线索',
  closed: '已关闭',
  ended: '已结束',
  follow_up_ended: '跟进结束',
  in_progress: '进行中',
  submitting: '提交中',
  submitted: '已提交',
  practice: '练习',
  chapter_exam: '章节考试'
}

function formatDateTime(value: unknown): string {
  if (!value) return '—'
  const date = new Date(String(value))
  if (Number.isNaN(date.getTime())) return String(value)
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate()
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

async function load() {
  loading.value = true
  try {
    data.value = await dataApi.overview()
  } finally {
    loading.value = false
  }
}

function go(resource: string) {
  router.push(`/resources/${resource}`)
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-heading">
      <div>
        <h2>运营概览</h2>
        <p>码帮智教育智能体平台 · 教学、学员、售前数据总览</p>
      </div>
      <el-button :icon="Document" @click="load">刷新数据</el-button>
    </div>

    <div class="stat-grid">
      <div
        v-for="item in stats"
        :key="item.key"
        class="stat-card"
        @click="go(item.key)"
      >
        <div class="stat-label">{{ item.label }}</div>
        <div class="stat-value">{{ item.value }}</div>
        <div class="stat-icon" :style="{ background: item.color }">
          <el-icon><component :is="item.icon" /></el-icon>
        </div>
      </div>
    </div>

    <div class="quick-card">
      <el-button type="primary" plain @click="go('courses')">管理教学内容</el-button>
      <el-button type="success" plain @click="go('students')">管理学员数据</el-button>
      <el-button type="warning" plain @click="go('leads')">跟进售前线索</el-button>
      <el-button plain @click="go('practice_sessions')">查看练习会话</el-button>
    </div>

    <div class="recent-grid">
      <el-card class="panel-card recent-card" shadow="never">
        <template #header>
          <div class="card-title">
            <span>最近线索</span>
            <el-button link type="primary" @click="go('leads')">查看全部</el-button>
          </div>
        </template>
        <el-table
          :data="data?.recentLeads || []"
          size="small"
          empty-text="暂无线索"
        >
          <el-table-column label="姓名" min-width="90">
            <template #default="{ row }">{{ row.name || '—' }}</template>
          </el-table-column>
          <el-table-column label="手机号" min-width="120">
            <template #default="{ row }">{{ row.phone || '—' }}</template>
          </el-table-column>
          <el-table-column label="状态" min-width="90">
            <template #default="{ row }">
              <el-tag size="small">{{
                statusLabels[row.status] || row.status
              }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="140">
            <template #default="{ row }">{{
              formatDateTime(row.updatedAt || row.createdAt)
            }}</template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card class="panel-card recent-card" shadow="never">
        <template #header>
          <div class="card-title">
            <span>最近练习</span>
            <el-button link type="primary" @click="go('practice_sessions')">
              查看全部
            </el-button>
          </div>
        </template>
        <el-table
          :data="data?.recentSessions || []"
          size="small"
          empty-text="暂无练习记录"
        >
          <el-table-column label="练习 ID" min-width="150">
            <template #default="{ row }">
              <span class="mono">{{ row.practiceId }}</span>
            </template>
          </el-table-column>
          <el-table-column label="课程" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ row.courseTitle || '—' }}</template>
          </el-table-column>
          <el-table-column label="类型" min-width="90">
            <template #default="{ row }">
              <el-tag size="small" type="info">
                {{ statusLabels[row.sessionType] || row.sessionType }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" min-width="90">
            <template #default="{ row }">
              <el-tag size="small">{{
                statusLabels[row.status] || row.status
              }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>
  </div>
</template>
