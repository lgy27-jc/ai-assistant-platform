<script setup lang="ts">
import { computed, nextTick, ref, shallowRef } from 'vue'
import { ChatError, sendChat } from './api'
import type { ChatRequest, ChatResult, Course, Mode, Selection } from './api'
import CourseSummary from './CourseSummary.vue'
import { redactContacts } from './contact'

interface ChatItem {
  id: string
  role: 'visitor' | 'assistant'
  text: string
  result?: ChatResult
  coursesById?: Map<string, Course>
}

const questions = ['想学编程', '可以试听吗？', '报名流程是什么？', '有就业指导吗？']
const mode = ref<Mode>('sse')
const draft = ref('')
const messages = ref<ChatItem[]>([])
const viewport = ref<HTMLElement>()
const composer = ref<HTMLTextAreaElement>()
const pending = shallowRef<ChatRequest>()
const controller = shallowRef<AbortController>()
const failure = ref<{ message: string; traceId: string }>()
const partial = ref('')
const activeDirection = ref('')
const busy = computed(() => Boolean(controller.value))
const userId = id()
let conversationId = id()

function id() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
}

async function scrollToLatest() {
  await nextTick()
  if (viewport.value) viewport.value.scrollTop = viewport.value.scrollHeight
}

async function requestReply(request: ChatRequest) {
  const current = new AbortController()
  controller.value = current
  failure.value = undefined
  partial.value = ''
  await scrollToLatest()
  try {
    const result = await sendChat(request, mode.value, current.signal, (text) => {
      if (controller.value !== current) return
      partial.value += text
      void scrollToLatest()
    })
    if (controller.value !== current) return
    messages.value.push({
      id: `${request.clientMessageId}-assistant`, role: 'assistant', text: result.answer, result,
      coursesById: new Map(result.courses.map(course => [course.courseId, course])),
    })
    activeDirection.value = [result.direction, result.job].filter(Boolean).join(' / ')
    pending.value = undefined
  } catch (error) {
    if (controller.value !== current) return
    failure.value = error instanceof ChatError ? error : {
      message: current.signal.aborted ? '好的，先停在这里。想继续时，点「重试」就好。' : '抱歉，刚才连接断开了。您可以点「重试」，小聪接着帮您。',
      traceId: '',
    }
  } finally {
    if (controller.value === current) {
      partial.value = ''
      controller.value = undefined
      await scrollToLatest()
    }
  }
}

function send(text: string, selection?: Selection) {
  const message = text.trim()
  if (!message || busy.value || pending.value) return
  const clientMessageId = id()
  // 本地联调扩展，正式接口字段由组长确认。重试沿用这个请求对象。
  const request = { message, userId, conversationId, clientMessageId, selection }
  messages.value.push({ id: clientMessageId, role: 'visitor', text: redactContacts(message) })
  pending.value = request
  draft.value = ''
  void requestReply(request)
}

function retry() {
  if (pending.value && !busy.value) void requestReply(pending.value)
}

function discardRetry() {
  failure.value = undefined
  pending.value = undefined
  composer.value?.focus()
}

function restart() {
  const previous = controller.value
  controller.value = undefined
  previous?.abort()
  conversationId = id()
  messages.value = []
  pending.value = undefined
  failure.value = undefined
  partial.value = ''
  draft.value = ''
  activeDirection.value = ''
  composer.value?.focus()
}

function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.shiftKey) return
  event.preventDefault()
  send(draft.value)
}
</script>

