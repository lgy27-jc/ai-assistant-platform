import { salesCourses } from "./sales-courses.js";

export const publicCoursesById = new Map(salesCourses.map(course => [course.id, course]));

// The public MBZ catalog and the local practice fixtures use different course IDs.
// Artwork is keyed by direction so real courses still get the right illustration.
export const directionThemes = new Map([
  ["人工智能", {
    id: "c_python", english: "Artificial Intelligence", icon: "ai.svg",
    intro: "从 Transformer 的工作原理学起，练习微调大模型、构建知识图谱。把模型接入自己的资料库，做一个能查资料、回答问题的智能助手。",
  }],
  ["前端开发", {
    id: "c_frontend", english: "Frontend Development", icon: "frontend.svg",
    intro: "用 HTML 和 CSS 还原设计稿，再用 JavaScript 和 Vue 实现搜索、筛选和表单校验。让同一个网页在电脑和手机上都方便使用。",
  }],
  ["后端开发", {
    id: "c_java", english: "Backend Development", icon: "backend.svg",
    intro: "用 Java 和 Spring Boot 编写接口，学习用户认证、数据存储和服务部署。跟着实战项目，从登录到提交订单，搭建一套完整的业务系统。",
  }],
  ["数据库开发", {
    id: "c_db", english: "Database Development", icon: "database.svg",
    intro: "学习用 MySQL 设计数据表，用 SQL 查询和汇总数据，再通过 JDBC 连接 Java 程序。你可以把订单存入数据库，按月统计销售额，生成业务报表。",
  }],
]);

// Keep a course browsable even when its old subject ID no longer appears in the directory.
export function groupCourses(catalog) {
  const groups = new Map([...directionThemes.keys()].map(name => [name, []]));
  for (const course of catalog) {
    const name = course.direction || null;
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(course);
  }
  const directions = [];
  for (const [direction, items] of groups) {
    if (!items.length) continue;
    const theme = directionThemes.get(direction);
    const jobs = [...new Set(items.map(course => course.job).filter(Boolean))];
    directions.push({
      name: direction || "其他课程", unclassified: !direction, items, jobs,
      id: "general", english: "Courses",
      intro: `这里有 ${items.length} 门课程。点击封面，查看每门课的学习内容和时长。`,
      ...theme,
    });
  }
  return directions;
}

export function catalogArtwork(courseId) {
  const direct = courseCatalog.find(({ id }) => id === courseId);
  if (direct) return direct;
  const direction = publicCoursesById.get(courseId)?.direction;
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
