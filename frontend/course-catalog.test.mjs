import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { groupCourses } from "./course-catalog.js";
import { courseCover, purchasedCourseCover } from "./course-cover.js";
import { practiceChapters } from "./practice-selection.js";
import { salesCourses } from "./sales-courses.js";
import { courseDuration } from "./ui.js";

test("公开课程按方向和二级分类分组，每门课仅出现一次", () => {
  const groups = groupCourses(salesCourses);
  assert.deepEqual(groups.flatMap(g => g.items.map(c => c.id)).sort(), salesCourses.map(c => c.id).sort());
  for (const group of groups) {
    assert.deepEqual(group.jobs, [...new Set(group.items.map(item => item.job).filter(Boolean))]);
    assert.ok(group.intro);
    assert.ok(group.items.every(course => (course.direction || "其他课程") === group.name));
  }
});

test("缺少二级分类仍保留所属方向，缺少一级方向可从其他课程查看", () => {
  const courses = [
    { id: "1", direction: "人工智能", job: null },
    { id: "2", direction: "人工智能", job: "大模型应用开发岗" },
    { id: "3", direction: null, job: null },
  ];
  const [ai, other] = groupCourses(courses);
  assert.equal(ai.name, "人工智能");
  assert.deepEqual(ai.items, courses.slice(0, 2));
  assert.deepEqual(ai.jobs, ["大模型应用开发岗"]);
  assert.equal(other.name, "其他课程");
  assert.deepEqual(other.items, [courses[2]]);
  assert.deepEqual(groupCourses([]), []);
});

test("四个课程方向分别加载本地矢量图标，其他课程保留默认图标", () => {
  const groups = groupCourses(salesCourses);
  const icons = groups.filter(group => group.icon).map(group => group.icon);
  assert.equal(new Set(icons).size, 4);
  for (const group of groups) {
    if (group.unclassified) {
      assert.equal(group.icon, undefined);
      continue;
    }
    const svg = readFileSync(new URL(`./assets/directions/${group.icon}`, import.meta.url), "utf8");
    assert.ok(svg.includes(`<title>${group.name}</title>`));
  }
});

test("已设计的课程按 ID 使用独立透明素材，远程整图不会盖住标题和插图", () => {
  for (const course of salesCourses) {
    const cover = courseCover({ ...course, cover: "https://example.org/old.jpg" });
    const path = `./assets/course-objects/${course.id}.webp`;
    assert.ok(cover.includes(`src="${path}"`), course.title);
    assert.doesNotMatch(cover, /public-cover/);
    const image = readFileSync(new URL(path, import.meta.url));
    assert.equal(image.toString("ascii", 8, 12), "WEBP");
    assert.ok(image.includes("ALPH"), course.title);
  }
});

test("已购课程、练习和展开后的章节按原始课程 ID 复用全部课程的封面", () => {
  for (const course of salesCourses) {
    const purchased = { courseId: course.id, title: "已购课程别名", cover: "https://example.org/old.jpg" };
    const chapters = practiceChapters(purchased, [{ chapterId: "a" }, { chapterId: "b" }]);
    for (const item of [purchased, ...chapters]) {
      assert.equal(purchasedCourseCover(item, "https://example.org"), courseCover(course), course.title);
    }
  }
});

test("公开目录以外的课程保留接口封面，章节沿用课程标题与配图", () => {
  const course = { courseId: "extra", title: "其他课程", cover: "images/cover.jpg" };
  const base = "http://localhost:8000";
  const cover = purchasedCourseCover(course, base);
  assert.match(cover, /src="http:\/\/localhost:8000\/images\/cover.jpg"/);
  const [chapter] = practiceChapters(course, [{ chapterId: "a" }, { chapterId: "b" }]);
  assert.equal(purchasedCourseCover(chapter, base), cover);
  const fallback = purchasedCourseCover({ ...course, cover: "javascript:bad()" }, base);
  assert.doesNotMatch(fallback, /public-cover|javascript:/);
  assert.match(fallback, /chapter\.svg/);
});

test("新增课程只加载 HTTPS 公开封面，保留本地备用插画并转义课程信息", () => {
  const course = { title: "示例 <svg onload=alert()>", job: "<script>", cover: "javascript:bad()" };
  const fallback = courseCover(course);
  assert.doesNotMatch(fallback, /public-cover|<script>|<svg onload/);
  assert.match(fallback, /class="cover-art"/);
  const cover = courseCover({ ...course, cover: 'https://example.org/photo?a=1&b=2' });
  assert.match(cover, /class="public-cover" src="https:\/\/example.org\/photo\?a=1&amp;b=2"/);
  assert.match(cover, /class="cover-art"/);
});

test("课程时长区分未知、整小时和不足一小时", () => {
  assert.equal(courseDuration(null), "");
  assert.equal(courseDuration(36), "36 分钟");
  assert.equal(courseDuration(60), "1 小时");
  assert.equal(courseDuration(88), "1 小时 28 分钟");
});
