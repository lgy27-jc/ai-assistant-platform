import test from "node:test";
import assert from "node:assert/strict";
import { AssistantUnavailableError, createClient, PracticeQuotaError } from "./api.js";
import { defaultSettings, resolveSettings } from "./config.js";
import { salesCourses } from "./sales-courses.js";

const studentId = "学员 + 1";
const courseId = "1947866074820304898";
const api = createClient({ ...defaultSettings, baseUrl: "https://app.test", studentId });

test("5173 预览忽略缓存的旧地址和学员身份，使用登录结果请求同主机 8000 端口", async (t) => {
  const saved = { mode: "live", baseUrl: "http://127.0.0.1:8080", studentId };
  const requests = capture(t);
  const settings = resolveSettings(saved, new URL("http://127.0.0.1:5173"));
  assert.equal(settings.studentId, "");
  await createClient({ ...settings, studentId }).analytics();
  assert.equal(requests[0].url.href, "http://127.0.0.1:8000/api/v1/analytics/student/" + encodeURIComponent(studentId));
  assert.equal(resolveSettings(saved, new URL("http://192.168.1.10:5173")).baseUrl, "http://192.168.1.10:8000");
});

test("部署站点保留同源代理和自定义接口设置", () => {
  const site = new URL("https://learn.test");
  assert.equal(resolveSettings(null, site).baseUrl, site.origin);
  const settings = resolveSettings({ mode: "live", baseUrl: "https://api.test/", studentId }, site);
  assert.equal(settings.baseUrl, "https://api.test");
  assert.equal(settings.studentId, "");
});

function capture(t, data = {}) {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, { method, body, headers }) => {
    requests.push({ url: new URL(url), method, headers, data: body && JSON.parse(body) });
    return Response.json({ code: 0, data });
  });
  return requests;
}

test("已购课程来自服务端，按原始 ID 补名、去重并拉取视频", async (t) => {
  const requests = capture(t, { courses: [
    { courseId, title: "" }, { courseId, title: "" }, { courseId: "live", title: "接口课程" },
  ] });
  const { courses } = await api.purchasedCourses();
  assert.equal(courses.length, 2);
  assert.equal(courses[0].courseId, courseId);
  assert.equal(courses[0].title, salesCourses.find(item => item.id === courseId)?.title ?? "课程 " + courseId);
  assert.equal(courses[1].title, "接口课程");
  assert.equal(requests[0].url.pathname, "/api/v1/practice/courses");
  assert.equal(requests[0].url.searchParams.get("studentId"), studentId);
  for (const scope of ["completed", "course"]) {
    await api.availableVideos(courses[0].courseId, scope);
    const { url } = requests.at(-1);
    assert.equal(url.pathname, "/api/v1/practice/available-videos");
    assert.deepEqual(Object.fromEntries(url.searchParams), { studentId, courseId, scope });
  }
});

test("无已购课程时不补演示数据，服务器错误的请求编号仅留在错误对象上", async (t) => {
  const requests = capture(t, { courses: [] });
  assert.deepEqual(await api.purchasedCourses(), { courses: [] });
  assert.equal(requests.length, 1);
  fetch.mock.mockImplementation(() => Response.json(
    { code: 50200, message: "课程接口未配置", traceId: "test-trace" }, { status: 502 },
  ));
  await assert.rejects(api.purchasedCourses(), { message: "服务暂时不可用，请稍后重试。", traceId: "test-trace" });
});

test("两种练习达到限额时只显示业务提示，保留响应体或响应头的请求编号供排查", async (t) => {
  capture(t);
  const message = "今日章节考试次数已用完（1/1），明天再来吧";
  fetch.mock.mockImplementation(() => Response.json(
    { code: 42900, message, traceId: "trace-body" }, { status: 429 },
  ));
  await assert.rejects(api.generateExam(courseId, "课程", "ch", []), {
    message, traceId: "trace-body", used: "1", limit: "1",
  });
  fetch.mock.mockImplementation(() => Response.json(
    { code: 42900, message: "今日练习次数已用完" }, { status: 429, headers: { "X-Trace-Id": "trace-header" } },
  ));
  await assert.rejects(api.generatePractice(courseId, []), {
    message: "今日练习次数已用完", traceId: "trace-header", used: undefined, limit: undefined,
  });
});

