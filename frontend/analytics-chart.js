import { empty, escape, formatPercent, formatScore, icon } from "./ui.js";

const pageSize = 8;
export const validRate = value => Number.isFinite(value) && value >= 0 && value <= 1;

// The API reports one rate per chapter and submission day, without sample sizes.
// Keep chapters separate so a day with multiple chapters never becomes a made-up average.
export function chapterSeries(rows, names) {
  const groups = new Map();
  for (const row of rows) {
    if (!validRate(row.accuracy) || !/^\d{4}-\d{2}-\d{2}$/.test(row.periodDate)) continue;
    const key = row.chapterId || row.chapterTitle;
    if (!key) continue;
    if (!groups.has(key)) {
      groups.set(key, { key, title: names.get(key) || "未分章", points: [] });
    }
    groups.get(key).points.push({
      label: row.periodDate.slice(5).replace("-", "/"),
      name: row.periodDate,
      value: row.accuracy,
      display: formatPercent(row.accuracy),
    });
  }
  const series = [...groups.values()];
  for (const group of series) {
    group.points.sort((a, b) => a.name.localeCompare(b.name));
    group.points.forEach((point, index) => {
      if (!index) return;
      const change = Math.round((point.value - group.points[index - 1].value) * 1000) / 10;
      point.comparison = change === 0 ? "与上个作答日持平"
        : `较上个作答日${change > 0 ? "提高" : "下降"} ${formatScore(Math.abs(change))} 个百分点`;
    });
  }
  return series.sort((a, b) => b.points.at(-1).name.localeCompare(a.points.at(-1).name));
}

function curve(levels) {
  const x = i => (i + .5) * 100 / levels.length;
  const path = levels.map((level, i) => `${i ? "L" : "M"}${x(i)} ${100 - level}`).join(" ");
  return `<svg class="trend-curve" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id="trend-wash" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox">
        <stop stop-color="#1bc5ad" stop-opacity=".26"/>
        <stop offset="1" stop-color="#1bc5ad" stop-opacity=".02"/>
      </linearGradient>
    </defs>
    <path d="${path} V100 H${x(0)} Z" fill="url(#trend-wash)"/>
    <path d="${path}" fill="none" stroke="#09998d" stroke-width="3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
  </svg>`;
}

function plotMarkup(points) {
  const levels = points.map(point => point.value * 100);
  const line = points.length > 1;
  return `<div class="trend-plot">
    ${[4, 3, 2, 1, 0].map(i => `<div class="trend-gridline" style="bottom:${25 * i}%" aria-hidden="true">
      <span>${formatPercent(i / 4)}</span>
    </div>`).join("")}
    ${line ? curve(levels) : ""}
    ${points.map((point, i) => `<button type="button" data-point="${i}" aria-pressed="false"
      aria-label="${escape(point.name)}，${escape(point.display)}" style="--level:${levels[i]}%;--delay:${i * 45}ms">
      <span class="${line || point.value === 0 ? "trend-dot" : "trend-bar"}"></span>
      <span class="trend-tick">${escape(point.label)}</span>
    </button>`).join("")}
  </div>`;
}

export function mountPlot(container, points) {
  if (!points.length) {
    container.innerHTML = empty("暂无章节正确率。");
    return;
  }
  const count = Math.ceil(points.length / pageSize);
  let page = count - 1;
  container.innerHTML = `<div class="trend-graphic"></div>
    <div class="trend-detail">
      <div class="trend-reading"><span></span><small></small><strong></strong></div>
      ${count > 1 ? `<div class="trend-pager">
        <button type="button" aria-label="上一组">${icon("previous")}</button>
        <small></small>
        <button type="button" aria-label="下一组">${icon("next")}</button>
      </div>` : ""}
    </div>`;
  const chart = container.querySelector(".trend-graphic");
  const [previous, next] = container.querySelectorAll(".trend-pager button");
  let visible;

  function inspect(button) {
    if (!button || button.getAttribute("aria-pressed") === "true") return;
    chart.querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-pressed", "true");
    const point = visible[button.dataset.point];
    container.querySelector(".trend-reading span").textContent = point.name;
    container.querySelector(".trend-reading small").textContent = point.comparison ?? "";
    container.querySelector(".trend-reading strong").textContent = point.display;
  }

  function show() {
    const end = points.length - (count - 1 - page) * pageSize;
    visible = points.slice(Math.max(0, end - pageSize), end);
    chart.innerHTML = plotMarkup(visible);
    inspect(chart.querySelector("button:last-child"));
    if (count > 1) {
      previous.disabled = page === 0;
      next.disabled = page === count - 1;
      container.querySelector(".trend-pager small").textContent = `${page + 1} / ${count}`;
    }
  }

  for (const event of ["pointerover", "focusin", "click"]) {
    chart.addEventListener(event, ({ target }) => inspect(target.closest("[data-point]")));
  }
  previous?.addEventListener("click", () => { page--; show(); });
  next?.addEventListener("click", () => { page++; show(); });
  show();
}