<template>
  <main class="frame">
    <header class="brand-bar">
      <div class="brand"><span class="brand-mark" aria-hidden="true">M</span> 码帮智</div>
      <span class="environment">本地演示</span>
    </header>

    <section class="workbench" aria-labelledby="title">
      <aside class="sidebar">
        <h1 id="title">课程顾问小聪</h1>
        <p>了解课程方向、报名流程和学习安排。</p>
        <button class="new-chat" type="button" @click="restart">＋ 新会话</button>

        <div class="shortcuts">
          <h2>快速咨询</h2>
          <button v-for="question in questions" :key="question" type="button"
                  :disabled="Boolean(pending)" @click="send(question)">
            {{ question }} <span aria-hidden="true">↗</span>
          </button>
        </div>
        <button class="human" type="button" :disabled="Boolean(pending)" @click="send('转人工')">转人工</button>
      </aside>

      <section class="chat" aria-label="咨询窗口">
        <header class="chat-bar">
          <div>
            <div class="chat-label"><span aria-hidden="true"></span> 游客咨询</div>
            <p v-if="activeDirection" class="focus">{{ activeDirection }}</p>
          </div>
          <fieldset class="transport">
            <legend class="sr-only">响应方式</legend>
            <label :class="{ selected: mode === 'json' }">
              <input v-model="mode" type="radio" name="mode" value="json" :disabled="busy">JSON
            </label>
            <label :class="{ selected: mode === 'sse' }">
              <input v-model="mode" type="radio" name="mode" value="sse" :disabled="busy">SSE
            </label>
          </fieldset>
        </header>

        <div ref="viewport" class="transcript" role="log" aria-label="咨询记录" :aria-live="busy ? 'off' : 'polite'">
          <article v-for="item in messages" :key="item.id" class="message" :class="item.role">
            <div class="message-meta">{{ item.role === 'visitor' ? '您' : '小聪' }}</div>
            <div class="bubble">{{ item.text }}</div>
            <CourseSummary v-if="item.result?.courses.length === 1 && !item.result.table"
                           :course="item.result.courses[0]" />
            <div v-if="item.result?.table" class="table-wrap">
              <table>
                <caption class="sr-only">课程咨询可选项目</caption>
                <thead><tr><th scope="col">序号</th><th scope="col">项目</th><th scope="col">操作</th></tr></thead>
                <tbody>
                  <tr v-for="row in item.result.table.rows" :key="row.itemId">
                    <td>{{ row.number }}</td>
                    <th scope="row">
                      <CourseSummary v-if="item.coursesById?.has(row.itemId)"
                                     :course="item.coursesById.get(row.itemId)!" />
                      <template v-else>{{ row.name }}<small v-if="row.description">{{ row.description }}</small></template>
                    </th>
                    <td>
                      <button class="choice" type="button" :disabled="Boolean(pending)"
                              :aria-label="`选择第${row.number}项，${row.name}`"
                              @click="send(row.name, { tableId: item.result!.table!.tableId, itemId: row.itemId })">
                        选择<span aria-hidden="true"> →</span>
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="item.result?.leadCaptured" class="receipt"><span aria-hidden="true">✓</span> 联系方式已登记</p>
            <details v-if="item.result?.faqSources?.length" class="sources">
              <summary>查看资料来源</summary>
              <ul><li v-for="source in item.result.faqSources" :key="source">{{ source }}</li></ul>
            </details>
            <button v-if="item.result?.handoffAvailable" class="text-button" type="button"
                    :disabled="Boolean(pending)" @click="send('转人工')">联系人工 →</button>
          </article>
          <article v-if="busy" class="message assistant">
            <div class="message-meta">小聪</div>
            <div class="bubble" role="status">{{ partial || '小聪正在帮您查资料，稍等一下哦…' }}</div>
          </article>
          <div v-if="failure" class="failure" role="alert">
            <p>{{ failure.message }}</p>
            <small v-if="failure.traceId">追踪 ID {{ failure.traceId }}</small>
            <button type="button" @click="retry">重试</button>
            <button type="button" @click="discardRetry">继续咨询</button>
          </div>
        </div>

        <form class="composer" @submit.prevent="send(draft)">
          <label class="sr-only" for="message">输入咨询问题</label>
          <textarea id="message" ref="composer" v-model="draft" rows="2" maxlength="2000"
                    placeholder="输入问题，或回复表格序号…" @keydown.enter="onEnter"></textarea>
          <button v-if="busy" class="send stop" type="button" @click="controller?.abort()">停止接收</button>
          <button v-else class="send" type="submit" :disabled="!draft.trim() || Boolean(pending)">发送 ↑</button>
        </form>
      </section>
    </section>
  </main>
</template>
