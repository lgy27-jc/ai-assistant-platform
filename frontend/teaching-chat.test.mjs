import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { createChatView } from "./chat.js";
import { createClient } from "./api.js";

function teachingView(warmup, overrides) {
  return chatView("teaching", { warmup, ...overrides });
}

function chatView(kind, overrides, dialogs) {
  const questions = [];
  const mount = createChatView(kind, {
    conversations: async () => ({ items: [], total: 0 }),
    async ask(id, text) {
      questions.push(text);
      return { conversationId: id, answer: "回答" };
    },
    ...overrides,
  }, "visitor", dialogs);
  function open() {
    const updates = [];
    const status = {};
    const input = new EventTarget();
    input.focus = () => {};
    const form = new EventTarget();
    const button = {};
    form.querySelector = selector => selector === "textarea" ? input : button;
    const confirmation = { form: new EventTarget(), ".remove-title": {}, '[role="status"]': {} };
    const dialog = Object.assign(new EventTarget(), {
      isConnected: true, dataset: {}, open: false,
      showModal() { this.open = true; }, close() { this.open = false; },
      querySelector: selector => confirmation[selector], querySelectorAll: () => [],
    });
    const nodes = {
      textarea: input, ".chat-form": form, ".chat-thinking": status,
      ".remove-dialog": dialog,
      ".chat-log": { querySelector: () => null }, ".chat-error": {}, ".history-body": {},
      ".message-region": { set innerHTML(html) { updates.push(html); } },
      '[data-action="new"]': {},
    };
    const root = Object.assign(new EventTarget(), {
      isConnected: true, querySelector: selector => nodes[selector] ?? null,
      setAttribute(name, value) { this[name] = value; },
      classList: { contains: () => false },
    });
    const container = { firstElementChild: root };
    const { endConversation } = mount(container);
    return {
      container, root, input, status, button, updates, endConversation,
      dialog, confirmation,
      click(action, id) {
        root.closest = () => ({ dataset: { action, id, index: id } });
        root.dispatchEvent(new Event("click"));
      },
      type(text) {
        input.value = text;
        input.dispatchEvent(new Event("input"));
      },
      submit() { form.dispatchEvent(new Event("submit")); },
    };
  }
  return { open, questions };
}

function assertThinking(html) {
  assert.match(html, /xc-inline/);
  assert.match(html, /xc-pending/);
  assert.match(html, /role="status"/);
  assert.match(html, /aria-label="小聪正在思考"/);
  assert.match(html, /href="#xc-helmet"/);
  assert.match(html.replace(/<[^>]*>/g, "").trim(), /小聪正在思考······$/);
}

function assertLoading(html) {
  assert.doesNotMatch(html, /xc-pending/);
  assert.match(html, /aria-label="正在努力加载中"/);
  assert.match(html.replace(/<[^>]*>/g, "").trim(), /正在努力加载中······$/);
}

test("咨询窗口用小聪的头像和名字，收到答复后撤下思考提示", async () => {
  const reply = Promise.withResolvers();
  const page = chatView("sales", { consult: () => reply.promise }).open();
  assert.match(page.updates[0], /你好！我是小聪～您想学点什么呢？/);
  assert.match(page.container.innerHTML, /id="consultation-heading">\s*<svg[^>]*class="xc-avatar".*<\/svg>小聪\s*<\/h2>/);
  page.type("我想学编程");
  page.submit();
  assert.equal(page.root["aria-busy"], "true");
  assertThinking(page.updates.at(-1));
  reply.resolve({ answer: "课程推荐" });
  await settle();
  assert.equal(page.root["aria-busy"], "false");
  assert.match(page.updates.at(-1), /class="message-author">.*href="#xc-helmet".*<\/svg>小聪<\/span>/);
  assert.match(page.updates.at(-1), /课程推荐/);
  assert.doesNotMatch(page.updates.at(-1), /chat-thinking|xc-loader/);
});

