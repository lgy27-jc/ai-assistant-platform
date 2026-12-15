import { PracticeQuotaError, userMessage } from "./api.js";
import { purchasedCourseCover } from "./course-cover.js";
import { practiceDrafts } from "./practice-draft.js";
import { durationText, practiceChapters, practiceSelection } from "./practice-selection.js";
import { isPending, questionTypes, summarizeResult } from "./result-summary.js";
import { empty, enableBackdropClose, escape, formatDate, formatScore, icon, loadingIndicator, notice, retry, workspace, xiaocongAvatar } from "./ui.js";

const draftTime = new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });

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

function questionMarkup(question, index, answer, active) {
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
  return `<fieldset class="question" ${active ? "" : "hidden"}>
    <legend><span class="question-index">${index + 1}</span><span class="question-type">${escape(questionTypes[question.type] ?? question.type)} · ${formatScore(question.points)} 分</span></legend>
    <p class="question-stem">${escape(question.stem)}</p>
    ${question.scenario ? `<p class="preserve-lines question-context">${escape(question.scenario)}</p>` : ""}
    ${question.code ? `<pre><code>${escape(question.code)}</code></pre>` : ""}
    <div class="question-inputs">${inputs}</div>
  </fieldset>`;
}

function questionNav(items, active, answers) {
  if (!items.length) return "";
  return `<nav class="question-nav" aria-label="题目切换">
    <button type="button" data-action="jump" data-index="${active - 1}" aria-label="上一题" ${active === 0 ? "disabled" : ""}>${icon("previous")}</button>
    <div class="question-numbers">
      ${items.map((item, index) => {
        const state = answers
          ? answered(answers.get(item.id)) ? "已答" : "未答"
          : isPending(item) ? "待批改"
            : item.isCorrect === true ? "正确" : item.isCorrect === false ? "错误" : "已批改";
        return `<button type="button" data-action="jump" data-index="${index}" data-state="${state}"
          aria-label="第 ${index + 1} 题，${state}" ${index === active ? 'aria-current="step"' : ""}>${index + 1}</button>`;
      }).join("")}
    </div>
    <button type="button" data-action="jump" data-index="${active + 1}" aria-label="下一题" ${active === items.length - 1 ? "disabled" : ""}>${icon("next")}</button>
  </nav>`;
}

function reviewVerdict(item) {
  if (isPending(item)) return '<span class="subtle">待批改</span>';
  if (!answered(item.answer)) return "";
  if (item.isCorrect === true) return `<span class="review-verdict correct">${icon("check")}回答正确</span>`;
  if (item.isCorrect === false) return `<span class="review-verdict incorrect">${icon("close")}回答错误</span>`;
  return "";
}

function referenceChoices(options, reference) {
  // 交卷和回顾均返回从 0 开始的选项下标，旧记录可能只有选项标签。
  const keys = typeof reference === "string" ? reference.trim().split(/[、,，\s]+/) : reference;
  const correct = Array.isArray(keys) ? keys.map(key =>
    Number.isInteger(key) ? key : options.findIndex(option => option.label === key)) : [];
  const known = correct.length > 0 && correct.every(index => options[index]);
  return `<ul class="review-options question-inputs" aria-label="参考答案">
    ${options.map(({ label, text }, index) => {
      const checked = known && correct.includes(index);
      return `<li class="choice${checked ? " correct" : ""}">
        ${checked ? `<span class="review-mark" role="img" aria-label="正确选项">${icon("check")}</span>`
          : '<span class="review-mark" aria-hidden="true"></span>'}
        <strong>${escape(label)}</strong><span>${escape(text)}</span>
      </li>`;
    }).join("")}
  </ul>`;
}

function reviewAnswer(item) {
  const choices = item.options?.length > 0;
  const reference = item.reference || item.referenceAnswer;
  const referenceMarkup = choices
    ? referenceChoices(item.options, item.referenceAnswer ?? item.reference)
    : reference != null ? `<span class="preserve-lines">${escape(answerText(reference))}</span>` : "";
  return `${referenceMarkup ? `<div class="review-reference"><dt>参考答案</dt><dd>${referenceMarkup}</dd></div>` : ""}
  <div class="review-answer">
    <dt>我的答案</dt>
    <dd>
      <span class="submitted-answer preserve-lines">${escape(answerText(item.answer, item.options))}</span>
      ${reviewVerdict(item)}
    </dd>
  </div>`;
}

