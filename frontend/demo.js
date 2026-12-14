import { salesCourses } from "./sales-courses.js";
import { isGraded, scoreRate } from "./result-summary.js";
import { courseCatalog } from "./course-catalog.js";
import { courses, defaultSettings, newId, readLocal, writeLocal } from "./config.js";

const videosByCourse = {
  c_python: [
    ["v_py_1", "ch_py_1", "变量与数据类型", 24, "Python 中的 int、float、str、bool 与列表。"],
    ["v_py_2", "ch_py_1", "运算符与流程控制", 26, "使用 if、for 和 range 控制程序流程。"],
    ["v_py_3", "ch_py_2", "函数与异常处理", 25, "函数参数、返回值与 try / except。"],
    ["v_py_4", "ch_py_2", "类、继承与多态", 29, "子类重写方法，同一接口可以有不同实现。"],
  ],
  c_frontend: [
    ["v_fe_1", "ch_fe_1", "HTML、CSS 与交互基础", 48, "使用语义化 HTML、CSS 布局和 JavaScript 事件。"],
  ],
};

const chapterTitles = {
  ch_py_1: "变量、类型与流程控制",
  ch_py_2: "函数、异常与面向对象",
  ch_fe_1: "Web 前端基础",
};

const pythonSet = [
  {
    type: "indefinite", points: 40,
    stem: "下列哪些是 Python 的内置数据类型？",
    options: ["int", "list", "arraylist", "str"],
    referenceAnswer: [0, 1, 3], reference: "A、B、D",
    explanation: "int、list 和 str 是 Python 内置类型。arraylist 不是 Python 的内置类型。",
  },
  {
    type: "essay", points: 40, stem: "解释 for 循环中 range(3) 会产生哪些值。",
    referenceAnswer: "0、1、2", reference: "0、1、2",
    keywords: ["0", "1", "2"], explanation: "range 默认从 0 开始，终点 3 不包含在结果中。",
  },
  {
    type: "code", points: 10, stem: "补全表达式，返回列表的元素个数。",
    code: "items = [2, 4, 6]\ncount = ____\nprint(count)",
    blanks: 1, referenceAnswer: ["len(items)"], reference: "len(items)",
    explanation: "len 返回序列中元素的个数。",
  },
  {
    type: "scenario", points: 10, stem: "怎样避免程序因输入 abc 而退出？",
    scenario: "程序用 int(value) 将用户输入转换为数字。",
    referenceAnswer: "使用 try / except 捕获 ValueError，并提示重新输入。",
    reference: "使用 try / except 捕获 ValueError，并提示重新输入。",
    keywords: ["except", "ValueError"], explanation: "转换无效字符串会抛出 ValueError，可以捕获该异常并处理。",
  },
];

const functionSet = [
  {
    type: "indefinite", points: 40, stem: "关于 Python 函数，下列哪些说法正确？",
    options: ["函数可以有返回值", "函数可以接收多个参数", "函数总是返回整数", "可以用 def 定义函数"],
    referenceAnswer: [0, 1, 3], reference: "A、B、D",
    explanation: "def 定义函数，参数数量与返回值类型由具体函数决定。",
  },
  {
    type: "essay", points: 40, stem: "子类重写方法后，调用子类实例的方法会执行哪个实现？",
    referenceAnswer: "执行子类中重写的方法。", reference: "执行子类中重写的方法。",
    keywords: ["子类", "重写"], explanation: "实例查找方法时优先使用其所属类中的实现。",
  },
  {
    type: "code", points: 10, stem: "补全语句，将两数之和返回给调用者。",
    code: "def add(a, b):\n    ____", blanks: 1,
    referenceAnswer: ["return a + b"], reference: "return a + b",
    explanation: "return 将表达式的值返回给调用者。",
  },
  pythonSet[3],
];

