import { chapterSeries, mountPlot, validRate } from "./analytics-chart.js";
import { paperBreakdown } from "./result-summary.js";
import { empty, escape, formatDate, formatPercent, formatScore, icon, notice, retry, workspace } from "./ui.js";

function rateMetric(symbol, label, value, hint) {
  const known = validRate(value);
  return `<div>
    <dt>${icon(symbol)}${label}</dt>
    <dd>${known ? formatPercent(value) : "—"}<small>${hint}</small></dd>
    ${known ? `<svg viewBox="0 0 44 44" class="metric-ring" aria-hidden="true">
      <circle cx="22" cy="22" r="18"/>
      <circle cx="22" cy="22" r="18" pathLength="100" stroke-dasharray="100" stroke-dashoffset="${100 - 100 * value}"/>
    </svg>` : ""}
  </div>`;
}

function overview(profile) {
  return `<dl class="metrics">
    ${rateMetric("target", "总体正确率", profile.overallAccuracy, "已批改题目中答对或达标的比例")}
    ${rateMetric("practice", "主观题得分率", profile.subjectiveAverageScore, "论述题与情境题的平均得分率")}
  </dl>`;
}

function emptyReport(lastActiveAt) {
  return `<div class="analytics-empty">
    <img src="./assets/analytics.svg" alt="" width="94" height="80">
    <h2>${lastActiveAt ? "暂无评分结果" : "还没有作答记录"}</h2>
    <p class="subtle">${lastActiveAt ? `最近作答于 ${formatDate(lastActiveAt)}。待批改的题目暂不计入统计。`
      : "提交练习并完成批改后，就能查看章节正确率、题型得分率和复习建议。"}</p>
    <div class="button-row">
      <a class="button primary" href="#center/practice">自主练习 ${icon("arrow")}</a>
      <a class="button secondary" href="#center/chapter">章节练习 ${icon("arrow")}</a>
    </div>
  </div>`;
}

function bar(rate) {
  return `<div class="analytics-track" aria-hidden="true"><span style="width:${rate * 100}%"></span></div>`;
}

function chapterLabels(rows) {
  const names = new Map();
  for (const { chapterId, chapterTitle } of rows) {
    if (chapterTitle && chapterTitle !== chapterId) names.set(chapterId || chapterTitle, chapterTitle);
  }
  let unknown = 0;
  for (const row of rows) {
    const key = row.chapterId || row.chapterTitle;
    if (!names.has(key)) names.set(key, key ? `章节 ${++unknown}` : "未分章");
  }
  return names;
}

// Fill in missing labels without blocking the report or resetting the student's selection.
async function resolveLabels(root, rows, api) {
  const ids = new Set(rows.filter(row => row.chapterId && (!row.chapterTitle || row.chapterTitle === row.chapterId))
    .map(row => row.chapterId));
  for (const row of rows) {
    if (row.chapterTitle && row.chapterTitle !== row.chapterId) ids.delete(row.chapterId);
  }
  if (!ids.size) return;
  const result = await api.purchasedCourses().catch(() => null);
  if (!root.isConnected || !result) return;
  const names = new Map(result.courses.map(course => [course.courseId, course.title]));
  if ([...ids].some(id => !names.has(id))) {
    await Promise.all(result.courses.map(async course => {
      const info = await api.availableVideos(course.courseId, "course").catch(() => null);
      for (const video of info?.videos ?? []) {
        if (video.chapterId && !names.has(video.chapterId)) names.set(video.chapterId, video.chapterTitle || course.title);
      }
    }));
  }
  if (!root.isConnected) return;
  for (const node of root.querySelectorAll("[data-chapter]")) {
    const id = node.dataset.chapter;
    if (ids.has(id) && names.get(id)) node.textContent = names.get(id);
  }
}

