import assert from "node:assert/strict";
import test from "node:test";
import { messageMarkup } from "./chat.js";
import { dialogFrames } from "./consultation-flight.js";
import { dialogPlacement, setupConsultation } from "./consultation.js";
import { openCourseDialog } from "./sales-course-dialog.js";

test("缺少课程 ID 的旧回复保留序号和点击，不按顺序猜测课程与简介的归属", () => {
  const courses = ["模型微调", "算法引擎"].map(title => ({ title, description: "课程长简介" }));
  const rows = courses.map(({ title, description }, i) => ({ number: i + 1, name: title, description }));
  const reply = { message: "请选择课程。", table: { kind: "course", rows }, courses };
  const html = messageMarkup(reply, "小聪", true);
  assert.equal(html.match(/data-action="select-option"/g).length, 2);
  const labels = html.replace(/<[^>]*>/g, "");
  assert.match(labels, /1\s+模型微调/);
  assert.match(labels, /2\s+算法引擎/);
  assert.doesNotMatch(html, /课程长简介|disabled/);
  assert.match(messageMarkup(reply, "小聪", false), /disabled/);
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
    assert.match(rest, /展开剩余 2 项.*收起.*data-index="5".*>6<.*选项6.*data-index="6".*>7<.*选项7/s);
    assert.doesNotMatch(rest, /disabled/);
    assert.equal(messageMarkup(reply, "小聪", false).match(/disabled/g).length, 7);
  }
  const courses = rows.slice(0, 6).map(row => ({ title: row.name }));
  const legacy = messageMarkup({ courses }, "小聪", true);
  assert.match(legacy, /选项5.*展开剩余 1 项.*选项6/s);
});

test("方向和分类的原始序号、名称及说明在同一按钮中，课程预览仍可单独打开", () => {
  const rows = [{ number: 3, name: "人工智能", itemId: "1", description: "学习模型" }];
  for (const kind of ["direction", "job"]) {
    const html = messageMarkup({ table: { kind, rows } }, "小聪", true);
    assert.match(html, /class="sales-options sales-categories"/);
    const button = html.match(/<button [^>]*class="sales-browse" data-action="select-option" data-index="0"\s*>.*?<\/button>/s)?.[0];
    assert.match(button, /class="sales-number">3<\/span>.*<strong>人工智能<\/strong>.*学习模型.*<svg/s);
  }
  const courses = [{ courseId: "1", title: "人工智能" }];
  const html = messageMarkup({ table: { kind: "course", rows }, courses }, "小聪", true);
  assert.doesNotMatch(html, /sales-categories|sales-browse/);
  assert.match(html, /data-action="course-detail".*查看详情.*<\/button>.*data-action="select-option".*选择这门课<svg/s);
});

test("旧回复缺课程 ID 时保留本轮答复，不追加无法确认归属的单课卡片", () => {
  const courses = [{ title: "算力架构", durationMinutes: 543, description: "介绍 GPU 和 NPU。" }];
  const selection = messageMarkup({ message: "《算力架构》共 9 小时 3 分钟。", courses }, "小聪");
  assert.equal(selection.match(/算力架构/g).length, 1);
  assert.doesNotMatch(selection, /course-suggestions|543|GPU/);
  const details = messageMarkup({ message: courses[0].description, courses }, "小聪");
  assert.equal(details.match(/GPU/g).length, 1);
});