const frontendSet = [
  {
    type: "indefinite", points: 40, stem: "下列哪些 HTML 元素拥有明确的原生语义？",
    options: ["button", "nav", "span", "main"],
    referenceAnswer: [0, 1, 3], reference: "A、B、D",
    explanation: "button 表示按钮，nav 表示导航，main 表示主要内容，span 是通用行内容器。",
  },
  {
    type: "essay", points: 40, stem: "为什么要为输入框提供 label？",
    referenceAnswer: "让用户和辅助技术知道输入框的用途。", reference: "让用户和辅助技术知道输入框的用途。",
    keywords: ["用途"], explanation: "绑定 label 可以给输入框提供可访问名称，点击标签还可以聚焦输入框。",
  },
  {
    type: "code", points: 10, stem: "补全 display 的值，启用弹性布局。",
    code: ".row { display: ____; }", blanks: 1,
    referenceAnswer: ["flex"], reference: "flex", explanation: "display: flex 让元素成为弹性容器。",
  },
  {
    type: "scenario", points: 10, stem: "应该监听哪个原生事件来处理表单提交？",
    scenario: "用户可能点击提交按钮，也可能在输入框里按回车。",
    referenceAnswer: "监听 form 的 submit 事件。", reference: "监听 form 的 submit 事件。",
    keywords: ["submit"], explanation: "监听 submit 可以同时覆盖按钮提交和键盘提交。",
  },
];

const pending = new Map(readLocal("demo-pending", []));

function getVideos(courseId) {
  return (videosByCourse[courseId] ?? []).map(([videoId, chapterId, title, minutes, summary]) => ({
    videoId, chapterId, title, durationSeconds: minutes * 60, summary,
    chapterTitle: chapterTitles[chapterId], contentMd: `# ${title}\n${summary}`,
  }));
}

function purchasedCourses(studentId) {
  if (studentId !== defaultSettings.studentId) return [];
  return Object.keys(videosByCourse).map((courseId) => {
    const videos = getVideos(courseId);
    return {
      courseId,
      title: courses[courseId],
      description: courseCatalog.find(({ id }) => id === courseId)?.description,
      chapterCount: new Set(videos.map((video) => video.chapterId)).size,
      videoCount: videos.length,
      durationSeconds: videos.reduce((sum, video) => sum + video.durationSeconds, 0),
    };
  });
}

function pageOf(items, { page = 1, pageSize = 20 } = {}) {
  return { items: items.slice((page - 1) * pageSize, page * pageSize), page, pageSize, total: items.length };
}

function teachingReply(question) {
  if (/多态|继承|子类/.test(question)) {
    return ["多态允许不同对象用相同的方法名实现各自的行为。例如 Cat 和 Dog 都实现 speak()，调用者只需要调用 animal.speak()。", "ch_py_2", "类、继承与多态"];
  }
  if (/异常|try|except/.test(question)) {
    return ["将可能失败的代码放进 try，把能处理的具体异常写在 except 后。例如 int('abc') 会触发 ValueError，可以捕获它并提示重新输入。", "ch_py_2", "函数与异常处理"];
  }
  if (/列表|list|类型/.test(question)) {
    return ["列表适合保存有顺序的一组数据，可以追加、删除和修改元素。元组 tuple 也有顺序，但创建后无法改动其中元素的位置或数量。", "ch_py_1", "变量与数据类型"];
  }
  if (/css|html|grid|flex/i.test(question)) {
    return ["Flex 布局适合沿一个主轴排列元素，Grid 适合同时安排多行和多列。试着给容器设置 display: flex，然后用 gap 控制项目间距。", "ch_fe_1", "HTML、CSS 与交互基础"];
  }
  return ["演示课件里暂时没有匹配的内容。试着问「什么是多态？」或「Python 列表和元组有什么区别？」。"];
}

const demoCourseDescriptions = Object.fromEntries(courseCatalog.map(({ id, description }) => [id, description]));
const salesTopics = new Map();

function consult({ conversationId, userId, message }) {
  const key = `${userId}/${conversationId}`;
  let courseId = salesTopics.get(key);
  let suggested;
  const named = salesCourses.find(course => message.includes(course.title));
  if (named) suggested = named.id;
  else if (/前端|网页|html/i.test(message)) suggested = "c_frontend";
  else if (/数据库|sql/i.test(message)) suggested = "c_db";
  else if (/python|人工智能|数据分析/i.test(message)) suggested = "c_python";
  else if (/后端|java/i.test(message)) suggested = "c_java";

  if (suggested) courseId = suggested;
  const selected = salesCourses.find(course => course.id === courseId);
  let answer;
  if (selected && /多久|多长时间|时长/.test(message)) {
    answer = selected.minutes ? `《${selected.title}》的课程时长为 ${selected.minutes} 分钟。` : "这门课暂未标注时长。";
  } else if (/费用|学费|价格|报名|多久|多长时间|时长/.test(message)) {
    answer = "演示中没有实时费用、开课时间和课表。可以告诉我你每周能学多久，我会帮你安排入门顺序。";
  } else if (selected) {
    answer = `《${selected.title}》${selected.job ? "属于" + selected.job + "方向" : "已收录在课程目录中"}。你想了解课程内容，还是学习时长？`;
  } else if (/零基础|初学|入门|适合我/.test(message)) {
    courseId ??= "c_python";
    answer = `零基础可以先学「${courses[courseId]}」。${demoCourseDescriptions[courseId]}每次先做一个小练习，能独立完成后再往下学。`;
  } else if (courseId) {
    answer = `可以从「${courses[courseId]}」开始。${demoCourseDescriptions[courseId]}你是想了解入门顺序，还是有一个想完成的项目？`;
  } else {
    answer = "你想做网页、开发后端服务，还是处理数据？也可以说说你已有的编程基础。";
  }
  if (courseId) salesTopics.set(key, courseId);
  return {
    conversationId,
    answer,
    courses: selected ? [{ courseId, title: selected.title, description: selected.description, durationMinutes: selected.minutes }]
      : courseId ? [{ courseId, title: courses[courseId], description: demoCourseDescriptions[courseId] }] : [],
    leadCaptured: false,
  };
}

