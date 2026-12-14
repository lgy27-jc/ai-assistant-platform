import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("页面入口、样式和间接导入的模块使用同一版本，避免浏览器复用旧脚本", () => {
  const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
  const html = read("./index.html");
  const entry = html.match(/import\("(\.\/app\.js\?v=[^"]+)"\)/)?.[1];
  assert.ok(entry);
  const revision = new URL(entry, import.meta.url).search;
  const { imports } = JSON.parse(html.match(/<script type="importmap">([\s\S]*?)<\/script>/)[1]);
  for (const [, href] of html.matchAll(/<link rel="(?:stylesheet|modulepreload)" href="([^"]+)"/g)) {
    assert.equal(new URL(href, import.meta.url).search, revision, href);
  }

  // Walk both static imports and lazy import() calls, starting at the browser entry.
  const modules = new Set([entry]);
  for (const url of modules) {
    for (const [, name] of read(url).matchAll(/(?:from\s+|import\()\s*["'](\.\/[^"']+\.js)["']/g)) {
      assert.equal(imports[name], name + revision, url + " → " + name);
      modules.add(imports[name]);
    }
  }
});
