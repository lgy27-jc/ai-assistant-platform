import { createClient } from "./api.js";
import { mountAnalytics } from "./analytics.js";
import { createChatView } from "./chat.js";
import { setupConsultation } from "./consultation.js";
import { salesCourses } from "./sales-courses.js";
import { courseCatalog } from "./course-catalog.js";
import { enableParallax, mountCourseShowcase } from "./course-showcase.js";
import { newId, readLocal, resolveSettings, writeLocal } from "./config.js";
import { logout, normalizeProfile, profile as fetchProfile, setToken, study as fetchStudy, token as mbzToken } from "./mbz-session.js";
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
  ["center/profile", "用户信息"],
]);
const main = document.querySelector("main");
const navigation = document.querySelectorAll(".site-nav a");
const consultation = setupConsultation();
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const settings = resolveSettings(readLocal("settings", null));
const api = createClient(settings);
const visitorId = readLocal("visitor", null) || newId();
writeLocal("visitor", visitorId);
const views = {
  "center/courses": (container) => mountMyCourses(container, api, settings.baseUrl),
  "center/teaching": createChatView("teaching", api, visitorId),
  "center/practice": createPracticeView(api, "practice"),
  "center/chapter": createPracticeView(api, "chapter_exam"),
  "center/analytics": (container) => mountAnalytics(container, api),
  "center/profile": null, // set below, needs local profile state
};
views["center/profile"] = mountProfile;
consultation.mount(createChatView("sales", api, visitorId));

let currentPage;
let landing;
let courseShowcase;
let scrollFrame;

let mbzUser = readLocal("mbz-profile", null);

function clearAuthState() {
  logout();
  settings.token = "";
  const saved = { ...settings };
  delete saved.token;
  writeLocal("settings", saved);
  localStorage.removeItem("mabangzhi:mbz-profile");
  localStorage.removeItem("mabangzhi:mbz-study");
  mbzUser = null;
  renderIdentity();
}

settings.onUnauthorized = () => {
  clearAuthState();
  if (location.hash !== "#center/profile") location.hash = "#center/profile";
  else renderCenter("center/profile");
};

function renderIdentity() {
  const frame = main.querySelector(".center");
  if (!frame) return;
  const identity = frame.querySelector(".center-identity");
  const logoutButton = frame.querySelector('[data-action="logout"]');
  const loggedIn = Boolean(settings.token || mbzUser);
  const name = mbzUser?.name || (settings.mode === "demo" ? "演示学员" : loggedIn ? "学员" : "未登录");
  const account = mbzUser?.phone || "";
  identity.textContent = loggedIn
    ? (account ? `${name} · ${account}` : name)
    : `${name} · 点击用户信息登录`;
  logoutButton.hidden = !loggedIn;
}

async function refreshProfile() {
  // 兼容旧会话：token 只在 cookie 里时迁到 settings，供 API 请求使用。
  if (!settings.token && mbzToken()) {
    settings.token = mbzToken();
    writeLocal("settings", settings);
  }
  if (!settings.token) return;
  if (!mbzToken()) setToken(settings.token);
  try {
    const previousStudentId = settings.studentId;
    const identity = await api.me();
    settings.studentId = identity.studentId;
    writeLocal("settings", settings);
    const result = normalizeProfile(await fetchProfile(), mbzUser?.phone || "");
    mbzUser = {
      ...result,
      name: identity.nickname || result.name,
      studentId: identity.studentId,
      vip: result.vip ?? mbzUser?.vip,
    };
    writeLocal("mbz-profile", mbzUser);
    const study = await fetchStudy().catch(() => null);
    if (study) writeLocal("mbz-study", study);
    if (previousStudentId !== identity.studentId
        && currentPage?.startsWith("center/")
        && currentPage !== "center/profile") {
      renderCenter(currentPage);
    }
  } catch (error) {
    if (error.status === 401 || error.unauthorized) {
      clearAuthState();
    }
  }
  renderIdentity();
}

function signOut() {
  clearAuthState();
  if (location.hash !== "#center/profile") location.hash = "#center/profile";
  else renderCenter("center/profile");
}

