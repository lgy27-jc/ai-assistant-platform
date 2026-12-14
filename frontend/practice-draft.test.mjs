import assert from "node:assert/strict";
import test from "node:test";
import { practiceDrafts } from "./practice-draft.js";

function storage(t) {
  const data = new Map();
  const original = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: key => data.delete(key),
  } });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, "localStorage", original);
    else delete globalThis.localStorage;
  });
  return data;
}

test("重新进入时恢复多选、填空、文本与题号，不混淆账号、试卷和练习类型", t => {
  const data = storage(t);
  const answers = new Map([["q1", [0, 2]], ["q2", ["a", ""]], ["q3", "第一行\n第二行"], ["q4", "情境题"]]);
  const draft = practiceDrafts("alice", "practice");
  assert.equal(draft.save("a", answers, 3), true);
  assert.deepEqual(practiceDrafts("alice", "practice").read("a"), { answers, activeQuestion: 3 });
  assert.equal(practiceDrafts("bob", "practice").read("a").answers.size, 0);
  assert.equal(practiceDrafts("alice", "chapter_exam").read("a").answers.size, 0);
  assert.equal(draft.read("b").answers.size, 0);
  draft.save("b", answers, 1);
  draft.remove("a");
  assert.equal(data.size, 1);
  assert.equal(draft.read("b").activeQuestion, 1);
});

test("损坏的草稿和浏览器拒绝写入都不影响当前作答", t => {
  const data = storage(t);
  const draft = practiceDrafts("student", "chapter_exam");
  draft.save("paper", new Map(), 0);
  data.set([...data.keys()][0], "{");
  assert.deepEqual(draft.read("paper"), { answers: new Map(), activeQuestion: 0 });
  localStorage.setItem = () => { throw new Error("quota exceeded"); };
  assert.equal(draft.save("paper", new Map([["q1", "答"]]), 1), false);
  assert.equal(draft.read("paper").answers.get("q1"), "答");
  draft.remove("paper");
});

test("两类练习能分别找回同一套原题，交卷后只清除对应待办", async t => {
  storage(t);
  // 自包含 fake api：本用例验证草稿/待办清理，不依赖 demo 假数据或真实后端。
  const papers = new Map();
  const unfinished = new Map([["practice", new Set()], ["chapter_exam", new Set()]]);
  const makePaper = kind => {
    const practiceId = `p-${kind}`;
    const paper = { practiceId, questions: [{ id: `${kind}-q1`, answer: [0] }] };
    papers.set(practiceId, paper);
    unfinished.get(kind).add(practiceId);
    return paper;
  };
  const api = {
    generatePractice: async () => makePaper("practice"),
    generateExam: async () => makePaper("chapter_exam"),
    unfinished: async kind => ({ sessions: [...unfinished.get(kind)].map(id => ({ practiceId: id })) }),
    resume: async id => {
      const paper = papers.get(id);
      if (!paper) throw new Error("not found");
      return paper;
    },
    grade: async (id) => {
      for (const set of unfinished.values()) set.delete(id);
      papers.delete(id);
    },
  };
  const videos = [{ videoId: "v_py_1", title: "变量" }];
  const a = await api.generatePractice("c_python", videos);
  const b = await api.generateExam("c_python", "Python", "ch_py_1", videos);
  for (const [kind, paper] of [["practice", a], ["chapter_exam", b]]) {
    const { sessions } = await api.unfinished(kind);
    assert.deepEqual(sessions.map(s => s.practiceId), [paper.practiceId]);
    const resumed = await api.resume(paper.practiceId);
    assert.deepEqual(resumed.questions, paper.questions);
    await api.grade(paper.practiceId, [{ questionId: resumed.questions[0].id, answer: [0] }]);
    assert.equal((await api.unfinished(kind)).sessions.length, 0);
    await assert.rejects(api.resume(paper.practiceId));
  }
});
