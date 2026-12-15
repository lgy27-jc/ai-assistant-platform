import { enableBackdropClose, icon } from "./ui.js";

const fields = ["name", "phone", "wechat", "remark"];
const mobile = /^(?:\+?86[ -]?)?(1[3-9]\d[ -]?\d{4}[ -]?\d{4})$/;

function validate(values) {
  const { name, phone, wechat, remark } = values;
  const errors = {};
  if (!name) {
    errors.name = "请填写姓名。";
  } else if ([...name].length > 64 || !/^\p{L}[\p{L} ·.'’-]*$/u.test(name)) {
    errors.name = "请填写有效姓名，最多 64 个字。";
  }
  if (!phone && !wechat) {
    errors.phone = "请填写联系电话或微信号。";
  } else if (phone) {
    const number = mobile.exec(phone)?.[1].replace(/[ -]/g, "");
    if (!number || phone.length > 32 || number === "17700000000") {
      errors.phone = "请填写有效的 11 位大陆手机号。";
    }
  }
  if (wechat && !/^[a-zA-Z][a-zA-Z0-9_-]{5,19}$/.test(wechat)) {
    errors.wechat = "微信号须以英文字母开头，共 6–20 位，可含字母、数字、下划线和短横线。";
  }
  if ([...remark].length > 2000) errors.remark = "备注最多 2000 个字。";
  return errors;
}

export function openLeadDialog(root, onSubmit, initial = {}) {
  const current = root.querySelector(".sales-lead-dialog[open]");
  if (current) return current;
  const dialog = root.ownerDocument.createElement("dialog");
  dialog.className = "sales-lead-dialog";
  dialog.setAttribute("aria-labelledby", "lead-title");
  dialog.setAttribute("closedby", "any");
  dialog.innerHTML = `<form method="dialog" novalidate>
    <header>
      <h2 id="lead-title">留下联系方式</h2>
      <button type="button" data-lead-cancel aria-label="关闭表单">${icon("close")}</button>
    </header>
    <p class="subtle">填写后，课程顾问可就本次咨询与您联系。</p>
    <label class="field">
      <span>姓名<span class="lead-required">（必填）</span></span>
      <input name="name" autocomplete="name" maxlength="64" required autofocus aria-describedby="lead-name-error">
      <span id="lead-name-error" role="alert"></span>
    </label>
    <fieldset>
      <legend>联系电话和微信号至少填写一项</legend>
      <label class="field">
        联系电话
        <input name="phone" type="tel" autocomplete="tel" maxlength="32" aria-describedby="lead-phone-error">
        <span id="lead-phone-error" role="alert"></span>
      </label>
      <label class="field">
        微信号
        <input name="wechat" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="20" aria-describedby="lead-wechat-error">
        <span id="lead-wechat-error" role="alert"></span>
      </label>
    </fieldset>
    <label class="field">
      <span>备注 <span class="subtle">（选填）</span></span>
      <textarea name="remark" rows="3" maxlength="2000" aria-describedby="lead-remark-error"></textarea>
      <span id="lead-remark-error" role="alert"></span>
    </label>
    <div class="button-row">
      <button type="button" class="button secondary" data-lead-cancel>取消</button>
      <button type="submit" class="button primary">提交联系方式</button>
    </div>
  </form>`;

  const form = dialog.querySelector("form");
  for (const key of fields) form.elements.namedItem(key).value = initial[key] ?? "";
  function check() {
    const values = Object.fromEntries(fields.map(key =>
      [key, form.elements.namedItem(key).value.normalize("NFKC").trim()]));
    const errors = validate(values);
    for (const key of fields) {
      form.elements.namedItem(key).setAttribute("aria-invalid", String(Boolean(errors[key])));
      form.querySelector(`#lead-${key}-error`).textContent = errors[key] ?? "";
    }
    return { values, invalid: Object.keys(errors)[0] };
  }

  let submitted = false;
  form.addEventListener("input", () => { if (submitted) check(); });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!dialog.open) return;
    submitted = true;
    const { values, invalid } = check();
    if (invalid) {
      form.elements.namedItem(invalid).focus();
      return;
    }
    dialog.close();
    onSubmit(values);
  });
  enableBackdropClose(dialog);
  dialog.addEventListener("click", event => {
    event.stopPropagation();
    if (event.target.closest("[data-lead-cancel]")) dialog.close();
  });
  dialog.addEventListener("keydown", event => {
    if (event.key === "Escape") event.stopPropagation();
  });
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  root.append(dialog);
  dialog.showModal();
  return dialog;
}
