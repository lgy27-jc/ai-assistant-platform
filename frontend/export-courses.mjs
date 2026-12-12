// Run manually after the sales catalog is refreshed. No SQLite files are served to the browser.
import { writeFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

const source = process.argv[2] || new URL("../contexts/sales_assistant/sales-demo.db", import.meta.url);
const db = new DatabaseSync(source, { readOnly: true });
try {
  const courses = db.prepare(`
    SELECT course_id AS id, direction, job, title, description, duration_minutes AS minutes
    FROM course ORDER BY sort_order, course_id
  `).all();
  if (!courses.length) throw new Error("课程表为空，未覆盖已有目录。");
  const rows = courses.map(course => "  " + JSON.stringify(course)).join(",\n");
  writeFileSync(new URL("./sales-courses.js", import.meta.url),
    `// Generated from sales-demo.db by export-courses.mjs. Keep course IDs as strings.\nexport const salesCourses = [\n${rows}\n];\n`);
  console.log(`已导出 ${courses.length} 门课程，${courses.filter(c => !c.direction || !c.job).length} 门分类不完整。`);
} finally {
  db.close();
}