test("咨询窗口按可用空间停靠，展开或拖动后仍能点击小聪", () => {
  const desktop = { left: 10, top: 78, right: 1459, bottom: 769 };
  const mobile = { left: 10, top: 68, right: 365, bottom: 657 };
  const right = { left: 1345, top: 624, right: 1451, bottom: 761 };
  const regular = { width: 500, height: 620 };
  for (const [area, anchor, size, saved] of [
    [desktop, right, regular],
    [desktop, right, { width: 780, height: 691 }],
    [desktop, right, regular, { left: 951, top: 78 }],
    [desktop, { left: 10, top: 210, right: 116, bottom: 347 }, regular],
    [mobile, { left: 285, top: 550, right: 363, bottom: 655 }, { width: 355, height: 589 }],
    [mobile, { left: 29, top: 68, right: 107, bottom: 173 }, { width: 355, height: 589 }],
  ]) {
    const box = dialogPlacement(area, anchor, size, saved);
    assert.ok(box.left >= area.left && box.top >= area.top);
    assert.ok(box.left + box.width <= area.right && box.top + box.height <= area.bottom);
    assert.ok(box.left + box.width < anchor.left || box.left > anchor.right
      || box.top + box.height < anchor.top || box.top > anchor.bottom);
    assert.equal(box.width, size.width);
    const verticalRoom = Math.max(anchor.top - area.top, area.bottom - anchor.bottom) - 10;
    assert.equal(box.height, area === desktop ? size.height : verticalRoom);
  }
  const saved = { left: 290, top: 113 };
  assert.deepEqual(dialogPlacement(desktop, right, regular, saved), { ...regular, ...saved });
});

function scene(t) {
  function element(left = 0, top = 0, width = 100, height = 100) {
    const classes = new Set();
    return Object.assign(new EventTarget(), {
      hidden: true,
      classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c) },
      setAttribute(name, value) { this[name] = value; },
      focus() { this.focused = true; },
      querySelector: () => Object.assign(new EventTarget(), { focus() {} }),
      getBoundingClientRect() {
        const x = parseFloat(this.style.left ?? left), y = parseFloat(this.style.top ?? top);
        return { left: x, top: y, width, height, right: x + width, bottom: y + height };
      },
      style: { setProperty(name, value) { this[name] = value; } }, dataset: {},
    });
  }
  const motion = Object.assign(new EventTarget(), { matches: false });
  const visualViewport = Object.assign(new EventTarget(), { width: 1200, height: 800 });
  const win = Object.assign(new EventTarget(), { visualViewport, matchMedia: () => motion });
  const launcher = element(1076, 645, 106, 137);
  const sprite = Object.assign(element(), {
    parentElement: launcher, offsetParent: launcher, offsetLeft: 3, offsetTop: 3, offsetWidth: 100, offsetHeight: 100,
  });
  const welcome = element(0, 0, 298, 87);
  const startButton = element(), dismissButton = element();
  welcome.querySelector = key => key === ".welcome-close" ? dismissButton : startButton;
  welcome.contains = node => node === startButton || node === dismissButton;
  const flights = [];
  launcher.querySelector = () => sprite;
  sprite.animate = frames => {
    const animation = { frames, cancel() { this.cancelled = true; } };
    animation.effect = { setKeyframes(next) { animation.frames = next; } };
    flights.push(animation);
    return animation;
  };
  const dialog = element(0, 0, 500, 620);
  function layer() {
    const node = element();
    node.animations = [];
    node.animate = (frames, options) => {
      const animation = {
        frames, options, currentTime: 0, reversals: 0,
        reverse() { this.reversals++; },
        cancel() { this.cancelled = true; },
        effect: { setKeyframes(next) { animation.frames = next; } },
      };
      node.animations.push(animation);
      return animation;
    };
    return node;
  }
  const shell = layer(), content = layer(), beam = layer(), projection = layer();
  welcome.children = [layer(), layer(), layer()];
  welcome.firstElementChild = welcome.children[0];
  dialog.children = [shell, beam, projection];
  dialog.firstElementChild = shell;
  shell.firstElementChild = content;
  const nodes = { "#consult-launcher": launcher, "#consult-welcome": welcome, "#consultation": dialog, ".site-header": element(0, 0, 1200, 68) };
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
  return { assistant, launcher, sprite, dialog, welcome, flights, transitions: shell.animations,
    content, beam, projection, visualViewport, motion };
}

