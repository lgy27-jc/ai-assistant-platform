import { courses } from "./config.js";
import { empty, escape, formatDate, formatScore, notice, retry, workspace } from "./ui.js";

const types = { indefinite: "多选题", essay: "论述题", code: "代码填空", scenario: "情境题" };
const sessionLabel = (type) => type === "chapter_exam" ? "章节考试" : "自主练习";

function answered(answer) {
  return Array.isArray(answer) ? answer.some((value) => String(value).trim()) : typeof answer === "string" && Boolean(answer.trim());
}

function answerText(answer, options) {
  if (!answered(answer)) return "未作答";
  if (!Array.isArray(answer)) return answer;
  return answer.map((value) => typeof value === "number" ? options?.[value]?.label ?? value + 1 : value || "（留空）").join("、");
}

function choiceInputs(question, index, answer) {
  return (question.options ?? []).map(({ label, text }, option) => `
    <label class="choice">
      <input type="checkbox" name="choice-${index}" data-question="${index}" value="${option}" ${answer?.includes(option) ? "checked" : ""}>
      <span><strong>${escape(label)}</strong> ${escape(text)}</span>
    </label>`).join("");
}

function questionMarkup(question, index, answer) {
  let inputs;
  if (question.type === "indefinite") {
    inputs = choiceInputs(question, index, answer);
  } else if (question.type === "code") {
    inputs = Array.from({ length: question.blanks }, (_, blank) => `
      <label class="field blank-field">第 ${blank + 1} 空
        <input type="text" data-question="${index}" data-blank="${blank}" value="${escape(answer?.[blank])}" spellcheck="false">
      </label>`).join("");
  } else {
    inputs = `<label class="sr-only" for="answer-${index}">第 ${index + 1} 题作答</label>
      <textarea id="answer-${index}" data-question="${index}" rows="4" placeholder="输入你的解法">${escape(answer)}</textarea>`;
  }
  return `<fieldset class="question">
    <legend><span class="question-index">${index + 1}</span><span class="question-type">${escape(types[question.type] ?? question.type)} · ${formatScore(question.points)} 分</span></legend>
    <p class="question-stem">${escape(question.stem)}</p>
    ${question.scenario ? `<p class="preserve-lines question-context">${escape(question.scenario)}</p>` : ""}
    ${question.code ? `<pre><code>${escape(question.code)}</code></pre>` : ""}
    <div class="question-inputs">${inputs}</div>
  </fieldset>`;
}

function resultMarkup(result, questions = []) {
  const items = result.items ?? (result.results ?? []).map((item) => ({
    ...questions.find(({ id }) => id === item.questionId), ...item,
  }));
  const needsReview = items.some(({ needsManualReview, gradingStatus }) => needsManualReview || gradingStatus === "manual");
  return `<section class="panel result-summary" aria-label="得分概览">
    <div><span class="subtle">得分</span><p class="score">${formatScore(result.totalScore)} <small>/ ${formatScore(result.fullScore)}</small></p></div>
    <div><span class="subtle">答对题数</span><p class="score">${escape(result.correctCount ?? 0)} <small>/ ${escape(result.questionCount ?? items.length)}</small></p></div>
  </section>
  ${needsReview ? notice("部分题目未完成自动批改，请查看逐题结果。") : ""}
  <div class="review-questions">
    ${items.map((item, index) => `<section class="panel review-item" aria-labelledby="review-${index}">
      <header><h3 id="review-${index}">第 ${index + 1} 题</h3><span>${formatScore(item.score)} / ${formatScore(item.maxScore ?? item.points)} 分</span></header>
      <p class="question-stem">${escape(item.stem)}</p>
      ${item.scenario ? `<p class="preserve-lines question-context">${escape(item.scenario)}</p>` : ""}
      ${item.code ? `<pre><code>${escape(item.code)}</code></pre>` : ""}
      ${item.options?.length ? `<ul class="review-options">${item.options.map(({ label, text }) => `<li>${escape(label)}. ${escape(text)}</li>`).join("")}</ul>` : ""}
      <dl>
        <div><dt>你的作答</dt><dd class="preserve-lines">${escape(answerText(item.answer, item.options))}</dd></div>
        ${item.reference || item.referenceAnswer != null
          ? `<div><dt>参考答案</dt><dd class="preserve-lines">${escape(item.reference || answerText(item.referenceAnswer, item.options))}</dd></div>` : ""}
        ${item.feedback ? `<div><dt>批改反馈</dt><dd class="preserve-lines">${escape(item.feedback)}</dd></div>` : ""}
        ${item.explanation ? `<div><dt>解析</dt><dd class="preserve-lines">${escape(item.explanation)}</dd></div>` : ""}
      </dl>
    </section>`).join("")}
  </div>`;
}