function mountProfile(container) {
  const user = mbzUser;
  if (!user) {
    container.innerHTML = `<section class="panel profile-card">
      <div class="panel-header"><h2>登录码帮主学院</h2></div>
      <form class="profile-login">
        <label>手机号<input name="mobile" type="tel" inputmode="tel" autocomplete="username" required></label>
        <label>密码<input name="password" type="password" autocomplete="current-password" required></label>
        <p class="notice" role="alert" hidden></p>
        <button class="button primary" type="submit">登录</button>
      </form>
    </section>`;
    const form = container.querySelector(".profile-login");
    const errorNode = form.querySelector(".notice");
    form.addEventListener("submit", async event => {
      event.preventDefault();
      errorNode.hidden = true;
      const mobile = form.elements.mobile.value.trim();
      const password = form.elements.password.value;
      const submit = form.querySelector('[type="submit"]');
      submit.disabled = true;
      submit.textContent = "登录中…";
      try {
        const auth = await api.login(mobile, password);
        if (!auth?.token || !auth?.studentId) {
          throw new Error("登录响应缺少 token 或 studentId，请稍后重试。");
        }
        setToken(auth.token);
        const profile = normalizeProfile(
          await fetchProfile().catch(() => ({})),
          mobile,
        );
        mbzUser = {
          ...profile,
          name: auth.nickname || profile.name,
          studentId: auth.studentId,
        };
        writeLocal("mbz-profile", mbzUser);
        writeLocal("mbz-study", await fetchStudy().catch(() => null));
        settings.token = auth.token;
        settings.studentId = auth.studentId;
        writeLocal("settings", settings);
        location.reload();
      } catch (error) {
        errorNode.textContent = error.message;
        errorNode.hidden = false;
      } finally {
        submit.disabled = false;
        submit.textContent = "登录";
      }
    });
    return;
  }

  container.innerHTML = `<div class="profile-page">
    <section class="panel profile-card">
      <div class="panel-header"><h2>你的基本信息</h2></div>
      <form class="profile-edit">
        <label>昵称<input name="nickname" value="${escapeAttr(user.name)}" maxlength="40"></label>
        <label>电话<input name="phone" value="${escapeAttr(user.phone)}" maxlength="40"></label>
        <label>注册日期<input value="${escapeAttr(user.registeredAt || '')}" disabled></label>
        <p class="notice" role="status" hidden></p>
        <button class="button primary" type="submit">保存修改</button>
      </form>
    </section>
    <section class="panel profile-card">
      <div class="panel-header"><h2>学习状态</h2></div>
      <div class="profile-activity" role="status"><p class="empty-state">正在加载学习记录…</p></div>
    </section>
  </div>`;

  const form = container.querySelector(".profile-edit");
  const noticeNode = form.querySelector(".notice");
  form.addEventListener("submit", event => {
    event.preventDefault();
    mbzUser = {
      ...mbzUser,
      name: form.elements.nickname.value.trim() || mbzUser.name,
      phone: form.elements.phone.value.trim() || mbzUser.phone,
    };
    writeLocal("mbz-profile", mbzUser);
    // 电话只是展示信息；登录身份以 token 解析出的 studentId 为准。
    noticeNode.textContent = "已保存到本浏览器。";
    noticeNode.hidden = false;
    renderIdentity();
  });

  const activity = container.querySelector(".profile-activity");
  void api.analytics().then(({ profile }) => {
    const rows = [
      ["book", "学习课程", Number.isFinite(profile.courseCount) ? `${profile.courseCount} 门` : "—"],
      ["play", "已学视频", Number.isFinite(profile.completedVideoCount) ? `${profile.completedVideoCount} 节` : "—"],
      ["history", "最近学习", formatDate(profile.lastActiveAt)],
    ];
    activity.innerHTML = `<dl>${rows.map(([symbol, label, value]) =>
      `<div><dt>${icon(symbol)}${label}</dt><dd>${value}</dd></div>`
    ).join("")}</dl>`;
  }).catch(() => {
    activity.innerHTML = '<p class="empty-state">暂时无法获取学习记录。</p>';
  });
}

function escapeAttr(value) {
  return String(value ?? "").replace(/&/g, "&amp;").replace(/"/g, "&quot;")
    .replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function renderCenter(page) {
  if (!main.querySelector(".center")) {
    main.replaceChildren(document.querySelector("#center-frame").content.cloneNode(true));
    main.querySelector(".center").addEventListener("click", event => {
      if (event.target.closest('[data-action="logout"]')) signOut();
    });
  }
  main.querySelector(".center").dataset.view = page.split("/")[1] || "overview";
  for (const link of main.querySelectorAll(".center-nav a, .profile-button")) {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  renderIdentity();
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
renderIdentity();
void refreshProfile();
void consultation.introduce();
