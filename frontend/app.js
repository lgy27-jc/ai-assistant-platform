import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { setupConsultation } from "./consultation.js";
import { salesCourses } from "./sales-courses.js";
import { courseCatalog } from "./course-catalog.js";
import { mountCourseShowcase } from "./course-showcase.js";
import { mountHomeHero } from "./home-hero.js";
import { enableLandingPaging } from "./landing-paging.js";
import { updateEntrance } from "./landing-motion.js";
import { newId, readLocal, resolveSettings, writeLocal } from "./config.js";
import { setupLogin, setupProfile } from "./account.js";
import { logout, token } from "./mbz-session.js";
import { mountMyCourses } from "./my-courses.js";
import { createPracticeView } from "./practice.js";
import { icon } from "./ui.js";

const pageNames = new Map([
  ["home", "编程学习平台"],
  ["courses", "全部课程"],
  ["center", "个人中心"],
  ["center/courses", "我的课程"],
  ["center/teaching", "智能助教"],
  ["center/practice", "自主练习"],
  ["center/chapter", "章节练习"],
  ["center/analytics", "学情分析"],
  ["center/profile", "用户信息"],
]);
const main = document.querySelector("main");
main.addEventListener("error", ({ target }) => {
  if (target.matches?.(".public-cover")) target.remove();
}, true);
const navigation = document.querySelectorAll(".site-nav a");
const consultation = setupConsultation();
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const settings = resolveSettings(readLocal("settings", null));
const publicApi = createClient(settings);
const visitorId = readLocal("visitor", null) || newId();
writeLocal("visitor", visitorId);
consultation.mount(createChatView("sales", publicApi, visitorId));

let currentPage;
let landing;
let landingPaging;
let courseShowcase;
let scrollFrame;
let highlightedPage;
let account;
let views;

// Rebuild views on account changes. Saved practice inputs belong to one account.
function setAccount(user) {
  account = user;
  views = null;
  if (!user) return;
  const api = createClient({
    ...settings,
    studentId: user.studentId,
    accessToken: user.accessToken,
    onUnauthorized() {
      if (account === user) signOut();
    },
  });
  const owner = user.memberId || user.studentId;
  views = {
    api,
    "center/courses": container => mountMyCourses(container, api, settings.baseUrl),
    "center/teaching": createChatView("teaching", api, visitorId),
    "center/practice": createPracticeView(api, "practice", owner, settings.baseUrl),
    "center/chapter": createPracticeView(api, "chapter_exam", owner, settings.baseUrl),
    "center/analytics": container => mountAnalytics(container, api),
  };
}

if (settings.mode === "demo") setAccount({ name: "演示学员", studentId: settings.studentId });
const loginDialog = setupLogin(publicApi, user => {
  setAccount(user);
  showPage();
}, () => {
  history.replaceState(null, "", `#${currentPage}`);
  consultation.setVisible(true);
  if (currentPage === "home") consultation.introduce("home");
});

function signOut() {
  logout();
  // Remove profile data saved by earlier versions. Browser settings are not proof of login.
  writeLocal("mbz-profile", null);
  writeLocal("mbz-study", null);
  writeLocal("settings", { mode: settings.mode, baseUrl: settings.baseUrl });
  setAccount(null);
  history.replaceState(null, "", "#home");
  showPage();
}

function renderCenter(page) {
  if (!main.querySelector(".center")) {
    main.replaceChildren(document.querySelector("#center-frame").content.cloneNode(true));
    setupProfile(main.querySelector(".center"), account, views.api, signOut);
  }
  main.querySelector(".center").dataset.view = page.split("/")[1];
  for (const link of main.querySelectorAll(".center-nav a")) {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  views[page](main.querySelector(".center-content"));
}

const isLanding = (page) => page === "home" || page === "courses";

function syncNavigation(page) {
  if (page === highlightedPage) return;
  if (page === "home") consultation.introduce("home");
  highlightedPage = page;
  document.title = `码聪学·${pageNames.get(page)}`;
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
      reducedMotion,
      onDetailClose() {
        if (location.hash.startsWith("#courses/")) history.replaceState(null, "", "#courses");
      },
    });
    mountHomeHero(landing.querySelector(".hero"), reducedMotion);
    landingPaging = enableLandingPaging(landing, reducedMotion);
  }
  if (landing.parentNode === main) return;
  main.replaceChildren(landing);
  trackLandingScroll();
}