function generate(path, data) {
  const isExam = path.endsWith("/chapter-exam");
  const chosen = Object.entries(videosByCourse).flatMap(([courseId]) => getVideos(courseId)
    .map((video) => ({ ...video, courseId })))
    .filter((video) => data.videos.some(({ videoId }) => videoId === video.videoId));
  const first = chosen[0];
  if (!first) throw new Error("请选择至少一节有课件的视频。");
  const practiceId = newId();
  const session = {
    practiceId, studentId: data.studentId,
    courseTitle: courses[first.courseId], chapterId: first.chapterId,
    sessionType: isExam ? "chapter_exam" : "practice",
    startedAt: new Date().toISOString(), courseId: first.courseId, videoId: first.videoId,
  };
  pending.set(practiceId, session);
  writeLocal("demo-pending", [...pending]);
  return demoPaper(session);
}

function demoQuestions({ courseId, chapterId, practiceId, videoId }) {
  const sample = chapterId === "ch_py_2" ? functionSet : courseId === "c_frontend" ? frontendSet : pythonSet;
  return sample.map((question, index) => ({
    ...question, id: `${practiceId}-${index + 1}`, videoId,
    options: question.options?.map((text, option) => ({ label: "ABCD"[option], text })),
  }));
}

function demoPaper(session) {
  return {
    ...session,
    questions: demoQuestions(session).map(({ referenceAnswer, reference, keywords, explanation, ...question }) => question),
    warnings: session.sessionType === "chapter_exam" ? ["本次章节练习使用 4 道示例题。"] : [],
  };
}

function grade(data, history) {
  const session = pending.get(data.practiceId);
  if (!session || session.studentId !== data.studentId) throw new Error("该练习已提交或已失效，请重新开始。");
  const items = demoQuestions(session).map(({ id, keywords, ...question }) => {
    const answer = data.answers.find(({ questionId }) => questionId === id)?.answer;
    const compact = (value) => JSON.stringify(value)?.replace(/\s/g, "");
    const isCorrect = keywords
      ? keywords.every((word) => String(answer ?? "").includes(word))
      : compact(answer) === compact(question.referenceAnswer);
    return {
      ...question, questionId: id, answer, isCorrect,
      score: isCorrect ? question.points : 0, maxScore: question.points,
      feedback: isCorrect ? "回答正确" : "请对照参考答案复习。",
      needsManualReview: false,
    };
  });
  const result = {
    ...session, status: "submitted", submittedAt: new Date().toISOString(),
    totalScore: items.reduce((sum, item) => sum + item.score, 0),
    fullScore: 100, correctCount: items.filter(({ isCorrect }) => isCorrect).length,
    questionCount: items.length, items,
  };
  writeLocal("reviews", [result, ...history]);
  pending.delete(data.practiceId);
  writeLocal("demo-pending", [...pending]);
  return { ...result, results: items };
}

