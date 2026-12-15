import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { createChatView } from "./chat.js";

function teachingView(warmup, overrides) {
  return chatView("teaching", { warmup, ...overrides });
}

function chatView(kind, overrides) {
  const questions = [];
  const mount = createChatView(kind, {
    conversations: async () => ({ items: [], total: 0 }),
    async ask(id, text) {
      questions.push(text);
      return { conversationId: id, answer: "回答" };
    },
    ...overrides,
  });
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
    mount(container);
    return {
      container, root, input, status, button, updates,
      dialog, confirmation,
      click(action, id) {
        root.closest = () => ({ dataset: { action, id } });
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
