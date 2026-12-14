import { courses } from "./config.js";
import { publicCoursesById } from "./course-catalog.js";

export class AssistantUnavailableError extends Error {
  constructor() {
    super("小聪正在维修中，请稍后重试");
  }
}

function normalizePurchasedCourses(data) {
  if (!Array.isArray(data?.courses)) throw new Error("暂时无法获取已购课程，请稍后重试。");
  const result = new Map();
  for (const course of data.courses) {
    // Never coerce the platform's long course IDs to JavaScript numbers.
    const id = course.courseId;
    if (!id || result.has(id)) continue;
    const title = course.title?.trim() || publicCoursesById.get(id)?.title
      || (Object.hasOwn(courses, id) ? courses[id] : `课程 ${id}`);
    result.set(id, { ...course, title });
  }
  return { courses: [...result.values()] };
}

export function createClient(settings) {
  const { baseUrl, mode, studentId, accessToken } = settings;
  const studentQuery = { studentId };

  async function request(path, { method = "GET", data, query = {}, token = accessToken } = {}) {
    if (mode === "demo") {
      const { demoRequest } = await import("./demo.js");
      return demoRequest(path, { method, data, query });
    }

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
        signal: AbortSignal.timeout(method === "POST" ? 300_000 : 120_000),
      });
    } catch (error) {
      if (chat) throw new AssistantUnavailableError();
      if (error.name === "TimeoutError") throw new Error("请求超时，请稍后重试。");
      throw new Error("无法连接后端，请检查服务、后端地址和 CORS 设置。");
    }

    const envelope = await response.json().catch(() => null);
    if (response.ok && envelope?.code === 0 && envelope.data != null) {
      if (chat && (typeof envelope.data.answer !== "string" || !envelope.data.answer.trim())) {
        throw new AssistantUnavailableError();
      }
      return envelope.data;
    }
    const code = Number(envelope?.code);
    const serverError = response.status >= 500 || (code >= 500 && code < 600) || (code >= 50000 && code < 60000);
    if (chat && (serverError || response.status === 408 || (response.ok && !code))) {
      throw new AssistantUnavailableError();
    }
    if (serverError && (path.startsWith("/teaching/") || method === "POST")) {
      throw new Error("服务暂时不可用，请稍后重试。");
    }
    const traceId = envelope?.traceId ?? response.headers.get("X-Trace-Id");
    const reason = path === "/sales/chat" ? "暂时无法完成咨询，请稍后重试。"
      : envelope?.code && envelope.message ? envelope.message
        : `后端未返回业务响应（HTTP ${response.status}），请确认已挂载对应接口。`;
    const error = new Error(traceId ? `${reason} 请求编号 ${traceId}` : reason);
    error.unauthorized = response.status === 401 || code === 40100;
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
    warmup: () => request("/teaching/warmup"),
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
