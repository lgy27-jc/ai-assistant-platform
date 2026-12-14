import test from "node:test";
import assert from "node:assert/strict";
import { practiceChapters, practiceSelection } from "./practice-selection.js";

const videos = [420, 600, 1680, 4500, 1].map((durationSeconds, index) => ({
  videoId: `v${index}`, durationSeconds,
}));
const select = (...indices) => practiceSelection(videos, new Set(indices.map(i => videos[i].videoId)));

test("单章模块保留课程标题，优先使用章节编号，缺失时兼容旧接口", () => {
  const course = { courseId: "module", title: "第五模块" };
  assert.deepEqual(practiceChapters(course, []), []);
  const [chapter] = practiceChapters(course, videos);
  assert.equal(chapter.chapterId, course.courseId);
  assert.equal(chapter.title, course.title);
  assert.equal(chapter.videos.length, videos.length);
  assert.equal(practiceChapters(course, [{ chapterId: "ch" }])[0].chapterId, "ch");
});

test("多章节按章节编号拆开，保留课程序号和章内视频顺序，不混合摘要", () => {
  const course = { courseId: "course", title: "Python" };
  const chapters = practiceChapters(course, [
    { videoId: "v1", chapterId: "ch1", chapterTitle: "变量", summary: "定义", durationSeconds: 30 },
    { videoId: "v2", chapterId: "ch2", title: "函数定义", durationSeconds: 60 },
    { videoId: "v3", chapterId: "ch1", summary: "赋值", durationSeconds: 20 },
  ]);
  assert.deepEqual(chapters.map(item => item.chapterId), ["ch1", "ch2"]);
  assert.equal(chapters[0].title, "Python · 变量");
  assert.equal(chapters[0].courseTitle, course.title);
  assert.deepEqual(chapters[0].videos.map(item => item.summary), ["定义", "赋值"]);
  assert.equal(chapters[0].durationSeconds, 50);
  assert.match(chapters[1].title, /第 2 章.*函数定义/);
  assert.equal(chapters[1].videoCount, 1);
});

test("选课必须相邻，不能跳过或取消中间的课时，勾选顺序不影响出题顺序", () => {
  assert.equal(select(0, 2, 3).continuous, false);
  assert.equal(select(0, 2, 3).valid, false);
  assert.equal(select(1, 3).continuous, false);
  assert.deepEqual(select(2, 1, 3).selected, videos.slice(1, 4));
  assert.equal(select(2, 3).valid, true);
});

test("不足 45 分钟显示差额，45 和 120 分钟均允许，超出一秒就不能生成", () => {
  assert.equal(select().valid, false);
  assert.match(select().hint, /连续.*45/);
  assert.match(select(1, 2).hint, /还差 7 分钟.*45 分钟/);
  assert.equal(select(0, 1, 2).valid, true);
  assert.equal(select(0, 1, 2, 3).valid, true);
  assert.equal(select(0, 1, 2, 3, 4).valid, false);
  assert.match(select(0, 1, 2, 3, 4).hint, /超出 1 秒/);
  const short = practiceSelection([{ videoId: "a", durationSeconds: 2699 }], new Set(["a"]));
  assert.equal(short.valid, false);
  assert.match(short.hint, /还差 1 秒/);
});
