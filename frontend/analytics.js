import { empty, escape, formatDate, formatPercent, icon, notice, retry, workspace } from "./ui.js";

function overview(profile) {
  const rate = (value) => Number.isFinite(value) ? formatPercent(value) : "—";
  const values = [
    ["book", "学习课程", profile.courseCount ?? 0],
    ["target", "总体正确率", rate(profile.overallAccuracy)],
    ["practice", "主观题得分率", rate(profile.subjectiveAverageScore)],
  ];
  if (Number.isFinite(profile.completedVideoCount)) {
    values.splice(1, 0, ["play", "已学视频", profile.completedVideoCount, profile.totalVideoCount]);
  }
  return `<dl class="metrics">
    ${values.map(([symbol, label, value, total]) => `<div>
      <dt>${icon(symbol)}${label}</dt>
      <dd>${escape(value)}${Number.isFinite(total) ? ` <small>/ ${total}</small>` : ""}</dd>
    </div>`).join("")}
  </dl>
  <p class="subtle analytics-rule">待评题目暂不计入学情统计；正确率与主观题得分率只按已判作答计算。</p>`;
}

function trendMarkup(trend, courseNames) {
  return trend.length ? `<ul class="trend-list">
    ${trend.map(({ chapterTitle, chapterId, periodDate, accuracy }) => {
      const name = courseNames.get(chapterId) || chapterTitle || chapterId || "未分章";
      return `<li>
        <div><strong>${escape(name)}</strong><small>${escape(periodDate)}</small></div>
        ${Number.isFinite(accuracy) ? `<meter aria-label="${escape(name)}正确率" min="0" max="1" value="${Math.min(1, Math.max(0, accuracy))}"></meter>` : ""}
        <span>${formatPercent(accuracy)}</span>
      </li>`;
    }).join("")}
  </ul>` : empty("暂无章节正确率。");
}

function weakMarkup(items, courseNames) {
  return items.length ? `<ul class="weak-list">
    ${items.map(({ chapterTitle, chapterId, accuracy, reason }) => {
      const name = courseNames.get(chapterId) || chapterTitle || chapterId || "未分章";
      return `<li><div><strong>${escape(name)}</strong><span>${formatPercent(accuracy)}</span></div>
        ${reason ? `<p>${escape(reason)}</p>` : ""}
      </li>`;
    }).join("")}
  </ul>` : empty("当前暂无需要重点复习的章节。");
}

function details({ profile, masteryTrend = [], weakPoints = [] }, courseNames) {
  const start = `<a class="button primary" href="#center/practice">开始练习 ${icon("arrow")}</a>`;
  const hasRecords = masteryTrend?.length || weakPoints?.length || Number.isFinite(profile.overallAccuracy)
    || Number.isFinite(profile.subjectiveAverageScore);
  if (!hasRecords) return `<section class="analytics-empty">
    <img src="./assets/analytics.svg" alt="" width="108" height="92">
    <h2>还没有作答记录</h2>
    <p>完成一次练习，就能看到各章正确率和复习建议。</p>
    ${start}
  </section>`;
  return `<div class="analytics-layout">
    <section class="analytics-panel" aria-labelledby="trend-heading">
      <h2 id="trend-heading">${icon("analytics")} 掌握趋势</h2>
      ${trendMarkup(masteryTrend ?? [], courseNames)}
    </section>
    <section class="analytics-panel" aria-labelledby="weak-heading">
      <h2 id="weak-heading">${icon("book")} 建议复习</h2>
      ${weakMarkup(weakPoints ?? [], courseNames)}
    </section>
  </div>
  <div class="analytics-actions">
    <span class="subtle">最近学习 ${formatDate(profile.lastActiveAt)}</span>
    ${start}
  </div>`;
}

export function mountAnalytics(container, api) {
  container.innerHTML = workspace("学情分析", "查看近期作答和需要复习的章节。", '<div class="analytics-content" aria-label="学情详情"></div>');
  const content = container.querySelector(".analytics-content");

  async function load() {
    content.innerHTML = notice("正在加载学情…");
    try {
      const [data, purchased] = await Promise.all([
        api.analytics(),
        api.purchasedCourses().catch(() => ({ courses: [] })),
      ]);
      // 学情里的 chapterId 可能来自课程模块，也可能来自视频所属章节；
      // 两种编号都映射到课程名，避免前端出现原始 ID。
      const courseNames = new Map();
      await Promise.all(purchased.courses.map(async course => {
        courseNames.set(course.courseId, course.title);
        try {
          const { videos } = await api.availableVideos(course.courseId, "course");
          for (const video of videos ?? []) {
            if (video.chapterId) courseNames.set(video.chapterId, course.title);
          }
        } catch {
          // 课程目录拉取失败时只保留 courseId 映射，不影响学情主体展示。
        }
      }));
      if (content.isConnected) content.innerHTML = overview(data.profile) + details(data, courseNames);
    } catch (failure) {
      if (content.isConnected) content.innerHTML = notice(failure.message, "error") + retry("reload");
    }
  }

  content.addEventListener("click", ({ target }) => {
    if (target.closest('[data-action="reload"]')) void load();
  });
  void load();
}
