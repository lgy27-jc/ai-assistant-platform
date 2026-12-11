import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { ChatError, readEventStream, sendChat } from './api.ts'
import { redactContacts } from './contact.ts'

function stream(text) {
  const encoded = new TextEncoder().encode(text)
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < encoded.length; i += 3) controller.enqueue(encoded.slice(i, i + 3))
      controller.close()
    },
  })
}

const answer = {
  answer: '已登记。', leadCaptured: true,
  table: { tableId: 'table-1', rows: [{ number: 5, itemId: 'c_5', name: '第五门' }] },
}

const frame = (event, data) => `event: ${event}\r\ndata: ${JSON.stringify(data)}\r\n\r\n`

test('分片中文和最终表格从同一个 SSE 结果恢复', async () => {
  const delta = []
  const body = stream(frame('meta', { traceId: 'trace-1' }) + frame('delta', { text: '已登记。' })
    + frame('done', { ok: true, data: answer }))
  assert.deepEqual(await readEventStream(body, text => delta.push(text)), answer)
  assert.deepEqual(delta, ['已登记。'])
})

test('已读到增量但缺少 done 时按断流处理', async () => {
  const body = stream(frame('meta', { traceId: 'trace-2' }) + frame('delta', { text: '处理中' }))
  await assert.rejects(readEventStream(body, () => {}), error => error instanceof ChatError
    && error.traceId === 'trace-2' && error.message.includes('小聪刚才没能说完'))
})

test('共享错误在聊天窗口显示为小聪的话术', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => Response.json({
    code: 40000, message: '请求参数错误', data: null, traceId: 'trace-shared',
  }, { status: 400 }))
  await assert.rejects(sendChat({ conversationId: 'window', userId: 'guest', message: '' }, 'json',
    new AbortController().signal, () => {}), error => error instanceof ChatError
    && error.traceId === 'trace-shared' && error.message.includes('小聪没收到完整的问题'))
})

test('error 事件保留服务端的追踪 ID', async () => {
  const body = stream(frame('error', { message: '暂时无法保存', traceId: 'trace-3' }))
  await assert.rejects(readEventStream(body, () => {}), error => error instanceof ChatError
    && error.traceId === 'trace-3' && error.message === '暂时无法保存')
})

test('跨传输重试沿用同一个消息和表格选择', async (context) => {
  const sent = []
  context.mock.method(globalThis, 'fetch', async (_url, options) => {
    sent.push({ accept: options.headers.Accept, body: JSON.parse(options.body) })
    if (sent.length === 1) {
      return new Response(frame('delta', { text: '处理中' }), {
        headers: { 'Content-Type': 'text/event-stream' },
      })
    }
    return Response.json({ code: 0, data: answer, traceId: 'trace-4' })
  })
  const request = {
    conversationId: 'window', userId: 'visitor', message: '第五门',
    clientMessageId: 'turn-5', selection: { tableId: 'table-1', itemId: 'c_5' },
  }
  const signal = new AbortController().signal
  await assert.rejects(sendChat(request, 'sse', signal, () => {}), ChatError)
  assert.deepEqual(await sendChat(request, 'json', signal, () => {}), answer)
  assert.deepEqual(sent.map(item => item.body), [request, request])
  assert.deepEqual(sent.map(item => item.accept), ['text/event-stream', 'application/json'])
})

test('HTTP 网关异常保留通用提示和追踪 ID', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => new Response('private backend diagnostic', {
    status: 502, headers: { 'X-Trace-Id': 'trace-502' },
  }))
  await assert.rejects(sendChat({ conversationId: 'window', userId: 'guest', message: '你好' }, 'json',
    new AbortController().signal, () => {}), error => error instanceof ChatError
    && error.traceId === 'trace-502' && error.message === '抱歉，小聪暂时无法回复，请稍后再试。')
})

test('SSE 内部异常使用同样的提示', async () => {
  const body = stream(frame('error', { code: 50000, message: 'private backend diagnostic', traceId: 'trace-50000' }))
  await assert.rejects(readEventStream(body, () => {}), error => error instanceof ChatError
    && error.traceId === 'trace-50000' && error.message === '抱歉，小聪暂时无法回复，请稍后再试。')
})

test('按前后端共用的样例隐藏访客联系方式', () => {
  const cases = JSON.parse(readFileSync(new URL('../../tests/contact-redaction.json', import.meta.url), 'utf8'))
  for (const { input, expected } of cases) assert.equal(redactContacts(input), expected)
})