function showChapters(panel, series, weak, names) {
  const chart = panel.querySelector(".trend-chart");
  const feedback = panel.querySelector(".analytics-feedback");
  const picker = panel.querySelector(".trend-picker");
  const suggested = weak.length > 0;
  // A daily accuracy is not a cumulative rate. Only the API can rank weak chapters.
  const rows = suggested ? weak.map(row => ({ ...row, key: row.chapterId || row.chapterTitle }))
    : series.map(({ key, points }) => ({ key, accuracy: points.at(-1).value, date: points.at(-1).name }))
      .sort((a, b) => a.accuracy - b.accuracy);
  feedback.innerHTML = `<h2>${icon("book")}${suggested ? "优先复习" : "各章最近表现"}
      <small>${suggested ? "累计正确率" : "最近作答日正确率"}</small></h2>
    <ul class="${suggested ? "weak-list" : "chapter-rates"}">${rows.map(({ key, accuracy, reason, date }) => {
      const index = series.findIndex(group => group.key === key);
      const label = `<strong data-chapter="${escape(key)}">${escape(names.get(key))}</strong>
        <span>${formatPercent(accuracy)}</span>`;
      return `<li>${index < 0 ? `<div>${label}</div>` : `<button type="button" data-series="${index}">${label}</button>`}
        ${bar(accuracy)}
        ${reason || date ? `<p>${escape(reason || date)}</p>` : ""}
      </li>`;
    }).join("")}</ul>`;
  if (!series.length) {
    chart.innerHTML = empty("暂无按作答日统计的章节正确率。");
    return;
  }
  picker.innerHTML = series.length === 1
    ? `<span data-chapter="${escape(series[0].key)}">${escape(series[0].title)}</span>`
    : `<select aria-label="选择章节">${series.map(({ key, title }) =>
      `<option data-chapter="${escape(key)}">${escape(title)}</option>`).join("")}</select>`;
  const select = picker.querySelector("select");
  function show(index) {
    if (select) select.selectedIndex = index;
    for (const button of feedback.querySelectorAll("[data-series]")) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.series) === index));
    }
    mountPlot(chart, series[index].points);
  }
  select?.addEventListener("change", () => show(select.selectedIndex));
  feedback.querySelector("ul").addEventListener("click", ({ target }) => {
    const button = target.closest("[data-series]");
    if (!button) return;
    show(Number(button.dataset.series));
    chart.scrollIntoView({ block: "nearest" });
  });
  const firstMatch = feedback.querySelector("[data-series]");
  show(suggested && firstMatch ? Number(firstMatch.dataset.series) : 0);
}

function scoreMarkup({ types, excluded }) {
  if (!types.length) return empty("本次练习暂无可统计的得分。");
  return `<ul class="type-rates">${types.map(({ label, score, max, count, rate }) => `<li>
    <strong>${escape(label)}</strong>
    <small>${count} 题 · ${formatScore(score)} / ${formatScore(max)} 分</small>
    <b>${formatPercent(rate)}</b>
    ${bar(rate)}
  </li>`).join("")}</ul>
  ${excluded ? `<p class="subtle">另有 ${excluded} 题暂无有效评分，未计入统计。</p>` : ""}`;
}

function lossMarkup({ types, losses }) {
  if (!losses.length) return empty(types.length ? "本次练习已计分的题目全部满分。" : "有评分结果后可查看失分题。");
  return losses.map(({ number, label, item }, index) => `<details ${index === 0 ? "open" : ""}>
    <summary>第 ${number} 题 · ${escape(label)}
      <span>${formatScore(item.score)} / ${formatScore(item.maxScore ?? item.points)} 分</span>
    </summary>
    <p>${escape(item.stem)}</p>
    ${item.feedback ? `<p>${escape(item.feedback)}</p>` : ""}
    ${item.explanation && item.explanation !== item.feedback ? `<p>${escape(item.explanation)}</p>` : ""}
  </details>`).join("");
}