export function createPracticeView(api, settings) {
  const configuredIds = settings.mode === "live" ? settings.courseIds : "";
  const courseIds = [...new Set(configuredIds.split(/[,，]/).map((value) => value.trim()).filter(Boolean))];
  const courseList = courseIds.length ? courseIds : Object.keys(courses);
  const titleFor = (id) => Object.hasOwn(courses, id) ? courses[id] : id;
  let root;
  let tab = "practice";
  let type = "practice";
  let courseId = courseList[0];
  let videos = [];
  let checked = new Set();
  let chapterId = "";
  let videoStatus = "loading";
  let videoError = "";
  let videoRequest = 0;
  let history = [];
  let historyStatus = "loading";
  let historyError = "";
  let historyRequest = 0;
  let review;
  let reviewRequest = 0;
  let reviewError = "";
  let historyFilter = "";
  let attempt;
  let answers = new Map();
  let graded;
  let busy = "";
  let taskError = "";

  function chapters() {
    const groups = new Map();
    for (const video of videos) {
      if (!video.chapterId) continue;
      if (!groups.has(video.chapterId)) groups.set(video.chapterId, []);
      groups.get(video.chapterId).push(video);
    }
    return groups;
  }

  function selectedVideos() {
    return type === "chapter_exam" ? chapters().get(chapterId) ?? [] : videos.filter(({ videoId }) => checked.has(videoId));
  }

  function selectionStatus() {
    const selected = selectedVideos();
    const seconds = selected.reduce((sum, video) => sum + (Number(video.durationSeconds) || 0), 0);
    const valid = type === "chapter_exam"
      ? selected.some(({ summary }) => summary?.trim())
      : seconds >= 2700 && seconds <= 7200;
    return { selected, seconds, valid };
  }

  function refreshSelection() {
    const form = root?.querySelector(".practice-options");
    if (!form) return;
    const { selected, seconds, valid } = selectionStatus();
    const length = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 }).format(seconds / 60);
    form.querySelector(".selection-status").textContent = type === "practice"
      ? `已选 ${selected.length} 节，共 ${length} 分钟（需要 45–120 分钟）`
      : selected.length ? `本章有 ${selected.length} 节视频${valid ? "" : "，暂无可考摘要"}` : "请选择一个章节。";
    form.querySelector('[type="submit"]').disabled = Boolean(busy) || !valid || videoStatus !== "ready";
  }

  function chooser() {
    let choices;
    if (videoStatus === "loading") {
      choices = notice("正在加载视频…");
    } else if (videoStatus === "error") {
      choices = notice(videoError, "error") + retry("reload-videos");
    } else if (type === "chapter_exam") {
      const groups = chapters();
      choices = groups.size ? `<label class="field">考试章节
        <select name="chapterId">
          <option value="">选择章节</option>
          ${Array.from(groups, ([id, group]) => `<option value="${escape(id)}" ${id === chapterId ? "selected" : ""}>${escape(group[0].chapterTitle || group[0].title)}${group[0].chapterTitle ? "" : "（首节）"}</option>`).join("")}
        </select>
      </label>` : empty("此课程暂无可用于考试的章节。");
    } else {
      choices = videos.length ? `<fieldset class="video-options"><legend>练习视频</legend>
        ${videos.map((video) => `<label class="choice video-option">
          <input type="checkbox" name="videoId" value="${escape(video.videoId)}" ${checked.has(video.videoId) ? "checked" : ""}>
          <span><strong>${escape(video.title)}</strong>${video.summary ? `<small>${escape(video.summary)}</small>` : ""}</span>
          <span class="video-length">${Number.isFinite(video.durationSeconds) ? `${Math.round(video.durationSeconds / 60)} 分钟` : "时长未知"}</span>
        </label>`).join("")}
      </fieldset>` : empty("此课程暂无可选视频。请选择其他课程。");
    }

    return `<form class="panel practice-options">
      <fieldset ${busy ? "disabled" : ""} class="filter-fields">
        <label class="field">作答方式
          <select name="sessionType">
            <option value="practice" ${type === "practice" ? "selected" : ""}>自主练习</option>
            <option value="chapter_exam" ${type === "chapter_exam" ? "selected" : ""}>章节考试</option>
          </select>
        </label>
        <label class="field">学习课程
          <select name="courseId">
            ${courseList.map((id) => `<option value="${escape(id)}" ${courseId === id ? "selected" : ""}>${escape(titleFor(id))}</option>`).join("")}
          </select>
        </label>
      </fieldset>
      <fieldset class="selection-fields" ${busy ? "disabled" : ""}>${choices}</fieldset>
      ${taskError ? notice(taskError, "error") : ""}
      <div class="practice-actions">
        <p class="selection-status subtle" role="status"></p>
        <button type="submit" class="button primary" disabled>${busy === "generating" ? "正在出题…" : "生成题目"}</button>
      </div>
    </form>`;
  }

  function paper() {
    return `<div class="paper-heading">
      <h2 tabindex="-1">${escape(attempt.courseTitle)} · ${sessionLabel(attempt.type)}</h2>
      ${graded ? "" : '<button type="button" class="button secondary" data-action="discard" ' + (busy ? "disabled" : "") + '>退出作答</button>'}
    </div>
    ${graded ? `<h2 class="result-heading" tabindex="-1">批改结果</h2>${resultMarkup(graded, attempt.questions)}
      <div class="button-row result-actions">
        <button type="button" class="button primary" data-action="reset">再做一套</button>
        <button type="button" class="button secondary" data-action="history">查看作答历史</button>
        <a href="#center/analytics" class="button secondary">查看学情</a>
      </div>` : `
      ${(attempt.warnings ?? []).map((warning) => notice(warning)).join("")}
      <form class="answer-form">
        <fieldset ${busy ? "disabled" : ""}>
          ${attempt.questions.map((question, index) => questionMarkup(question, index, answers.get(question.id))).join("")}
        </fieldset>
        ${taskError ? notice(taskError, "error") : ""}
        <div class="practice-actions">
          <span class="subtle" id="answered-count"></span>
          <button class="button primary" type="submit" ${busy ? "disabled" : ""}>${busy === "grading" ? "正在批改…" : "提交作答"}</button>
        </div>
      </form>
      <dialog class="discard-dialog" aria-labelledby="discard-heading">
        <h2 id="discard-heading">退出本次作答？</h2>
        <p class="subtle">退出后会清除这套题的当前答案。</p>
        <div class="button-row">
          <button type="button" class="button secondary" data-action="cancel-discard" autofocus>继续作答</button>
          <button type="button" class="button danger" data-action="reset">退出作答</button>
        </div>
      </dialog>
    `}`;
  }

  function historyMarkup() {
    if (historyStatus === "loading") return notice("正在加载作答记录…");
    if (historyStatus === "error") return notice(historyError, "error") + retry("reload-history");
    const rows = history.filter(({ sessionType }) => !historyFilter || sessionType === historyFilter);
    return `<section class="panel history-panel" aria-labelledby="history-heading">
      <div class="panel-header">
        <h2 id="history-heading">作答记录</h2>
        <label class="field"><span class="sr-only">记录类型</span><select name="historyFilter">
          <option value="">全部记录</option>
          <option value="practice" ${historyFilter === "practice" ? "selected" : ""}>自主练习</option>
          <option value="chapter_exam" ${historyFilter === "chapter_exam" ? "selected" : ""}>章节考试</option>
        </select></label>
      </div>
      ${rows.length ? `<ul class="history-list">
        ${rows.map((item) => `<li>
          <div><strong>${escape(item.courseTitle || "学习课程")}</strong><small>${sessionLabel(item.sessionType)} / ${formatDate(item.submittedAt)}</small></div>
          <span>${formatScore(item.totalScore)} / ${formatScore(item.fullScore)}</span>
          <button class="button secondary" type="button" data-action="review" data-id="${escape(item.practiceId)}">回顾<span class="sr-only"> ${escape(item.courseTitle || "")} ${formatDate(item.submittedAt)}</span></button>
        </li>`).join("")}
      </ul>` : empty("当前没有作答记录。完成一次练习或考试后可在这里回顾。")}
    </section>`;
  }

  function render() {
    if (!root?.isConnected) return;
    root.querySelectorAll(".workspace-tabs button").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.action === tab));
      button.disabled = Boolean(busy);
    });
    const content = root.querySelector(".practice-content");
    if (tab !== "history") {
      content.innerHTML = attempt ? paper() : chooser();
      if (attempt && !graded) showAnsweredCount();
      if (!attempt) refreshSelection();
    } else if (review) {
      content.innerHTML = `<div class="paper-heading">
        <h2>${escape(review.courseTitle || "作答回顾")}</h2>
        <button type="button" class="button secondary" data-action="history">返回作答历史</button>
      </div>${resultMarkup(review)}`;
    } else {
      content.innerHTML = (reviewError || "") + historyMarkup();
    }
  }

  function showAnsweredCount() {
    const node = root?.querySelector("#answered-count");
    if (node) node.textContent = `已答 ${[...answers.values()].filter(answered).length} / ${attempt.questions.length} 题`;
  }

  async function loadVideos() {
    const request = ++videoRequest;
    videoStatus = "loading";
    videos = [];
    checked = new Set();
    chapterId = "";
    taskError = "";
    render();
    try {
      const response = await api.availableVideos(courseId, type === "chapter_exam" ? "course" : "completed");
      if (request !== videoRequest) return;
      videos = response.videos ?? [];
      videoStatus = "ready";
    } catch (failure) {
      if (request !== videoRequest) return;
      videoStatus = "error";
      videoError = failure.message;
    }
    render();
  }

  async function generate() {
    const { selected, valid } = selectionStatus();
    if (busy || !valid) return;
    busy = "generating";
    taskError = "";
    render();
    try {
      const courseTitle = titleFor(courseId);
      const result = type === "chapter_exam"
        ? await api.generateExam(courseId, courseTitle, chapterId, selected)
        : await api.generatePractice(selected);
      if (!result.questions?.length) throw new Error("后端未生成可用题目，请检查课件后重试。");
      attempt = { ...result, type, courseTitle };
      answers = new Map();
    } catch (failure) {
      taskError = failure.message;
    } finally {
      busy = "";
      render();
      root?.querySelector(attempt ? ".paper-heading h2" : ".practice-actions button")?.focus();
    }
  }

  async function submitAnswers() {
    if (busy || !attempt) return;
    const submitted = [...answers].filter(([, answer]) => answered(answer)).map(([questionId, answer]) => ({ questionId, answer }));
    if (!submitted.length) {
      taskError = "请至少完成一道题再提交。";
      render();
      root?.querySelector("[data-question]")?.focus();
      return;
    }
    busy = "grading";
    taskError = "";
    render();
    try {
      const result = await api.grade(attempt.practiceId, submitted);
      graded = { ...result, results: result.results.map((item) => ({ ...item, answer: answers.get(item.questionId) })) };
    } catch (failure) {
      taskError = failure.message;
    } finally {
      busy = "";
      render();
      root?.querySelector(graded ? ".result-heading" : ".practice-actions button")?.focus();
    }
  }

  async function loadHistory() {
    const request = ++historyRequest;
    historyStatus = "loading";
    render();
    try {
      const response = await api.history();
      if (request !== historyRequest) return;
      history = response.sessions ?? [];
      historyStatus = "ready";
    } catch (failure) {
      if (request !== historyRequest) return;
      historyStatus = "error";
      historyError = failure.message;
    }
    render();
  }

  function showHistory() {
    reviewRequest++;
    tab = "history";
    review = undefined;
    reviewError = "";
    void loadHistory();
  }

  async function loadReview(id) {
    const request = ++reviewRequest;
    reviewError = notice("正在加载回顾…");
    render();
    try {
      const response = await api.review(id);
      if (request !== reviewRequest) return;
      review = response;
      reviewError = "";
    } catch (failure) {
      if (request !== reviewRequest) return;
      reviewError = notice(failure.message, "error");
    }
    render();
  }

  function updateAnswer(input) {
    const question = attempt.questions[Number(input.dataset.question)];
    if (question.type === "indefinite") {
      const choices = root.querySelectorAll(`input[name="${input.name}"]:checked`);
      answers.set(question.id, Array.from(choices, ({ value }) => Number(value)));
    } else if (question.type === "code") {
      const response = answers.get(question.id) ?? Array(question.blanks).fill("");
      response[Number(input.dataset.blank)] = input.value;
      answers.set(question.id, response);
    } else {
      answers.set(question.id, input.value);
    }
    showAnsweredCount();
  }

  return function mount(container) {
    container.innerHTML = workspace("自主练习", "选一组视频巩固所学，也可以完成一次章节考试。", `
      <div class="workspace-tabs" aria-label="练习视图">
        <button type="button" data-action="practice">开始练习</button>
        <button type="button" data-action="history">作答历史</button>
      </div>
      <div class="practice-content"></div>`);
    root = container.firstElementChild;
    root.addEventListener("input", ({ target }) => {
      if (target.hasAttribute("data-question")) updateAnswer(target);
    });
    root.addEventListener("change", ({ target }) => {
      switch (target.name) {
        case "sessionType": type = target.value; void loadVideos(); break;
        case "courseId": courseId = target.value; void loadVideos(); break;
        case "chapterId": chapterId = target.value; refreshSelection(); break;
        case "videoId":
          if (target.checked) checked.add(target.value);
          else checked.delete(target.value);
          refreshSelection();
          break;
        case "historyFilter":
          historyFilter = target.value;
          render();
          root.querySelector('[name="historyFilter"]').focus();
          break;
      }
    });
    root.addEventListener("submit", (event) => {
      event.preventDefault();
      if (event.target.matches(".practice-options")) void generate();
      if (event.target.matches(".answer-form")) void submitAnswers();
    });
    root.addEventListener("click", ({ target }) => {
      const button = target.closest("button");
      switch (button?.dataset.action) {
        case "practice":
          tab = "practice";
          reviewRequest++;
          render();
          break;
        case "history": showHistory(); break;
        case "reload-videos": void loadVideos(); break;
        case "reload-history": void loadHistory(); break;
        case "review": void loadReview(button.dataset.id); break;
        case "discard": root.querySelector(".discard-dialog").showModal(); break;
        case "cancel-discard": root.querySelector(".discard-dialog").close(); break;
        case "reset":
          attempt = undefined;
          graded = undefined;
          answers.clear();
          taskError = "";
          render();
          root.querySelector('[name="sessionType"]').focus();
          break;
      }
    });
    render();
    if (tab === "history" && !review) void loadHistory();
    else if (!videoRequest) void loadVideos();
  };
}
