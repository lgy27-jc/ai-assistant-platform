import assert from "node:assert/strict";
import test from "node:test";
import { messageMarkup } from "./chat.js";
import { dialogFrames } from "./consultation-flight.js";
import { dialogPlacement, setupConsultation } from "./consultation.js";

test("小聪的候选表只列课名和序号，旧接口返回的简介也不展开", () => {
  const courses = ["模型微调", "算法引擎"].map(title => ({ title, description: "课程长简介" }));
  const rows = courses.map(({ title, description }, i) => ({ number: i + 1, name: title, description }));
  const reply = { message: "请选择课程。", table: { kind: "course", rows }, courses };
  const html = messageMarkup(reply, "小聪", true);
  assert.equal(html.match(/data-action="select-option"/g).length, 2);
  assert.match(html, /1\. 模型微调/);
  assert.match(html, /2\. 算法引擎/);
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

test("点击面板内部和打开入口保持窗口，点击外部收起且不抢走焦点", t => {
  const { assistant, launcher, dialog, welcome, transitions } = scene(t);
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
  const outside = new Event("click", { cancelable: true });
  document.dispatchEvent(outside);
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
