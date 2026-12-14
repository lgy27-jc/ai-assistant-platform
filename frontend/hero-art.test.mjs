import assert from "node:assert/strict";
import test from "node:test";
import { circles, duration, layout } from "./hero-art.js";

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
