import assert from "node:assert/strict";
import test from "node:test";
import { courseMotion, nearbyCard, updateEntrance } from "./landing-motion.js";

function section() {
  const classes = new Set();
  return { classList: {
    add: name => classes.add(name),
    contains: name => classes.has(name),
    remove: name => classes.delete(name),
  } };
}

test("往返两屏时各入场一次，半屏内回拉不重播当前页", () => {
  const hero = section();
  const catalog = section();
  const entries = [];
  for (const y of [0, 10, 0, 90, 330, 170, 0, 180, 500, 710.5, 711, 510, 711, 380, 0]) {
    if (updateEntrance(hero, 711 - y, 711)) entries.push(["首页", y]);
    if (updateEntrance(catalog, y, 711)) entries.push(["课程", y]);
  }
  assert.deepEqual(entries, [
    ["首页", 0], ["课程", 90], ["课程", 180], ["首页", 510], ["首页", 380],
  ]);
});

test("直达课程页只触发课程入场，长列表向下滚动也不会重播", () => {
  const catalog = section();
  assert.equal(updateEntrance(catalog, 0, 0), false);
  assert.equal(updateEntrance(catalog, 786, 786), true);
  assert.equal(updateEntrance(catalog, 1100, 786), false);
  assert.equal(updateEntrance(catalog, 786, 786), false);
});

test("筛选时同排相邻卡片可平移，跨行或远距离变化改用淡入淡出", () => {
  const to = { left: 60, top: 154, width: 260, height: 240 };
  assert.equal(nearbyCard({ left: 340, top: 194 }, to), true);
  assert.equal(nearbyCard({ left: 620, top: 154 }, to), false);
  assert.equal(nearbyCard({ left: 60, top: 412 }, to), false);
});

test("减少动态效果时直接渲染当前筛选结果，不依赖动画完成事件", () => {
  const layout = { querySelector: () => null, isConnected: true, animate: assert.fail };
  const motion = courseMotion(layout, { matches: true, addEventListener() {} });
  let updates = 0;
  motion.enter();
  motion.change(() => ++updates, 1, true);
  motion.change(() => ++updates, -1);
  assert.equal(updates, 2);
});
