const iconPaths = {
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
  overview: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/>',
  library: '<rect x="3" y="4" width="4" height="16" rx="1"/><rect x="8" y="4" width="4" height="16" rx="1"/><path d="m14 6 4-1 4 14-4 1zM4 15h2m3 0h2"/>',
  book: '<path d="M12 6c-3-2-7-2-10-1v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14"/>',
  history: '<path d="M3 11a9 9 0 1 1 2.5 7.2M3 5v6h6m3-4v5l3 2"/>',
  play: '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m10 9 5 3-5 3z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  previous: '<path d="m15 5-7 7 7 7"/>',
  next: '<path d="m9 5 7 7-7 7"/>',
  send: '<path d="m2 10 20-8-8 20-3-9zm9 3L22 2"/>',
  user: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="9" r="3.3"/><path d="M5.5 19.5a6.8 5.4 0 0 1 13 0"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  teaching: '<path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-8l-5 4v-4H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z"/><path d="m9 9-2 2 2 2m6-4 2 2-2 2"/>',
  practice: '<rect x="5" y="3" width="15" height="18" rx="2"/><path d="M9 7h7M9 11h7m-7 5 2 2 4-4"/>',
  analytics: '<path d="M3 3v17h18M7 15l4-4 4 2 5-7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};

export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${iconPaths[name]}</svg>`;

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

export function workspace(title, description, body) {
  return `<section class="workspace">
    <header class="page-heading">
      <h1>${escape(title)}</h1>
      <p>${escape(description)}</p>
    </header>
    ${body}
  </section>`;
}