for (const salesTransport of ["json", "sse"]) {
  test(`售前 ${salesTransport} 保留答复、可选表格及联系入口，不渲染内部来源`, async t => {
    const data = {
      answer: "请选择方向",
      table: { tableId: "directions", kind: "direction", rows: [{ number: 1, name: "人工智能", itemId: "ai" }] },
      faqSources: ["报名 FAQ · 课程咨询 (v123)"],
      sources: [{ chapterTitle: "内部资料" }],
      handoffAvailable: true, canLeaveContact: true,
    };
    t.mock.method(globalThis, "fetch", (_, { headers }) => {
      if (headers.Accept === "application/json") return Response.json({ code: 0, data });
      const events = 'event: delta\ndata: {"text":"正在介绍方向"}\n\n' +
        "event: done\ndata: " + JSON.stringify({ ok: true, data }) + "\n\n";
      return new Response(events, { headers: { "Content-Type": "text/event-stream" } });
    });
    const page = chatView("sales", createClient({ baseUrl: "https://app.test", salesTransport })).open();
    page.type("有哪些课程？");
    page.submit();
    await settle();
    if (salesTransport === "sse") assert.match(page.status.innerHTML, /正在介绍方向/);
    const html = page.updates.at(-1);
    assert.match(html, /请选择方向.*data-action="select-option" data-index="0"\s*>.*>1<.*人工智能.*联系顾问.*填写联系方式/s);
    assert.doesNotMatch(html, /参考资料|课件出处|FAQ|v123|内部资料|正在介绍方向/);
  });
}

for (const kind of ["teaching", "sales"]) {
  test(kind + " 在 done 前预览增量，断流后撤掉半截回答并可重发", async t => {
    let sender;
    t.mock.method(globalThis, "fetch", () => new Response(new ReadableStream({
      start(controller) { sender = controller; },
    }), { headers: { "Content-Type": "text/event-stream" } }));
    const client = createClient({ baseUrl: "https://app.test" });
    const page = chatView(kind, {
      ask: client.ask, consult: client.consult, warmup: async () => ({ status: "done" }),
    }).open();
    page.type("什么是多态？");
    page.submit();
    await settle();
    for (const text of ["同一接口", "<不同实现>"]) {
      sender.enqueue(new TextEncoder().encode("event: delta\ndata: " + JSON.stringify({ text }) + "\n\n"));
      await settle();
      assert.match(page.status.innerHTML, /同一接口/);
      assert.doesNotMatch(page.status.innerHTML, /课件出处|填写联系方式|xc-loader/);
      assert.equal(page.input.readOnly, true);
    }
    assert.match(page.status.innerHTML, /同一接口&lt;不同实现&gt;/);
    sender.close();
    await settle();
    assert.doesNotMatch(page.updates.at(-1), /同一接口|chat-thinking/);
    assert.match(page.updates.at(-1), /什么是多态？.*重新发送/s);
    assert.equal(page.input.readOnly, false);
  });
}

test("助教即时答疑和历史会话均保留课件出处", async () => {
  const page = teachingView(async () => ({ status: "done" }), {
    ask: async () => ({ answer: "答复", sources: [{ headingPath: "类与对象 > 继承" }] }),
    messages: async () => ({
      items: [{ role: "assistant", message: "历史答复", sources: [{ chapterTitle: "多态章节" }] }],
      total: 1,
    }),
  }).open();
  page.type("继承是什么？");
  page.submit();
  await settle();
  assert.match(page.updates.at(-1), /答复.*课件出处.*类与对象 &gt; 继承/s);
  page.click("conversation", "previous");
  await settle();
  assert.match(page.updates.at(-1), /历史答复.*课件出处.*多态章节/s);
});

