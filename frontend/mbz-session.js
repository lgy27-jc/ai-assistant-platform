const ORIGIN = "https://www.mbz-edu.cn";
const COOKIE = "gj_token";
const TAB_TOKEN = "mabangzhi:tab-token";
const REMEMBER_SECONDS = 7 * 24 * 60 * 60;

function rememberedToken() {
  try {
    const entry = document.cookie.split("; ").find(item => item.startsWith(`${COOKIE}=`));
    return entry ? decodeURIComponent(entry.slice(COOKIE.length + 1)) : "";
  } catch {
    return "";
  }
}

export function token() {
  try {
    return sessionStorage.getItem(TAB_TOKEN) || rememberedToken();
  } catch {
    return rememberedToken();
  }
}

function writeCookie(value) {
  const secure = location.protocol === "https:" ? "; Secure" : "";
  const maxAge = value ? REMEMBER_SECONDS : 0;
  document.cookie = `${COOKIE}=${encodeURIComponent(value)}; Path=/; SameSite=Lax${secure}; Max-Age=${maxAge}`;
}

// Only an explicit login can start the remember period. Restoring a login never renews it.
export function setToken(value, remember = false) {
  try {
    if (value && remember) {
      sessionStorage.removeItem(TAB_TOKEN);
      writeCookie(value);
    } else {
      if (rememberedToken()) writeCookie("");
      if (value) sessionStorage.setItem(TAB_TOKEN, value);
      else sessionStorage.removeItem(TAB_TOKEN);
    }
    return token() === value;
  } catch {
    return false;
  }
}

async function request(path, { body, accessToken } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.token = accessToken;
  let response;
  try {
    response = await fetch(ORIGIN + path, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "omit",
      signal: AbortSignal.timeout(12000),
    });
  } catch {
    throw new Error("无法连接课程服务，请检查网络后重试。");
  }
  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload || payload.success === false ||
      (payload.code != null && Number(payload.code) !== 20000)) {
    const message = typeof payload?.message === "string" ? payload.message : "";
    const unauthorized = response.status === 401 || (accessToken &&
      ([20003, 20081].includes(Number(payload?.code)) ||
       /未登[录陆]|请(重新|先)?登[录陆]|登[录陆].{0,5}(过期|失效)|token.{0,12}(过期|无效|失效)/i.test(message)));
    const reason = unauthorized ? "登录已过期，请重新登录。"
      : body && response.status < 500 ? "未能登录，请检查账号和密码或稍后重试。"
        : "课程服务暂时不可用，请稍后重试。";
    throw Object.assign(new Error(reason), { unauthorized });
  }
  return payload;
}

export async function login(mobile, password) {
  const result = await request("/educenter/member/login", { body: { mobile, password } });
  const value = result.data?.token ?? result.token ??
    (typeof result.data === "string" ? result.data : "");
  if (typeof value !== "string" || !value.trim()) throw new Error("未能登录，请稍后重试。");
  return value.trim();
}

export async function profile(accessToken) {
  if (!accessToken) throw Object.assign(new Error("请先登录"), { unauthorized: true });
  const result = await request("/educenter/member/getMemberInfo", { accessToken });
  return result.data?.userInfo ?? result.data?.memberInfo ?? result.data?.member ??
    result.data?.user ?? result.data ?? {};
}

export async function studyTimes(accessToken) {
  if (!accessToken) throw new Error("请先登录");
  const result = await request("/educenter/member/getUcenterInfo", { accessToken });
  const data = result.data?.userInfo ?? result.data ?? result;
  const times = ["dayStudyTime", "weekStudyTime", "monthStudyTime"].map(key => {
    const value = data?.[key];
    const seconds = typeof value === "string" && value.trim() ? Number(value) : value;
    return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
  });
  if (times.every(value => value === null)) throw new Error("暂无学习时长数据");
  return times;
}

export function logout() {
  return setToken("");
}

function avatarUrl(profile) {
  for (const value of [profile.avatar, profile.headImg, profile.avatarUrl]) {
    if (typeof value !== "string" || !value.trim()) continue;
    try {
      const url = new URL(value.trim(), ORIGIN);
      if (url.protocol === "https:" || url.protocol === "http:") return url.href;
    } catch {
      // A missing or malformed photo should not prevent login.
    }
  }
  return "";
}

export function normalizeProfile(profile, mobile = "") {
  const phone = String(profile.mobile || profile.phone || mobile || "").trim();
  const id = profile.id || profile.memberId;
  const memberId = typeof id === "string" || Number.isSafeInteger(id) ? String(id).trim() : "";
  const registered = String(profile.gmtCreate || profile.createTime || "").match(/^\d{4}-\d\d-\d\d/);
  return {
    name: profile.nickname || profile.nickName || profile.name || profile.username || "学员",
    studentId: phone || memberId,
    memberId,
    maskedPhone: phone.replace(/^(\+?86)?(1\d{2})\d{4}(\d{4})$/, "$1$2****$3"),
    registeredAt: registered?.[0] || "",
    avatar: avatarUrl(profile),
  };
}
