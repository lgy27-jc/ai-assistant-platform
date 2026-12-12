import { demoRequest } from "./demo.js";

export function createClient(settings) {
  const { baseUrl, mode, studentId } = settings;
  const studentQuery = { studentId };

  async function request(path, { method = "GET", data, query = {} } = {}) {
    if (mode === "demo") return demoRequest(path, { method, data, query });

    const params = new URLSearchParams(query);
    const url = `${baseUrl}/api/v1${path}${params.size ? `?${params}` : ""}`;
    let response;
    try {
      response = await fetch(url, {
        method,
        ...(data === undefined ? {} : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }),
        signal: AbortSignal.timeout(120_000),
      });
    } catch (error) {
      if (error.name === "TimeoutError") throw new Error("请求超时，请稍后重试。");
      throw new Error("无法连接后端，请检查服务、后端地址和 CORS 设置。");
    }

    const envelope = await response.json().catch(() => null);
    if (response.ok && envelope?.code === 0) return envelope.data;
    const traceId = envelope?.traceId ?? response.headers.get("X-Trace-Id");
    const reason = envelope?.code
      ? envelope.message
      : `后端未返回业务响应（HTTP ${response.status}），请确认已挂载对应接口。`;
    throw new Error(traceId ? `${reason} 请求编号 ${traceId}` : reason);
  }

  return {
    ask: (conversationId, question) => request("/teaching/ask", {
      method: "POST", data: { conversationId, studentId, question },
    }),
    consult: (conversationId, userId, message) => request("/sales/chat", {
      method: "POST", data: { conversationId, userId, message },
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
    analytics: () => request(`/analytics/student/${encodeURIComponent(studentId)}`),
    purchasedCourses: () => request("/practice/courses", { query: studentQuery }),
    availableVideos: (courseId, scope) => request("/practice/available-videos", {
      query: { ...studentQuery, courseId, scope },
    }),
    generatePractice: (videos) => request("/practice/generate", {
      method: "POST",
      data: {
        studentId,
        courseDocument: videos.map((video) => video.contentMd || video.summary).filter(Boolean).join("\n\n"),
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
    history: (sessionType) => request("/practice/history", { query: { ...studentQuery, sessionType } }),
    review: (id) => request(`/practice/${encodeURIComponent(id)}`, { query: studentQuery }),
  };
}
