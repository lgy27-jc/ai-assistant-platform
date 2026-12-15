import assert from "node:assert/strict";
import test from "node:test";
import { circles, duration, layout, scenes } from "./hero-art.js";
import { pickScene } from "./home-hero.js";

const variants = ["fibonacci", "flower", "hanoi", "koch", "tree"];

function tab() {
  const data = new Map();
  return { sessionStorage: {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
  } };
}

test("首次进入首页时五版均可选中，屏幕和草图成对提供", () => {
  const first = variants.map((_, index) => pickScene(tab(), () => (index + 0.5) / variants.length));
  assert.deepEqual(first.sort(), variants);
  for (const id of variants) {
    assert.equal(typeof scenes[id].drawScreen, "function");
    assert.equal(typeof scenes[id].drawSketch, "function");
  }
});

test("同一标签页连续刷新时每轮五版各一次，跨轮不连续重复", () => {
  const browser = tab();
  let previous;
  for (let round = 0; round < 5; round++) {
    const seen = [];
    // 交替从头、尾抽取，确保每次换轮都尝试抽中上一轮的最后一版。
    const value = round % 2 ? 0.999 : 0;
    for (let i = 0; i < variants.length; i++) {
      const scene = pickScene(browser, () => value);
      assert.notEqual(scene, previous);
      seen.push(scene);
      previous = scene;
    }
    assert.deepEqual(seen.sort(), variants);
  }
});

test("刷新时忽略过期、重复和与上一版相同的记录", () => {
  const browser = { sessionStorage: {
    getItem: () => JSON.stringify({ last: "tree", rest: ["old", "tree", "koch", "koch"] }),
    setItem: () => {},
  } };
  assert.equal(pickScene(browser, () => 0), "koch");
});

test("标签页存储被禁用、写入失败或记录损坏时仍可正常抽取", () => {
  const blocked = { get sessionStorage() { throw Error("blocked"); } };
  const corrupt = { sessionStorage: {
    getItem: () => "{",
    setItem() { throw Error("quota"); },
  } };
  for (const browser of [blocked, corrupt]) {
    const selected = variants.map((_, index) => pickScene(browser, () => index / variants.length));
    assert.deepEqual(selected.sort(), variants);
  }
});

test("首页动画在 circle 输入后起笔、right 输入后转向，完成后停在 24 圈", () => {
  assert.equal(circles(5.97), 0);
  assert.equal(circles(6.78), 1);
  let previous = 0;
  for (let frame = 0; frame <= duration * 60; frame++) {
    const count = circles(frame / 60);
    assert.ok(count >= previous && count <= 24);
    previous = count;
  }
  assert.equal(circles(10.3), 24);
  assert.equal(circles(duration), 24);
});

test("在桌面、手机和接近方形的平板上移动鼠标时，底图不露边，电脑屏幕不被裁掉", () => {
  for (const [width, height, portrait] of [
    [1469, 711, false], [1024, 912, false], [1920, 732, false], [568, 262, false],
    [390, 487, true], [320, 281, true], [768, 434, true],
  ]) {
    const { x, y, s } = layout(width, height, portrait);
    const size = `${width} × ${height}`;
    assert.ok(x + 9 <= 0 && x - 9 + 1838 * s >= width, size);
    assert.ok(y + 7 <= 0 && y - 7 + 856 * s >= height, size);
    assert.ok(x - 9 + 1012 * s > 0 && x + 9 + 1435 * s < width, size);
    assert.ok(y - 7 + 165 * s > 0 && y + 7 + 421 * s < height, size);
  }
});
