import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { PracticeQuotaError } from "./api.js";
import { createPracticeView } from "./practice.js";

// 只模拟练习工作区的固定节点，页面内容和事件处理都由实际视图生成。
function workspace(t, mount) {
  const events = {};
  const content = { classList: { toggle() {} }, querySelector: () => null };
  const dialog = () => ({
    open: false, addEventListener() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
  });
  const quota = dialog();
  const confirmation = dialog();
  const tabs = [];
  const root = {
    isConnected: true,
    addEventListener(name, handler) { events[name] = handler; },
    querySelectorAll(selector) { return selector === ".workspace-tabs button" ? tabs : []; },
    querySelector(selector) {
      if (selector === ".practice-content") return content;
      if (selector === ".quota-dialog") return quota;
      if (selector === ".submit-dialog") return confirmation;
      if (selector === '.workspace-tabs [data-action="history"]') return tabs[1];
      if (selector === ".unfinished") return { replaceChildren() {} };
      if (selector === ".choice-list") return { scrollTop: 0 };
      if (selector === '[data-action="practice"]') return tabs[0];
      if (selector === '[data-action="back-to-courses"]') return { focus() {} };
      if (selector.startsWith(".question-numbers")) return { dataset: {}, setAttribute() {} };
      return null;
    },
  };
  const container = {
    firstElementChild: root,
    set innerHTML(html) {
      tabs.length = 0;
      for (const [, action, textContent] of html.matchAll(/data-action="(practice|history)">([^<]+)/g)) {
        tabs.push({
          dataset: { action }, textContent, focused: false,
          focus() { this.focused = true; },
          setAttribute(key, value) { this[key] = value; },
        });
      }
    },
  };
  const state = {
    content, tabs, quota, confirmation,
    open() { mount(container); return settle(); },
    click(action, { detail = 1, ...props } = {}) {
      events.click({ detail, target: { closest: () => ({ dataset: { action, ...props } }) } });
      return settle();
    },
    select() { events.change({ target: { name: "videoId", checked: true, value: "v1" } }); },
    answer(question = "0", value = "我的解法") {
      events.input({ target: { hasAttribute: () => true, dataset: { question }, value } });
    },
    submit(form) {
      events.submit({ preventDefault() {}, target: { matches: selector => selector === form } });
      return settle();
    },
  };
  globalThis.document = { body: { classList: { toggle(name, active) {
    if (name === "exam-focused") state.focused = active;
  } } } };
  t.after(() => { delete globalThis.document; });
  return state;
}

function practiceView(t, mode, api) {
  globalThis.ResizeObserver = class { observe() {} disconnect() {} };
  t.after(() => { delete globalThis.ResizeObserver; });
  return workspace(t, createPracticeView({
    purchasedCourses: async () => ({ courses: [{ courseId: "c1", title: "测试课程" }] }),
    availableVideos: async () => ({ videos: [{ videoId: "v1", chapterId: "ch1", durationSeconds: 3000 }] }),
    unfinished: async () => ({ sessions: [] }),
    ...api,
  }, mode, "tester"));
}

