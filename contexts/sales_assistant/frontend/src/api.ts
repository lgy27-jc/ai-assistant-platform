export type Mode = 'json' | 'sse'

// 本地联调扩展，正式接口字段由组长确认。
export interface Selection {
  tableId: string
  itemId: string
}

export interface ChatRequest {
  conversationId: string
  userId: string
  message: string
  clientMessageId?: string // 本地联调扩展，正式接口字段由组长确认。
  selection?: Selection
}

export interface TableRow {
  number: number
  itemId: string
  name: string
  description: string | null
}

export interface ChoiceTable {
  tableId: string
  kind: 'direction' | 'job' | 'course'
  rows: TableRow[]
}

export interface Course {
  courseId: string
  title: string
  description: string | null
  coverUrl: string | null
  durationMinutes: number | null
}

export interface ChatResult {
  conversationId: string
  intent: string
  direction: string | null
  job: string | null
  courses: Course[]
  answer: string
  leadCaptured: boolean
  leadId: string | null
  // 本地联调扩展，正式接口字段由组长确认。
  table: ChoiceTable | null
  handoffAvailable: boolean
  handoffRecorded: boolean
  faqSources: string[]
}

export class ChatError extends Error {
  readonly traceId: string

  constructor(message: string, traceId = '') {
    super(message)
    this.traceId = traceId
  }
}

interface Envelope {
  code: number
  message: string
  traceId: string
  data: ChatResult | null
}

const incompleteReply = '抱歉，小聪刚才没能说完。您可以点「重试」，我再为您回复。'
const serverRetry = '抱歉，小聪暂时无法回复，请稍后再试。'

function errorCopy(code: number, message: string | undefined, fallback: string): string {
  if (code >= 50000) return serverRetry
  if (code === 40000) return '抱歉，小聪没收到完整的问题。您可以重新输入后再发送。'
  return message || fallback
}

function readEnvelope(body: Envelope, ok: boolean, trace: string): ChatResult {
  if (!ok || body.code !== 0 || !body.data) {
    const message = errorCopy(body.code, body.message, '抱歉，小聪暂时没能回复这条消息。您可以点「重试」，我再看看。')
    throw new ChatError(message, body.traceId || trace)
  }
  return body.data
}

function readError(error: unknown, trace: string): ChatError {
  if (error instanceof ChatError) return error
  if (error instanceof Error && error.name === 'AbortError') {
    return new ChatError('好的，先停在这里。想继续时，点「重试」就好。', trace)
  }
  return new ChatError(incompleteReply, trace)
}

export async function readEventStream(body: ReadableStream<Uint8Array>, onDelta: (text: string) => void,
                                     initialTrace = ''): Promise<ChatResult> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  const frameEnd = /\r\n\r\n|\n\n|\r\r/
  let rest = ''
  let trace = initialTrace
  try {
    while (true) {
      const { value, done } = await reader.read()
      rest += decoder.decode(value, { stream: !done })
      for (let boundary = frameEnd.exec(rest); boundary; boundary = frameEnd.exec(rest)) {
        const frame = rest.slice(0, boundary.index)
        rest = rest.slice(boundary.index + boundary[0].length)
        const lines = frame.split(/\r\n|\n|\r/)
        const event = lines.find(line => line.startsWith('event:'))?.slice(6).trim()
        const payload = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n')
        if (!event || !payload) continue
        const data = JSON.parse(payload)
        if (event === 'meta') trace = data.traceId || trace
        if (event === 'delta' && typeof data.text === 'string') onDelta(data.text)
        if (event === 'error') {
          const message = errorCopy(data.code, data.message, '抱歉，刚才的聊天中断了。您可以点「重试」，小聪接着帮您。')
          throw new ChatError(message, data.traceId || trace)
        }
        // 本地联调扩展，SSE done.data 正式接口字段由组长确认。
        if (event === 'done' && data.ok && data.data) return data.data as ChatResult
      }
      if (done) break
    }
    throw new ChatError(incompleteReply, trace)
  } catch (error) {
    throw readError(error, trace)
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

export async function sendChat(request: ChatRequest, mode: Mode, signal: AbortSignal,
                               onDelta: (text: string) => void): Promise<ChatResult> {
  const response = await fetch('/api/v1/sales/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: mode === 'sse' ? 'text/event-stream' : 'application/json',
    },
    body: JSON.stringify(request),
    signal,
  })
  const trace = response.headers.get('X-Trace-Id') || ''
  if (response.status >= 500) {
    const data = await response.json().catch(() => null) as Partial<Envelope> | null
    throw new ChatError(serverRetry, data?.traceId || trace)
  }
  if (response.ok && response.body && response.headers.get('content-type')?.includes('text/event-stream')) {
    return readEventStream(response.body, onDelta, trace)
  }
  try {
    return readEnvelope(await response.json() as Envelope, response.ok, trace)
  } catch (error) {
    throw readError(error, trace)
  }
}