function trackLandingScroll() {
  if (landing?.parentNode !== main || scrollFrame) return;
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = undefined;
    if (landing.parentNode !== main) return;
    const courses = landing.querySelector(".course-showcase");
    const coursesTop = courses.getBoundingClientRect().top;
    const headerBottom = document.querySelector(".site-header").getBoundingClientRect().bottom;
    const height = window.innerHeight - headerBottom;
    updateEntrance(landing.querySelector(".hero"), coursesTop - headerBottom, height);
    if (updateEntrance(courses, window.innerHeight - coursesTop, height)) courseShowcase.enter();
    syncNavigation(coursesTop < (window.innerHeight + headerBottom) / 2 ? "courses" : "home");
  });
}

function showPage(moveFocus = true) {
  landingPaging?.reset();
  const requested = location.hash.slice(1);
  const selectedCourse = [...salesCourses, ...courseCatalog].find(({ id }) => requested === `courses/${encodeURIComponent(id)}`);
  const destination = selectedCourse ? "courses" : requested;
  const legacyCenterPages = ["teaching", "practice", "analytics"];
  const route = legacyCenterPages.includes(destination)
    ? `center/${destination}`
    : pageNames.has(destination) ? destination : "home";
  const openProfile = route === "center/profile";
  const destinationPage = route === "center" || openProfile ? "center/analytics" : route;
  if (settings.mode === "live" && account && token() !== account.accessToken) setAccount(null);
  const locked = !isLanding(destinationPage) && !account;
  const page = locked ? (isLanding(currentPage) ? currentPage : "home") : destinationPage;
  if (!locked && requested && !selectedCourse && requested !== page) history.replaceState(null, "", `#${page}`);
  if (!locked) loginDialog.dismiss();
  const previous = currentPage;
  const changed = page !== previous;
  if (changed) main.querySelector("#user-info[open]")?.close();
  currentPage = page;
  document.body.classList.toggle("in-center", !isLanding(page));
  document.body.classList.remove("exam-focused");
  consultation.setVisible(isLanding(page) && !locked);
  syncKeyboard();
  // During a slide the visible section determines both the tab title and active link.
  if (!isLanding(previous) || !isLanding(page)) syncNavigation(page);
  if (isLanding(page)) {
    renderLanding();
  } else {
    courseShowcase?.showCourse();
    landing?.querySelectorAll(".in-view").forEach(section => section.classList.remove("in-view"));
    renderCenter(page);
    if (moveFocus && changed && !reducedMotion.matches) {
      main.querySelector(".center-content").animate?.(
        [{ opacity: 0.5, transform: "translateY(8px)" }, { opacity: 1, transform: "translateY(0)" }],
        { duration: 260, easing: "ease-out" },
      );
    }
  }
  main.querySelectorAll("[data-icon]:empty").forEach((node) => { node.innerHTML = icon(node.dataset.icon); });

  if (locked) {
    courseShowcase?.showCourse();
    loginDialog.open();
    return;
  }
  if (openProfile) main.querySelector(".profile-button").click();
  const smooth = moveFocus && !reducedMotion.matches && isLanding(previous);
  if (page === "courses") {
    if (!selectedCourse && moveFocus) main.querySelector("#courses-heading").focus({ preventScroll: true });
    if (changed || !selectedCourse) {
      landingPaging.goTo(page, smooth && !selectedCourse);
    }
  } else if (moveFocus && (changed || page === "home")) {
    if (changed) main.focus({ preventScroll: true });
    if (page === "home") landingPaging.goTo(page, smooth);
    else window.scrollTo(0, 0);
  }
  if (isLanding(page)) courseShowcase.showCourse(selectedCourse);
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
if (currentPage === "courses") consultation.introduce("courses");
