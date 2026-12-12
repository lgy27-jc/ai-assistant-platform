import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { setupConsultation } from "./consultation.js";
import { courseCatalog } from "./course-catalog.js";
import { enableParallax, mountCourseShowcase } from "./course-showcase.js";
import { defaultSettings, newId, readLocal, writeLocal } from "./config.js";
import { mountMyCourses } from "./my-courses.js";
import { createPracticeView } from "./practice.js";
import { icon } from "./ui.js";

const pageNames = new Map([
  ["home", "编程学习平台"],
  ["courses", "课程展示"],
  ["center", "个人中心"],
  ["center/courses", "我的课程"],
  ["center/teaching", "智能助教"],
  ["center/practice", "自主练习"],
  ["center/chapter", "章节练习"],
  ["center/analytics", "学情分析"],
]);
const main = document.querySelector("main");
const settingsDialog = document.querySelector("#settings");
const settingsForm = document.querySelector("#settings-form");
const connectionFields = document.querySelector("#connection-fields");
const settingsError = document.querySelector("#settings-error");
const navigation = document.querySelectorAll(".site-nav a");
const consultation = setupConsultation();
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let settings = { ...defaultSettings, ...readLocal("settings", {}) };
let views;
let currentPage;
let landing;
let courseShowcase;
let scrollFrame;

function resetViews() {
  const api = createClient(settings.mode === "demo" ? defaultSettings : settings);
  const visitorId = readLocal("visitor", null) || newId();
  writeLocal("visitor", visitorId);
  views = {
    "center/courses": (container) => mountMyCourses(container, api, settings.baseUrl),
    "center/teaching": createChatView("teaching", api, visitorId),
    "center/practice": createPracticeView(api, settings, "practice"),
    "center/chapter": createPracticeView(api, settings, "chapter_exam"),
    "center/analytics": (container) => mountAnalytics(container, api),
  };
  consultation.mount(createChatView("sales", api, visitorId));
}

function renderCenter(page) {
  const previousFrame = main.querySelector(".center");
  if (!previousFrame) main.replaceChildren(document.querySelector("#center-frame").content.cloneNode(true));
  main.querySelector(".center").dataset.view = page.split("/")[1] || "overview";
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

const isLanding = (page) => page === "home" || page === "courses";

function highlightNavigation(page) {
  const section = isLanding(page) ? page : "center";
  for (const link of navigation) {
    if (link.hash === `#${section}`) link.setAttribute("aria-current", section === page ? "page" : "location");
    else link.removeAttribute("aria-current");
  }
}

function renderLanding() {
  if (!landing) {
    landing = document.createElement("div");
    landing.append(document.querySelector("#home-view").content.cloneNode(true));
    const courseSection = landing.querySelector(".course-showcase");
    courseShowcase = mountCourseShowcase(courseSection, {
      consultAbout: consultation.consultAbout,
      onOutlineClose() {
        if (location.hash.startsWith("#courses/")) history.replaceState(null, "", "#courses");
      },
    });
    enableParallax(landing.querySelector(".hero"));
  }
  if (landing.parentNode === main) return;
  main.replaceChildren(landing);
}

function trackLandingScroll() {
  if (landing?.parentNode !== main || scrollFrame) return;
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = undefined;
    if (landing.parentNode !== main) return;
    const coursesTop = landing.querySelector(".course-showcase").getBoundingClientRect().top;
    highlightNavigation(coursesTop <= window.innerHeight * 0.4 ? "courses" : "home");
  });
}

function showPage(moveFocus = true) {
  const requested = location.hash.slice(1);
  const outlineCourse = courseCatalog.find(({ id }) => requested === `courses/${id}`);
  const destination = outlineCourse ? "courses" : requested;
  const legacyCenterPages = ["teaching", "practice", "analytics"];
  const page = legacyCenterPages.includes(destination)
    ? `center/${destination}`
    : pageNames.has(destination) ? destination : "home";
  if (requested && !outlineCourse && requested !== page) history.replaceState(null, "", `#${page}`);
  const previous = currentPage;
  const changed = page !== previous;
  currentPage = page;
  document.body.classList.toggle("in-center", !isLanding(page));
  syncKeyboard();
  document.title = `码帮智 · ${pageNames.get(page)}`;
  highlightNavigation(page);
  if (isLanding(page)) {
    renderLanding();
  } else {
    courseShowcase?.showOutline();
    renderCenter(page);
    if (moveFocus && changed && !reducedMotion.matches) {
      main.querySelector(".center-content").animate?.(
        [{ opacity: 0.5, transform: "translateY(8px)" }, { opacity: 1, transform: "translateY(0)" }],
        { duration: 260, easing: "ease-out" },
      );
    }
  }
  main.querySelectorAll("[data-icon]:empty").forEach((node) => { node.innerHTML = icon(node.dataset.icon); });

  const smooth = moveFocus && !reducedMotion.matches && isLanding(previous);
  if (page === "courses") {
    if (!outlineCourse && moveFocus) main.querySelector("#courses-heading").focus({ preventScroll: true });
    if (changed || !outlineCourse) {
      main.querySelector(".course-showcase").scrollIntoView({ behavior: smooth && !outlineCourse ? "smooth" : "auto" });
    }
  } else if (moveFocus && (changed || page === "home")) {
    if (changed) main.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: smooth && page === "home" ? "smooth" : "auto" });
  }
  if (isLanding(page)) courseShowcase.showOutline(outlineCourse?.id);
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
document.addEventListener("click", (event) => {
  const jump = event.target.closest('a[href="#home"], a[href="#courses"]');
  if (!jump || jump.hash !== location.hash || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  showPage();
});
window.addEventListener("hashchange", () => showPage());
window.addEventListener("scroll", trackLandingScroll, { passive: true });
window.addEventListener("resize", trackLandingScroll);

// Virtual keyboards may shrink only the visual viewport on mobile browsers.
function syncKeyboard() {
  const view = window.visualViewport;
  const typing = document.activeElement?.matches(".center-content textarea, .center-content input[type=text]");
  // Keep the button under the finger while focus moves from the field to Send.
  const editing = typing || document.body.classList.contains("typing");
  const keyboard = editing && document.body.classList.contains("in-center")
    && view?.scale === 1 && window.innerHeight - view.height > 110;
  document.body.classList.toggle("typing", Boolean(keyboard));
  if (keyboard) {
    document.body.style.setProperty("--typing-height", `${view.height}px`);
    if (typing) document.activeElement.scrollIntoView({ block: "nearest" });
  } else {
    document.body.style.removeProperty("--typing-height");
  }
}
window.visualViewport?.addEventListener("resize", syncKeyboard);
document.addEventListener("focusin", syncKeyboard);

resetViews();
showPage(false);
void consultation.introduce();