test("出题只按业务限额识别次数用尽，不把普通限流或服务异常当成限额", async t => {
  const fetchStub = t.mock.method(globalThis, "fetch");
  const message = "今日练习次数已用完（12/10），明天再来吧";
  fetchStub.mock.mockImplementation(() => Response.json({ code: 42900, message }, { status: 429 }));
  await assert.rejects(api.generatePractice(courseId, []),
    error => error instanceof PracticeQuotaError && error.used === "12" && error.limit === "10");
  fetchStub.mock.mockImplementation(() => Response.json({ code: 42900, message: "内部响应（3/3）" }, { status: 429 }));
  await assert.rejects(api.generatePractice(courseId, []), {
    message: "今日出题次数已达上限，明天再来吧。", used: undefined, limit: undefined,
  });
  for (const [status, code] of [[429, undefined], [500, 42900]]) {
    fetchStub.mock.mockImplementation(() => Response.json({ code, message }, { status }));
    await assert.rejects(api.generatePractice(courseId, []),
      error => !(error instanceof PracticeQuotaError) && error.message === "服务暂时不可用，请稍后重试。");
  }
});

test("练习接口返回非业务响应时不展示 HTTP 状态和配置提示", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("Not found", { status: 404 }));
  await assert.rejects(api.history("chapter_exam"), { message: "服务暂时不可用，请稍后重试。" });
});

test("自主练习携带已选课程，仅在课件完整时发送正文", async (t) => {
  const requests = capture(t);
  const videos = [
    { videoId: "a", contentMd: "第一节" }, { videoId: "b", contentMd: "", summary: "只有摘要" },
  ];
  await api.generatePractice(courseId, videos);
  assert.deepEqual(requests[0].data, { studentId, courseId, courseDocument: "", videos: [{ videoId: "a" }, { videoId: "b" }] });
  videos[1].contentMd = "第二节";
  await api.generatePractice(courseId, videos);
  assert.equal(requests[1].data.courseDocument, "第一节\n\n第二节");
});

test("章节练习只提交本章摘要，批改和回顾使用同一学员", async (t) => {
  const requests = capture(t);
  const video = { videoId: "v", title: "课程介绍", summary: "摘要" };
  await api.generateExam(courseId, "课程", "ch", [{ ...video, contentMd: "正文" }]);
  assert.deepEqual(requests[0].data, { studentId, courseId, courseTitle: "课程", chapterId: "ch", videos: [video] });
  const answers = [{ questionId: "q", answer: [0, 2] }];
  await api.grade("pr", answers);
  assert.deepEqual(requests[1].data, { studentId, practiceId: "pr", answers });
  await api.history("chapter_exam");
  assert.deepEqual(Object.fromEntries(requests[2].url.searchParams), { studentId, sessionType: "chapter_exam" });
  await api.review("pr");
  assert.equal(requests[3].url.searchParams.get("studentId"), studentId);
});

test("未选择记录类型时不传 sessionType", async (t) => {
  const requests = capture(t);
  await api.history();
  assert.deepEqual(Object.fromEntries(requests[0].url.searchParams), { studentId });
});

test("未交卷按学员与类型查询，续答只读取原题", async t => {
  const requests = capture(t);
  for (const sessionType of ["chapter_exam", "practice"]) {
    await api.unfinished(sessionType);
    assert.equal(requests.at(-1).url.pathname, "/api/v1/practice/unfinished");
    assert.deepEqual(Object.fromEntries(requests.at(-1).url.searchParams), { studentId, sessionType });
  }
  await api.resume("pr #1");
  assert.equal(requests.at(-1).url.pathname, "/api/v1/practice/pr%20%231/resume");
  assert.deepEqual(Object.fromEntries(requests.at(-1).url.searchParams), { studentId });
  assert.ok(requests.every(r => r.method === "GET"));
});