test("投影光束从机器人中心发出，扫描边界和原尺寸对话框同步展开", t => {
  const { assistant, dialog, transitions, beam, projection, content } = scene(t);
  assistant.open();
  const chat = transitions[0], light = beam.animations[0], grid = projection.animations[0];
  assert.equal(chat.options.direction, "normal");
  assert.deepEqual(light.options, chat.options);
  assert.deepEqual(grid.options, chat.options);
  assert.equal(projection.dataset.sweep, "left");
  const [x, y] = beam.style["--source"].split(" ").map(parseFloat);
  const rect = dialog.getBoundingClientRect();
  assert.equal(rect.left + x, 1076 + 3 + 50);
  assert.equal(rect.top + y, 645 + 3 + 50);
  assert.ok(light.frames[1].clipPath.startsWith(`polygon(${x}px ${y}px,`));
  for (const frame of grid.frames.filter(frame => frame.inset)) {
    const panel = chat.frames.find(key => key.offset === frame.offset);
    assert.ok(panel.clipPath.includes(frame.inset));
    assert.equal(panel.easing, frame.easing);
  }
  assert.equal(grid.frames[2].inset, "0px 0px 0px 0px");
  assert.equal(light.frames.at(-1).opacity, 0);
  assert.equal(grid.frames.at(-1).opacity, 0);
  assert.equal(chat.frames.at(-1).opacity, 1);
  assert.equal(content.animations.length, 0);
  chat.onfinish();
  assert.ok(chat.cancelled && light.cancelled && grid.cancelled);
});

test("窄屏上方和下方的挂件分别从临近边缘扫描，光束和扫描线保持对齐", t => {
  const { launcher, sprite } = scene(t);
  const box = { left: 10, top: 200, width: 355, height: 410 };
  launcher.style.left = "245px";
  for (const [top, direction, edge] of [[70, "down", 3], [645, "up", box.height - 3]]) {
    launcher.style.top = top + "px";
    const frames = dialogFrames(sprite, box);
    assert.equal(frames.direction, direction);
    const [, beam, screen] = frames.layers;
    const [start, right, end, left] = screen[1].inset.split(" ").map(parseFloat);
    assert.equal(left + right, 0);
    assert.equal(box.height - start - end, 3);
    const y = edge - parseFloat(frames.beamInset);
    assert.equal(beam[1].clipPath, `polygon(${frames.source}, 0px ${y}px, ${box.width}px ${y}px)`);
  }
});

test("小屏只剩文字按钮时从按钮中心投影，移动后更新方向并保留进度", t => {
  const { assistant, launcher, sprite, dialog, transitions, beam, projection } = scene(t);
  sprite.offsetParent = null;
  assistant.open();
  const opening = transitions[0];
  opening.currentTime = 80;
  launcher.style.left = "20px";
  window.dispatchEvent(new Event("resize"));
  const [x, y] = beam.style["--source"].split(" ").map(parseFloat);
  const [top, , , left] = beam.style.inset.split(" ").map(parseFloat);
  const rect = dialog.getBoundingClientRect();
  assert.equal(rect.left + left + x, 20 + 106 / 2);
  assert.equal(rect.top + top + y, 645 + 137 / 2);
  assert.equal(projection.dataset.sweep, "right");
  assert.equal(transitions.length, 1);
  assert.equal(opening.currentTime, 80);
});

test("点击面板或入口保留对话，点击外部结束一次会话且不抢走焦点", t => {
  const { assistant, launcher, dialog, welcome, transitions } = scene(t);
  const endConversation = t.mock.fn();
  assistant.mount(() => ({ endConversation }));
  assistant.open();
  const opening = transitions[0];
  transitions[0].onfinish();
  for (const parent of [launcher, welcome, dialog]) {
    const event = new Event("click");
    // 点击选项时原按钮可能已被重绘移除，事件路径仍保留面板。
    event.composedPath = () => [new EventTarget(), parent, document];
    document.dispatchEvent(event);
    assert.equal(dialog.hidden, false);
    assert.equal(launcher["aria-expanded"], "true");
  }
  assert.equal(endConversation.mock.callCount(), 0);
  const outside = new Event("click", { cancelable: true });
  document.dispatchEvent(outside);
  assert.equal(endConversation.mock.callCount(), 1);
  document.dispatchEvent(new Event("click"));
  assert.equal(endConversation.mock.callCount(), 1);
  assert.equal(dialog.hidden, false);
  assert.equal(dialog.inert, true);
  assert.equal(launcher["aria-expanded"], "false");
  assert.ok(!launcher.focused && !outside.defaultPrevented);
  assert.deepEqual(transitions[1].frames, opening.frames);
  assert.equal(transitions[1].options.direction, "reverse");
  transitions[1].onfinish();
  assert.equal(dialog.hidden, true);
  launcher.dispatchEvent(new Event("click"));
  assert.equal(dialog.hidden, false);
  assert.equal(dialog.inert, false);
  launcher.dispatchEvent(new Event("click"));
  assert.equal(endConversation.mock.callCount(), 1);
});