// Fetch just the selected paper. History totals can include questions awaiting review.
async function showPaper(panel, api) {
  const chart = panel.querySelector(".trend-chart");
  const feedback = panel.querySelector(".analytics-feedback");
  const picker = panel.querySelector(".trend-picker");
  chart.innerHTML = notice("正在加载作答记录…");
  feedback.innerHTML = `<h2>${icon("search")}失分题解析<small>优先看低得分率题型</small></h2><div class="loss-list"></div>`;
  const losses = feedback.querySelector(".loss-list");
  const history = await api.history().catch(() => null);
  if (!losses.isConnected) return;
  if (!Array.isArray(history?.sessions)) {
    chart.innerHTML = notice("暂时无法读取作答记录。", "error") + retry("reload-paper");
    return;
  }
  if (!history.sessions.length) {
    chart.innerHTML = empty("暂无可查看的已提交练习。");
    return;
  }
  picker.innerHTML = `<select aria-label="选择练习">${history.sessions.map(session => {
    const kind = session.sessionType === "chapter_exam" ? "章节练习" : "自主练习";
    return `<option value="${escape(session.practiceId)}">${formatDate(session.submittedAt)} · ${kind}${session.courseTitle ? " · " + escape(session.courseTitle) : ""}</option>`;
  }).join("")}</select>`;
  const select = picker.querySelector("select");
  async function draw() {
    chart.innerHTML = notice("正在加载批改详情…");
    losses.replaceChildren();
    const loading = chart.firstElementChild;
    const review = await api.review(select.value).catch(() => null);
    if (!loading.isConnected) return;
    if (!Array.isArray(review?.items)) {
      chart.innerHTML = notice("暂时无法读取批改详情。", "error") + retry("reload-review");
      chart.querySelector("button").addEventListener("click", draw);
      return;
    }
    const result = paperBreakdown(review.items);
    feedback.querySelector("small").hidden = !result.losses.length;
    chart.innerHTML = scoreMarkup(result);
    losses.innerHTML = lossMarkup(result);
    feedback.scrollTop = 0;
  }
  select.addEventListener("change", draw);
  await draw();
}

export function mountAnalytics(container, api) {
  container.innerHTML = workspace("学情分析", "查看答题表现，找出需要复习的章节和题型。", '<div class="analytics-content" aria-label="学情详情"></div>');
  const content = container.querySelector(".analytics-content");

  async function load() {
    content.innerHTML = notice("正在加载学情…");
    try {
      const { profile, masteryTrend, weakPoints } = await api.analytics();
      if (!content.isConnected) return;
      const weak = (weakPoints ?? []).filter(row => validRate(row.accuracy));
      const trend = masteryTrend ?? [];
      const rows = [...trend, ...weak];
      const names = chapterLabels(rows);
      const series = chapterSeries(trend, names);
      const hasChapters = series.length || weak.length;
      if (!hasChapters && !validRate(profile.overallAccuracy) && !validRate(profile.subjectiveAverageScore)) {
        content.innerHTML = overview(profile) + emptyReport(profile.lastActiveAt);
        return;
      }
      content.innerHTML = overview(profile) + `
        <div class="analytics-layout">
          <section class="analytics-panel" aria-label="答题表现">
            <div class="trend-header">
              ${hasChapters ? `<div class="report-switch">
                <button type="button" data-view="chapters">章节正确率</button>
                <button type="button" data-view="paper">题型得分率</button>
              </div>` : `<h2>${icon("analytics")}题型得分率</h2>`}
              <div class="trend-picker"></div>
            </div>
            <div class="trend-chart"></div>
          </section>
          <section class="analytics-panel analytics-feedback" aria-label="学习反馈"></section>
        </div>
        <div class="analytics-actions">
          <span class="subtle">${profile.lastActiveAt ? `最近作答 ${formatDate(profile.lastActiveAt)}` : "仅统计已批改的题目"}；待评题目暂不计入学情统计</span>
          <a class="button primary" href="#center/${weak.length ? "chapter" : "practice"}">${weak.length ? "章节练习" : "自主练习"} ${icon("arrow")}</a>
        </div>`;
      const panel = content.querySelector(".analytics-layout");
      const tabs = panel.querySelectorAll(".report-switch button");
      function switchView(view) {
        for (const tab of tabs) tab.setAttribute("aria-pressed", String(tab.dataset.view === view));
        panel.querySelector(".trend-picker").replaceChildren();
        panel.querySelector(".trend-chart").replaceChildren();
        panel.querySelector(".analytics-feedback").replaceChildren();
        if (view === "paper") void showPaper(panel, api);
        else {
          showChapters(panel, series, weak, names);
          void resolveLabels(panel, rows, api);
        }
      }
      panel.addEventListener("click", ({ target }) => {
        const tab = target.closest(".report-switch button");
        if (tab?.getAttribute("aria-pressed") === "false") switchView(tab.dataset.view);
        if (target.closest('[data-action="reload-paper"]')) switchView("paper");
      });
      switchView(hasChapters ? "chapters" : "paper");
    } catch (failure) {
      if (content.isConnected) content.innerHTML = notice(failure.message, "error") + retry("reload");
    }
  }

  content.addEventListener("click", ({ target }) => {
    if (target.closest('[data-action="reload"]')) void load();
  });
  void load();
}
