<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Edit, EditPen, Plus, Refresh, Search } from '@element-plus/icons-vue'
import { dataApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useMetaStore } from '../stores/meta'
import type { FieldMeta, FilterMeta, Option, Row } from '../types'

const route = useRoute()
const metaStore = useMetaStore()
const authStore = useAuthStore()

const resourceKey = computed(() => String(route.params.resource || ''))
const resource = computed(() => metaStore.resourceMap[resourceKey.value])
const groupField = computed(() => {
  const key = resource.value?.groupBy
  if (!key) return null
  return resource.value?.fields.find((field) => field.key === key) || null
})
const isGrouped = computed(() => Boolean(groupField.value))
const groupCountLabel = computed(() => {
  if (resourceKey.value === 'conversation_messages') return '消息数'
  if (resourceKey.value === 'practice_questions') return '题目数'
  if (resourceKey.value === 'practice_answers') return '答题数'
  return '记录数'
})
const groupTotalText = computed(() => {
  if (!isGrouped.value) return `${total.value} 条`
  const unit =
    resourceKey.value === 'conversation_messages'
      ? '个会话'
      : resourceKey.value === 'practice_answers'
        ? '次练习的作答'
        : '次练习的题目'
  return `${total.value} ${unit}`
})

const rows = ref<Row[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)

const filterValues = reactive<Record<string, any>>({})
const lookupCache = reactive<Record<string, Option[]>>({})

const dialogVisible = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const editingId = ref('')
const form = reactive<Record<string, any>>({})
const formErrors = reactive<Record<string, string>>({})
const submitting = ref(false)

const regradeVisible = ref(false)
const regradeTarget = ref<Row | null>(null)
const regradeSubmitting = ref(false)
const regradeError = ref('')
const regradeForm = reactive({
  score: null as number | null,
  reviewer: '',
  reason: '',
  operationId: ''
})

const listFields = computed(() =>
  (resource.value?.fields || []).filter((field) => field.inList && !field.hidden)
)
const formFields = computed(() =>
  (resource.value?.fields || []).filter((field) => !field.hidden)
)
const entityName = computed(() => (resource.value?.title || '记录').replace(/管理$/, ''))
const visibleFormFields = computed(() =>
  formFields.value.filter(
    (field) => !(dialogMode.value === 'create' && field.readonly)
  )
)
const dialogTitle = computed(
  () => `${dialogMode.value === 'create' ? '新增' : '编辑'}${entityName.value}`
)

const integerFields = new Set([
  'sortOrder',
  'durationMinutes',
  'durationSeconds',
  'correctCount',
  'questionCount'
])

function isWide(field: FieldMeta): boolean {
  return field.type === 'json' || field.type === 'longtext'
}

function isIntegerField(key: string): boolean {
  return integerFields.has(key)
}

function isFieldDisabled(field: FieldMeta): boolean {
  return field.readonly || (dialogMode.value === 'edit' && field.key === resource.value?.pk)
}

