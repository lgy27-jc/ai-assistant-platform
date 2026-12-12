import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { setupConsultation } from "./consultation.js";
import { salesCourses } from "./sales-courses.js";
import { courseCatalog } from "./course-catalog.js";
import { enableParallax, mountCourseShowcase } from "./course-showcase.js";
import { defaultSettings, newId, readLocal, writeLocal } from "./config.js";
import { mountMyCourses } from "./my-courses.js";
import { createPracticeView } from "./practice.js";
import { formatDate, icon } from "./ui.js";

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
const navigation = document.querySelectorAll(".site-nav a");
const consultation = setupConsultation();
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const savedSettings = readLocal("settings", null);
const settings = { ...defaultSettings };
if (settings.mode === "live" && savedSettings?.mode === "live") {
  const { baseUrl, studentId } = savedSettings;
  if (typeof baseUrl === "string") settings.baseUrl = baseUrl.trim().replace(/\/+$/, "") || settings.baseUrl;
  if (typeof studentId === "string" && studentId.trim()) settings.studentId = studentId.trim();
}
const api = createClient(settings);
const visitorId = readLocal("visitor", null) || newId();
writeLocal("visitor", visitorId);
const views = {
  "center/courses": (container) => mountMyCourses(container, api, settings.baseUrl),
  "center/teaching": createChatView("teaching", api, visitorId),
  "center/practice": createPracticeView(api, "practice"),
  "center/chapter": createPracticeView(api, "chapter_exam"),
  "center/analytics": (container) => mountAnalytics(container, api),
};
consultation.mount(createChatView("sales", api, visitorId));

let currentPage;
let landing;
let courseShowcase;
let scrollFrame;

function setupProfile(frame) {
  const dialog = frame.querySelector("#user-info");
  const name = settings.mode === "demo" ? "演示学员" : "学员";
  frame.querySelector(".center-identity").textContent = `${name} · ${settings.studentId}`;
  dialog.querySelector(".profile-identity strong").textContent = name;
  dialog.querySelector(".profile-identity bdi").textContent = settings.studentId;

  const activity = dialog.querySelector(".profile-activity");
  let loading = false;
  frame.querySelector(".profile-button").addEventListener("click", async () => {
    dialog.showModal();
    if (loading) return;
    loading = true;
    activity.textContent = "正在加载学习记录…";
    try {
      const { profile } = await api.analytics();
      const rows = [
        ["book", "学习课程", Number.isFinite(profile.courseCount) ? `${profile.courseCount} 门` : "—"],
        ["play", "已学视频", Number.isFinite(profile.completedVideoCount) ? `${profile.completedVideoCount} 节` : "—"],
        ["history", "最近学习", formatDate(profile.lastActiveAt)],
      ];
      activity.innerHTML = `<dl>${rows.map(([symbol, label, value]) =>
        `<div><dt>${icon(symbol)}${label}</dt><dd>${value}</dd></div>`
      ).join("")}</dl>`;
    } catch {
      activity.textContent = "暂时无法获取学习记录。";
    } finally {
      loading = false;
    }
  });
}

function renderCenter(page) {
  if (!main.querySelector(".center")) {
    main.replaceChildren(document.querySelector("#center-frame").content.cloneNode(true));
    setupProfile(main.querySelector(".center"));
  }
  main.querySelector(".center").dataset.view = page.split("/")[1] || "overview";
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
  const outlineCourse = [...salesCourses, ...courseCatalog].find(({ id }) => requested === `courses/${encodeURIComponent(id)}`);
  const destination = outlineCourse ? "courses" : requested;
  const legacyCenterPages = ["teaching", "practice", "analytics"];
  const page = legacyCenterPages.includes(destination)
    ? `center/${destination}`
    : pageNames.has(destination) ? destination : "home";
  if (requested && !outlineCourse && requested !== page) history.replaceState(null, "", `#${page}`);
  const previous = currentPage;
  const changed = page !== previous;
  if (changed) main.querySelector("#user-info[open]")?.close();
  currentPage = page;
  document.body.classList.toggle("in-center", !isLanding(page));
  consultation.setVisible(isLanding(page));
  syncKeyboard();
  document.title = `码聪学 · ${pageNames.get(page)}`;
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
  const typing = document.activeElement?.matches(".center-content :is(textarea, input[type=text], input[type=search])");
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

showPage(false);
void consultation.introduce();
