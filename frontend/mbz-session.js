// Browser-side MBZ session, ported from the previous frontend for the new SPA.
// Token lives in the gj_token cookie (same name as the upstream site).
const ORIGIN = "https://www.mbz-edu.cn";
const COOKIE = "gj_token";

export function token() {
  const entry = document.cookie.split("; ").find(item => item.startsWith(`${COOKIE}=`));
  try {
    return entry ? decodeURIComponent(entry.slice(COOKIE.length + 1)) : "";
  } catch {
    return "";
  }
}

export function setToken(value) {
  const expiration = value ? "" : "; Max-Age=0";
  document.cookie = `${COOKIE}=${encodeURIComponent(value)}; Path=/; SameSite=Lax${expiration}`;
  return token() === value;
}

async function request(path, { body, authenticated = false } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (authenticated) {
    const value = token();
    if (!value) throw Object.assign(new Error("请先登录"), { unauthorized: true });
    headers.token = value;
  }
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
    const unauthorized = response.status === 401 || (authenticated &&
      ([20003, 20081].includes(Number(payload?.code)) ||
       /未登[录陆]|请(重新|先)?登[录陆]|登[录陆].{0,5}(过期|失效)|token.{0,12}(过期|无效|失效)/i.test(message)));
    throw Object.assign(new Error(message || "课程服务暂时不可用，请稍后重试。"), { unauthorized });
  }
  return payload;
}

export async function login(mobile, password) {
  const result = await request("/educenter/member/login", { body: { mobile, password } });
  const value = result.data?.token ?? result.token ??
    (typeof result.data === "string" ? result.data : "");
  if (typeof value !== "string" || !value.trim()) throw new Error("登录接口未返回有效令牌。");
  if (!setToken(value.trim())) {
    throw new Error("浏览器无法保存登录状态，请通过本地 HTTP 地址打开并允许 Cookie。");
  }
  return value.trim();
}

export async function profile() {
  const result = await request("/educenter/member/getMemberInfo", { authenticated: true });
  return result.data?.userInfo ?? result.data?.memberInfo ?? result.data?.member ??
    result.data?.user ?? result.data ?? {};
}

export async function study() {
  const result = await request("/educenter/member/getUcenterInfo", { authenticated: true });
  return result.data?.userInfo ?? result.data ?? result;
}

export function logout() {
  setToken("");
  return !token();
}

export function normalizeProfile(profile, mobile = "") {
  return {
    name: profile.nickname || profile.nickName || profile.name || profile.username || "学员",
    phone: profile.mobile || profile.phone || mobile || "",
    registeredAt: profile.gmtCreate || profile.createTime || "",
    avatar: profile.avatar || profile.headImg || profile.avatarUrl || "",
    vip: profile.isVip,
  };
}
