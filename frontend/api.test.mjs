import test from "node:test";
import assert from "node:assert/strict";
import { AssistantUnavailableError, createClient } from "./api.js";
import { defaultSettings, resolveSettings } from "./config.js";
import { salesCourses } from "./sales-courses.js";

const studentId = "学员 + 1";
const courseId = "1947866074820304898";
const api = createClient({ ...defaultSettings, baseUrl: "https://app.test", studentId });

test("5173 预览忽略缓存的旧接口地址，保留学员并请求同主机 8000 端口", async (t) => {
  const saved = { mode: "live", baseUrl: "http://127.0.0.1:8080", studentId };
  const requests = capture(t);
  const settings = resolveSettings(saved, new URL("http://127.0.0.1:5173"));
  await createClient(settings).analytics();
  assert.equal(requests[0].url.href, "http://127.0.0.1:8000/api/v1/analytics/student/" + encodeURIComponent(studentId));
  assert.equal(resolveSettings(saved, new URL("http://192.168.1.10:5173")).baseUrl, "http://192.168.1.10:8000");
});

test("部署站点保留同源代理和自定义接口设置", () => {
  const site = new URL("https://learn.test");
  assert.equal(resolveSettings(null, site).baseUrl, site.origin);
  assert.equal(resolveSettings({ mode: "live", baseUrl: "https://api.test/" }, site).baseUrl, "https://api.test");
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

test("无已购课程时不补演示数据，后端错误保留请求编号", async (t) => {
  const requests = capture(t, { courses: [] });
  assert.deepEqual(await api.purchasedCourses(), { courses: [] });
  assert.equal(requests.length, 1);
  fetch.mock.mockImplementation(() => Response.json(
    { code: 50200, message: "课程接口未配置", traceId: "test-trace" }, { status: 502 },
  ));
  await assert.rejects(api.purchasedCourses(), /课程接口未配置.*test-trace/);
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
