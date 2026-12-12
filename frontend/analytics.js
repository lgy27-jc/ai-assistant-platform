import { empty, escape, formatDate, formatPercent, notice, retry, workspace } from "./ui.js";

function overview(profile) {
  const values = [
    ["学习课程", profile.courseCount ?? 0],
    ["总体正确率", formatPercent(profile.overallAccuracy)],
    ["主观题得分率", formatPercent(profile.subjectiveAverageScore)],
  ];
  if (Number.isFinite(profile.completedVideoCount)) {
    values.splice(1, 0, ["已学视频", `${profile.completedVideoCount} / ${profile.totalVideoCount ?? 0}`]);
  }
  return `<dl class="metrics">
    ${values.map(([label, value]) => `<div><dt>${label}</dt><dd>${escape(value)}</dd></div>`).join("")}
  </dl>`;
}

function trendMarkup(trend) {
  return trend.length ? `<ul class="trend-list">
    ${trend.map(({ chapterTitle, chapterId, periodDate, accuracy }) => `
      <li>
        <div><strong>${escape(chapterTitle || chapterId)}</strong><small>${escape(periodDate)}</small></div>
        ${Number.isFinite(accuracy) ? `<meter aria-label="${escape(chapterTitle || chapterId)}正确率" min="0" max="1" value="${Math.min(1, Math.max(0, accuracy))}"></meter>` : ""}
        <span>${formatPercent(accuracy)}</span>
      </li>
    `).join("")}
  </ul>` : empty("完成一次练习后即可查看章节正确率。");
}

function weakMarkup(items) {
  return items.length ? `<ul class="weak-list">
    ${items.map(({ chapterTitle, chapterId, accuracy, reason }) => `
      <li><div><strong>${escape(chapterTitle || chapterId)}</strong><span>${formatPercent(accuracy)}</span></div>
        ${reason ? `<p>${escape(reason)}</p>` : ""}
      </li>
    `).join("")}
  </ul>` : empty("当前暂无需要重点复习的章节。");
}

export function mountAnalytics(container, api) {
  container.innerHTML = workspace("学情分析", "查看近期作答和需要复习的章节。", '<div class="analytics-content" aria-label="学情详情"></div>');
  const content = container.querySelector(".analytics-content");

  async function load() {
    content.innerHTML = notice("正在加载学情…");
    try {
      const { profile, masteryTrend, weakPoints } = await api.analytics();
      if (!content.isConnected) return;
      content.innerHTML = `
        ${overview(profile)}
        <p class="subtle activity">最近学习 ${formatDate(profile.lastActiveAt)}</p>
        <div class="analytics-layout">
          <section class="panel analytics-panel" aria-labelledby="trend-heading">
            <h2 id="trend-heading">掌握趋势</h2>
            ${trendMarkup(masteryTrend ?? [])}
          </section>
          <section class="panel analytics-panel" aria-labelledby="weak-heading">
            <h2 id="weak-heading">建议复习</h2>
            ${weakMarkup(weakPoints ?? [])}
            <a class="button secondary" href="#center/practice">开始练习</a>
          </section>
        </div>`;
    } catch (failure) {
      if (content.isConnected) content.innerHTML = notice(failure.message, "error") + retry("reload");
    }
  }

  content.addEventListener("click", ({ target }) => {
    if (target.closest('[data-action="reload"]')) void load();
  });
  void load();
}