test("登录与恢复使用后端身份，续答携带 Bearer 令牌", async (t) => {
  const identity = { token: "test-token", studentId: "school-member-id", nickname: "学员" };
  const requests = capture(t, identity);
  const login = await api.login("example-user", "example-password");
  assert.deepEqual(requests[0].data, { mobile: "example-user", password: "example-password" });
  assert.equal(requests[0].url.pathname, "/api/v1/auth/login");
  assert.equal(requests[0].headers.Authorization, undefined);
  assert.deepEqual(await api.me(login.token), identity);
  assert.equal(requests[1].url.pathname, "/api/v1/auth/me");
  assert.equal(requests[1].headers.Authorization, "Bearer test-token");

  let expired = false;
  const memberApi = createClient({
    ...defaultSettings, baseUrl: "https://app.test", studentId: login.studentId,
    accessToken: login.token, onUnauthorized: () => { expired = true; },
  });
  await memberApi.resume("pr_1");
  assert.equal(requests[2].headers.Authorization, "Bearer test-token");
  assert.equal(requests[2].url.searchParams.get("studentId"), login.studentId);
  fetch.mock.mockImplementation(() => Response.json(
    { code: 40100, message: "登录已过期" }, { status: 401 },
  ));
  await assert.rejects(memberApi.resume("pr_1"), error => error.unauthorized);
  assert.equal(expired, true);
});

test("咨询传递消息编号和选项快照，访客与学员身份分开", async (t) => {
  const requests = capture(t, { answer: "好的" });
  const turn = { message: "前端开发", clientMessageId: "msg", selection: { tableId: "table", itemId: "frontend" } };
  await api.consult("c", "visitor", turn);
  assert.equal(requests[0].url.pathname, "/api/v1/sales/chat");
  assert.deepEqual(requests[0].data, { conversationId: "c", userId: "visitor", ...turn });
  await api.ask("t", "什么是多态？");
  assert.deepEqual(requests[1].data, { conversationId: "t", studentId, question: "什么是多态？" });
  await api.conversations(1);
  assert.equal(requests.at(-1).url.pathname, "/api/v1/teaching/conversations");
  assert.deepEqual(Object.fromEntries(requests.at(-1).url.searchParams), { studentId, page: "1", pageSize: "20" });
  await api.messages("会话 #1", 2);
  assert.equal(requests.at(-1).url.pathname, "/api/v1/teaching/conversations/" + encodeURIComponent("会话 #1"));
  assert.deepEqual(Object.fromEntries(requests.at(-1).url.searchParams), { studentId, page: "2", pageSize: "20" });
  await api.removeConversation("会话 #1");
  assert.equal(requests.at(-1).method, "DELETE");
  assert.equal(requests.at(-1).url.searchParams.get("studentId"), studentId);
  await api.analytics();
  assert.equal(requests.at(-1).url.pathname, "/api/v1/analytics/student/" + encodeURIComponent(studentId));
});

test("公开课程快照使用码帮主真实分类，不保留演示岗位名", () => {
  const fakeJobs = ["算法工程师", "Web 前端工程师", "Java 开发工程师", "数据库工程师", "Python 后端工程师"];
  const classified = salesCourses.filter(course => course.direction && course.job);
  assert.ok(classified.length > 0);
  assert.ok(classified.every(course => !fakeJobs.includes(course.job)));
  assert.ok(classified.every(course => /^\d+$/.test(course.id)));
});

test("咨询和助教的服务故障可转为对话回复，不覆盖其他业务提示", async (t) => {
  const failed = t.mock.method(globalThis, "fetch", async () => Response.json(
    { code: 50000, message: "服务器内部错误", traceId: "private" }, { status: 500 },
  ));
  const expected = error => error instanceof AssistantUnavailableError && error.message === "小聪正在维修中，请稍后重试";
  await assert.rejects(api.consult("c", "visitor", { message: "测试" }), expected);
  await assert.rejects(api.ask("c", "测试"), expected);
  await assert.rejects(api.generatePractice(courseId, []), /服务暂时不可用/);
  failed.mock.mockImplementation(() => new Response("Bad gateway", { status: 502 }));
  await assert.rejects(api.ask("c", "测试"), expected);
  failed.mock.mockImplementation(() => new Response(null, { status: 408 }));
  await assert.rejects(api.consult("c", "visitor", { message: "测试" }), expected);
  failed.mock.mockImplementation(() => Response.json({ code: 50001, message: "模型故障" }));
  await assert.rejects(api.ask("c", "测试"), expected);
  failed.mock.mockImplementation(() => Response.json({ code: 0, data: { answer: "" } }));
  await assert.rejects(api.ask("c", "测试"), expected);
  failed.mock.mockImplementation(() => Response.json({ code: 42900, message: "今日出题已达上限" }, { status: 429 }));
  await assert.rejects(api.generatePractice(courseId, []), /今日出题已达上限/);
});

