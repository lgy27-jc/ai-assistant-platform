import { courses } from "./config.js";
import { salesCourses } from "./sales-courses.js";

const publicTitles = new Map(salesCourses.map(({ id, title }) => [id, title]));

// FastAPI/Pydantic 的 422 是英文（"String should have at most 2000 characters"），
// 直接抛给学生会不知道怎么办。只翻译长度超限和字段缺失这两种最常见的情况，
// 其余保持原样，免得把真正的接口问题掩盖成一句笼统的提示。
function validationHint(envelope) {
  const detail = Array.isArray(envelope?.detail) ? envelope.detail : [];
  for (const item of detail) {
    const message = String(item?.msg ?? "");
    const limit = message.match(/at most (\d+)/);
    if (limit) return `内容太长，最多 ${limit[1]} 字。`;
    if (String(item?.type ?? "") === "missing") return "请求缺少必填字段，请刷新页面后重试。";
  }
  return null;
}

function normalizePurchasedCourses(data) {
  if (!Array.isArray(data?.courses)) throw new Error("暂时无法获取已购课程，请稍后重试。");
  const result = new Map();
  for (const course of data.courses) {
    // Never coerce the platform's long course IDs to JavaScript numbers.
    const id = course.courseId;
    if (!id || result.has(id)) continue;
    const title = course.title?.trim() || publicTitles.get(id)
      || (Object.hasOwn(courses, id) ? courses[id] : `课程 ${id}`);
    result.set(id, { ...course, title });
  }
  return { courses: [...result.values()] };
}

export function createClient(settings) {
  const { baseUrl, mode } = settings;
  // settings 会在登录/登出后原地更新，请求时实时读取，避免闭包拿到旧身份。
  const currentStudentId = () => String(settings.studentId || "").trim();
  const currentToken = () => String(settings.token || "").trim();
  const studentQuery = () => ({ studentId: currentStudentId() });

  async function request(path, { method = "GET", data, query = {} } = {}) {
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
    const headers = {};
    const token = currentToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (data !== undefined) headers["Content-Type"] = "application/json";
    let response;
    try {
      response = await fetch(url, {
        method,
        ...(Object.keys(headers).length ? { headers } : {}),
        ...(data === undefined ? {} : { body: JSON.stringify(data) }),
        signal: AbortSignal.timeout(method === "POST" ? 300_000 : 120_000),
      });
    } catch (error) {
      if (error.name === "TimeoutError") throw new Error("请求超时，请稍后重试。");
      throw new Error("无法连接后端，请检查服务、后端地址和 CORS 设置。");
    }

    const envelope = await response.json().catch(() => null);
    if (response.ok && envelope?.code === 0 && envelope.data != null) return envelope.data;
    // 登录接口本身的 401 是账号密码错误，不触发“登录失效”清理。
    if ((response.status === 401 || envelope?.code === 40100) && path !== "/auth/login") {
      settings.token = "";
      settings.onUnauthorized?.();
    }
    if (response.status === 422) {
      const hint = validationHint(envelope);
      if (hint) throw new Error(hint);
    }
    const traceId = envelope?.traceId ?? response.headers.get("X-Trace-Id");
    const reason = path === "/sales/chat" ? "暂时无法完成咨询，请稍后重试。"
      : envelope?.code && envelope.message ? envelope.message
        : `后端未返回业务响应（HTTP ${response.status}），请确认已挂载对应接口。`;
    const error = new Error(traceId ? `${reason} 请求编号 ${traceId}` : reason);
    error.status = response.status;
    error.code = envelope?.code;
    throw error;
  }

  return {
    login: (mobile, password) => request("/auth/login", {
      method: "POST", data: { mobile, password },
    }),
    me: () => request("/auth/me"),
    ask: (conversationId, question) => request("/teaching/ask", {
      method: "POST", data: { conversationId, studentId: currentStudentId(), question },
    }),
    consult: (conversationId, userId, { message, clientMessageId, selection }) => request("/sales/chat", {
      method: "POST", data: { conversationId, userId, message, clientMessageId, selection },
    }),
    conversations: (page) => request("/teaching/conversations", {
      query: { ...studentQuery(), page, pageSize: 20 },
    }),
    messages: (id, page) => request(`/teaching/conversations/${encodeURIComponent(id)}`, {
      query: { ...studentQuery(), page, pageSize: 20 },
    }),
    removeConversation: (id) => request(`/teaching/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE", query: studentQuery(),
    }),
    warmup: () => request("/teaching/warmup"),
    analytics: () => request(`/analytics/student/${encodeURIComponent(currentStudentId())}`),
    purchasedCourses: () => request("/practice/courses", { query: studentQuery() }).then(normalizePurchasedCourses),
    availableVideos: (courseId, scope) => request("/practice/available-videos", {
      query: { ...studentQuery(), courseId, scope },
    }),
    generatePractice: (courseId, videos) => request("/practice/generate", {
      method: "POST",
      data: {
        studentId: currentStudentId(),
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
        studentId: currentStudentId(), courseId, courseTitle, chapterId,
        videos: videos.map(({ videoId, title, summary }) => ({ videoId, title, summary: summary ?? "" })),
      },
    }),
    grade: (practiceId, answers) => request("/practice/grade", {
      method: "POST", data: { practiceId, studentId: currentStudentId(), answers },
    }),
    history: (sessionType) => request("/practice/history", { query: { ...studentQuery(), sessionType } }),
    review: (id) => request(`/practice/${encodeURIComponent(id)}`, { query: studentQuery() }),
  };
}
