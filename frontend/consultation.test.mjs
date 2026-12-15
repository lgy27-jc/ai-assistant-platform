import assert from "node:assert/strict";
import test from "node:test";
import { messageMarkup } from "./chat.js";
import { setupConsultation } from "./consultation.js";

test("小聪的候选表只列课名和序号，旧接口返回的简介也不展开", () => {
  const courses = ["模型微调", "算法引擎"].map(title => ({ title, description: "课程长简介" }));
  const rows = courses.map(({ title, description }, i) => ({ number: i + 1, name: title, description }));
  const reply = { message: "请选择课程。", table: { kind: "course", rows }, courses };
  const html = messageMarkup(reply, "小聪助手", true);
  assert.equal(html.match(/data-action="select-option"/g).length, 2);
  assert.match(html, /1\. 模型微调/);
  assert.match(html, /2\. 算法引擎/);
  assert.doesNotMatch(html, /课程长简介|disabled/);
  assert.match(messageMarkup(reply, "小聪助手", false), /disabled/);
});

test("小聪的方向、分类和课程都只折叠第六项起的选项，保留原表索引", () => {
  const rows = Array.from({ length: 7 }, (_, i) => ({ number: i + 1, name: "选项" + (i + 1) }));
  for (const kind of ["direction", "job", "course"]) {
    const reply = { message: "请选择", table: { kind, rows: rows.slice(0, 5) } };
    assert.doesNotMatch(messageMarkup(reply, "小聪", true), /<details/);
    reply.table.rows = rows;
    const html = messageMarkup(reply, "小聪", true);
    const [first, rest] = html.split('<details class="more-options">');
    assert.equal(first.match(/data-index=/g).length, 5);
    assert.doesNotMatch(first, /选项6/);
    assert.match(rest, /展开剩余 2 项.*收起.*data-index="5".*6\. 选项6.*data-index="6".*7\. 选项7/s);
    assert.doesNotMatch(rest, /disabled/);
    assert.equal(messageMarkup(reply, "小聪", false).match(/disabled/g).length, 7);
  }
  const courses = rows.slice(0, 6).map(row => ({ title: row.name }));
  const legacy = messageMarkup({ courses }, "小聪", true);
  assert.match(legacy, /选项5.*展开剩余 1 项.*选项6/s);
});

test("选课和内容追问只显示本轮答复，不重复追加单课卡片", () => {
  const courses = [{ title: "算力架构", durationMinutes: 543, description: "介绍 GPU 和 NPU。" }];
  const selection = messageMarkup({ message: "《算力架构》共 9 小时 3 分钟。", courses }, "小聪助手");
  assert.equal(selection.match(/算力架构/g).length, 1);
  assert.doesNotMatch(selection, /course-suggestions|543|GPU/);
  const details = messageMarkup({ message: courses[0].description, courses }, "小聪助手");
  assert.equal(details.match(/GPU/g).length, 1);
});

function scene(t) {
  function element(left = 0, top = 0, width = 100, height = 100) {
    const classes = new Set();
    return Object.assign(new EventTarget(), {
      hidden: true,
      classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c) },
      querySelector: () => new EventTarget(),
      getBoundingClientRect: () => ({ left, top, width, height, right: left + width, bottom: top + height }),
      style: { setProperty() {} }, dataset: {},
    });
  }
  const motion = Object.assign(new EventTarget(), { matches: false });
  const visualViewport = Object.assign(new EventTarget(), { width: 1200, height: 800 });
  const win = Object.assign(new EventTarget(), { visualViewport, matchMedia: () => motion });
  const launcher = element(1076, 645, 106, 137);
  const sprite = Object.assign(element(), {
    offsetParent: launcher, offsetLeft: 3, offsetTop: 3, offsetWidth: 100, offsetHeight: 100,
  });
  const welcome = element();
  const flights = [];
  launcher.querySelector = () => sprite;
  sprite.animate = frames => {
    const animation = { frames, cancel() { this.cancelled = true; } };
    animation.effect = { setKeyframes(next) { animation.frames = next; } };
    flights.push(animation);
    return animation;
  };
  const nodes = { "#consult-launcher": launcher, "#consult-welcome": welcome, "#consultation": element() };
  const globals = {
    window: win, document: Object.assign(new EventTarget(), { querySelector: key => nodes[key] }),
    location: { hash: "#home" }, requestAnimationFrame: callback => callback(),
  };
  for (const [key, value] of Object.entries(globals)) {
    globalThis[key] = value;
    t.after(() => { delete globalThis[key]; });
  }
  const assistant = setupConsultation();
  assistant.setVisible(true);
  return { assistant, launcher, welcome, flights, visualViewport, motion };
}

test("首页飞行期间视口刷新、滚动和尺寸变化不提前结束动画", t => {
  const { assistant, launcher, flights, visualViewport, welcome } = scene(t);
  assistant.introduce("home");
  visualViewport.dispatchEvent(new Event("resize"));
  visualViewport.dispatchEvent(new Event("scroll"));
  const firstFrame = flights[0].frames[0].transform;
  visualViewport.height -= 5;
  window.dispatchEvent(new Event("resize"));
  assert.equal(flights.length, 1);
  assert.ok(launcher.classList.contains("is-flying"));
  assert.ok(welcome.hidden);
  assert.ok(!flights[0].cancelled);
  assert.notEqual(flights[0].frames[0].transform, firstFrame);
  flights[0].onfinish();
  assert.ok(!launcher.classList.contains("is-flying"));
  assert.ok(!welcome.hidden);
});

test("从课程页首次进入首页时飞入，随后不再重播", t => {
  const { assistant, flights } = scene(t);
  assistant.introduce("courses");
  flights[0].onfinish();
  assistant.introduce("home");
  assert.equal(flights.length, 2);
  flights[1].onfinish();
  assistant.introduce("home");
  assert.equal(flights.length, 2);
});

test("开启减少动态效果时直接显示欢迎语", t => {
  const { assistant, motion, flights, welcome } = scene(t);
  motion.matches = true;
  assistant.introduce("home");
  assert.equal(flights.length, 0);
  assert.ok(!welcome.hidden);
});