test("断网或超时时两位助手使用相同的维修对话", async (t) => {
  const network = t.mock.method(globalThis, "fetch");
  for (const error of [new TypeError("Failed to fetch"), new DOMException("Timeout", "TimeoutError")]) {
    network.mock.mockImplementation(async () => { throw error; });
    const expected = error => error instanceof AssistantUnavailableError && error.message === "小聪正在维修中，请稍后重试";
    await assert.rejects(api.ask("c", "问题"), expected);
    await assert.rejects(api.consult("c", "visitor", { message: "问题" }), expected);
  }
});

test("模型鉴权、限流、业务异常和无效回复都使用可重试的维修提示", async t => {
  const fetchStub = t.mock.method(globalThis, "fetch");
  const client = createClient({ ...defaultSettings, accessToken: "member", onUnauthorized: () => assert.fail("不应退出登录") });
  for (const [status, payload] of [
    [401, { error: { message: "Incorrect API key" } }],
    [403, { code: 40300, message: "Forbidden" }],
    [404, null], [409, { code: 40900 }], [422, { detail: "validation" }],
    [429, { code: 42900, message: "rate_limit_exceeded" }],
    [200, { code: 401, message: "invalid_api_key" }],
    [200, { code: 40000, message: "API Key 无效" }],
    [200, { code: 0, data: { answer: "Error code: 401 - Unauthorized" } }],
    [200, { code: 0, data: { answer: "内容", table: { rows: "invalid" } } }],
  ]) {
    fetchStub.mock.mockImplementation(() => Response.json(
      { ...payload, traceId: "internal-id" }, { status },
    ));
    const expected = { message: "小聪正在维修中，请稍后重试", traceId: "internal-id" };
    await assert.rejects(client.consult("c", "visitor", { message: "问题" }), expected);
    await assert.rejects(client.ask("c", "问题"), expected);
  }
  fetchStub.mock.mockImplementation(() => Response.json({ code: 0, data: { answer: "HTTP 401 表示需要身份验证。" } }));
  assert.equal((await client.ask("c", "HTTP 401 是什么意思？")).answer, "HTTP 401 表示需要身份验证。");
});

test("只有学员登录失效需要重新登录，公开咨询的 40100 不影响登录状态", async t => {
  t.mock.method(globalThis, "fetch", () => Response.json({ code: 40100, message: "内部错误" }, { status: 401 }));
  let expired = 0;
  const client = createClient({ ...defaultSettings, accessToken: "member", onUnauthorized: () => expired++ });
  await assert.rejects(client.consult("c", "visitor", { message: "问题" }), AssistantUnavailableError);
  assert.equal(expired, 0);
  await assert.rejects(client.ask("c", "问题"), { unauthorized: true });
  assert.equal(expired, 1);
});

test("非对话页面只显示可识别的业务提示，隐藏异常、配置和请求编号", async t => {
  const fetchStub = t.mock.method(globalThis, "fetch");
  for (const call of [() => api.login("a", "b"), () => api.analytics(), () => api.messages("c", 1),
    () => api.removeConversation("c"), () => api.generatePractice(courseId, [])]) {
    for (const code of [40000, 42900, 50001, 77777]) {
      fetchStub.mock.mockImplementation(() => Response.json(
        { code, message: "SQL 错误 1146 请求编号 private", traceId: "private" },
      ));
      await assert.rejects(call(), e => e.traceId === "private" && !/SQL|1146|请求编号|private/.test(e.message));
    }
    fetchStub.mock.mockImplementation(() => new Response("<html>Bad Gateway</html>", { status: 502 }));
    await assert.rejects(call(), e => !/HTTP|后端|Gateway/.test(e.message));
    fetchStub.mock.mockImplementation(async () => { throw new TypeError("Failed to fetch"); });
    await assert.rejects(call(), /网络连接失败，请稍后重试/);
  }
});

function eventStream(frames) {
  const bytes = new TextEncoder().encode(frames);
  return new Response(new ReadableStream({
    start(controller) {
      // 刻意把中文、多行 JSON 和 CRLF 的边界拆开。
      for (let i = 0; i < bytes.length; i += 2) controller.enqueue(bytes.slice(i, i + 2));
      controller.close();
    },
  }), { headers: { "Content-Type": "text/event-stream; charset=utf-8", "X-Trace-Id": "header" } });
}

