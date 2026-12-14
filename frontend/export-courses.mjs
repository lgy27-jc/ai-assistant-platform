// Export the public course snapshot shown on the landing page.
// Default source is the live mbz-edu.cn API; pass a SQLite path to export from a local cache.
// No SQLite file is served to the browser: output is always frontend/sales-courses.js.
import { writeFileSync } from "node:fs";

const BASE = "https://www.mbz-edu.cn";
const argument = process.argv[2];
const output = new URL("./sales-courses.js", import.meta.url);

function clean(value) {
  return String(value ?? "").replace(/<[^>]+>/g, " ")
    .replace(/&(?:nbsp|ensp|emsp);/g, " ").replace(/&ldquo;/g, "“").replace(/&rdquo;/g, "”")
    .replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
}

async function fromApi() {
  const subjectPayload = await (await fetch(`${BASE}/eduservice/subject/getAllSubject`)).json();
  const data = subjectPayload.data;
  const directions = Array.isArray(data) ? data : (data?.list ?? []);
  const parents = new Map();
  const labels = new Map();
  for (const direction of directions) {
    parents.set(String(direction.id), direction.title);
    for (const child of direction.children ?? []) {
      labels.set(`${direction.id}|${child.id}`, child.title);
    }
  }
  const page = await (await fetch(`${BASE}/eduservice/coursefront/getFrontCourseList/1/100/undefined`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  })).json();
  const items = page.data?.items ?? [];
  return items.map((course) => {
    const seconds = Number(course.duration ?? 0);
    return {
      id: String(course.id),
      direction: parents.get(String(course.subjectParentId)) ?? null,
      job: labels.get(`${course.subjectParentId}|${course.subjectId}`) ?? null,
      title: String(course.title ?? ""),
      cover: course.cover || null,
      lessonCount: Number(course.lessonNum) || null,
      description: course.description,
      minutes: Number.isFinite(seconds) && seconds > 0 ? Math.round(seconds / 60) : null,
    };
  });
}

function fromSqlite(path) {
  const { DatabaseSync } = requireSqlite();
  const db = new DatabaseSync(path, { readOnly: true });
  try {
    return db.prepare(`
      SELECT course_id AS id, direction, job, title, cover_url AS cover, description, duration_minutes AS minutes
      FROM course ORDER BY sort_order, course_id
    `).all();
  } finally {
    db.close();
  }
}

function requireSqlite() {
  // Kept dynamic so the default API mode works on Node versions without node:sqlite.
  return { DatabaseSync: globalThis.DatabaseSync ?? nodeSqlite() };
}

function nodeSqlite() {
  // eslint-disable-next-line no-undef
  return process.getBuiltinModule("node:sqlite").DatabaseSync;
}

const courses = argument ? fromSqlite(argument) : await fromApi();
if (!courses.length) throw new Error("课程表为空，未覆盖已有目录。");
const rows = courses.map(course => "  " + JSON.stringify({ ...course, description: clean(course.description) })).join(",\n");
writeFileSync(output,
  `// Generated from ${argument ? "local SQLite cache" : "mbz-edu.cn getAllSubject + getFrontCourseList"}. Keep course IDs as strings.\nexport const salesCourses = [\n${rows}\n];\n`);
console.log(`已导出 ${courses.length} 门课程，${courses.filter((c) => !c.direction || !c.job).length} 门分类不完整。`);