test("查到空分类后只恢复原表，仍可点选兄弟分类；出现新表后旧表停用", async () => {
  const requests = [];
  const table = { tableId: "jobs", kind: "job", rows: [
    { name: "大模型公共知识", number: 1, itemId: "empty" },
    { name: "大模型算法开发岗", number: 2, itemId: "algorithm" },
  ] };
  const responses = [
    { answer: "选择分类", table },
    { answer: "暂无课程", continueTableId: table.tableId, canLeaveContact: true },
    { answer: "已有课程", table: { tableId: "courses", kind: "course", rows: [{ name: "算法", number: 1, itemId: "c" }] } },
  ];
  const page = chatView("sales", {
    async consult(id, visitor, turn) {
      requests.push(turn);
      return responses.shift();
    },
  }).open();
  page.type("人工智能");
  page.submit();
  await settle();
  page.click("select-option", "0");
  await settle();
  const empty = page.updates.at(-1);
  assert.match(empty, /暂无课程.*返回选项.*填写联系方式/s);
  assert.doesNotMatch(empty, /disabled/);
  page.click("select-option", "1");
  await settle();
  assert.deepEqual(requests.slice(1).map(turn => turn.selection), [
    { tableId: "jobs", itemId: "empty" }, { tableId: "jobs", itemId: "algorithm" },
  ]);
  assert.equal(page.updates.at(-1).match(/disabled/g).length, 2);
  assert.doesNotMatch(page.updates.at(-1), /返回选项|填写联系方式/);
});

for (const closeBy of ["关闭按钮", "点击窗口外侧"]) {
  test(`${closeBy}结束会话后新会话不会收到旧会话的片段、错误和最终回复`, async () => {
    const responses = [Promise.withResolvers(), Promise.withResolvers()];
    const requests = [];
    const page = chatView("sales", {
      consult(id, user, turn, hooks) {
        requests.push({ id, hooks });
        return responses[requests.length - 1].promise;
      },
    }).open();
    page.type("旧问题");
    page.submit();
    requests[0].hooks.onText("旧预览");
    assert.match(page.status.innerHTML, /旧预览/);
    if (closeBy === "关闭按钮") page.click("end-consultation");
    else page.endConversation();
    assert.equal(requests[0].hooks.signal.aborted, true);
    assert.match(page.updates.at(-1), /chat-welcome/);
    page.type("新问题");
    page.submit();
    assert.notEqual(requests[0].id, requests[1].id);
    requests[1].hooks.onText("新预览");
    requests[0].hooks.onText("迟到的旧回复");
    responses[0].resolve({ answer: "旧答复" });
    await settle();
    assert.equal(page.input.readOnly, true);
    assert.match(page.status.innerHTML, /新预览/);
    responses[1].resolve({ answer: "新答复" });
    await settle();
    assert.match(page.updates.at(-1), /新问题.*新答复/s);
    assert.doesNotMatch(page.updates.at(-1), /旧问题|旧答复|维修中|新预览/);
  });
}

test("断流重发复用原 ID，已提交的故障查询用新 ID，请求人工保留草稿", async () => {
  const requests = [];
  const page = chatView("sales", {
    async consult(id, visitor, turn) {
      requests.push(turn);
      if (requests.length === 1) throw new Error();
      if (requests.length === 2) return { answer: "资料不可用", retryable: true };
      if (turn.message === "我要联系顾问") {
        return { answer: "顾问的联系电话是 12345678901。", handoffRecorded: true };
      }
      return { answer: "未查询到", handoffAvailable: true, canLeaveContact: true };
    },
  }).open();
  page.type("是否可自学？");
  page.submit();
  await settle();
  page.type("周六下午联系");
  page.click("retry-message");
  await settle();
  assert.match(page.updates.at(-1), /资料不可用.*重新发送/s);
  page.click("retry-message");
  await settle();
  assert.deepEqual(requests[0], requests[1]);
  assert.notEqual(requests[1].clientMessageId, requests[2].clientMessageId);
  assert.equal(page.updates.at(-1).match(/是否可自学/g).length, 1);
  page.click("request-human");
  await settle();
  assert.equal(requests.at(-1).message, "我要联系顾问");
  assert.match(page.updates.at(-1), /我要联系顾问.*顾问的联系电话是 12345678901。/s);
  assert.doesNotMatch(page.updates.at(-1), /填写联系方式|request-human|show-choices/);
  assert.equal(page.input.value, "周六下午联系");
  assert.equal(requests.length, 4);
});

