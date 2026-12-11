export const defaultSettings = {
  mode: "demo",
  baseUrl: "http://127.0.0.1:8000",
  studentId: "stu_1",
  courseIds: "",
};

export const courses = {
  c_python: "Python 基础",
  c_java: "Java 后端",
  c_frontend: "Web 前端",
  c_db: "数据库基础",
};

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
