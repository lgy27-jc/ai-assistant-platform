import assert from "node:assert/strict";
import test from "node:test";
import { openLeadDialog } from "./sales-lead-dialog.js";

// 复用原生事件，模拟单个弹窗需要的表单和焦点操作。
function leadWindow(initial = {}) {
  const inputs = {};
  const errors = {};
  const submissions = [];
  const form = new EventTarget();
  for (const key of ["name", "phone", "wechat", "remark"]) {
    errors[`#lead-${key}-error`] = {};
    inputs[key] = {
      setAttribute(name, value) { this[name] = value; },
      focus() { form.focused = key; },
    };
  }
  form.elements = { namedItem: key => inputs[key] };
  form.querySelector = selector => errors[selector];
  const dialog = Object.assign(new EventTarget(), {
    setAttribute(name, value) { this[name] = value; },
    showModal() { this.open = true; },
    close() { this.open = false; this.dispatchEvent(new Event("close")); },
    remove() { this.removed = true; },
    querySelector: selector => selector === "form" ? form : null,
    closest: () => null,
    getBoundingClientRect: () => ({ left: 20, right: 220, top: 10, bottom: 380 }),
  });
  const root = {
    querySelector: () => dialog.open ? dialog : null,
    ownerDocument: { createElement: tag => { assert.equal(tag, "dialog"); return dialog; } },
    append(node) { assert.equal(node, dialog); },
  };
  openLeadDialog(root, values => submissions.push(values), initial);
  return { root, dialog, form, inputs, submissions, submit() { form.dispatchEvent(new Event("submit")); } };
}

test("留资窗口不显示示例，重复点击不会重开或清空表单", () => {
  const page = leadWindow({ remark: "<img src=x>" });
  const { dialog, root, inputs } = page;
  assert.equal(dialog.open, true);
  assert.match(dialog.innerHTML, /姓名.*联系电话和微信号至少填写一项.*备注/s);
  assert.doesNotMatch(dialog.innerHTML, /示例|例如|placeholder|<img/);
  assert.equal(inputs.remark.value, "<img src=x>");
  inputs.name.value = "张女士";
  assert.equal(openLeadDialog(root, assert.fail), dialog);
  assert.equal(inputs.name.value, "张女士");
});

test("姓名必填，空白姓名不能提交，补填后保留联系方式", () => {
  const page = leadWindow({ name: " 　", wechat: "Wechat_123" });
  assert.match(page.dialog.innerHTML, /姓名.*（必填）.*<input name="name"[^>]+ required\b/s);
  assert.match(page.dialog.innerHTML, /备注.*（选填）/);
  page.submit();
  assert.equal(page.form.focused, "name");
  assert.equal(page.form.querySelector("#lead-name-error").textContent, "请填写姓名。");
  assert.equal(page.submissions.length, 0);
  page.inputs.name.value = "刘女士";
  page.form.dispatchEvent(new Event("input"));
  assert.equal(page.inputs.name["aria-invalid"], "false");
  page.submit();
  assert.deepEqual(page.submissions, [{ name: "刘女士", phone: "", wechat: "Wechat_123", remark: "" }]);
});

test("联系方式至少填一项，改填微信号后可提交且只回调一次", () => {
  const page = leadWindow({ name: "刘女士", phone: "  " });
  page.submit();
  assert.equal(page.form.focused, "phone");
  assert.equal(page.inputs.phone["aria-invalid"], "true");
  assert.equal(page.submissions.length, 0);
  page.inputs.wechat.value = " Wechat_123 ";
  page.form.dispatchEvent(new Event("input"));
  assert.equal(page.inputs.phone["aria-invalid"], "false");
  page.submit();
  page.submit();
  assert.deepEqual(page.submissions, [{ name: "刘女士", phone: "", wechat: "Wechat_123", remark: "" }]);
  assert.equal(page.dialog.removed, true);
});

test("只填电话或同时填写电话和微信，四项独立提交并规范化空格全角字符", () => {
  for (const wechat of ["", "wx-123"]) {
    const page = leadWindow({
      name: " 王小明 ", phone: "＋８６ １３８-００００-８１２３", wechat, remark: " 周六下午联系我 ",
    });
    page.submit();
    assert.deepEqual(page.submissions, [{
      name: "王小明", phone: "+86 138-0000-8123", wechat, remark: "周六下午联系我",
    }]);
  }
});

test("两种联系方式都要校验格式，无效输入保留内容并聚焦错误字段", () => {
  for (const [key, badValue] of [
    ["phone", "+86 177 0000 0000"], ["phone", "12345"], ["phone", "13800008123xxxx"],
    ["wechat", "123abc"], ["wechat", "short"], ["wechat", "ab_123!"], ["wechat", "w".repeat(21)],
    ["name", "·小明"], ["name", "张".repeat(65)], ["remark", "a".repeat(2001)],
  ]) {
    const page = leadWindow({ name: "刘女士", phone: "13800008123", wechat: "WeChat123", [key]: badValue });
    page.submit();
    assert.equal(page.submissions.length, 0);
    assert.equal(page.dialog.open, true);
    assert.equal(page.form.focused, key);
    assert.equal(page.inputs[key].value, badValue);
    assert.equal(page.inputs[key]["aria-invalid"], "true");
  }
});

test("取消及点击遮罩不提交联系方式，拖动从弹窗内开始时不关闭", () => {
  const page = leadWindow({ phone: "13800008123" });
  page.dialog.closest = () => ({});
  page.dialog.dispatchEvent(new Event("click"));
  assert.equal(page.dialog.removed, true);
  assert.deepEqual(page.submissions, []);
  const second = leadWindow({ wechat: "wechat1" });
  const pointer = (type, x) => second.dialog.dispatchEvent(
    Object.assign(new Event(type), { clientX: x, clientY: 80 }),
  );
  pointer("pointerdown", 50);
  pointer("click", 10);
  assert.equal(second.dialog.open, true);
  pointer("pointerdown", 10);
  pointer("click", 10);
  assert.equal(second.dialog.removed, true);
  assert.deepEqual(second.submissions, []);
});