test("售前气泡隐藏手机号和微信，留资提交仍使用原文并保留长课程编号", async () => {
  const message = "课程 2033791137406443522，＋８６ １３８-００００-８１２３，微信号为Demo_123";
  const sent = [];
  const page = chatView("sales", {
    async consult(id, user, turn) {
      sent.push(turn.message);
      return { answer: "好的。" };
    },
  }).open();
  page.type(message);
  page.submit();
  await settle();
  assert.deepEqual(sent, [message]);
  assert.match(page.updates.at(-1), /2033791137406443522.*138\*\*\*\*8123.*微信\[已隐藏\]/);
  assert.doesNotMatch(page.updates.at(-1), /Demo_123|００００/);
});

test("SSE 选项断流按原键重放，收到已提交的可重试回执后换键重新查课", async t => {
  const bodies = [];
  const table = { tableId: "direction-table", kind: "direction", rows: [{ number: 1, name: "人工智能", itemId: "ai" }] };
  t.mock.method(globalThis, "fetch", (_, { headers, body }) => {
    bodies.push(JSON.parse(body));
    assert.equal(headers.Accept, "text/event-stream");
    const data = [
      { answer: "请选择方向", table }, null,
      { answer: "课程信息稍后同步", retryable: true }, { answer: "已查询到课程" },
    ][bodies.length - 1];
    const events = 'event: delta\ndata: {"text":"临时内容"}\n\n' +
      (data ? "event: done\ndata: " + JSON.stringify({ ok: true, data }) + "\n\n" : "");
    return new Response(events, { headers: { "Content-Type": "text/event-stream" } });
  });
  const page = chatView("sales", createClient({ baseUrl: "https://app.test" })).open();
  page.type("想学编程");
  page.submit();
  await settle();
  page.click("select-option", "0");
  await settle();
  assert.match(page.updates.at(-1), /抱歉，小聪正在维修中。您的问题还在.*data-action="retry-message">重新发送/s);
  page.click("retry-message");
  await settle();
  assert.match(page.updates.at(-1), /课程信息稍后同步.*重新发送/s);
  page.click("retry-message");
  await settle();
  assert.deepEqual(bodies[1], bodies[2]);
  assert.notEqual(bodies[2].clientMessageId, bodies[3].clientMessageId);
  assert.deepEqual(bodies[3].selection, { tableId: table.tableId, itemId: "ai" });
  assert.equal(bodies[3].conversationId, bodies[1].conversationId);
  assert.equal(page.updates.at(-1).match(/已查询到课程/g).length, 1);
  assert.doesNotMatch(page.updates.at(-1), /临时内容|维修中|重新发送|课程信息稍后同步/);
});

test("就绪检查完成前可以输入，检查完成不重绘欢迎区，切回助教复用检查结果", async () => {
  const probe = Promise.withResolvers();
  let calls = 0;
  const view = teachingView(() => { calls++; return probe.promise; });
  const page = view.open();
  assert.equal(page.input.readOnly, false);
  assert.equal(page.button.disabled, false);
  assert.doesNotMatch(page.updates[0], /warmup-notice|模型正在加载/);
  page.type("我的问题");
  probe.resolve({ status: "done" });
  await settle();
  assert.equal(page.updates.length, 1);
  page.root.isConnected = false;
  const reopened = view.open();
  assert.equal(reopened.input.value, "我的问题");
  reopened.submit();
  await settle();
  assert.deepEqual(view.questions, ["我的问题"]);
  assert.equal(calls, 1);
});

test("首问预热时显示加载，就绪后原位切到思考，不重绘消息且只发送一次", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let calls = 0;
  let status = "running";
  const reply = Promise.withResolvers();
  const sent = [];
  const view = teachingView(async () => { calls++; return { status }; }, {
    ask(id, text) { sent.push(text); return reply.promise; },
  });
  const page = view.open();
  assert.match(page.container.innerHTML, /<h1>小聪助教<\/h1>/);
  await settle();
  t.mock.timers.tick(3000);
  await settle();
  assert.equal(calls, 1);
  assert.equal(page.updates.length, 1);
  page.type("第一问");
  page.submit();
  page.submit();
  await settle();
  t.mock.timers.tick(1000);
  await settle();
  const loading = page.updates.at(-1);
  assert.match(loading, /chat-thinking.*xc-inline/s);
  assertLoading(loading);
  assert.equal(page.status.innerHTML, undefined);
  assert.equal(page.updates.length, 2);
  assert.deepEqual(sent, []);
  status = "done";
  t.mock.timers.tick(1000);
  await settle();
  assert.equal(page.updates.length, 2);
  assertThinking(page.status.innerHTML);
  assert.deepEqual(sent, ["第一问"]);
  reply.resolve({ answer: "回答" });
  await settle();
  assert.match(page.updates.at(-1), /class="message-author">.*href="#xc-helmet".*<\/svg>小聪助教<\/span>/);
  assert.doesNotMatch(page.updates.at(-1), /chat-thinking|xc-loader/);
  const afterWarmup = calls;
  page.type("第二问");
  page.submit();
  assertThinking(page.updates.at(-1));
  await settle();
  assert.equal(calls, afterWarmup);
  assert.deepEqual(sent, ["第一问", "第二问"]);
});