test("快速开关咨询窗口时从当前进度反向播放，结束后保留最后的开关状态", t => {
  const { launcher, dialog, transitions, beam, projection } = scene(t);
  const toggle = () => launcher.dispatchEvent(new Event("click"));
  toggle();
  transitions[0].currentTime = 80;
  toggle();
  toggle();
  assert.equal(transitions.length, 1);
  assert.equal(transitions[0].reversals, 2);
  assert.equal(beam.animations[0].reversals, 2);
  assert.equal(projection.animations[0].reversals, 2);
  transitions[0].onfinish();
  assert.equal(dialog.hidden, false);
  assert.equal(dialog.inert, false);
  toggle();
  transitions[1].currentTime = 60;
  toggle();
  assert.equal(transitions[1].reversals, 1);
  transitions[1].onfinish();
  assert.equal(dialog.hidden, false);
  assert.equal(launcher["aria-expanded"], "true");
});

test("同一帧内连续点击两次保留原状态，避免动画从另一端闪现", t => {
  const { launcher, dialog, transitions } = scene(t);
  const toggle = () => launcher.dispatchEvent(new Event("click"));
  toggle();
  toggle();
  assert.equal(dialog.hidden, true);
  assert.ok(transitions[0].cancelled);
  toggle();
  transitions[1].onfinish();
  toggle();
  toggle();
  assert.ok(transitions[2].cancelled);
  assert.equal(dialog.hidden, false);
  assert.equal(dialog.inert, false);
  assert.equal(launcher["aria-expanded"], "true");
});

test("切换减少动态效果或离开公开页面时，咨询窗口立即结束过渡", t => {
  const { assistant, launcher, dialog, transitions, motion } = scene(t);
  assistant.open();
  motion.matches = true;
  motion.dispatchEvent(new Event("change"));
  assert.ok(transitions[0].cancelled);
  assert.equal(dialog.hidden, false);
  launcher.dispatchEvent(new Event("click"));
  assert.equal(dialog.hidden, true);
  assert.equal(transitions.length, 1);
  motion.matches = false;
  assistant.open();
  transitions[1].onfinish();
  launcher.dispatchEvent(new Event("click"));
  assistant.setVisible(false);
  assert.ok(transitions[2].cancelled);
  assert.equal(dialog.hidden, true);
  assert.equal(launcher.hidden, true);
});

test("不支持动画时小聪窗口仍可直接打开和关闭", t => {
  const { assistant, launcher, dialog } = scene(t);
  delete dialog.firstElementChild.animate;
  assistant.open();
  assert.equal(dialog.hidden, false);
  launcher.dispatchEvent(new Event("click"));
  assert.equal(dialog.hidden, true);
});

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
  assert.ok(welcome.children.every(layer => !layer.animations.length));
  welcome.querySelector(".welcome-close").dispatchEvent(new Event("click"));
  assert.ok(welcome.hidden);
});

test("小聪停靠后投影欢迎框，点击开始咨询时欢迎框反向收回并展开聊天框", t => {
  const { assistant, flights, welcome, dialog, transitions } = scene(t);
  assistant.introduce("home");
  assert.ok(welcome.hidden);
  flights[0].onfinish();
  const [card, beam, screen] = welcome.children;
  assert.equal(screen.dataset.sweep, "left");
  assert.equal(card.animations[0].frames[0].opacity, 0);
  assert.equal(beam.animations[0].frames.at(-1).opacity, 0);
  assert.equal(screen.animations[0].frames.at(-1).opacity, 0);
  card.animations[0].onfinish();
  assert.ok(welcome.children.every(layer => layer.animations[0].cancelled));
  assert.ok(!welcome.hidden && !welcome.inert);

  welcome.querySelector("[data-open-consultation]").dispatchEvent(new Event("click"));
  assert.ok(welcome.inert && !welcome.hidden);
  assert.ok(!dialog.hidden && !dialog.inert);
  assert.deepEqual(card.animations[0].options, transitions[0].options);
  for (const layer of welcome.children) {
    assert.equal(layer.animations[1].options.direction, "reverse");
    assert.deepEqual(layer.animations[1].frames, layer.animations[0].frames);
  }
  card.animations[1].onfinish();
  assert.ok(welcome.hidden && !dialog.hidden);
  transitions[0].onfinish();
  assert.ok(!dialog.hidden);
});

