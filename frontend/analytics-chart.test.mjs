import assert from "node:assert/strict";
import test from "node:test";
import { chapterSeries } from "./analytics-chart.js";
import { paperBreakdown } from "./result-summary.js";
import { demoRequest } from "./demo.js";

test("同一天的不同章节分别作图，默认展示最近有记录的章节", () => {
  const groups = chapterSeries([
    { chapterId: "a", periodDate: "2026-12-01", accuracy: .7 },
    { chapterId: "b", periodDate: "2026-12-03", accuracy: 1 },
    { chapterId: "b", periodDate: "2026-12-01", accuracy: 0 },
  ], new Map([["a", "基础"], ["b", "实战"]]));
  assert.deepEqual(groups.map(group => group.title), ["实战", "基础"]);
  assert.deepEqual(groups[0].points.map(p => [p.label, p.display]), [["12/01", "0%"], ["12/03", "100%"]]);
  assert.equal(groups[1].points[0].display, "70%");
});

test("缺失或无效的正确率不参与绘图，真实零分保留", () => {
  const rows = [undefined, null, NaN, -1, 1.2, 0].map(accuracy => ({
    chapterId: "a", periodDate: "2026-12-10", accuracy,
  }));
  const [group] = chapterSeries(rows, new Map());
  assert.equal(group.points.length, 1);
  assert.equal(group.points[0].value, 0);
  assert.deepEqual(chapterSeries([], new Map()), []);
});

test("按同章相邻作答日比较，跨日变化用百分点，单次作答不推断趋势", () => {
  const [group] = chapterSeries([.4, .6, .6, .25].map((accuracy, i) => ({
    chapterId: "a", periodDate: `2026-12-${11 + 2 * i}`, accuracy,
  })).reverse(), new Map());
  assert.deepEqual(group.points.map(item => item.comparison), [
    undefined, "较上个作答日提高 20 个百分点", "与上个作答日持平", "较上个作答日下降 35 个百分点",
  ]);
});

test("按题型合计得分与满分，保留零分、部分得分和原题号，排除待评和异常项", () => {
  const result = paperBreakdown([
    { type: "essay", score: 2, maxScore: 5 },
    { type: "essay", score: 0, maxScore: 5, needsManualReview: true },
    { type: "code", score: 0, points: 5 },
    { type: "essay", score: 10, maxScore: 10 },
    { type: "code", score: null, points: 5 },
    { type: "essay", score: 0, maxScore: 0 },
    { type: "code", score: 3, maxScore: 2 },
    { type: "code", score: 1, maxScore: 2, gradingStatus: "failed" },
  ]);
  assert.equal(result.excluded, 5);
  assert.deepEqual(result.types.map(({ label, rate, count }) => [label, rate, count]), [
    ["代码填空", 0, 1], ["论述题", .8, 2],
  ]);
  assert.deepEqual(result.losses.map(item => item.number), [3, 1]);
  assert.deepEqual(paperBreakdown([{ score: null }]), { types: [], losses: [], excluded: 1 });
});

test("演示模式按北京时间归并同章同日的练习，按题目数计算正确率", async t => {
  const reviews = [
    { chapterId: "ch_py_1", submittedAt: "2026-12-14T12:45:00Z", items: [
      { isCorrect: true, type: "essay", score: 8, maxScore: 10 },
      { isCorrect: false, type: "scenario", score: 1, maxScore: 5 },
      { isCorrect: false, type: "essay", score: null, needsManualReview: true },
    ] },
    { chapterId: "ch_py_1", submittedAt: "2026-12-13T17:15:00Z", items: Array(2).fill({ isCorrect: false, score: 0 }) },
    { chapterId: "pending", submittedAt: "2026-12-12T11:00:00Z", items: [{ score: 0, gradingStatus: "manual" }] },
  ];
  const original = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true, value: { getItem: key => key === "mabangzhi:reviews" ? JSON.stringify(reviews) : null },
  });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, "localStorage", original);
    else delete globalThis.localStorage;
  });
  const { masteryTrend, profile, weakPoints } = await demoRequest("/analytics/student/stu_1", {});
  assert.equal(profile.subjectiveAverageScore, .5);
  assert.equal(profile.overallAccuracy, .25);
  assert.equal(weakPoints.length, 1);
  assert.equal(weakPoints[0].accuracy, .25);
  assert.equal(masteryTrend.length, 1);
  assert.equal(masteryTrend[0].periodDate, "2026-12-14");
  assert.equal(masteryTrend[0].accuracy, .25);
});