function resultMarkup(result, active) {
  const items = result.items ?? result.results ?? [];
  const summary = summarizeResult({ ...result, items });
  return `<section class="panel result-summary" aria-label="得分概览">
    <div><span class="subtle">得分</span><p class="score">${escape(summary.scoreText)}</p></div>
    <div><span class="subtle">答对题数</span><p class="score">${escape(summary.correctText)}</p></div>
  </section>
  ${summary.pendingText ? notice(summary.pendingText) : ""}
  <div class="question-deck">
    ${questionNav(items, active)}
    <div class="review-questions">
      ${items.map((item, index) => `<section class="review-item" aria-labelledby="review-${index}" ${index === active ? "" : "hidden"}>
        <header><h3 id="review-${index}">第 ${index + 1} 题</h3><span>${formatScore(item.score)} / ${formatScore(item.maxScore ?? item.points)} 分</span></header>
        <p class="question-stem">${escape(item.stem)}</p>
        ${item.scenario ? `<p class="preserve-lines question-context">${escape(item.scenario)}</p>` : ""}
        ${item.code ? `<pre><code>${escape(item.code)}</code></pre>` : ""}
        <dl>
          ${reviewAnswer(item)}
          ${item.feedback ? `<div><dt>批改反馈</dt><dd class="preserve-lines">${escape(item.feedback)}</dd></div>` : ""}
          ${item.explanation ? `<div><dt>解析</dt><dd class="preserve-lines">${escape(item.explanation)}</dd></div>` : ""}
        </dl>
      </section>`).join("")}
    </div>
  </div>`;
}