test("状态接口异常时仍可正常提问", async () => {
  const view = teachingView(async () => { throw new Error("超时"); });
  const page = view.open();
  page.type("什么是多态？");
  page.submit();
  await settle();
  assert.deepEqual(view.questions, ["什么是多态？"]);
});

test("离开时未完成检查，返回后保留尚未发送的问题", async () => {
  const probe = Promise.withResolvers();
  const view = teachingView(() => probe.promise);
  const page = view.open();
  page.type("稍后再问");
  page.submit();
  page.root.isConnected = false;
  probe.resolve({ status: "done" });
  await settle();
  assert.deepEqual(view.questions, []);
  assert.equal(view.open().input.value, "稍后再问");
});

test("助教的推荐问题和异常重试，保留原问题与新草稿", async () => {
  const sent = [];
  const page = teachingView(async () => ({ status: "done" }), {
    async ask(id, text) {
      sent.push([id, text]);
      if (sent.length < 3) throw new Error("API Key invalid 请求编号 internal");
      return { answer: "答复成功" };
    },
  }).open();
  assert.match(page.updates[0], /data-prompt="怎么理解神经网络？"/);
  page.type("怎么理解神经网络？");
  page.submit();
  await settle();
  page.type("下一个问题");
  for (let retry = 0; retry < 2; retry++) {
    assert.match(page.updates.at(-1), /小聪正在维修中，请稍后重试.*重新发送/s);
    assert.equal(page.updates.at(-1).match(/怎么理解神经网络？/g).length, 1);
    assert.equal(page.root.querySelector(".chat-error").innerHTML, "");
    page.click("retry-message");
    await settle();
  }
  assert.deepEqual(sent, [sent[0], sent[0], sent[0]]);
  assert.equal(page.input.value, "下一个问题");
  assert.match(page.updates.at(-1), /答复成功/);
  assert.doesNotMatch(page.updates.at(-1), /维修中|重新发送|internal/);
});

test("可直接删除指定历史，取消或删除失败保留当前会话，删除当前会话后回到欢迎页", async () => {
  let items = ["a", "b"].map(id => ({ conversationId: id, lastMessage: "会话" + id }));
  const removed = [];
  const page = teachingView(async () => ({ status: "done" }), {
    conversations: async () => ({ items, total: items.length }),
    messages: async () => ({ items: [{ role: "user", message: "历史提问" }], total: 1 }),
    async removeConversation(id) {
      removed.push(id);
      if (removed.length === 1) throw new Error("SQL 1146");
      items = items.filter(row => row.conversationId !== id);
      return { conversationId: id, deleted: true };
    },
  }).open();
  await settle();
  const history = page.root.querySelector(".history-body");
  assert.equal(history.innerHTML.match(/data-action="remove"/g).length, 2);
  page.click("conversation", "a");
  await settle();
  page.type("草稿");
  page.click("remove", "b");
  assert.equal(page.confirmation[".remove-title"].textContent, "会话b");
  page.click("cancel-remove");
  assert.deepEqual(removed, []);
  page.click("remove", "b");
  const confirm = () => page.confirmation.form.dispatchEvent(new Event("submit"));
  confirm();
  confirm();
  await settle();
  assert.deepEqual(removed, ["b"]);
  assert.equal(page.dialog.open, true);
  assert.equal(page.confirmation['[role="status"]'].textContent, "暂时无法删除这段会话，请稍后重试。");
  confirm();
  await settle();
  assert.doesNotMatch(history.innerHTML, /会话b/);
  assert.equal(page.input.value, "草稿");
  assert.match(page.updates.at(-1), /历史提问/);
  page.click("remove", "a");
  confirm();
  await settle();
  assert.deepEqual(removed, ["b", "b", "a"]);
  assert.equal(page.dialog.open, false);
  assert.match(page.updates.at(-1), /chat-welcome/);
  assert.match(history.innerHTML, /发起提问后/);
});

