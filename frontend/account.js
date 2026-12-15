import { UserFacingError, userMessage } from "./api.js";
import { logout, normalizeProfile, profile, setToken, studyTimes, token } from "./mbz-session.js";
import { enableBackdropClose, escape, formatDate, formatPercent, icon, loadingIndicator, studyTime } from "./ui.js";

export function setupLogin(api, onSuccess, onCancel) {
  const dialog = document.querySelector("#center-login");
  const form = dialog.querySelector("form");
  const error = form.querySelector(".notice");
  const submit = form.querySelector('[type="submit"]');
  const close = dialog.querySelector("[data-close]");
  const heading = dialog.querySelector("#login-heading");
  const restoreStatus = dialog.querySelector(".login-restore");
  restoreStatus.innerHTML = loadingIndicator("inline");
  close.querySelector("[data-icon]").innerHTML = icon("close");
  let attempt = 0;
  let restoreTimer;

  function showLogin(restoring = false) {
    clearTimeout(restoreTimer);
    restoreTimer = undefined;
    form.hidden = restoring;
    heading.textContent = restoring ? "正在登录" : "登录个人中心";
    restoreStatus.hidden = !restoring;
    if (!dialog.open) dialog.showModal();
    if (restoring) heading.focus({ preventScroll: true });
  }

  function busy(label) {
    submit.textContent = label || "登录";
    for (const control of form.elements) control.disabled = Boolean(label);
  }

  function dismiss() {
    if (!dialog.open && restoreTimer === undefined) return;
    attempt++;
    clearTimeout(restoreTimer);
    restoreTimer = undefined;
    if (dialog.open) dialog.close();
    form.reset();
    busy("");
    error.hidden = true;
  }

  // Keep a cancelled request from saving its token or opening a different account.
  async function authenticate(existingToken) {
    const id = ++attempt;
    const mobile = form.elements.mobile.value.trim();
    const remember = form.elements.remember.checked;
    let account;
    error.hidden = true;
    busy("登录中…");
    try {
      const identity = existingToken
        ? await api.me(existingToken)
        : await api.login(mobile, form.elements.password.value);
      if (id !== attempt) return;
      const accessToken = existingToken || identity.token;
      if (!identity.studentId || !accessToken) throw new UserFacingError("未获取到学员信息，请重新登录。");
      const details = await profile(accessToken).catch(() => ({}));
      if (id !== attempt) return;
      const user = normalizeProfile({ nickname: identity.nickname, ...details }, mobile);
      if (existingToken ? token() !== existingToken : !setToken(accessToken, remember)) {
        throw new UserFacingError("登录状态未能保存，请允许浏览器使用网站存储后重试。");
      }
      account = { ...user, studentId: identity.studentId, accessToken };
    } catch (failure) {
      if (id !== attempt) return;
      if (existingToken && failure.unauthorized && token() === existingToken) logout();
      error.textContent = existingToken && failure.unauthorized ? "登录已过期，请重新登录。"
        : userMessage(failure, "登录暂时不可用，请稍后重试。");
      error.hidden = false;
      busy("");
      form.elements.password.value = "";
      if (existingToken) showLogin();
      (mobile ? form.elements.password : form.elements.mobile).focus();
      return;
    }
    dismiss();
    onSuccess(account);
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!submit.disabled) void authenticate();
  });
  function cancel() {
    dismiss();
    onCancel();
  }
  enableBackdropClose(dialog, cancel);
  close.addEventListener("click", cancel);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    cancel();
  });
  return {
    open() {
      if (dialog.open || restoreTimer !== undefined) return;
      const saved = token();
      if (!saved) return showLogin();
      // Fast restores go straight to the requested page without flashing a dialog.
      restoreTimer = setTimeout(() => showLogin(true), 200);
      void authenticate(saved);
    },
    dismiss,
  };
}

function profileRow(symbol, label, value) {
  return `<div><dt>${icon(symbol)}${label}</dt><dd>${escape(value)}</dd></div>`;
}

export function setupProfile(frame, user, api, onLogout) {
  const dialog = frame.querySelector("#user-info");
  for (const avatar of frame.querySelectorAll(".account-avatar")) {
    avatar.innerHTML = icon("user");
    if (!user.avatar) continue;
    const photo = new Image();
    photo.alt = "";
    photo.referrerPolicy = "no-referrer";
    photo.addEventListener("load", () => avatar.replaceChildren(photo), { once: true });
    photo.src = user.avatar;
  }

  enableBackdropClose(dialog);
  const account = user.maskedPhone || user.memberId || user.studentId;
  frame.querySelector(".center-identity").textContent = `${user.name} · ${account}`;
  dialog.querySelector(".profile-identity strong").textContent = user.name;
  dialog.querySelector(".profile-account").textContent = `${user.maskedPhone ? "手机号" : "学员 ID"}　${account}`;
  dialog.querySelector(".profile-details").innerHTML = [
    user.memberId && user.memberId !== account && profileRow("user", "学员 ID", user.memberId),
    user.registeredAt && profileRow("calendar", "注册日期", user.registeredAt),
  ].filter(Boolean).join("");
  dialog.querySelector(".profile-actions").hidden = !user.accessToken;
  dialog.querySelector('[data-action="logout"]').addEventListener("click", onLogout);

  // The academy and practice service can be reached independently.
  function section(node, label, content) {
    async function load() {
      if (node.getAttribute("aria-busy") === "true") return;
      node.setAttribute("aria-busy", "true");
      node.innerHTML = loadingIndicator("inline");
      try {
        node.innerHTML = await content();
      } catch {
        node.innerHTML = `<div class="profile-retry">${label}暂时无法加载<button type="button">重试</button></div>`;
      } finally {
        node.removeAttribute("aria-busy");
      }
    }
    node.addEventListener("click", event => { if (event.target.closest("button")) void load(); });
    return load;
  }

  const study = dialog.querySelector(".profile-study");
  study.hidden = !user.accessToken;
  const loadStudy = section(study.querySelector('[role="status"]'), "学习时长", async () => {
    const times = await studyTimes(user.accessToken);
    return `<dl>${["今日", "本周", "本月"].map((period, i) =>
      `<div><dt>${period}</dt><dd>${studyTime(times[i])}</dd></div>`
    ).join("")}</dl>`;
  });
  const loadActivity = section(dialog.querySelector(".profile-activity"), "课程与练习记录", async () => {
    const { profile } = await api.analytics();
    const rows = [
      profileRow("book", "已购课程", Number.isFinite(profile.courseCount) ? `${profile.courseCount} 门` : "暂无"),
      profileRow("play", "课程总课时", Number.isFinite(profile.totalVideoCount) ? `${profile.totalVideoCount} 节` : "暂无"),
      Number.isFinite(profile.overallAccuracy) && profileRow("target", "总体正确率", formatPercent(profile.overallAccuracy)),
      profileRow("history", "最近练习", profile.lastActiveAt ? formatDate(profile.lastActiveAt) : "暂无交卷记录"),
    ];
    return `<dl>${rows.filter(Boolean).join("")}</dl>`;
  });
  frame.querySelector(".profile-button").addEventListener("click", () => {
    dialog.showModal();
    if (!study.hidden) void loadStudy();
    void loadActivity();
  });
}
