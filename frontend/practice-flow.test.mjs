import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { createPracticeView } from "./practice.js";

// 只模拟练习工作区的固定节点，页面内容和事件处理都由实际视图生成。
function workspace(t, mount) {
  const events = {};
  const content = { classList: { toggle() {} }, querySelector: () => null };
  const tabs = [];
  const root = {
    isConnected: true,
    addEventListener(name, handler) { events[name] = handler; },
    querySelectorAll(selector) { return selector === ".workspace-tabs button" ? tabs : []; },
    querySelector(selector) {
      if (selector === ".practice-content") return content;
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
        tabs.push({ dataset: { action }, textContent, setAttribute(key, value) { this[key] = value; } });
      }
    },
  };
  const state = {
    content, tabs,
    open() { mount(container); return settle(); },
    click(action, props) {
      events.click({ target: { closest: () => ({ dataset: { action, ...props } }) } });
      return settle();
    },
    select() { events.change({ target: { name: "videoId", checked: true, value: "v1" } }); },
    answer() { events.input({ target: { hasAttribute: () => true, dataset: { question: "0" }, value: "我的解法" } }); },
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

for (const mode of ["practice", "chapter_exam"]) {
  test(mode + " 交卷后保留开始练习，回顾归作答历史，再练和重新进入都回到选择页", async t => {
    globalThis.ResizeObserver = class { observe() {} disconnect() {} };
    t.after(() => { delete globalThis.ResizeObserver; });
    const question = { id: "q1", type: "essay", stem: "题干", points: 100 };
    const item = { questionId: "q1", score: 85, feedback: "解析内容" };
    let generated = 0;
    const api = {
      purchasedCourses: async () => ({ courses: [{ courseId: "c1", title: "测试课程" }] }),
      availableVideos: async () => ({ videos: [{ videoId: "v1", chapterId: "ch1", durationSeconds: 3000 }] }),
      unfinished: async () => ({ sessions: [] }),
      resume: async practiceId => ({ practiceId, sessionType: mode, questions: [question] }),
      [mode === "practice" ? "generatePractice" : "generateExam"]: async () =>
        ({ practiceId: "p" + ++generated, questions: [question] }),
      grade: async () => ({ totalScore: 85, results: [item] }),
      history: async kind => ({ sessions: kind === mode ? [{ practiceId: "p1" }] : [] }),
      review: async () => ({ items: [{ ...question, ...item, answer: "上次作答" }] }),
    };
    const ui = workspace(t, createPracticeView(api, mode, "tester"));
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
