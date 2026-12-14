import test from "node:test";
import assert from "node:assert/strict";
import { enableLandingPaging, pageDrag } from "./landing-paging.js";

for (const [direction, start, end, sign] of [["向下", 0, 800, 1], ["向上", 800, 0, -1]]) {
  test(`${direction}滑动不超过半屏时回弹，超过半屏才切换`, () => {
    const drag = pageDrag(start, 800, 800, sign);
    drag.move(sign * 120);
    assert.equal(drag.position, start + sign * 120);
    assert.equal(drag.destination(), start);
    drag.move(sign * 280);
    assert.equal(drag.destination(), start);
    drag.move(sign);
    assert.equal(drag.destination(), end);
  });

  test(`${direction}滑过分界后又往回滑，按松手位置判断`, () => {
    const drag = pageDrag(start, 800, 800, sign);
    drag.move(sign * 480);
    drag.move(-sign * 150);
    assert.equal(drag.destination(), start);
    drag.move(sign * 1200);
    assert.equal(drag.position, end);
  });
}

test("小屏只在两屏交界处接管滚动，保留长内容和页脚", () => {
  assert.equal(pageDrag(0, 700, 500, 120), undefined);
  assert.equal(pageDrag(200, 700, 500, -120), undefined);
  assert.equal(pageDrag(700, 700, 500, 120), undefined);
  assert.equal(pageDrag(850, 700, 500, -120), undefined);
  const up = pageDrag(700, 700, 500, -120);
  up.move(-260);
  assert.equal(up.destination(), 200);
});

// Replay a wheel gesture on a 711 px page with a deterministic frame clock.
function replay(t, start, events) {
  let time = 0;
  const frames = new Set();
  const timers = new Map();
  const positions = [start];
  const header = { getBoundingClientRect: () => ({ bottom: 68 }), addEventListener() {} };
  const courses = { getBoundingClientRect: () => ({ top: innerHeight - scrollY }) };
  const container = new EventTarget();
  container.isConnected = true;
  container.querySelector = () => courses;
  container.closest = () => null;
  const win = new EventTarget();
  win.scrollTo = (_, y) => { globalThis.scrollY = Math.round(y); };
  const globals = {
    document: { querySelector: () => header, documentElement: { classList: { add() {}, remove() {} } } },
    window: win, scrollY: start, innerHeight: 779,
    WheelEvent: { DOM_DELTA_LINE: 1, DOM_DELTA_PAGE: 2 },
    performance: { now: () => time },
    requestAnimationFrame: fn => { frames.add(fn); return fn; },
    cancelAnimationFrame: fn => frames.delete(fn),
    setTimeout: (fn, delay) => { timers.set(fn, time + delay); return fn; },
    clearTimeout: fn => timers.delete(fn),
  };
  for (const [name, value] of Object.entries(globals)) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, name);
    Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, name, previous);
      else delete globalThis[name];
    });
  }
  enableLandingPaging(container, { matches: false });
  for (; time <= 1500; time += 16) {
    for (const [at, deltaY] of events) {
      if (at !== time) continue;
      if (typeof deltaY === "object") {
        globalThis.innerHeight = deltaY.height;
        win.dispatchEvent(new Event("resize"));
      } else {
        const event = new Event("wheel", { cancelable: true });
        container.dispatchEvent(Object.assign(event, { deltaY, deltaX: 0, deltaMode: 0 }));
      }
    }
    for (const [fn, at] of timers) if (at <= time && timers.delete(fn)) fn();
    for (const fn of [...frames]) if (frames.delete(fn)) fn(time);
    positions.push(scrollY);
  }
  return positions;
}

for (const sign of [1, -1]) {
  test(`连续${sign > 0 ? "下" : "上"}滚时不会在两次输入之间反向回弹`, t => {
    const path = replay(t, sign > 0 ? 0 : 711, [[0, 240 * sign], [224, 200 * sign]]);
    assert.equal(path.at(-1), sign > 0 ? 711 : 0);
    assert.ok(path.slice(1).every((y, i) => (y - path[i]) * sign >= 0));
  });
}

test("惯性尾段不会让首页停在离顶部几十像素的位置", t => {
  const tail = Array.from({ length: 21 }, (_, i) => [96 + 32 * i, -0.16]);
  const path = replay(t, 711, [[0, -683], ...tail]);
  assert.ok(path.slice(-40).every(y => y === 0));
});

test("接近半屏的大步滚动还在跟随时，接续输入保留完整位移", t => {
  const path = replay(t, 711, [[0, -345], [288, -20]]);
  assert.equal(path.at(-1), 0);
  assert.ok(path.slice(1).every((y, i) => y <= path[i]));
});

test("窗口刷新尺寸时仍完成回到首页的动画", t => {
  const path = replay(t, 711, [[0, -410], [304, { height: 779 }]]);
  assert.equal(path.at(-1), 0);
});

test("放大窗口后仍以课程区域的新位置为终点", t => {
  const path = replay(t, 0, [[0, 410], [304, { height: 1510 }]]);
  assert.equal(path.at(-1), 1442);
});

test("过半后主动回拉仍按同一手势的净位移判断", t => {
  const path = replay(t, 0, [[0, 420], [144, -180]]);
  assert.equal(path.at(-1), 0);
});
