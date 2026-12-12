import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { setupConsultation } from "./consultation.js";
import { defaultSettings, readLocal, writeLocal } from "./config.js";
import { createPracticeView } from "./practice.js";
import { icon } from "./ui.js";

const pageNames = new Map([
  ["home", "编程学习平台"],
  ["center", "个人中心"],
  ["center/teaching", "智能助教"],
  ["center/practice", "自主练习"],
  ["center/analytics", "学情分析"],
]);
const main = document.querySelector("main");
const settingsDialog = document.querySelector("#settings");
const settingsForm = document.querySelector("#settings-form");
const connectionFields = document.querySelector("#connection-fields");
const settingsError = document.querySelector("#settings-error");
const navigation = document.querySelectorAll(".site-nav a");
const consultation = setupConsultation();
let settings = { ...defaultSettings, ...readLocal("settings", {}) };
let views;
let currentPage;

function resetViews() {
  const api = createClient(settings.mode === "demo" ? defaultSettings : settings);
  const visitorId = readLocal("visitor", null) || crypto.randomUUID();
  writeLocal("visitor", visitorId);
  views = {
    "center/teaching": createChatView("teaching", api, visitorId),
    "center/practice": createPracticeView(api, settings),
    "center/analytics": (container) => mountAnalytics(container, api),
  };
  consultation.mount(createChatView("sales", api, visitorId));
}

function renderCenter(page) {
  const previousFrame = main.querySelector(".center");
  if (!previousFrame) main.replaceChildren(document.querySelector("#center-frame").content.cloneNode(true));
  const mode = settings.mode === "demo" ? "演示学员" : "联调学员";
  const studentId = settings.mode === "demo" ? defaultSettings.studentId : settings.studentId;
  main.querySelector(".center-identity").textContent = `${mode} · ${studentId}`;
  for (const link of main.querySelectorAll(".center-nav a")) {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const content = main.querySelector(".center-content");
  if (page === "center") {
    content.replaceChildren(document.querySelector("#center-overview").content.cloneNode(true));
  } else {
    views[page](content);
  }
}

function showPage(moveFocus = true) {
  const requested = location.hash.slice(1);
  const legacyCenterPages = ["teaching", "practice", "analytics"];
  const page = legacyCenterPages.includes(requested)
    ? `center/${requested}`
    : pageNames.has(requested) ? requested : "home";
  if (requested && requested !== page) history.replaceState(null, "", `#${page}`);
  const changed = page !== currentPage;
  document.title = `码帮智 · ${pageNames.get(page)}`;
  for (const link of navigation) {
    if (link.hash === (page === "home" ? "#home" : "#center")) {
      link.setAttribute("aria-current", page === "home" || page === "center" ? "page" : "location");
    } else {
      link.removeAttribute("aria-current");
    }
  }
  if (page === "home") {
    main.replaceChildren(document.querySelector("#home-view").content.cloneNode(true));
  } else {
    renderCenter(page);
  }
  main.querySelectorAll("[data-icon]:empty").forEach((node) => { node.innerHTML = icon(node.dataset.icon); });
  currentPage = page;
  if (moveFocus && changed) {
    main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
  if (requested === "sales") consultation.open();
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

main.addEventListener("click", ({ target }) => {
  if (!target.closest("[data-open-settings]")) return;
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
void consultation.introduce();
