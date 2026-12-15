import { publicCoursesById } from "./course-catalog.js";

// Only copy written for students may be displayed. Keep diagnostic fields off the page.
export class UserFacingError extends Error {}

export function userMessage(error, fallback) {
  return error instanceof UserFacingError ? error.message : fallback;
}

export const maintenanceReply = "小聪正在维修中，请稍后重试";

export class AssistantUnavailableError extends UserFacingError {
  constructor() {
    super(maintenanceReply);
  }
}

export class PracticeQuotaError extends UserFacingError {
  constructor(message) {
    // The API currently includes usage only in its student-facing message.
    const daily = /^今日(?:练习|章节考试|出题)(?:次数)?(?:已用完|已达上限)(?:（(\d+)\/(\d+)），明天再来吧)?[。！]?$/;
    const match = typeof message === "string" ? daily.exec(message) : null;
    super(match ? message : "今日出题次数已达上限，明天再来吧。");
    this.used = match?.[1];
    this.limit = match?.[2];
  }
}

function validReply(data) {
  const text = typeof data.answer === "string" && data.answer.trim();
  if (!text || text === maintenanceReply || data.error || data.success === false) return false;
  // Some gateways wrap a provider failure in a successful response.
  if (/^(?:Error code:\s*[45]\d\d\b|(?:openai\.)?AuthenticationError:|Traceback \(most recent call last\)|\{\s*"error"\s*:)/i.test(text)) return false;
  if (/^(?:invalid[_ ]api[_ ]key|Incorrect API key|401 Unauthorized)\b/i.test(text)) return false;
  if (data.table != null && !Array.isArray(data.table.rows)) return false;
  return [data.sources, data.courses, data.faqSources, data.table?.rows].every(
    items => items == null || (Array.isArray(items) && items.every(item => item != null)),
  );
}

function failureTip(path, code, message) {
  if (path === "/auth/login" && code === 40100) return "未能登录，请检查账号和密码或稍后重试。";
  if (code === 40100) return "登录已过期，请重新登录。";
  if (path.startsWith("/practice/")) {
    if (code === 40410) return "课件内容暂时不全，请联系老师补充。";
    if (code === 40910) return "该练习已提交或正在提交，请稍后查看作答历史。";
    if (code === 40920) return "正在批改，请稍后查看作答历史。";
    if (code === 40300) return "暂时无法访问这项内容，请确认当前账号的课程权限。";
    if (code === 40400) return "未找到这项练习，请刷新后重试。";
    if (code === 40000 || code === 42200) {
      if (message === "该章节暂无可考内容") return "这一章暂时没有可练习的内容。";
      if (path === "/practice/grade") return "请检查作答内容后重新提交。";
      if (path.endsWith("/resume")) return "暂时无法继续作答，请刷新练习记录。";
      if (path === "/practice/generate" || path === "/practice/chapter-exam") return "请重新选择课程或视频后再试。";
    }
  }
  return "服务暂时不可用，请稍后重试。";
}

function normalizePurchasedCourses(data) {
  if (!Array.isArray(data?.courses)) throw new UserFacingError("暂时无法获取已购课程，请稍后重试。");
  const result = new Map();
  for (const course of data.courses) {
    // Never coerce the platform's long course IDs to JavaScript numbers.
    const id = course.courseId;
    if (!id || result.has(id)) continue;
    const title = course.title?.trim() || publicCoursesById.get(id)?.title || `课程 ${id}`;
    result.set(id, { ...course, title });
  }
  return { courses: [...result.values()] };
}

export function createClient(settings) {
  const { baseUrl, studentId, accessToken } = settings;
  const studentQuery = { studentId };

  async function request(path, { method = "GET", data, query = {}, token = accessToken, timeout } = {}) {
    // Drop unset filters: Pydantic Literal params reject the literal string "undefined".
    const activeQuery = Object.fromEntries(
      Object.entries(query).filter(([, value]) => value !== undefined && value !== null && value !== ""),
    );
    const params = new URLSearchParams(activeQuery);
    const url = `${baseUrl}/api/v1${path}${params.size ? `?${params}` : ""}`;
    const chat = path === "/sales/chat" || path === "/teaching/ask";
    const headers = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (data !== undefined) headers["Content-Type"] = "application/json";
    let response;
    try {
      response = await fetch(url, {
        method,
        headers,
        ...(data === undefined ? {} : { body: JSON.stringify(data) }),
        signal: AbortSignal.timeout(timeout ?? (method === "POST" ? 300_000 : 120_000)),
      });
    } catch (error) {
      if (chat) throw new AssistantUnavailableError();
      if (error?.name === "TimeoutError") throw new UserFacingError("请求超时，请稍后重试。");
      throw new UserFacingError("网络连接失败，请稍后重试。");
    }

    const envelope = await response.json().catch(() => null);
    if (response.ok && envelope?.code === 0 && envelope.data != null && !envelope.error
        && envelope.success !== false && (!chat || validReply(envelope.data))) {
      return envelope.data;
    }
    const code = Number(envelope?.code);
    const failureCode = response.status >= 500 ? 50000 : code;
    let error;
    if (chat) error = new AssistantUnavailableError();
    else if (path.startsWith("/practice/") && failureCode === 42900) error = new PracticeQuotaError(envelope?.message);
    else error = new UserFacingError(failureTip(path, failureCode, envelope?.message));
    error.traceId = envelope?.traceId ?? response.headers.get("X-Trace-Id");
    // Sales is public. A provider's HTTP 401 alone does not invalidate a student's login.
    error.unauthorized = path !== "/sales/chat" && (code === 40100 || (!chat && response.status === 401));
    if (error.unauthorized && token && path !== "/auth/login") settings.onUnauthorized?.();
    throw error;
  }

  return {
    login: (mobile, password) => request("/auth/login", {
      method: "POST", data: { mobile, password }, token: "",
    }),
    me: (token) => request("/auth/me", { token }),
    ask: (conversationId, question) => request("/teaching/ask", {
      method: "POST", data: { conversationId, studentId, question },
    }),
    consult: (conversationId, userId, { message, clientMessageId, selection }) => request("/sales/chat", {
      method: "POST", data: { conversationId, userId, message, clientMessageId, selection },
    }),
    conversations: (page) => request("/teaching/conversations", {
      query: { ...studentQuery, page, pageSize: 20 },
    }),
    messages: (id, page) => request(`/teaching/conversations/${encodeURIComponent(id)}`, {
      query: { ...studentQuery, page, pageSize: 20 },
    }),
    removeConversation: (id) => request(`/teaching/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE", query: studentQuery,
    }),
    warmup: () => request("/teaching/warmup", { timeout: 5000 }),
    analytics: () => request(`/analytics/student/${encodeURIComponent(studentId)}`),
    purchasedCourses: () => request("/practice/courses", { query: studentQuery }).then(normalizePurchasedCourses),
    availableVideos: (courseId, scope) => request("/practice/available-videos", {
      query: { ...studentQuery, courseId, scope },
    }),
    generatePractice: (courseId, videos) => request("/practice/generate", {
      method: "POST",
      data: {
        studentId,
        courseId,
        // A partial document would bypass server-side retrieval and missing-content warnings.
        courseDocument: videos.every((video) => video.contentMd?.trim())
          ? videos.map((video) => video.contentMd).join("\n\n") : "",
        videos: videos.map(({ videoId }) => ({ videoId })),
      },
    }),
    generateExam: (courseId, courseTitle, chapterId, videos) => request("/practice/chapter-exam", {
      method: "POST",
      data: {
        studentId, courseId, courseTitle, chapterId,
        videos: videos.map(({ videoId, title, summary }) => ({ videoId, title, summary: summary ?? "" })),
      },
    }),
    grade: (practiceId, answers) => request("/practice/grade", {
      method: "POST", data: { practiceId, studentId, answers },
    }),
    unfinished: (sessionType) => request("/practice/unfinished", { query: { ...studentQuery, sessionType } }),
    resume: (id) => request(`/practice/${encodeURIComponent(id)}/resume`, { query: studentQuery }),
    history: (sessionType) => request("/practice/history", { query: { ...studentQuery, sessionType } }),
    review: (id) => request(`/practice/${encodeURIComponent(id)}`, { query: studentQuery }),
  };
}