for (const mode of ["practice", "chapter_exam"]) {
  test(mode + " 整页加载课程和视频时居中，回顾加载时保留历史列表并原位提示", async t => {
    const ui = practiceView(t, mode, {
      history: async () => ({ sessions: [{ practiceId: "p1" }] }),
      review: async () => { throw new Error("offline"); },
    });
    const checkLoading = async pending => {
      const html = ui.content.innerHTML;
      assert.match(html, /aria-label="正在努力加载中"/);
      assert.doesNotMatch(html, /xc-inline|xc-pending/);
      await pending;
      assert.doesNotMatch(ui.content.innerHTML, /xc-loader/);
    };
    await checkLoading(ui.open());
    await checkLoading(ui.click("choose-course", { index: "0" }));
    await checkLoading(ui.click("history"));
    const review = ui.click("review", { id: "p1" });
    assert.match(ui.content.innerHTML, /xc-loader xc-inline.*history-list/s);
    await review;
    assert.doesNotMatch(ui.content.innerHTML, /xc-loader/);
    assert.match(ui.content.innerHTML, /暂时无法读取批改详情/);
  });

  test(mode + " 次数用尽时弹窗提示，保留选择，可查看同类型作答历史", async t => {
    const chapter = mode === "chapter_exam";
    const history = t.mock.fn(async () => ({ sessions: [] }));
    const generate = t.mock.fn(async () => {
      throw new PracticeQuotaError(chapter ? "今日章节考试次数已用完（1/1），明天再来吧" : "今日练习次数已用完（2/2），明天再来吧");
    });
    const ui = practiceView(t, mode, { [chapter ? "generateExam" : "generatePractice"]: generate, history });
    await ui.open();
    await ui.click("choose-course", { index: "0" });
    if (!chapter) ui.select();
    await ui.submit(".practice-options");
    assert.equal(ui.quota.open, true);
    assert.match(ui.quota.innerHTML, chapter ? /今日章节练习次数已用完.*1 \/ 1/s : /今日自主练习次数已用完.*2 \/ 2/s);
    assert.match(ui.quota.innerHTML, /明天.*00:00.*恢复.*我知道了.*查看作答历史/s);
    assert.doesNotMatch(ui.content.innerHTML, /notice error/);
    await ui.click("dismiss-quota");
    assert.equal(ui.quota.open, false);
    if (!chapter) assert.match(ui.content.innerHTML, /value="v1" checked/);
    generate.mock.mockImplementation(async () => { throw new PracticeQuotaError("今日出题次数已达上限"); });
    await ui.submit(".practice-options");
    assert.equal(ui.quota.open, true);
    assert.doesNotMatch(ui.quota.innerHTML, /已用 /);
    await ui.click("quota-history");
    assert.equal(ui.quota.open, false);
    assert.equal(ui.tabs[1]["aria-pressed"], "true");
    assert.equal(ui.tabs[1].focused, false, "鼠标或触屏打开历史时不强制聚焦标签");
    assert.deepEqual(history.mock.calls.map(call => call.arguments), [[mode]]);
    assert.equal(generate.mock.callCount(), 2);
    assert.match(ui.content.innerHTML, /history-panel/);
    await ui.click("practice");
    await ui.submit(".practice-options");
    assert.equal(ui.quota.open, true);
    await ui.click("quota-history", { detail: 0 });
    assert.equal(ui.tabs[1].focused, true, "键盘打开历史时保留焦点提示");
    await ui.click("practice");
    generate.mock.mockImplementation(async () => { throw new Error("internal"); });
    await ui.submit(".practice-options");
    assert.equal(ui.quota.open, false);
    assert.match(ui.content.innerHTML, /暂时无法生成题目/);
    assert.doesNotMatch(ui.content.innerHTML, /internal/);
  });

  test(mode + " 提交前确认进度，取消保留答案，失败重试需要再次确认", async t => {
    const questions = ["q1", "q2"].map(id => ({ id, type: "essay", stem: id, points: 50 }));
    const grade = t.mock.fn(async () => { throw new Error("offline"); });
    const ui = practiceView(t, mode, {
      resume: async practiceId => ({ practiceId, sessionType: mode, questions }),
      grade,
    });
    await ui.open();
    await ui.click("resume", { id: "p1" });
    await ui.submit(".answer-form");
    assert.equal(ui.confirmation.open, false);
    assert.match(ui.content.innerHTML, /请至少完成一道题/);
    ui.answer();
    await ui.submit(".answer-form");
    assert.equal(ui.confirmation.open, true);
    assert.match(ui.confirmation.innerHTML, /确认提交答案吗？.*1 题未答.*继续作答.*确认提交/s);
    await ui.click("cancel-submit");
    assert.equal(ui.confirmation.open, false);
    assert.equal(grade.mock.callCount(), 0);
    ui.answer("1", "补答");
    await ui.submit(".answer-form");
    assert.match(ui.confirmation.innerHTML, /已完成全部 2 题/);
    assert.equal(grade.mock.callCount(), 0);
    await ui.click("confirm-submit");
    assert.equal(ui.confirmation.open, false);
    assert.equal(grade.mock.callCount(), 1);
    assert.deepEqual(grade.mock.calls[0].arguments, ["p1", [
      { questionId: "q1", answer: "我的解法" }, { questionId: "q2", answer: "补答" },
    ]]);
    assert.match(ui.content.innerHTML, /暂时无法提交答案/);
    await ui.submit(".answer-form");
    assert.equal(ui.confirmation.open, true);
    assert.equal(grade.mock.callCount(), 1);
    grade.mock.mockImplementation(async () => ({ results: [] }));
    await Promise.all([ui.click("confirm-submit"), ui.click("confirm-submit")]);
    assert.equal(grade.mock.callCount(), 2);
    assert.match(ui.content.innerHTML, /批改结果/);
  });

  test(mode + " 交卷后保留开始练习，回顾归作答历史，再练和重新进入都回到选择页", async t => {
    const question = { id: "q1", type: "essay", stem: "题干", points: 100 };
    const item = { questionId: "q1", score: 85, feedback: "解析内容" };
    let generated = 0;
    const ui = practiceView(t, mode, {
      resume: async practiceId => ({ practiceId, sessionType: mode, questions: [question] }),
      [mode === "practice" ? "generatePractice" : "generateExam"]: async () =>
        ({ practiceId: "p" + ++generated, questions: [question] }),
      grade: async () => ({ totalScore: 85, results: [item] }),
      history: async kind => ({ sessions: kind === mode ? [{ practiceId: "p1" }] : [] }),
      review: async () => ({ items: [{ ...question, ...item, answer: "上次作答" }] }),
    });
    const checkTabs = active => {
      assert.equal(ui.focused, false);
      assert.deepEqual(ui.tabs.map(tab => tab.textContent), ["开始练习", "作答历史"]);
      assert.equal(ui.tabs.find(tab => tab["aria-pressed"] === "true")?.dataset.action, active);
    };
    const checkStart = () => {
      checkTabs("practice");
      assert.match(ui.content.innerHTML, /生成题目/);
      assert.doesNotMatch(ui.content.innerHTML, /result-summary|answer-form|history-list/);
      if (mode === "practice") assert.match(ui.content.innerHTML, /value="v1" checked/);
    };
    async function finish() {
      await ui.submit(".practice-options");
      assert.match(ui.content.innerHTML, /answer-form/);
      ui.answer();
      await ui.submit(".answer-form");
      assert.equal(ui.confirmation.open, true);
      await ui.click("confirm-submit");
      assert.equal(ui.focused, true);
      assert.match(ui.content.innerHTML, /题干.*我的解法.*解析内容.*查看作答历史/s);
      assert.match(ui.content.innerHTML, /data-action="back">返回/);
      assert.doesNotMatch(ui.content.innerHTML, /查看学情|#center\/analytics/);
    }
    await ui.open();
    await ui.click("choose-course", { index: "0" });
    if (mode === "practice") ui.select();
    await finish();
    await ui.click("back");
    checkStart();
    assert.equal(generated, 1);
    await finish();
    await ui.click("history");
    checkTabs("history");
    assert.match(ui.content.innerHTML, /history-list/);
    await ui.click("resume", { id: "unfinished" });
    ui.answer();
    await ui.submit(".answer-form");
    await ui.click("confirm-submit");
    await ui.click("back");
    checkTabs("history");
    assert.match(ui.content.innerHTML, /history-list/);
    assert.equal(generated, 2);
    await ui.click("review", { id: "p1" });
    checkTabs("history");
    assert.match(ui.content.innerHTML, /返回作答历史.*上次作答/s);
    await ui.click("history");
    await ui.click("practice");
    checkStart();
    await finish();
    await ui.click("reset");
    checkStart();
    await finish();
    await ui.open();
    checkStart();
    assert.equal(generated, 4);
  });
}