test("售前默认请求 SSE，按段预览中文，最终回执和 JSON 模式结果一致", async t => {
  const request = { clientMessageId: "msg-5", message: "5" };
  const reply = { conversationId: "window", answer: "您好", courses: [{ courseId, title: "大模型" }] };
  const requests = [];
  t.mock.method(globalThis, "fetch", async (_, { headers, body }) => {
    requests.push([headers.Accept, JSON.parse(body)]);
    if (headers.Accept === "application/json") return Response.json({ code: 0, data: reply });
    return eventStream([
      ": 心跳", 'event: meta\ndata: {"traceId":"metadata"}',
      'event: delta\ndata: {"text":"您"}', 'event: delta\ndata: {"text":"好"}',
      'event: done\ndata: {"ok":true,\ndata: "data":' + JSON.stringify(reply) + '}', "",
    ].join("\n\n").replaceAll("\n", "\r\n"));
  });
  const partial = [];
  const streamed = await api.consult("window", "guest", request, { onText: answer => partial.push(answer) });
  const direct = await createClient(resolveSettings(null, new URL("https://app.test/?salesTransport=json")))
    .consult("window", "guest", request, { onText: () => assert.fail("JSON 无增量消息") });
  assert.deepEqual(partial, ["您", "您好"]);
  assert.deepEqual(streamed, reply);
  assert.deepEqual(streamed, direct);
  assert.deepEqual(requests.map(([accept]) => accept), ["text/event-stream", "application/json"]);
  assert.deepEqual(requests[0][1], requests[1][1]);
  assert.equal(requests[0][1].clientMessageId, "msg-5");
});

test("售前 SSE 断流、错误事件及非法回执统一允许重试，仅保留可用的追踪编号", async t => {
  const stub = t.mock.method(globalThis, "fetch");
  for (const [frames, traceId] of [
    ['event: meta\ndata: {"traceId":"meta"}\n\nevent: delta\ndata: {"text":"未完成"}\n\n', "meta"],
    ['event: error\ndata: {"code":50000,"message":"内部原因","traceId":"error"}\n\n', "error"],
    ['event: done\ndata: {"ok":false,"data":{"answer":"不可用"}}\n\n', "header"],
    ["event: delta\ndata: {not-a-json}\n\n", "header"],
    ['event: done\ndata: {"ok":true,"data":{"answer":"Error code: 401 - Unauthorized"}}\n\n', "header"],
  ]) {
    stub.mock.mockImplementation(() => eventStream(frames));
    await assert.rejects(api.consult("window", "guest", { message: "报名" }),
      { message: "小聪正在维修中，请稍后重试", traceId });
    await assert.rejects(api.ask("window", "什么是多态？"),
      { message: "小聪正在维修中，请稍后重试", traceId });
  }
});

test("助教携带登录身份请求 SSE，支持跨字节的中文和最终课件出处", async t => {
  const reply = { conversationId: "session", answer: "同一接口\n不同实现", sources: [{ chapterId: "chapter" }] };
  const stub = t.mock.method(globalThis, "fetch", () => eventStream([
    'event: meta\ndata: {"traceId":"trace"}',
    'event: delta\ndata: {"text":"同一接口"}',
    'event: delta\ndata: {"text":"\\n不同实现"}',
    "event: done\ndata: " + JSON.stringify({ ok: true, data: reply }), "",
  ].join("\r\n\r\n")));
  const client = createClient({ baseUrl: "https://app.test", studentId, accessToken: "session-token" });
  const partial = [];
  const result = await client.ask("session", "什么是多态？", { onText: text => partial.push(text) });
  const [url, { headers, body }] = stub.mock.calls[0].arguments;
  assert.equal(url, "https://app.test/api/v1/teaching/ask");
  assert.equal(headers.Authorization, "Bearer session-token");
  assert.equal(headers.Accept, "text/event-stream");
  assert.deepEqual(JSON.parse(body), { conversationId: "session", studentId, question: "什么是多态？" });
  assert.deepEqual(partial, ["同一接口", reply.answer]);
  assert.deepEqual(result, reply);
});