function formatDateTime(value: unknown): string {
  if (!value) return '—'
  const date = new Date(String(value))
  if (Number.isNaN(date.getTime())) return String(value)
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate()
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function formatJson(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  let text: string
  try {
    text = typeof value === 'string' ? value : JSON.stringify(value)
  } catch {
    text = String(value)
  }
  return text.length > 180 ? `${text.slice(0, 180)}…` : text
}

function formatText(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  return String(value)
}

function formatSelect(field: FieldMeta, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (field.optionsFrom) return String(value)
  const matched = field.options.find((option) => option.value === String(value))
  return matched ? matched.label : String(value)
}

function filterOptionsFor(filter: FilterMeta): Option[] {
  if (filter.optionsFrom) {
    return lookupCache[filter.optionsFrom.resource] || []
  }
  if (filter.type === 'boolean') {
    return [
      { label: '是', value: 'true' },
      { label: '否', value: 'false' }
    ]
  }
  return filter.options
}

function optionsFor(field: FieldMeta): Option[] {
  if (field.optionsFrom) {
    return lookupCache[field.optionsFrom.resource] || []
  }
  return field.options
}

async function preloadOptions() {
  for (const key of Object.keys(lookupCache)) delete lookupCache[key]
  const sources = new Set<string>()
  for (const filter of resource.value?.filters || []) {
    if (filter.optionsFrom) sources.add(filter.optionsFrom.resource)
  }
  for (const field of formFields.value) {
    if (field.optionsFrom) sources.add(field.optionsFrom.resource)
  }
  await Promise.all(
    Array.from(sources).map(async (source) => {
      try {
        const result = await dataApi.lookup(source, '', 500)
        lookupCache[source] = result.items
      } catch {
        lookupCache[source] = []
      }
    })
  )
}

async function load() {
  if (!resource.value) return
  loading.value = true
  try {
    const params: Record<string, unknown> = {
      page: page.value,
      pageSize: pageSize.value
    }
    if (isGrouped.value) params.grouped = 1
    for (const [key, value] of Object.entries(filterValues)) {
      if (value !== '' && value !== null && value !== undefined) {
        params[key] = value
      }
    }
    const result = await dataApi.list(resource.value.key, params)
    rows.value = result.items
    total.value = result.total
  } catch {
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

async function initialize() {
  await metaStore.load()
  page.value = 1
  for (const key of Object.keys(filterValues)) delete filterValues[key]
  for (const filter of resource.value?.filters || []) {
    filterValues[filter.key] = ''
  }
  await preloadOptions()
  await load()
}

function search() {
  page.value = 1
  void load()
}

function resetFilters() {
  for (const filter of resource.value?.filters || []) {
    filterValues[filter.key] = ''
  }
  page.value = 1
  void load()
}

function onSizeChange() {
  page.value = 1
  void load()
}

function defaultValue(field: FieldMeta): any {
  if (field.type === 'switch') {
    return typeof field.default === 'boolean' ? field.default : false
  }
  if (field.type === 'number') {
    return typeof field.default === 'number' ? field.default : null
  }
  if (field.type === 'json') {
    if (field.default === undefined || field.default === null) return ''
    return JSON.stringify(field.default, null, 2)
  }
  if (field.type === 'datetime') return null
  return field.default === undefined || field.default === null ? '' : String(field.default)
}

function resetForm() {
  for (const key of Object.keys(form)) delete form[key]
  for (const field of formFields.value) {
    form[field.key] = defaultValue(field)
  }
  clearErrors()
}

function clearErrors() {
  for (const key of Object.keys(formErrors)) delete formErrors[key]
}

function openCreate() {
  dialogMode.value = 'create'
  editingId.value = ''
  resetForm()
  dialogVisible.value = true
}

function openEdit(row: Row) {
  if (!resource.value) return
  dialogMode.value = 'edit'
  editingId.value = String(row[resource.value.pk])
  resetForm()
  for (const field of formFields.value) {
    const value = row[field.key]
    if (field.type === 'json') {
      form[field.key] =
        value === null || value === undefined ? '' : JSON.stringify(value, null, 2)
    } else if (field.type === 'datetime') {
      form[field.key] = value ? new Date(String(value)) : null
    } else if (field.type === 'switch') {
      form[field.key] = Boolean(value)
    } else if (field.type === 'number') {
      form[field.key] =
        value === null || value === undefined || value === '' ? null : Number(value)
    } else {
      form[field.key] = value === null || value === undefined ? '' : String(value)
    }
  }
  dialogVisible.value = true
}

async function submit() {
  if (!resource.value) return
  clearErrors()
  const payload: Row = {}
  const errors: Record<string, string> = {}

  for (const field of formFields.value) {
    if (field.readonly) continue
    if (dialogMode.value === 'edit' && field.key === resource.value.pk) continue

    let value = form[field.key]
    if (field.type === 'json') {
      const text = typeof value === 'string' ? value.trim() : ''
      if (!text) {
        value = null
      } else {
        try {
          value = JSON.parse(text)
        } catch {
          errors[field.key] = 'JSON 格式不正确'
          continue
        }
      }
    } else if (field.type === 'datetime') {
      if (value instanceof Date) {
        value = value.toISOString()
      } else if (!value) {
        value = null
      }
    } else if (field.type === 'number') {
      if (value === '' || value === undefined) value = null
    } else if (field.type === 'select') {
      if (value === '' || value === undefined) value = null
    } else if (value === undefined) {
      value = null
    }

    if (
      field.required &&
      (value === null || value === undefined || (typeof value === 'string' && !value.trim()))
    ) {
      errors[field.key] = '该字段必填'
      continue
    }
    payload[field.key] = value
  }

  if (Object.keys(errors).length) {
    Object.assign(formErrors, errors)
    ElMessage.warning('请检查表单中标红的必填项')
    return
  }

  submitting.value = true
  try {
    if (dialogMode.value === 'create') {
      await dataApi.create(resource.value.key, payload)
      ElMessage.success('新增成功')
      page.value = 1
    } else {
      await dataApi.update(resource.value.key, editingId.value, payload)
      ElMessage.success('保存成功')
    }
    dialogVisible.value = false
    await load()
  } catch {
    // 错误提示由 axios 拦截器统一处理
  } finally {
    submitting.value = false
  }
}

async function removeRow(row: Row) {
  if (!resource.value) return
  const id = String(row[resource.value.pk])
  try {
    await ElMessageBox.confirm(
      `确定删除「${resource.value.title}」记录 ${id} 吗？删除后不可恢复。`,
      '删除确认',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger'
      }
    )
  } catch {
    return
  }
  try {
    await dataApi.remove(resource.value.key, id)
    ElMessage.success('删除成功')
    if (rows.value.length === 1 && page.value > 1) {
      page.value -= 1
    }
    await load()
  } catch {
    // 关联数据阻止删除等错误由拦截器提示
  }
}

function handleDialogClosed() {
  clearErrors()
}

function canRegrade(row: Row): boolean {
  return (
    resource.value?.key === 'practice_answers' &&
    row.gradingStatus === 'manual' &&
    (row.score === null || row.score === undefined || row.score === '')
  )
}

function groupItems(group: Row): Row[] {
  return Array.isArray(group.items) ? group.items : []
}

function groupFieldValue(group: Row, key: string): string {
  for (const item of groupItems(group)) {
    const value = item[key]
    if (value !== null && value !== undefined && value !== '') return String(value)
  }
  return '—'
}

function groupSelectLabels(group: Row, key: string): string {
  const field = resource.value?.fields.find((item) => item.key === key)
  const labels: string[] = []
  for (const item of groupItems(group)) {
    const value = item[key]
    if (value === null || value === undefined || value === '') continue
    const label = field ? formatSelect(field, value) : String(value)
    if (!labels.includes(label)) labels.push(label)
  }
  return labels.length ? labels.join('、') : '—'
}

function groupManualCount(group: Row): number {
  return groupItems(group).filter(
    (item) =>
      item.gradingStatus === 'manual' &&
      (item.score === null || item.score === undefined || item.score === '')
  ).length
}

function groupScoreSummary(group: Row): string {
  let scored = 0
  let totalScore = 0
  for (const item of groupItems(group)) {
    if (item.score !== null && item.score !== undefined && item.score !== '') {
      scored += 1
      totalScore += Number(item.score) || 0
    }
  }
  return `${Math.round(totalScore * 100) / 100}（${scored} 题已判）`
}

function groupRowKey(row: Row): string {
  return `group:${row.groupValue ?? ''}`
}

function chronologicalMessages(group: Row): Row[] {
  // 后端按时间倒序返回，聊天展示按时间正序更直观
  return [...groupItems(group)].reverse()
}

function latestMessage(group: Row): string {
  const items = groupItems(group)
  for (const item of items) {
    const text = item.message
    if (text !== null && text !== undefined && String(text).trim() !== '') {
      return String(text)
    }
  }
  return '—'
}

function roleLabel(role: unknown): string {
  if (role === 'user') return '用户'
  if (role === 'assistant') return '助手'
  return String(role || '未知')
}

function formatSources(sources: unknown): string {
  if (!Array.isArray(sources) || !sources.length) return ''
  return sources
    .map((item: any) => {
      if (item && typeof item === 'object') {
        const title = item.chapterTitle || item.chapterId || ''
        const heading = item.headingPath ? ` > ${item.headingPath}` : ''
        return `${title}${heading}`.trim() || JSON.stringify(item)
      }
      return String(item)
    })
    .filter(Boolean)
    .join('；')
}

function openRegrade(row: Row) {
  regradeTarget.value = row
  regradeError.value = ''
  regradeForm.score = null
  regradeForm.reviewer =
    authStore.user?.username || authStore.user?.displayName || 'admin'
  regradeForm.reason = ''
  regradeForm.operationId = ''
  regradeVisible.value = true
}

async function submitRegrade() {
  const target = regradeTarget.value
  if (!target) return
  regradeError.value = ''
  const maxScore = Number(target.maxScore)
  const score = regradeForm.score
  if (score === null || score === undefined || Number.isNaN(Number(score))) {
    regradeError.value = '请输入补评分数'
    return
  }
  if (Number.isFinite(maxScore) && maxScore > 0 && (score < 0 || score > maxScore)) {
    regradeError.value = `补评分数必须在 0 到 ${maxScore} 之间`
    return
  }
  if (!regradeForm.reviewer.trim()) {
    regradeError.value = '请填写补评人'
    return
  }
  if (!regradeForm.reason.trim()) {
    regradeError.value = '请填写补评原因'
    return
  }
  regradeSubmitting.value = true
  try {
    await dataApi.regradeAnswer(String(target.answerId), {
      score: Number(score),
      reviewer: regradeForm.reviewer.trim(),
      reason: regradeForm.reason.trim(),
      operationId: regradeForm.operationId.trim() || undefined
    })
    ElMessage.success('补评成功，已写入批改回顾并重算会话成绩')
    regradeVisible.value = false
    await load()
  } catch (err) {
    regradeError.value = err instanceof Error ? err.message : '补评失败'
  } finally {
    regradeSubmitting.value = false
  }
}

onMounted(() => {
  void initialize()
})

watch(resourceKey, () => {
  void initialize()
})
</script>

<template>
  <div>
    <div class="page-heading">
      <div>
        <h2>{{ resource?.title || '资源管理' }}</h2>
        <p>
          {{ resource?.group || '业务数据' }} · 共 {{ isGrouped ? groupTotalText : `${total} 条记录` }}
        </p>
      </div>
      <el-button type="primary" :icon="Plus" :disabled="!resource" @click="openCreate">
        新增{{ entityName }}
      </el-button>
    </div>

    <el-card class="panel-card filter-card" shadow="never">
      <el-form inline>
        <el-form-item
          v-for="filter in resource?.filters || []"
          :key="filter.key"
          :label="filter.label"
        >
          <el-input
            v-if="filter.type === 'text'"
            v-model="filterValues[filter.key]"
            clearable
            placeholder="输入后回车"
            style="width: 190px"
            @keyup.enter="search"
          />
          <el-select
            v-else
            v-model="filterValues[filter.key]"
            clearable
            filterable
            placeholder="全部"
            style="width: 190px"
            @change="search"
          >
            <el-option
              v-for="option in filterOptionsFor(filter)"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="search">查询</el-button>
          <el-button :icon="Refresh" @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="panel-card table-card" shadow="never">
      <div class="table-toolbar">
        <div class="toolbar-title">
          <strong>{{ resource?.title }}</strong> · 共 {{ groupTotalText }}
        </div>
        <el-button size="small" :icon="Refresh" @click="load">刷新</el-button>
      </div>

      <el-table
        v-if="isGrouped"
        v-loading="loading"
        :data="rows"
        :row-key="groupRowKey"
        border
        stripe
        empty-text="暂无数据"
      >
        <el-table-column type="expand" width="48">
          <template #default="{ row }">
            <div v-if="resourceKey === 'conversation_messages'" class="message-thread">
              <div
                v-for="message in chronologicalMessages(row)"
                :key="message.messageId"
                class="message-item"
                :class="message.role === 'user' ? 'is-user' : 'is-assistant'"
              >
                <div class="message-meta">
                  <el-tag
                    size="small"
                    :type="message.role === 'user' ? 'primary' : 'success'"
                  >
                    {{ roleLabel(message.role) }}
                  </el-tag>
                  <span class="message-meta-text">
                    {{ message.userId || '—' }} · {{ formatDateTime(message.createTime) }}
                  </span>
                  <span class="message-actions">
                    <el-button
                      link
                      type="primary"
                      size="small"
                      :icon="Edit"
                      @click="openEdit(message)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      size="small"
                      :icon="Delete"
                      @click="removeRow(message)"
                    >
                      删除
                    </el-button>
                  </span>
                </div>
                <div class="message-body">{{ message.message }}</div>
                <div v-if="formatSources(message.sources)" class="message-sources">
                  溯源：{{ formatSources(message.sources) }}
                </div>
              </div>
            </div>
            <div v-else class="group-children">
              <el-table
                :data="groupItems(row)"
                :row-key="resource?.pk || 'id'"
                border
                size="small"
              >
                <el-table-column
                  v-for="field in listFields"
                  :key="field.key"
                  :prop="field.key"
                  :label="field.label"
                  :min-width="field.width || 130"
                  show-overflow-tooltip
                >
                  <template #default="{ row: child }">
                    <el-tag
                      v-if="field.type === 'switch'"
                      size="small"
                      :type="child[field.key] ? 'success' : 'info'"
                    >
                      {{ child[field.key] ? '是' : '否' }}
                    </el-tag>
                    <span v-else-if="field.type === 'datetime'">
                      {{ formatDateTime(child[field.key]) }}
                    </span>
                    <span v-else-if="field.type === 'json'" class="mono">
                      {{ formatJson(child[field.key]) }}
                    </span>
                    <span v-else-if="field.type === 'select'">
                      {{ formatSelect(field, child[field.key]) }}
                    </span>
                    <span v-else>{{ formatText(child[field.key]) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="220" fixed="right">
                  <template #default="{ row: child }">
                    <el-button
                      v-if="canRegrade(child)"
                      link
                      type="warning"
                      :icon="EditPen"
                      @click="openRegrade(child)"
                    >
                      补评
                    </el-button>
                    <el-button
                      link
                      type="primary"
                      :icon="Edit"
                      @click="openEdit(child)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      :icon="Delete"
                      @click="removeRow(child)"
                    >
                      删除
                    </el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>

        <el-table-column
          :label="groupField?.label || '分组'"
          min-width="220"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <span class="mono">{{ row.groupValue || '—' }}</span>
          </template>
        </el-table-column>

        <template v-if="resourceKey === 'conversation_messages'">
          <el-table-column label="用户 ID" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">
              {{ groupFieldValue(row, 'userId') }}
            </template>
          </el-table-column>
          <el-table-column label="来源" min-width="100">
            <template #default="{ row }">
              {{ groupSelectLabels(row, 'source') }}
            </template>
          </el-table-column>
        </template>

        <template v-else-if="resourceKey === 'practice_answers'">
          <el-table-column label="学员" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">
              {{ groupFieldValue(row, 'studentId') }}
            </template>
          </el-table-column>
          <el-table-column label="已判得分" min-width="150">
            <template #default="{ row }">
              {{ groupScoreSummary(row) }}
            </template>
          </el-table-column>
          <el-table-column label="待批改" min-width="90" align="center">
            <template #default="{ row }">
              {{ groupManualCount(row) }}
            </template>
          </el-table-column>
        </template>

        <template v-else-if="resourceKey === 'practice_questions'">
          <el-table-column label="题型" min-width="160">
            <template #default="{ row }">
              {{ groupSelectLabels(row, 'questionType') }}
            </template>
          </el-table-column>
        </template>

        <el-table-column
          v-if="resourceKey === 'conversation_messages'"
          label="最近消息"
          min-width="260"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <span class="message-preview">{{ latestMessage(row) }}</span>
          </template>
        </el-table-column>

        <el-table-column
          :label="groupCountLabel"
          width="100"
          align="center"
        >
          <template #default="{ row }">{{ row.count }}</template>
        </el-table-column>
        <el-table-column label="最近时间" min-width="170">
          <template #default="{ row }">
            {{ formatDateTime(row.latestAt) }}
          </template>
        </el-table-column>
      </el-table>

      <el-table
        v-else
        v-loading="loading"
        :data="rows"
        :row-key="resource?.pk || 'id'"
        border
        stripe
        empty-text="暂无数据"
      >
        <el-table-column
          v-for="field in listFields"
          :key="field.key"
          :prop="field.key"
          :label="field.label"
          :min-width="field.width || 130"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <el-tag
              v-if="field.type === 'switch'"
              size="small"
              :type="row[field.key] ? 'success' : 'info'"
            >
              {{ row[field.key] ? '是' : '否' }}
            </el-tag>
            <span v-else-if="field.type === 'datetime'">
              {{ formatDateTime(row[field.key]) }}
            </span>
            <span v-else-if="field.type === 'json'" class="mono">
              {{ formatJson(row[field.key]) }}
            </span>
            <span v-else-if="field.type === 'select'">
              {{ formatSelect(field, row[field.key]) }}
            </span>
            <span v-else>{{ formatText(row[field.key]) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="canRegrade(row)"
              link
              type="warning"
              :icon="EditPen"
              @click="openRegrade(row)"
            >
              补评
            </el-button>
            <el-button link type="primary" :icon="Edit" @click="openEdit(row)">
              编辑
            </el-button>
            <el-button link type="danger" :icon="Delete" @click="removeRow(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          background
          layout="total, sizes, prev, pager, next, jumper"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

    <el-dialog
      v-model="dialogVisible"
      :title="dialogTitle"
      width="860px"
      append-to-body
      destroy-on-close
      @closed="handleDialogClosed"
    >
      <el-form label-position="top" class="resource-form">
        <el-row :gutter="16">
          <el-col
            v-for="field in visibleFormFields"
            :key="field.key"
            :span="isWide(field) ? 24 : 12"
          >
            <el-form-item>
              <template #label>
                <span>
                  {{ field.label }}
                  <i v-if="field.required" class="required-star">*</i>
                </span>
              </template>

              <el-date-picker
                v-if="field.type === 'datetime'"
                v-model="form[field.key]"
                type="datetime"
                :placeholder="field.readonly ? '' : '选择时间'"
                style="width: 100%"
                :disabled="isFieldDisabled(field)"
              />
              <el-select
                v-else-if="field.type === 'select'"
                v-model="form[field.key]"
                filterable
                clearable
                placeholder="请选择"
                style="width: 100%"
                :disabled="isFieldDisabled(field)"
              >
                <el-option
                  v-for="option in optionsFor(field)"
                  :key="option.value"
                  :label="option.label"
                  :value="option.value"
                />
              </el-select>
              <el-switch
                v-else-if="field.type === 'switch'"
                v-model="form[field.key]"
                :disabled="isFieldDisabled(field)"
              />
              <el-input-number
                v-else-if="field.type === 'number'"
                v-model="form[field.key]"
                :precision="isIntegerField(field.key) ? 0 : 2"
                :step="isIntegerField(field.key) ? 1 : 0.5"
                controls-position="right"
                style="width: 100%"
                :disabled="isFieldDisabled(field)"
              />
              <el-input
                v-else-if="field.type === 'json'"
                v-model="form[field.key]"
                type="textarea"
                :rows="field.rows || 6"
                class="json-editor"
                placeholder="请输入合法 JSON"
                :disabled="isFieldDisabled(field)"
              />
              <el-input
                v-else-if="field.type === 'longtext'"
                v-model="form[field.key]"
                type="textarea"
                :rows="field.rows || 6"
                :disabled="isFieldDisabled(field)"
              />
              <el-input
                v-else
                v-model="form[field.key]"
                :disabled="isFieldDisabled(field)"
                :placeholder="field.key === resource?.pk ? '留空自动生成' : ''"
              />

              <div v-if="field.help" class="field-help">{{ field.help }}</div>
              <div v-if="formErrors[field.key]" class="field-error">
                {{ formErrors[field.key] }}
              </div>
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>

      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="submitting" @click="submit">
            保存
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog
      v-model="regradeVisible"
      title="人工补评"
      width="560px"
      append-to-body
      destroy-on-close
    >
      <el-form label-position="top">
        <el-form-item label="作答 ID">
          <el-input :model-value="String(regradeTarget?.answerId || '')" disabled />
        </el-form-item>
        <el-form-item>
          <template #label>
            <span>
              补评分数
              <span class="field-help">
                （该题满分 {{ regradeTarget?.maxScore ?? '—' }}；
                达到满分 60% 记为判对）
              </span>
            </span>
          </template>
          <el-input-number
            v-model="regradeForm.score"
            :precision="2"
            :step="0.5"
            :min="0"
            :max="Number(regradeTarget?.maxScore) || undefined"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="补评人">
          <el-input v-model="regradeForm.reviewer" placeholder="请输入补评人标识" />
        </el-form-item>
        <el-form-item label="补评原因">
          <el-input
            v-model="regradeForm.reason"
            type="textarea"
            :rows="4"
            placeholder="请说明人工核对参考答案后的补分依据"
          />
        </el-form-item>
        <el-form-item label="幂等键（可选）">
          <el-input
            v-model="regradeForm.operationId"
            placeholder="留空自动生成；同一次补评重放可复用"
          />
        </el-form-item>
      </el-form>
      <div v-if="regradeError" class="field-error">{{ regradeError }}</div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="regradeVisible = false">取消</el-button>
          <el-button
            type="primary"
            :loading="regradeSubmitting"
            @click="submitRegrade"
          >
            确认补评
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>
