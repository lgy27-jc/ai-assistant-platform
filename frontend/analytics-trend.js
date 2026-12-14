import { empty, escape, formatPercent } from "./ui.js";

const DAY_MS = 86_400_000;
const stylesheet = new URL("./analytics-trend.css", import.meta.url).href;

const formatDay = (time) => new Date(time).toISOString().slice(0, 10);

function groupChapters(records) {
  const chapters = new Map();
  for (const { chapterId, chapterTitle, periodDate, accuracy } of records) {
    // A date without a time is already the server's reporting day.
    const time = Date.parse(`${periodDate}T00:00:00Z`);
    if (!chapterId || !Number.isFinite(time) || !Number.isFinite(accuracy) || accuracy < 0 || accuracy > 1) {
      continue;
    }
    if (!chapters.has(chapterId)) chapters.set(chapterId, []);
    chapters.get(chapterId).push({ title: chapterTitle, time, accuracy });
  }

  return Array.from(chapters, ([id, points]) => {
    points.sort((a, b) => a.time - b.time);
    const latest = points.at(-1);
    return { id, title: latest.title || id, latest: latest.time, points };
  }).sort((a, b) => b.latest - a.latest || a.id.localeCompare(b.id));
}

function chartOptions(points) {
  const data = [];
  for (const { time, accuracy } of points) {
    const previous = data.at(-1);
    // A single null point is enough to break the line across unrecorded days.
    if (previous && time - previous[0] > DAY_MS) data.push([previous[0] + DAY_MS, null]);
    data.push([time, accuracy]);
  }

  const range = points.length === 1
    ? { min: points[0].time - DAY_MS, max: points[0].time + DAY_MS }
    : {};
  return {
    useUTC: true,
    animation: false,
    grid: { top: 16, right: 18, bottom: 34, left: 52 },
    tooltip: {
      trigger: "item",
      renderMode: "richText",
      confine: true,
      formatter: ({ value: [time, accuracy] }) => `${formatDay(time)}  ${formatPercent(accuracy)}`,
    },
    xAxis: {
      type: "time",
      minInterval: DAY_MS,
      axisLabel: { hideOverlap: true, formatter: (time) => formatDay(time).slice(5) },
      ...range,
    },
    yAxis: { type: "value", min: 0, max: 1, interval: 0.25, axisLabel: { formatter: formatPercent } },
    series: [{
      type: "line",
      color: "#087d73",
      symbol: "circle",
      symbolSize: 7,
      showAllSymbol: true,
      connectNulls: false,
      data,
    }],
  };
}

class AnalyticsMasteryTrend extends HTMLElement {
  connectedCallback() {
    void this.render();
  }

  disconnectedCallback() {
    this.disposeChart();
  }

  disposeChart() {
    this.resizeObserver?.disconnect();
    this.chart?.dispose();
    this.resizeObserver = null;
    this.chart = null;
  }

  async render() {
    const chapters = groupChapters(this.records);
    if (!chapters.length) {
      this.innerHTML = empty("暂无章节正确率。");
      return;
    }

    const titleCounts = new Map();
    for (const { title } of chapters) titleCounts.set(title, (titleCounts.get(title) ?? 0) + 1);
    this.innerHTML = `
      <label class="analytics-trend-picker">
        章节
        <select>
          ${chapters.map(({ id, title }) => `<option value="${escape(id)}">${escape(
            titleCounts.get(title) > 1 ? `${title}（${id}）` : title,
          )}</option>`).join("")}
        </select>
      </label>
      <div class="analytics-trend-chart" role="img" hidden></div>
      <p class="subtle" role="status" hidden>折线图暂不可用，可查看下方明细。</p>
      <details class="analytics-trend-details" open>
        <summary>正确率明细</summary>
        <ul aria-label="按日期排列的正确率"></ul>
      </details>`;

    const picker = this.querySelector("select");
    const chartNode = this.querySelector(".analytics-trend-chart");
    const chartNotice = this.querySelector("[role=status]");
    const details = this.querySelector("details");
    const list = this.querySelector("ul");
    const update = () => {
      const { title, points } = chapters[picker.selectedIndex];
      chartNode.setAttribute("aria-label", `${title}正确率折线图，按日期的数值可在正确率明细中查看`);
      list.innerHTML = points.map(({ time, accuracy }) =>
        `<li><time datetime="${formatDay(time)}">${formatDay(time)}</time><strong>${formatPercent(accuracy)}</strong></li>`,
      ).join("");
      this.chart?.setOption(chartOptions(points), { notMerge: true });
    };
    picker.addEventListener("change", update);
    update();

    try {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = stylesheet;
      const stylesReady = new Promise((resolve, reject) => {
        link.addEventListener("load", resolve, { once: true });
        link.addEventListener("error", reject, { once: true });
      });
      this.prepend(link);
      const [echarts] = await Promise.all([
        import("./assets/analytics-echarts-6.1.0/echarts.esm.min.js"),
        stylesReady,
      ]);
      if (!chartNode.isConnected) return;

      chartNode.hidden = false;
      this.chart = echarts.init(chartNode, null, { renderer: "svg" });
      update();
      details.open = false;
      this.resizeObserver = new ResizeObserver(() => this.chart?.resize());
      this.resizeObserver.observe(chartNode);
    } catch {
      if (!chartNode.isConnected) return;
      this.disposeChart();
      chartNode.hidden = true;
      chartNotice.hidden = false;
      details.open = true;
    }
  }
}

customElements.define("analytics-mastery-trend", AnalyticsMasteryTrend);

export function mountMasteryTrend(container, records) {
  const trend = document.createElement("analytics-mastery-trend");
  trend.records = records;
  container.replaceChildren(trend);
}