test("欢迎投影随视口重定位，关闭时从当前帧收回，重复关闭不重新播放", t => {
  const { assistant, flights, launcher, welcome, visualViewport } = scene(t);
  assistant.introduce("home");
  flights[0].onfinish();
  const [card, beam] = welcome.children;
  const animation = card.animations[0];
  animation.currentTime = 230;
  const source = beam.style["--source"];
  visualViewport.width = 900;
  visualViewport.dispatchEvent(new Event("resize"));
  assert.notEqual(beam.style["--source"], source);
  assert.equal(animation.currentTime, 230);
  welcome.querySelector(".welcome-close").dispatchEvent(new Event("click"));
  welcome.querySelector(".welcome-close").dispatchEvent(new Event("click"));
  assert.ok(launcher.focused && welcome.inert);
  for (const layer of welcome.children) {
    assert.equal(layer.animations.length, 1);
    assert.equal(layer.animations[0].reversals, 1);
  }
  animation.onfinish();
  assert.ok(welcome.hidden);
});

test("离开公开页面或切换减少动态效果会清理欢迎框所有投影图层", t => {
  const { assistant, flights, welcome, motion } = scene(t);
  assistant.introduce("home");
  flights[0].onfinish();
  motion.matches = true;
  motion.dispatchEvent(new Event("change"));
  assert.ok(!welcome.hidden && welcome.children.every(layer => layer.animations[0].cancelled));
  motion.matches = false;
  welcome.querySelector(".welcome-close").dispatchEvent(new Event("click"));
  assistant.setVisible(false);
  assert.ok(welcome.hidden && welcome.children.every(layer => layer.animations[1].cancelled));
});

