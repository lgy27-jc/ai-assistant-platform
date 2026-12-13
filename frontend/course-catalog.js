import { salesCourses } from "./sales-courses.js";

// The public MBZ catalog and the local practice fixtures use different course IDs.
// Artwork is keyed by direction so real courses still get the right illustration.
export const directionThemes = new Map([
  ["人工智能", { id: "c_python", english: "Artificial Intelligence" }],
  ["前端开发", { id: "c_frontend", english: "Frontend Development" }],
  ["后端开发", { id: "c_java", english: "Backend Development" }],
  ["数据库开发", { id: "c_db", english: "Database Development" }],
]);

export function showcaseArtwork(direction) {
  const theme = directionThemes.get(direction);
  const art = courseCatalog.find(({ id }) => id === theme?.id);
  return art ? { ...theme, image: art.image } : { id: "general", image: "learning-hero.webp" };
}

export function catalogArtwork(courseId) {
  const direct = courseCatalog.find(({ id }) => id === courseId);
  if (direct) return direct;
  const direction = salesCourses.find(({ id }) => id === courseId)?.direction;
  const theme = directionThemes.get(direction);
  return theme ? courseCatalog.find(({ id }) => id === theme.id) : undefined;
}

export const courseCatalog = [
  {
    id: "c_python",
    image: "course-python.webp",
    portrait: "python-portrait.webp",
    english: "Python Fundamentals",
    description: "第一段程序，从一行 print 开始。用列表记下分数，用循环算出平均值，再把重复的步骤写成函数。",
    topics: ["变量与数据类型", "循环与流程控制", "函数与异常处理"],
    question: "我想了解 Python 基础课程。",
  },
  {
    id: "c_frontend",
    image: "course-web.webp",
    portrait: "web-portrait.webp",
    english: "Web Development",
    description: "把一张设计稿变成能用的网页。用 HTML 搭结构，给它加上随屏幕变化的 CSS 布局，再让按钮响应点击。",
    topics: ["页面结构", "响应式布局", "浏览器交互"],
    question: "我想了解 Web 前端课程。",
  },
  {
    id: "c_java",
    image: "course-java.webp",
    portrait: "java-portrait.webp",
    english: "Java Backend Development",
    description: "按下提交按钮后，服务器做了什么？从 Java 的类与对象学起，跟着一次请求，读懂数据如何传到后端、再返回页面。",
    topics: ["Java 语法", "面向对象", "后端请求与响应"],
    question: "我想了解 Java 后端课程。",
  },
  {
    id: "c_db",
    image: "course-database.webp",
    portrait: "database-portrait.webp",
    english: "Database Fundamentals",
    description: "一张成绩表，能回答多少问题？用 SQL 筛选记录、排序，再按课程分组，算出每门课的平均分。",
    topics: ["数据表与字段", "SQL 查询与筛选", "排序与汇总"],
    question: "我想了解数据库基础课程。",
  },
];
