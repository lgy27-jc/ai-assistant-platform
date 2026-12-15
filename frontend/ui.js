const iconPaths = {
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18M8 14h2m4 0h2m-8 3h2"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
  library: '<rect x="3" y="4" width="4" height="16" rx="1"/><rect x="8" y="4" width="4" height="16" rx="1"/><path d="m14 6 4-1 4 14-4 1zM4 15h2m3 0h2"/>',
  book: '<path d="M12 6c-3-2-7-2-10-1v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14"/>',
  history: '<path d="M3 11a9 9 0 1 1 2.5 7.2M3 5v6h6m3-4v5l3 2"/>',
  play: '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m10 9 5 3-5 3z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  previous: '<path d="m15 5-7 7 7 7"/>',
  next: '<path d="m9 5 7 7-7 7"/>',
  send: '<path d="m2 10 20-8-8 20-3-9zm9 3L22 2"/>',
  back: '<path d="m9 4-6 6 6 6M3 10h12a6 6 0 0 1 6 6v4"/>',
  headset: '<path d="M3 13v-2a9 9 0 0 1 18 0v6a4 4 0 0 1-4 4h-5"/><rect x="3" y="11" width="4" height="7" rx="2"/><rect x="17" y="11" width="4" height="7" rx="2"/>',
  edit: '<path d="M12 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M17.5 3.5a2.12 2.12 0 0 1 3 3L12 15l-4 1 1-4z"/>',
  user: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="9" r="3.3"/><path d="M5.5 19.5a6.8 5.4 0 0 1 13 0"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  check: '<path d="m4.5 12 5 5 10-10"/>',
  minimize: '<path d="M4 16h16"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7"/>',
  expand: '<path d="M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6"/>',
  shrink: '<path d="M10 4v6H4m16 0h-6V4m0 16v-6h6M4 14h6v6"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  practice: '<rect x="5" y="3" width="15" height="18" rx="2"/><path d="M9 7h7M9 11h7m-7 5 2 2 4-4"/>',
  analytics: '<path d="M3 3v17h18M7 15l4-4 4 2 5-7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};

export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${iconPaths[name]}</svg>`;

export const xiaocongAvatar = '<svg class="xc-avatar" width="40" height="30" viewBox="0 -6 192 144" aria-hidden="true"><use href="#xc-helmet"/></svg>';

export function loadingIndicator(mode = "center") {
  const thinking = mode === "thinking";
  const label = thinking ? "小聪正在思考" : "正在努力加载中";
  const letters = Array.from(label + "······", (letter, index) => {
    const dot = index >= label.length;
    const delay = dot ? label.length * 118 + (index - label.length) * 83 : index * 118;
    return `<span${dot ? ' class="xc-dot"' : ""} style="--delay:${delay}ms">${letter}</span>`;
  });
  return `<span class="xc-loader${mode === "center" ? "" : " xc-inline"}${thinking ? " xc-pending" : ""}" role="status" aria-label="${label}">
    <span class="xc-portrait" aria-hidden="true">${xiaocongAvatar}</span>
    <span class="xc-words" aria-hidden="true">${letters.join("")}</span>
  </span>`;
}

export function enableBackdropClose(dialog, dismiss = () => dialog.close()) {
  // Older Safari versions lack dialog light dismissal. Ignore drags starting inside.
  if (!("closedBy" in dialog)) {
    const outside = event => {
      if (event.target !== dialog) return false;
      const rect = dialog.getBoundingClientRect();
      return event.clientX < rect.left || event.clientX >= rect.right
        || event.clientY < rect.top || event.clientY >= rect.bottom;
    };
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", event => { pressedOutside = outside(event); });
    dialog.addEventListener("click", event => {
      if (pressedOutside && outside(event)) dismiss();
      pressedOutside = false;
    });
  }
}

export function escape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

export const notice = (message, type = "") =>
  `<p class="notice ${type}" ${type === "error" ? 'role="alert"' : 'role="status"'}>${escape(message)}</p>`;

export const empty = (message) => `<p class="empty-state">${escape(message)}</p>`;
export const retry = (action) => `<button type="button" class="button secondary" data-action="${action}">重试</button>`;

const dateTime = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

export const formatDate = (time) => time && Number.isFinite(Date.parse(time)) ? dateTime.format(new Date(time)) : "暂无";
export const formatPercent = (value) => Number.isFinite(value) ? percent.format(value) : "暂无";
export const formatScore = (value) => Number.isFinite(value) ? decimal.format(value) : "待批改";

export function studyTime(seconds) {
  if (!Number.isFinite(seconds)) return "暂无";
  if (seconds > 0 && seconds < 60) return "不足 1 分钟";
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `${minutes} 分钟` : `${Math.floor(minutes / 60)} 小时${minutes % 60 ? ` ${minutes % 60} 分` : ""}`;
}

export function courseDuration(minutes) {
  if (!(minutes > 0)) return "";
  const hours = Math.floor(minutes / 60);
  return [hours && `${hours} 小时`, minutes % 60 && `${minutes % 60} 分钟`].filter(Boolean).join(" ");
}

export function workspace(title, description, body) {
  return `<section class="workspace">
    <header class="page-heading">
      <h1>${escape(title)}</h1>
      <p>${escape(description)}</p>
    </header>
    ${body}
  </section>`;
}