test("同名课程按字符串 ID 对应封面、时长和简介，保留可点击的原始行号", () => {
  const courses = [
    { courseId: "6012345678912345679", title: "算法", description: "图遍历", coverUrl: "https://assets.test/graph.webp", durationMinutes: 89 },
    { courseId: "6012345678912345678", title: "算法", description: "优先队列", coverUrl: "https://assets.test/queue.webp" },
  ];
  const rows = [...courses].reverse().map(({ courseId, title }, i) => ({ itemId: courseId, name: title, number: i + 1 }));
  const html = messageMarkup({ courses, table: { kind: "course", rows } }, "小聪", true);
  assert.match(html, /<table .*课程与简介.*意向课程/s);
  const [, first, second] = html.split("</tr>");
  assert.match(first, /course-detail" data-index="0".*queue.webp.*1\. 算法.*待确认.*优先队列.*select-option" data-index="0".*选择这门课/s);
  assert.match(second, /course-detail" data-index="1".*graph.webp.*2\. 算法.*1 小时 29 分钟.*图遍历.*select-option" data-index="1".*选择这门课/s);
  assert.doesNotMatch(html, /disabled/);
  const details = messageMarkup({ courses: [courses[0]], message: "来看算法。" }, "小聪", true);
  assert.match(details, /course-detail" data-index="0".*graph.webp.*1 小时 29 分钟.*图遍历/s);
  assert.doesNotMatch(details, /select-option/);
});

test("单门课程必须先选择，历史消息仍能打开详情，展开后详情与选择对应原行", () => {
  const courses = Array.from({ length: 6 }, (_, i) => ({ courseId: String(i), title: "算法 " + i }));
  const rows = courses.map(({ courseId, title }, i) => ({ number: i + 1, name: title, itemId: courseId }));
  const only = { courses: [courses[0]], table: { kind: "course", rows: [rows[0]] } };
  const single = messageMarkup(only, "小聪", true);
  assert.match(single, /course-detail" data-index="0".*暂无课程简介.*选择这门课/s);
  const history = messageMarkup(only, "小聪", false);
  assert.match(history, /course-detail" data-index="0">.*select-option" data-index="0"\s+disabled/s);
  const list = messageMarkup({ courses, table: { kind: "course", rows } }, "小聪", true);
  assert.match(list, /展开剩余 1 项.*course-detail" data-index="5".*6\. 算法 5.*select-option" data-index="5"/s);
});

test("缩略课程完整显示长课名，只截断简介，优先使用真实封面并保留本地配图", () => {
  const course = {
    courseId: "1947866074820304898", title: "深度学习".repeat(5), description: "模块练习".repeat(12),
    coverUrl: "https://assets.test/remote.webp?size=full&v=1",
  };
  const html = messageMarkup({ courses: [course] }, "小聪", true);
  assert.equal(html.match(/······/g).length, 1);
  assert.ok(html.includes(`<strong>${course.title}</strong>`) && !html.includes(course.description));
  const table = { kind: "course", rows: [{ itemId: course.courseId, name: course.title, number: 1 }] };
  const listing = messageMarkup({ table, courses: [course] }, "小聪", true);
  assert.ok(listing.includes(`<strong>1. ${course.title}</strong>`));
  assert.match(listing, /class="sales-course-intro">[^<]+······<\/span>/);
  assert.match(html, /course-objects\/1947866074820304898.webp.*sales-cover-photo" src="https:\/\/assets.test\/remote.webp\?size=full&amp;v=1"/s);
  for (const coverUrl of [null, "javascript:alert(1)", "https://user:pw@assets.test/1.jpg", "bad"]) {
    const fallback = messageMarkup({ courses: [{ ...course, coverUrl }] }, "小聪", true);
    assert.match(fallback, /course-objects\/1947866074820304898.webp/);
    assert.doesNotMatch(fallback, /sales-cover-photo/);
  }
});

test("详情完整显示正文，关闭不选择，弹窗内确认仅回调一次，历史课程没有选择入口", t => {
  const course = {
    courseId: "1", title: "深度学习".repeat(5), description: "系列课".repeat(20) + "\n<示例>", durationMinutes: 90,
  };
  let selected = 0;
  const choose = () => { selected++; };
  const root = { append(child) { this.dialog = child; } };
  globalThis.document = {
    createElement(tag) {
      assert.equal(tag, "dialog");
      const controls = {
        "#sales-course-heading": { focus() { document.activeElement = this; } },
        "[data-close-course]": new EventTarget(),
        "[data-choose-course]": new EventTarget(),
      };
      return Object.assign(new EventTarget(), {
        setAttribute(key, value) { this[key] = value; },
        querySelector: selector => controls[selector],
        showModal() { this.open = true; document.activeElement = controls["[data-close-course]"]; },
        close() { this.open = false; this.dispatchEvent(new Event("close")); },
        remove() { root.dialog = null; },
      });
    },
  };
  t.after(() => { delete globalThis.document; });
  openCourseDialog(root, course, choose);
  const { innerHTML } = root.dialog;
  assert.equal(document.activeElement, root.dialog.querySelector("#sales-course-heading"));
  assert.match(innerHTML, /<h2 id="sales-course-heading" tabindex="-1" autofocus>/);
  assert.doesNotMatch(innerHTML, /<button[^>]*(?:tabindex="-1"|autofocus)/);
  assert.ok(innerHTML.includes(course.title) && innerHTML.includes("系列课".repeat(20)));
  assert.match(innerHTML, /1 小时 30 分钟.*\n&lt;示例&gt;.*data-choose-course>选择这门课/s);
  assert.doesNotMatch(innerHTML, /······|<示例>/);
  root.dialog.querySelector("[data-close-course]").dispatchEvent(new Event("click"));
  assert.equal(root.dialog, null);
  assert.equal(selected, 0);
  openCourseDialog(root, course, choose);
  const button = root.dialog.querySelector("[data-choose-course]");
  button.dispatchEvent(new Event("click"));
  button.dispatchEvent(new Event("click"));
  assert.equal(selected, 1);
  assert.equal(root.dialog, null);
  openCourseDialog(root, course);
  assert.doesNotMatch(root.dialog.innerHTML, /data-choose-course/);
  root.dialog.close();
  assert.equal(root.dialog, null);
  assert.equal(selected, 1);
});

const previousChoices = { tableId: "list", kind: "course", rows: [
  { number: 1, name: "基础", itemId: "basic" },
  { number: 2, name: "进阶", itemId: "advanced" },
] };

test("返回和联系顾问为辅助按钮，填写联系方式打开弹窗，登记后不重复展示入口", () => {
  const reply = { continueTableId: "list", handoffAvailable: true, canLeaveContact: true };
  const offer = messageMarkup(reply, "小聪", true, previousChoices);
  assert.match(offer, /class="button secondary" data-action="show-choices"><svg .*?<\/svg>返回选项<\/button>/);
  assert.match(offer, /class="button secondary" data-action="request-human"><svg .*?<\/svg>联系顾问<\/button>/);
  assert.match(offer, /class="button primary" data-action="open-lead" aria-haspopup="dialog"><svg .*?<\/svg>填写联系方式<\/button>/);
  assert.doesNotMatch(offer, /联系人工|演示|leave-phone|leave-wechat|tel:/);
  const recorded = messageMarkup({ ...reply, leadCaptured: true, handoffRecorded: true }, "小聪", true, previousChoices);
  assert.match(recorded, /联系方式已登记/);
  assert.doesNotMatch(recorded, /show-choices|request-human|open-lead|已接通|tel:/);
  assert.doesNotMatch(messageMarkup(reply, "小聪", false, previousChoices), /show-choices|request-human|open-lead/);
});

test("联系顾问后完整展示顾问电话，即使旧接口带有留资标记也不再追问学员联系方式", () => {
  const reply = {
    message: "顾问的联系电话是 12345678901。",
    continueTableId: "list",
    handoffAvailable: true,
    handoffRecorded: true,
    canLeaveContact: true,
  };
  const html = messageMarkup(reply, "小聪", true, previousChoices);
  assert.match(html, /顾问的联系电话是 12345678901。/);
  assert.doesNotMatch(html, /已记录人工咨询意向|演示|class="sources"|request-human|show-choices|返回选项|open-lead|填写联系方式/);
});

test("仅在原表仍有其他选项可换时提示返回，登记成功或本轮已列出选项时不重复提示", () => {
  const reply = { continueTableId: previousChoices.tableId };
  for (const table of [
    undefined,
    { ...previousChoices, tableId: "other" },
    { ...previousChoices, rows: [] },
    { ...previousChoices, rows: previousChoices.rows.slice(0, 1) },
    { ...previousChoices, rows: [previousChoices.rows[0], previousChoices.rows[0]] },
  ]) {
    assert.doesNotMatch(messageMarkup(reply, "小聪", true, table), /show-choices|返回选项/);
  }
  for (const extra of [{ leadCaptured: true }, { table: previousChoices }]) {
    assert.doesNotMatch(messageMarkup({ ...reply, ...extra }, "小聪", true, previousChoices), /show-choices|返回选项/);
  }
});

test("售前新旧消息都隐藏 FAQ、版本、通用出处及人工咨询提示，仍展示联系方式登记反馈", () => {
  const reply = {
    message: "已为您登记。",
    faqSources: ["报名 FAQ · 报名方式 (v123)"],
    sources: [{ headingPath: "来源小节" }, { chapterId: "chapter-v456" }],
    handoffRecorded: true,
    leadCaptured: true,
  };
  for (const active of [true, false]) {
    const html = messageMarkup(reply, "小聪", active);
    assert.match(html, /已为您登记。.*联系方式已登记/s);
    assert.doesNotMatch(html, /参考资料|课件出处|FAQ|报名方式|v123|来源小节|v456|已记录人工咨询意向|仅作演示/);
  }
});
