import test from "node:test";
import assert from "node:assert/strict";
import { summarizeResult } from "./result-summary.js";

const scored = (score, maxScore, isCorrect) => ({ score, maxScore, isCorrect, needsManualReview: false });
const pending = (maxScore) => ({ score: null, maxScore, isCorrect: false, needsManualReview: true });

test("全卷待评时显示待评，不显示 0 分", () => {
  const summary = summarizeResult({
    totalScore: 0,
    fullScore: 100,
    correctCount: 0,
    questionCount: 1,
    results: [pending(100)],
  });

  assert.equal(summary.mode, "pending");
  assert.equal(summary.scoreText, "待评");
  assert.equal(summary.pendingCount, 1);
  assert.match(summary.pendingText, /1 题待评/);
});

test("部分待评时只统计已判部分，并说明整卷满分", () => {
  const summary = summarizeResult({
    totalScore: 69,
    fullScore: 100,
    correctCount: 2,
    questionCount: 4,
    results: [scored(40, 40, true), scored(24, 40, false), scored(5, 10, false), pending(10)],
  });

  assert.equal(summary.mode, "partial");
  assert.equal(summary.scoreText, "已判 69 / 90 分（整卷 100）");
  assert.equal(summary.correctText, "已判答对 1 / 3");
  assert.match(summary.pendingText, /1 题待评/);
});

test("无待评时保持原有总分与答对题数", () => {
  const summary = summarizeResult({
    totalScore: 100,
    fullScore: 100,
    correctCount: 2,
    questionCount: 2,
    results: [scored(40, 40, true), scored(60, 60, true)],
  });

  assert.equal(summary.mode, "scored");
  assert.equal(summary.scoreText, "100 / 100");
  assert.equal(summary.correctText, "2 / 2");
  assert.equal(summary.pendingText, "");
});

test("真实零分不会被当成待评", () => {
  const summary = summarizeResult({
    totalScore: 0,
    fullScore: 100,
    correctCount: 0,
    questionCount: 1,
    results: [scored(0, 100, false)],
  });

  assert.equal(summary.mode, "scored");
  assert.equal(summary.scoreText, "0 / 100");
});

test("小数分保留两位并去掉多余尾零", () => {
  const summary = summarizeResult({
    totalScore: 33.33,
    fullScore: 100,
    correctCount: 0,
    questionCount: 2,
    results: [scored(33.33, 50, false), pending(50)],
  });

  assert.equal(summary.scoreText, "已判 33.33 / 50 分（整卷 100）");
});

test("总分缺失时不冒充 0 分", () => {
  const summary = summarizeResult({
    totalScore: null,
    fullScore: 100,
    correctCount: 0,
    questionCount: 1,
    results: [scored(null, 100, false)],
  });

  assert.equal(summary.mode, "pending");
  assert.equal(summary.scoreText, "待评");
});

test("manual 但已有分数仍算待评（与报名字段口径一致）", () => {
  const summary = summarizeResult({
    totalScore: 60,
    fullScore: 100,
    correctCount: 1,
    questionCount: 1,
    results: [{ score: 60, maxScore: 100, isCorrect: true, gradingStatus: "manual" }],
  });

  assert.equal(summary.mode, "pending");
});
