import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { defaultSettings, readLocal, writeLocal } from "./config.js";
import { createPracticeView } from "./practice.js";
import { icon } from "./ui.js";

const pageNames = new Map([
  ["home", "编程学习平台"],
  ["teaching", "智能助教"],
  ["practice", "自主练习"],
  ["analytics", "学情分析"],
  ["sales", "课程咨询"],
]);
const main = document.querySelector("main");
const settingsDialog = document.querySelector("#settings");
const settingsForm = document.querySelector("#settings-form");
const connectionButton = document.querySelector("#open-settings");
const connectionFields = document.querySelector("#connection-fields");
const settingsError = document.querySelector("#settings-error");
const navigation = document.querySelectorAll(".site-nav a");
let settings = { ...defaultSettings, ...readLocal("settings", {}) };
let views;
let currentPage;

function resetViews() {
  const api = createClient(settings);
  const visitorId = readLocal("visitor", null) || crypto.randomUUID();
  writeLocal("visitor", visitorId);
  views = {
    teaching: createChatView("teaching", api, visitorId),
    sales: createChatView("sales", api, visitorId),
    practice: createPracticeView(api, settings),
    analytics: (container) => mountAnalytics(container, api),
  };
  connectionButton.dataset.mode = settings.mode;
  document.querySelector("#connection-label").textContent = settings.mode === "live" ? "联调模式" : "演示模式";
}

function showPage(moveFocus = true) {
  const requested = location.hash.slice(1);
  const page = pageNames.has(requested) ? requested : "home";
  const changed = page !== currentPage;
  document.title = `码帮智 · ${pageNames.get(page)}`;
  for (const link of navigation) {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (page === "home") {
    main.replaceChildren(document.querySelector("#home-view").content.cloneNode(true));
    main.querySelectorAll("[data-icon]").forEach((node) => { node.innerHTML = icon(node.dataset.icon); });
  } else {
    views[page](main);
  }
  currentPage = page;
  if (moveFocus && changed) {
    main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function updateConnectionFields() {
  const live = settingsForm.elements.mode.value === "live";
  connectionFields.hidden = !live;
  for (const name of ["baseUrl", "studentId", "courseIds"]) {
    settingsForm.elements[name].disabled = !live;
  }
  settingsForm.elements.baseUrl.required = live;
  settingsForm.elements.studentId.required = live;
}

connectionButton.addEventListener("click", () => {
  for (const [key, value] of Object.entries(settings)) {
    if (settingsForm.elements.namedItem(key)) settingsForm.elements[key].value = value;
  }
  settingsError.hidden = true;
  updateConnectionFields();
  settingsDialog.showModal();
});
document.querySelector("#close-settings").addEventListener("click", () => settingsDialog.close());
settingsForm.elements.mode.addEventListener("change", updateConnectionFields);
settingsForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const { mode, baseUrl, studentId, courseIds } = settingsForm.elements;
  const next = { ...settings, mode: mode.value };
  if (next.mode === "live") {
    try {
      const url = new URL(baseUrl.value.trim().replace(/\/+$/, ""));
      if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash || !studentId.value.trim()) {
        throw new Error("invalid settings");
      }
      next.baseUrl = url.href.replace(/\/+$/, "");
      next.studentId = studentId.value.trim();
      next.courseIds = courseIds.value.trim();
    } catch {
      settingsError.textContent = "请输入有效的 HTTP 或 HTTPS 后端地址及学员 ID。地址无需填写 /api/v1。";
      settingsError.hidden = false;
      return;
    }
  }
  const changed = Object.keys(next).some((key) => next[key] !== settings[key]);
  settings = next;
  writeLocal("settings", settings);
  settingsDialog.close();
  if (changed) {
    resetViews();
    showPage(false);
  }
});

document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  main.focus();
});
window.addEventListener("hashchange", () => showPage());
resetViews();
showPage(false);
