export function resolveSettings(saved, site = globalThis.location) {
  const preview = site?.port === "5173";
  const settings = {
    mode: "live",
    baseUrl: preview ? `${site.protocol}//${site.hostname}:8000` : site?.origin ?? "http://127.0.0.1:8000",
    studentId: "stu_1",
    token: "",
  };
  if (settings.mode !== "live" || saved?.mode !== "live") return settings;

  // The local preview always uses the project's FastAPI port, even with old browser settings.
  if (!preview && typeof saved.baseUrl === "string") {
    settings.baseUrl = saved.baseUrl.trim().replace(/\/+$/, "") || settings.baseUrl;
  }
  if (typeof saved.studentId === "string" && saved.studentId.trim()) settings.studentId = saved.studentId.trim();
  if (typeof saved.token === "string" && saved.token.trim()) settings.token = saved.token.trim();
  return settings;
}

export const defaultSettings = resolveSettings();

export const courses = {
  c_python: "Python 基础",
  c_java: "Java 后端",
  c_frontend: "Web 前端",
  c_db: "数据库基础",
};

// Phones previewing the app over a local HTTP address may lack randomUUID.
export function newId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (n) => n.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

const sessionStorageFallback = new Map();

export function readLocal(key, fallback) {
  try {
    return sessionStorageFallback.get(key) ?? JSON.parse(localStorage.getItem(`mabangzhi:${key}`)) ?? fallback;
  } catch {
    return sessionStorageFallback.get(key) ?? fallback;
  }
}

export function writeLocal(key, value) {
  try {
    localStorage.setItem(`mabangzhi:${key}`, JSON.stringify(value));
    sessionStorageFallback.delete(key);
  } catch {
    sessionStorageFallback.set(key, value);
  }
}