function analytics(history) {
  const items = history.flatMap((session) => session.items).filter(isGraded);
  const subjective = items.filter(({ type }) => type === "essay" || type === "scenario")
    .map(scoreRate).filter(rate => rate !== null);
  const accuracy = (items) => items.length
    ? items.filter(({ isCorrect }) => isCorrect).length / items.length
    : null;
  // Match the server's per-chapter, per-day grouping even for several papers on the same day.
  const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai" });
  const groups = new Map();
  for (const session of history) {
    const { chapterId, submittedAt } = session;
    const graded = session.items.filter(isGraded);
    if (!chapterId || !graded.length) continue;
    const periodDate = day.format(new Date(submittedAt));
    const key = `${chapterId}/${periodDate}`;
    if (!groups.has(key)) groups.set(key, { chapterId, periodDate, answers: [] });
    groups.get(key).answers.push(...graded);
  }
  const masteryTrend = Array.from(groups.values(), ({ chapterId, periodDate, answers }) => ({
    chapterId, chapterTitle: chapterTitles[chapterId], periodDate, accuracy: accuracy(answers),
  }));
  const weakPoints = Array.from(new Set(masteryTrend.map(({ chapterId }) => chapterId))).map((chapterId) => ({
    chapterId, chapterTitle: chapterTitles[chapterId],
    accuracy: accuracy(history.filter((session) => session.chapterId === chapterId).flatMap((session) => session.items).filter(isGraded)),
    reason: "回看本章视频，再练习答错的题目。",
  })).filter(({ accuracy }) => accuracy < 0.6).sort((a, b) => a.accuracy - b.accuracy).slice(0, 3);
  return {
    profile: {
      courseCount: Object.keys(videosByCourse).length, completedVideoCount: 5, totalVideoCount: 5,
      overallAccuracy: accuracy(items),
      subjectiveAverageScore: subjective.length ? subjective.reduce((a, b) => a + b, 0) / subjective.length : null,
      lastActiveAt: history[0]?.submittedAt ?? null,
    },
    masteryTrend, weakPoints,
  };
}

export async function demoRequest(path, { method, data, query }) {
  const history = readLocal("reviews", []);
  if (path === "/sales/chat") return consult(data);
  if (path === "/teaching/ask") {
    const [answer, chapterId, headingPath] = teachingReply(data.question);
    const sources = chapterId ? [{ chapterId, chapterTitle: chapterTitles[chapterId], headingPath }] : [];
    const conversations = readLocal("conversations", {});
    const messages = conversations[data.conversationId] ?? [];
    const createTime = new Date().toISOString();
    messages.push(
      { messageId: newId(), role: "user", message: data.question, createTime },
      { messageId: newId(), role: "assistant", message: answer, sources, createTime },
    );
    conversations[data.conversationId] = messages;
    writeLocal("conversations", conversations);
    return { conversationId: data.conversationId, answer, sources };
  }
  if (path === "/teaching/conversations") {
    const entries = Object.entries(readLocal("conversations", {})).map(([conversationId, messages]) => ({
      conversationId, lastMessage: messages.at(-1).message, updatedAt: messages.at(-1).createTime,
      messageCount: messages.length,
    })).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
    return pageOf(entries, query);
  }
  if (path.startsWith("/teaching/conversations/")) {
    const id = decodeURIComponent(path.split("/").at(-1));
    const conversations = readLocal("conversations", {});
    if (!conversations[id]) throw new Error("该会话不存在。");
    if (method === "GET") return pageOf(conversations[id], query);
    delete conversations[id];
    writeLocal("conversations", conversations);
    return { conversationId: id, deleted: true };
  }
  if (path.startsWith("/analytics/student/")) return analytics(history);
  if (path === "/practice/courses") return { courses: purchasedCourses(query.studentId) };
  if (path === "/practice/available-videos") return { videos: getVideos(query.courseId) };
  if (path === "/practice/generate" || path === "/practice/chapter-exam") return generate(path, data);
  if (path === "/practice/grade") return grade(data, history);
  if (path === "/practice/unfinished") {
    const sessions = [...pending.values()].reverse()
      .filter(item => item.studentId === query.studentId && item.sessionType === query.sessionType)
      .map(item => ({ ...item, questionCount: demoQuestions(item).length, canResume: true }));
    return { sessions };
  }
  if (path.endsWith("/resume")) {
    const session = pending.get(decodeURIComponent(path.split("/").at(-2)));
    if (!session || session.studentId !== query.studentId) throw new Error("该练习不存在或已交卷。");
    return demoPaper(session);
  }
  if (path === "/practice/history") {
    const sessions = query.sessionType ? history.filter((row) => row.sessionType === query.sessionType) : history;
    return { sessions };
  }
  if (path.startsWith("/practice/")) {
    const id = decodeURIComponent(path.split("/").at(-1));
    const review = history.find(({ practiceId }) => practiceId === id);
    if (!review) throw new Error("该作答记录不存在。");
    return review;
  }
  throw new Error("该功能没有演示数据。");
}