test("历史数据异常时保留草稿和推荐问题，隐藏接口诊断信息", async () => {
  const page = teachingView(async () => ({ status: "done" }), {
    conversations: async () => ({ items: "SQL 1146" }),
    messages: async () => ({ items: null, traceId: "private" }),
  }).open();
  const history = page.root.querySelector(".history-body");
  assertLoading(history.innerHTML);
  assert.match(history.innerHTML, /xc-inline/);
  await settle();
  assert.match(history.innerHTML, /暂时无法加载会话历史/);
  page.type("我的草稿");
  page.click("conversation", "a");
  assertLoading(page.updates.at(-1));
  await settle();
  assert.equal(page.input.value, "我的草稿");
  assert.match(page.updates.at(-1), /chat-welcome/);
  assert.match(page.root.querySelector(".chat-error").innerHTML, /暂时无法读取这段会话/);
});

test("课程详情不发送意向，选课按原表 ID 回复，表单与会话草稿隔离并支持断流重发", async t => {
  const table = { tableId: "course-table", kind: "course", rows: [
    { name: "同名课", number: 1, itemId: "a" }, { name: "同名课", number: 2, itemId: "b" },
  ] };
  const courses = [{ courseId: "b", title: "同名课", description: "完整简介乙" }, { courseId: "a", title: "同名课" }];
  const requests = [];
  t.mock.method(globalThis, "fetch", (_, { body }) => {
    requests.push(JSON.parse(body));
    if (requests.length === 3) throw new Error("offline");
    const data = requests.length === 1 ? { answer: "选课", table, courses }
      : requests.length === 2 ? { answer: "已选", canLeaveContact: true }
        : { answer: "已登记", leadCaptured: true };
    return Response.json({ code: 0, data });
  });
  let detail;
  let submit;
  const page = chatView("sales", createClient({ baseUrl: "https://app.test" }), {
    showCourse(root, course, choose) { detail = { course, choose }; },
    showLead(root, onSubmit) { submit = onSubmit; },
  }).open();
  page.type("有哪些课程");
  page.submit();
  await settle();
  page.type("我的后续问题");
  page.click("course-detail", "1");
  assert.deepEqual(detail.course, courses[0]);
  assert.equal(requests.length, 1);
  detail.choose();
  await settle();
  assert.deepEqual(requests[1].selection, { tableId: table.tableId, itemId: "b" });
  assert.equal(requests[1].message, "我对《同名课》感兴趣");
  assert.match(page.updates.at(-1), /填写联系方式/);
  page.click("open-lead");
  assert.equal(requests.length, 2);
  const leadForm = { name: "刘女士", phone: "13800008123", wechat: "hello_666", remark: "周六联系" };
  submit(leadForm);
  await settle();
  assert.deepEqual(requests[2].leadForm, leadForm);
  assert.equal(requests[2].message, "提交联系方式");
  assert.equal(requests[2].selection, undefined);
  assert.doesNotMatch(page.updates.at(-1), /我刚刚提交了联系方式！/);
  page.click("retry-message");
  await settle();
  assert.deepEqual(requests[2], requests[3]);
  assert.equal(page.updates.at(-1).match(/我刚刚提交了联系方式！/g).length, 1);
  assert.match(page.updates.at(-1), /联系方式已登记/);
  assert.doesNotMatch(page.updates.at(-1), /刘女士|13800008123|hello_666|周六联系|填写联系方式/);
  assert.equal(page.input.value, "我的后续问题");
});