export function createPracticeView(api, sessionType, owner, baseUrl) {
  const drafts = practiceDrafts(owner, sessionType);
  const byChapter = sessionType === "chapter_exam";
  const title = byChapter ? "章节练习" : "自主练习";
  const description = byChapter ? "选择章节，查看视频介绍并练习整章内容。" : "先选一门课程，再挑选想巩固的视频。";
  let courseList = [];
  let root;
  // 作答、交卷结果和历史回顾各自持有当前试卷，离开时不覆盖两个固定入口。
  let view = { kind: "practice" };
  const category = byChapter ? "章节" : "课程";
  let course;
  let courseSearch = "";
  let directoryScroll = 0;
  let videos = [];
  let checked = new Set();
  let loadStatus = "loading";
  let loadError = "";
  let loadRequest = 0;
  let history = [];
  let historyStatus = "loading";
  let historyError = "";
  let historyRequest = 0;
  let reviewRequest = 0;
  let reviewNotice = "";
  let busy = "";
  let generationStartedAt;
  let generationTimer;
  let taskError = "";
  let unfinished = [];
  let unfinishedRequest = 0;
  let unfinishedError = "";
  let saved = true;

  function saveStatus() {
    return saved ? "已自动保存到本机" : "仅暂存于当前页面，刷新将丢失答案";
  }

  function saveProgress() {
    if (view.kind !== "answer") return;
    const { attempt, answers, activeQuestion } = view;
    const previous = saved;
    saved = drafts.save(attempt.practiceId, answers, activeQuestion);
    const status = root?.querySelector(".draft-status");
    if (status && previous !== saved) {
      status.textContent = saveStatus();
      status.classList.toggle("unsaved", !saved);
    }
  }

  function renderUnfinished() {
    if (!root?.isConnected) return;
    const list = root.querySelector(".unfinished");
    list.hidden = (view.kind !== "practice" && view.kind !== "history") || (!unfinished.length && !unfinishedError);
    if (list.hidden) {
      list.replaceChildren();
      return;
    }
    list.innerHTML = unfinished.map(item => {
      const { answers } = drafts.read(item.practiceId);
      const count = [...answers.values()].filter(answered).length;
      const locked = item.canResume === false;
      const date = Date.parse(item.startedAt);
      const started = Number.isFinite(date) ? ` · ${draftTime.format(date)}` : "";
      return `<div class="unfinished-row">
        <div><strong>${escape(item.courseTitle || title)}</strong>
          <small>${locked ? "提交中" : "未提交"} · 已答 ${count} / ${escape(item.questionCount)} 题${started}</small>
        </div>
        <button class="button" type="button" data-action="${locked ? "reload-unfinished" : "resume"}"
          data-id="${escape(item.practiceId)}" ${busy ? "disabled" : ""}>${locked ? "刷新状态" : "继续作答"}</button>
      </div>`;
    }).join("") + (unfinishedError ? `<div class="unfinished-row">${escape(unfinishedError)}${retry("reload-unfinished")}</div>` : "");
  }

  async function loadUnfinished() {
    const request = ++unfinishedRequest;
    try {
      const { sessions } = await api.unfinished(sessionType);
      if (request !== unfinishedRequest) return;
      if (!Array.isArray(sessions)) throw new Error("缺少试卷列表");
      unfinished = sessions;
      unfinishedError = "";
    } catch {
      if (request !== unfinishedRequest) return;
      unfinishedError = "未能读取待完成的练习";
    }
    renderUnfinished();
  }

  function startAnswering(attempt, answers = new Map(), activeQuestion = 0) {
    historyRequest++;
    view = { kind: "answer", attempt, answers, activeQuestion, returnTo: view.kind };
    taskError = "";
    saveProgress();
  }

  async function resume(id) {
    if (busy) return;
    reviewRequest++;
    reviewNotice = "";
    busy = "resuming";
    unfinishedError = "";
    render();
    try {
      const paper = await api.resume(id);
      if (paper.practiceId !== id || paper.sessionType !== sessionType || !paper.questions?.length) {
        throw new Error("未能恢复原试卷，请重试。");
      }
      const draft = drafts.read(id);
      const currentIds = new Set(paper.questions.map(question => question.id));
      startAnswering(
        { ...paper, courseTitle: paper.courseTitle || "学习课程" },
        new Map([...draft.answers].filter(([key]) => currentIds.has(key))),
        Math.min(draft.activeQuestion, paper.questions.length - 1),
      );
    } catch (failure) {
      unfinishedError = userMessage(failure, "未能恢复原试卷，请重试。");
    } finally {
      busy = "";
      render();
      root?.querySelector(".paper-heading h2")?.focus();
    }
  }

  function directory() {
    if (loadStatus === "loading") return loadingIndicator();
    if (loadStatus === "error") return notice(loadError, "error") + retry("reload-options");
    if (!courseList.length) return '<p class="empty-state">还没有购买课程，<a href="#courses">去选课</a></p>';
    const label = byChapter ? "选择练习章节" : "选择学习课程";
    return `<section class="practice-directory" aria-labelledby="directory-title">
      <div class="filter-fields">
        <h2 id="directory-title">${label}<small role="status"></small></h2>
        <label class="video-search">${icon("search")}
          <input type="search" name="courseSearch" value="${escape(courseSearch)}"
            aria-label="搜索${category}" placeholder="搜索${category}名称">
        </label>
      </div>
      <div class="choice-list">
        <ul class="owned-grid practice-courses">
          ${courseList.map((item, index) => {
            const { title, chapterCount, videoCount, durationSeconds } = item;
            const details = [
              byChapter && chapterCount > 1 && `展开 ${chapterCount} 章`,
              videoCount > 0 && `${videoCount} 节视频`,
              durationSeconds > 0 && durationText(durationSeconds),
            ].filter(Boolean);
            return `<li>
              <button type="button" class="owned-card" data-action="choose-course" data-index="${index}">
                ${purchasedCourseCover(item, baseUrl)}
                <span class="owned-copy">
                  <strong>${escape(title)}</strong>
                  <span class="owned-details">
                    <span class="owned-meta">${escape(details.join(" · "))}</span>
                    <span class="owned-open">${icon("next")}</span>
                  </span>
                </span>
              </button>
            </li>`;
          }).join("")}
        </ul>
        <p class="no-matches empty-state" hidden>没有找到相关${category}，换个关键词试试。</p>
      </div>
    </section>`;
  }

  function filterCourses(value) {
    courseSearch = value;
    const term = value.trim().toLowerCase();
    const list = root.querySelector(".choice-list");
    let visible = 0;
    list.querySelectorAll(".practice-courses li").forEach((row, index) => {
      row.hidden = !courseList[index].title.toLowerCase().includes(term);
      if (!row.hidden) visible += byChapter ? Number(courseList[index].chapterCount) || 1 : 1;
    });
    root.querySelector("#directory-title small").textContent = `${term ? "找到" : "共"} ${visible} ${byChapter ? "章" : "门"}`;
    list.querySelector(".no-matches").hidden = visible > 0;
    list.scrollTop = 0;
  }

  function detailToggle(video, index) {
    return `<button type="button" data-action="toggle-detail" aria-label="${escape(video.title)}的视频详情"
      aria-expanded="false" aria-controls="video-info-${index}" hidden>${icon("next")}</button>`;
  }

  // Only clipped rows need an expander. Recheck when the list reflows or a search reveals a row.
  const rowObserver = new ResizeObserver((entries) => {
    const changes = [];
    for (const { target } of entries) {
      if (!target.isConnected || target.hidden) continue;
      const toggle = target.querySelector('[aria-expanded="false"]');
      if (!toggle) continue;
      const clipped = [...target.querySelectorAll("strong, small")].some(node => node.scrollHeight > node.clientHeight + 1);
      if (toggle.hidden === clipped) changes.push([toggle, clipped]);
    }
    for (const [toggle, clipped] of changes) toggle.hidden = !clipped;
  });

  function watchVideoRows() {
    rowObserver.disconnect();
    root.querySelectorAll(".video-row").forEach(row => rowObserver.observe(row));
  }

  function filterVideos(value) {
    const term = value.trim().toLowerCase();
    const list = root.querySelector(".choice-list");
    let visible = 0;
    list.querySelectorAll(".video-row").forEach((row, index) => {
      const { title, summary } = videos[index];
      row.hidden = !`${title} ${summary ?? ""}`.toLowerCase().includes(term);
      if (!row.hidden) visible++;
    });
    root.querySelector(".video-count").textContent = term ? `找到 ${visible} 节` : `共 ${videos.length} 节`;
    list.querySelector(".no-matches").hidden = visible > 0;
    list.scrollTop = 0;
  }

  function selectionStatus() {
    if (!byChapter) return practiceSelection(videos, checked);
    return { selected: videos, valid: videos.length > 0 };
  }

  function refreshSelection(warning = "") {
    const form = root?.querySelector(".practice-options");
    if (!form) return;
    const { selected, seconds, valid, hint } = selectionStatus();
    const status = form.querySelector(".selection-status");
    status.textContent = !byChapter
      ? `已选 ${selected.length} 节，共 ${durationText(seconds)}`
      : selected.length ? `本章有 ${selected.length} 节视频` : "暂无可练习的章节";
    if (loadStatus !== "ready") status.textContent = "";
    status.classList.toggle("valid", valid);
    const limit = form.querySelector(".duration-limit");
    if (limit) {
      limit.textContent = [warning, hint].filter(Boolean).join(" ");
      limit.classList.toggle("attention", Boolean(warning || (selected.length && !valid)));
      form.querySelector('[data-action="clear-selection"]').hidden = !selected.length;
    }
    form.querySelector('[type="submit"]').disabled = Boolean(busy) || !valid || loadStatus !== "ready";
  }

  function chooser() {
    if (!course) return directory();
    const hasVideos = !byChapter && loadStatus === "ready" && videos.length > 0;
    const searchable = hasVideos && videos.length > 8;
    let choices;
    if (loadStatus === "loading") {
      choices = loadingIndicator();
    } else if (loadStatus === "error") {
      choices = notice(loadError, "error") + retry("reload-options");
    } else if (byChapter) {
      choices = videos.length ? `<ul class="chapter-videos" aria-label="本章视频">
        ${videos.map((video, index) => `<li class="video-row">${icon("play")}
          <span class="lesson-name" id="video-info-${index}"><strong>${escape(video.title)}</strong>${video.summary ? `<small>${escape(video.summary)}</small>` : ""}</span>
          ${detailToggle(video, index)}
        </li>`).join("")}
      </ul>` : empty("本章暂无可练习的视频，请选择其他章节。");
    } else {
      choices = videos.length ? videos.map((video, index) => `<div class="video-row">
        <label class="video-option" id="video-info-${index}">
          <input type="checkbox" name="videoId" value="${escape(video.videoId)}" ${checked.has(video.videoId) ? "checked" : ""}>
          <strong>${escape(video.title)}</strong>
          <small>${escape(video.summary)}</small>
          <span class="video-length">${icon("play")}${Number.isFinite(video.durationSeconds) ? durationText(video.durationSeconds) : "时长未知"}</span>
        </label>
        ${detailToggle(video, index)}
      </div>`).join("") : empty("此课程暂无可选视频。请选择其他课程。");
    }

    return `<form class="panel practice-options">
      <fieldset ${busy ? "disabled" : ""} class="filter-fields">
        <div class="practice-heading">
          <button type="button" data-action="back-to-courses">${icon("previous")}返回${category}</button>
          <h2 title="${escape(course.title)}">${escape(course.title)}</h2>
        </div>
        ${searchable ? `<label class="video-search">${icon("search")}
          <input type="search" aria-label="搜索视频或知识点" placeholder="搜索视频或知识点">
        </label>` : ""}
      </fieldset>
      ${hasVideos ? `<div class="video-heading">
        <strong id="video-heading">练习视频</strong>
        <button type="button" data-action="clear-selection" ${busy ? "disabled" : ""} hidden>清空选择</button>
        <span class="video-count" role="status">共 ${videos.length} 节</span>
      </div>` : ""}
      <div class="choice-list">
        <fieldset class="selection-fields" ${hasVideos ? 'aria-labelledby="video-heading"' : ""} ${busy ? "disabled" : ""}>
          ${choices}
          ${searchable ? '<p class="no-matches empty-state" hidden>没有找到相关视频，换个关键词试试。</p>' : ""}
        </fieldset>
      </div>
      ${taskError ? notice(taskError, "error") : ""}
      <div class="practice-actions">
        <div class="selection-summary">
          <p class="selection-status subtle" role="status"></p>
          ${hasVideos ? '<span class="duration-limit" role="status"></span>' : ""}
        </div>
        ${busy === "generating" ? `<div class="generation-wait xc-pending">
          ${xiaocongAvatar}
          <span role="status">生成题目中…</span>
          <span role="timer">已等待 <b class="generation-seconds">0</b> 秒</span>
        </div>` : ""}
        <button type="submit" class="button primary" disabled>生成题目</button>
      </div>
    </form>`;
  }

  function resultPage() {
    return `<div class="paper-heading">
      <h2>${escape(view.result.courseTitle)} · ${title}</h2>
    </div>
    <h2 class="result-heading sr-only" tabindex="-1">批改结果</h2>
    ${resultMarkup(view.result, view.activeQuestion)}
    <div class="button-row result-actions">
      <button type="button" class="button primary" data-action="reset">再做一套</button>
      <button type="button" class="button secondary" data-action="history">查看作答历史</button>
      <button type="button" class="button secondary" data-action="back">返回</button>
    </div>`;
  }

  function paper() {
    const { attempt, answers, activeQuestion } = view;
    return `<div class="paper-heading">
      <h2 tabindex="-1">${escape(attempt.courseTitle)} · ${title}</h2>
      ${byChapter ? "" : `<button type="button" class="button secondary" data-action="pause" ${busy ? "disabled" : ""}>保存并退出</button>`}
    </div>
      ${attempt.warnings?.length ? notice("部分视频的课件不完整，已用其余视频生成题目。") : ""}
      <form class="answer-form">
        <div class="question-deck">
          ${questionNav(attempt.questions, activeQuestion, answers)}
          <div class="question-window">
            <fieldset ${busy ? "disabled" : ""}>
              ${attempt.questions.map((question, index) => questionMarkup(question, index, answers.get(question.id), index === activeQuestion)).join("")}
            </fieldset>
          </div>
        </div>
        ${taskError ? notice(taskError, "error") : ""}
        <div class="practice-actions">
          <div><span class="subtle" id="answered-count"></span>
            ${byChapter ? "" : `<small class="draft-status ${saved ? "" : "unsaved"}" role="status">${saveStatus()}</small>`}
          </div>
          <button class="button primary" type="submit" aria-haspopup="dialog" ${busy ? "disabled" : ""}>${busy === "grading" ? "正在批改…" : "提交作答"}</button>
        </div>
      </form>
    `;
  }

  function historyMarkup() {
    if (historyStatus === "loading") return loadingIndicator();
    if (historyStatus === "error") return notice(historyError, "error") + retry("reload-history");
    return `<section class="panel history-panel" aria-labelledby="history-heading">
      <div class="panel-header">
        <h2 id="history-heading">${title}记录</h2>
      </div>
      ${history.length ? `<ul class="history-list">
        ${history.map((item) => `<li>
          <div><strong>${escape(item.courseTitle || "学习课程")}</strong><small>${formatDate(item.submittedAt)}</small></div>
          <span>${formatScore(item.totalScore)} / ${formatScore(item.fullScore)}</span>
          <button class="button secondary" type="button" data-action="review" data-id="${escape(item.practiceId)}">回顾<span class="sr-only"> ${escape(item.courseTitle || "")} ${formatDate(item.submittedAt)}</span></button>
        </li>`).join("")}
      </ul>` : empty(`完成一次${title}后，可在这里回顾作答和解析。`)}
    </section>`;
  }

  function updateGenerationTime(node) {
    if (!node?.isConnected) return;
    // 用请求起点计算时间，切回标签页或重新进入练习时仍能显示实际等待秒数。
    const elapsed = performance.now() - generationStartedAt;
    node.textContent = String(Math.floor(elapsed / 1000));
    generationTimer = setTimeout(() => updateGenerationTime(node), Math.ceil(1000 - elapsed % 1000));
  }

  function render() {
    clearTimeout(generationTimer);
    if (!root?.isConnected) return;
    // 出题/交卷后占用整页，避免侧栏等无关信息干扰作答。
    const focused = view.kind === "answer" || view.kind === "result";
    const tab = view.kind === "review" ? "history" : view.kind;
    document.body.classList.toggle("exam-focused", focused);
    renderUnfinished();
    root.querySelectorAll(".workspace-tabs button").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.action === tab));
      button.disabled = Boolean(busy);
    });
    rowObserver.disconnect();
    const content = root.querySelector(".practice-content");
    content.classList.toggle("with-paper", focused || view.kind === "review");
    if (busy === "resuming") {
      content.innerHTML = loadingIndicator();
    } else if (view.kind === "answer") {
      content.innerHTML = paper();
      showAnsweredCount();
    } else if (view.kind === "result") {
      content.innerHTML = resultPage();
    } else if (view.kind === "practice") {
      const keepFocus = content.querySelector('[data-action="back-to-courses"]:focus');
      content.innerHTML = chooser();
      if (content.querySelector(".practice-directory")) {
        filterCourses(courseSearch);
        content.querySelector(".choice-list").scrollTop = directoryScroll;
      } else if (course) {
        refreshSelection();
        if (busy === "generating") updateGenerationTime(content.querySelector(".generation-seconds"));
        watchVideoRows();
        if (keepFocus) content.querySelector('[data-action="back-to-courses"]').focus({ preventScroll: true });
      }
    } else if (view.kind === "review") {
      content.innerHTML = `<div class="paper-heading">
        <h2>${escape(view.result.courseTitle || "作答回顾")}</h2>
        <button type="button" class="button secondary" data-action="history">返回作答历史</button>
      </div>${resultMarkup(view.result, view.activeQuestion)}`;
    } else {
      content.innerHTML = reviewNotice + historyMarkup();
    }
    const current = content.querySelector('[aria-current="step"]');
    if (current) centerNumber(current);
  }

  function centerNumber(number) {
    const row = number.parentElement;
    row.scrollLeft = number.offsetLeft - (row.clientWidth - number.offsetWidth) / 2;
    row.scrollTop = number.offsetTop - (row.clientHeight - number.offsetHeight) / 2;
  }

  function goToQuestion(index) {
    const questions = root.querySelectorAll(view.kind === "answer" ? ".question" : ".review-item");
    if (!questions[index]) return;
    view.activeQuestion = index;
    saveProgress();
    // Keep the existing form controls and draft answers when switching questions.
    const nav = root.querySelector(".question-nav");
    const number = nav.querySelector(`.question-numbers [data-index="${index}"]`);
    nav.querySelector("[aria-current]").removeAttribute("aria-current");
    number.setAttribute("aria-current", "step");
    const [previous, next] = nav.querySelectorAll(":scope > button");
    previous.disabled = index === 0;
    previous.dataset.index = index - 1;
    next.disabled = index === questions.length - 1;
    next.dataset.index = index + 1;
    questions.forEach((question, i) => { question.hidden = i !== index; });
    root.querySelector(".question-window, .review-questions").scrollTop = 0;
    centerNumber(number);
    number.focus({ preventScroll: true });
  }

  function answeredCount() {
    return [...view.answers.values()].filter(answered).length;
  }

  function showAnsweredCount() {
    const node = root?.querySelector("#answered-count");
    if (node) node.textContent = `已答 ${answeredCount()} / ${view.attempt.questions.length} 题`;
  }

  async function loadOptions() {
    const request = ++loadRequest;
    loadStatus = "loading";
    videos = [];
    checked = new Set();
    taskError = "";
    render();
    try {
      if (!course) {
        const result = await api.purchasedCourses();
        if (request !== loadRequest) return;
        courseList = result.courses;
      } else if (byChapter && course.videos) {
        videos = course.videos;
      } else {
        const response = await api.availableVideos(course.courseId, byChapter ? "course" : "completed");
        if (request !== loadRequest) return;
        videos = response.videos ?? [];
        if (byChapter && videos.length) {
          const chapters = practiceChapters(course, videos);
          const index = courseList.indexOf(course);
          if (chapters.length > 1) {
            // Expand only this module in place. Never submit a mix of chapters.
            courseList.splice(index, 1, ...chapters);
            return showDirectory(index);
          }
          course.chapterId = chapters[0].chapterId;
        }
      }
      loadStatus = "ready";
    } catch (failure) {
      if (request !== loadRequest) return;
      loadStatus = "error";
      loadError = userMessage(failure, "暂时无法加载课程，请稍后重试。");
    }
    render();
  }

  function showQuota({ used, limit }) {
    const dialog = root.querySelector(".quota-dialog");
    const usage = used && limit ? `<span>已用 <strong>${escape(used)} / ${escape(limit)}</strong> 次</span>` : "";
    dialog.innerHTML = `
      <button class="dialog-close" type="button" data-action="dismiss-quota" aria-label="关闭提示">${icon("close")}</button>
      <svg class="quota-calendar" viewBox="0 0 240 128" aria-hidden="true"><use href="./assets/practice-calendar.svg#calendar"/></svg>
      <h2 id="quota-title" tabindex="-1" autofocus>今日${title}次数已用完</h2>
      <p id="quota-detail">${usage}<span>明天 <strong>00:00</strong> 恢复</span></p>
      <div class="dialog-actions">
        <button type="button" class="button secondary" data-action="dismiss-quota">我知道了</button>
        <button type="button" class="button dialog-primary" data-action="quota-history">${icon("history")}查看作答历史</button>
      </div>`;
    dialog.showModal();
  }

  async function generate() {
    const { selected, valid } = selectionStatus();
    if (busy || view.kind !== "practice" || !valid) return;
    let quota;
    busy = "generating";
    generationStartedAt = performance.now();
    taskError = "";
    render();
    try {
      const { courseId, courseTitle = course.title } = course;
      const result = byChapter
        ? await api.generateExam(courseId, courseTitle, course.chapterId, selected)
        : await api.generatePractice(courseId, selected);
      if (!Array.isArray(result.questions) || !result.questions.length) {
        taskError = "暂时无法生成题目，请稍后重试。";
        return;
      }
      startAnswering({ ...result, courseTitle });
    } catch (failure) {
      if (failure instanceof PracticeQuotaError) quota = failure;
      else taskError = userMessage(failure, "暂时无法生成题目，请稍后重试。");
    } finally {
      busy = "";
      render();
      root?.querySelector(view.kind === "answer" ? ".paper-heading h2" : ".practice-actions button")?.focus();
      if (quota && root?.isConnected) showQuota(quota);
    }
  }

  function requestSubmission() {
    if (busy || view.kind !== "answer") return;
    const count = answeredCount();
    if (!count) {
      taskError = "请至少完成一道题再提交。";
      render();
      root?.querySelector(".question:not([hidden]) [data-question]")?.focus();
      return;
    }
    const dialog = root.querySelector(".submit-dialog");
    const total = view.attempt.questions.length;
    const progress = count === total
      ? `已完成全部 ${total} 题`
      : `已答 ${count} / ${total} 题，还有 <strong>${total - count} 题未答</strong>`;
    dialog.innerHTML = `
      <button class="dialog-close" type="button" data-action="cancel-submit" aria-label="关闭提示">${icon("close")}</button>
      <img src="./assets/${byChapter ? "chapter" : "practice"}.svg" width="90" height="76" alt="">
      <h2 id="submit-title" tabindex="-1" autofocus>确认提交答案吗？</h2>
      <p id="submit-detail">${progress}<br>提交后将无法修改答案。</p>
      <div class="dialog-actions">
        <button type="button" class="button secondary" data-action="cancel-submit">继续作答</button>
        <button type="button" class="button dialog-primary" data-action="confirm-submit">${icon("send")}确认提交</button>
      </div>`;
    dialog.showModal();
  }

  async function submitAnswers() {
    const dialog = root.querySelector(".submit-dialog");
    if (!dialog.open || busy || view.kind !== "answer") return;
    dialog.close();
    const { attempt, answers } = view;
    const submitted = [...answers].filter(([, answer]) => answered(answer)).map(([questionId, answer]) => ({ questionId, answer }));
    busy = "grading";
    taskError = "";
    render();
    try {
      const { results, ...summary } = await api.grade(attempt.practiceId, submitted);
      const questions = new Map(attempt.questions.map(question => [question.id, question]));
      const items = results.map(item => ({
        ...questions.get(item.questionId), ...item, answer: answers.get(item.questionId),
      }));
      view = {
        kind: "result", result: { ...summary, courseTitle: attempt.courseTitle, items },
        activeQuestion: 0, returnTo: view.returnTo,
      };
      drafts.remove(attempt.practiceId);
      unfinishedRequest++;
      unfinished = unfinished.filter(item => item.practiceId !== attempt.practiceId);
    } catch (failure) {
      taskError = userMessage(failure, "暂时无法提交答案，请稍后重试。");
    } finally {
      busy = "";
      render();
      root?.querySelector(view.kind === "result" ? ".result-heading" : ".practice-actions button")?.focus();
    }
  }

  async function loadHistory() {
    const request = ++historyRequest;
    historyStatus = "loading";
    render();
    try {
      const response = await api.history(sessionType);
      if (request !== historyRequest) return;
      history = response.sessions ?? [];
      historyStatus = "ready";
    } catch (failure) {
      if (request !== historyRequest) return;
      historyStatus = "error";
      historyError = userMessage(failure, "暂时无法加载作答历史，请稍后重试。");
    }
    render();
  }

  function returnToPractice() {
    historyRequest++;
    reviewRequest++;
    view = { kind: "practice" };
    taskError = "";
  }

  function showHistory() {
    if (busy) return;
    reviewRequest++;
    view = { kind: "history" };
    reviewNotice = "";
    void loadUnfinished();
    void loadHistory();
  }

  async function loadReview(id) {
    if (busy || view.kind !== "history") return;
    const request = ++reviewRequest;
    reviewNotice = loadingIndicator("inline");
    render();
    try {
      const response = await api.review(id);
      if (request !== reviewRequest) return;
      view = { kind: "review", result: response, activeQuestion: 0 };
      reviewNotice = "";
    } catch (failure) {
      if (request !== reviewRequest) return;
      reviewNotice = notice(userMessage(failure, "暂时无法读取批改详情，请稍后重试。"));
    }
    render();
  }

  function updateAnswer(input) {
    const { attempt, answers } = view;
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
    saveProgress();
    const number = root.querySelector(`.question-numbers [data-index="${input.dataset.question}"]`);
    number.dataset.state = answered(answers.get(question.id)) ? "已答" : "未答";
    number.setAttribute("aria-label", `第 ${Number(input.dataset.question) + 1} 题，${number.dataset.state}`);
    if (taskError && answered(answers.get(question.id))) {
      taskError = "";
      root.querySelector(".answer-form .error")?.remove();
    }
    showAnsweredCount();
  }

  function showDirectory(index) {
    loadRequest++; // Ignore late video responses after returning to the directory.
    course = undefined;
    videos = [];
    loadStatus = "ready";
    render();
    root.querySelector(`[data-action="choose-course"][data-index="${index}"]`)?.focus({ preventScroll: true });
  }

  return function mount(container) {
    // 重新进入练习模块时只保留未交卷的作答，已提交的试卷从作答历史回顾。
    if (view.kind !== "answer") returnToPractice();
    container.innerHTML = workspace(title, description, `
      <div class="workspace-tabs" aria-label="练习视图">
        <button type="button" data-action="practice">开始练习</button>
        <button type="button" data-action="history">作答历史</button>
      </div>
      <section class="unfinished" aria-label="未提交的练习" hidden></section>
      <div class="practice-content"></div>
      <dialog class="practice-dialog quota-dialog" aria-labelledby="quota-title" aria-describedby="quota-detail" closedby="any"></dialog>
      <dialog class="practice-dialog submit-dialog" aria-labelledby="submit-title" aria-describedby="submit-detail" closedby="any"></dialog>`);
    root = container.firstElementChild;
    enableBackdropClose(root.querySelector(".quota-dialog"));
    enableBackdropClose(root.querySelector(".submit-dialog"));
    root.addEventListener("input", ({ target }) => {
      if (target.hasAttribute("data-question")) updateAnswer(target);
      if (target.name === "courseSearch") filterCourses(target.value);
      else if (target.type === "search") filterVideos(target.value);
    });
    root.addEventListener("keydown", (event) => {
      // Pressing Enter in the video filter should never generate a paper.
      if (event.target.type === "search" && event.key === "Enter" && !event.isComposing) event.preventDefault();
    });
    root.addEventListener("change", ({ target }) => {
      if (target.name !== "videoId") return;
      const next = new Set(checked);
      if (target.checked) next.add(target.value);
      else next.delete(target.value);
      if (!practiceSelection(videos, next).continuous) {
        target.checked = !target.checked;
        refreshSelection(target.checked ? "请从首尾取消，保持连续。" : "不能跳选，请勾选相邻视频。");
        return;
      }
      checked = next;
      refreshSelection();
    });
    root.addEventListener("submit", (event) => {
      event.preventDefault();
      if (event.target.matches(".practice-options")) void generate();
      if (event.target.matches(".answer-form")) requestSubmission();
    });
    root.addEventListener("click", ({ target, detail }) => {
      const button = target.closest("button");
      switch (button?.dataset.action) {
        case "choose-course":
          directoryScroll = root.querySelector(".choice-list").scrollTop;
          course = courseList[Number(button.dataset.index)];
          void loadOptions();
          root.querySelector('[data-action="back-to-courses"]').focus({ preventScroll: true });
          break;
        case "back-to-courses": showDirectory(courseList.indexOf(course)); break;
        case "clear-selection":
          checked.clear();
          root.querySelectorAll('[name="videoId"]').forEach(input => { input.checked = false; });
          refreshSelection();
          break;
        case "toggle-detail":
          button.setAttribute("aria-expanded", String(button.getAttribute("aria-expanded") !== "true"));
          break;
        case "jump": goToQuestion(Number(button.dataset.index)); break;
        case "cancel-submit": root.querySelector(".submit-dialog").close(); break;
        case "confirm-submit": void submitAnswers(); break;
        case "dismiss-quota": root.querySelector(".quota-dialog").close(); break;
        case "quota-history":
          root.querySelector(".quota-dialog").close();
          showHistory();
          // 仅键盘或辅助技术激活时转移焦点，避免点按后标签残留焦点框。
          if (detail === 0) root.querySelector('.workspace-tabs [data-action="history"]').focus({ preventScroll: true });
          break;
        case "history": showHistory(); break;
        case "reload-options": void loadOptions(); break;
        case "reload-history": void loadHistory(); break;
        case "review": void loadReview(button.dataset.id); break;
        case "resume": void resume(button.dataset.id); break;
        case "reload-unfinished": void loadUnfinished(); break;
        case "practice":
        case "pause":
        case "back":
        case "reset":
          if (busy) break;
          if (button.dataset.action === "back" && view.returnTo === "history") {
            showHistory();
            break;
          }
          saveProgress();
          returnToPractice();
          render();
          void loadUnfinished();
          if (button.dataset.action !== "practice") {
            root.querySelector('[data-action="back-to-courses"], [data-action="choose-course"]')?.focus();
          }
          break;
      }
    });
    render();
    if (view.kind === "practice") {
      void loadUnfinished();
      if (!loadRequest || loadStatus === "error") void loadOptions();
    }
  };
}
