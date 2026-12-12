'use strict';

const svg = {
  search: '<circle cx="10.8" cy="10.8" r="5.8"/><path d="m15 15 4 4"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  book: '<path d="M12 6v15m0-14C9 4 5 4 3 5v14c3-1 6-1 9 2 3-3 6-3 9-2V5c-2-1-6-1-9 2Z"/>',
  user: '<circle cx="12" cy="8" r="3.3"/><path d="M5 20v-1a7 7 0 0 1 14 0v1"/>',
  lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
};
const icon = name => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + svg[name] + '</svg>';
const textEntities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const safe = value => String(value ?? '').replace(/[&<>"']/g, character => textEntities[character]);

function imageURL(value) {
  if (typeof value !== 'string' || !value.trim()) return '';
  try {
    const url = new URL(value, 'https://www.mbz-edu.cn');
    return url.protocol === 'https:' ? url.href : '';
  } catch {
    return '';
  }
}

function plainText(value) {
  if (typeof value !== 'string') return '';
  const fragment = document.createElement('template');
  fragment.innerHTML = value.replace(/<\/(p|div|li|h[1-6])\s*>|<br\s*\/?>/gi, '$& ');
  fragment.content.querySelectorAll('script, style, template').forEach(node => node.remove());
  return fragment.content.textContent.replace(/\s+/g, ' ').trim();
}

function courseOf(entry) {
  const item = entry?.course ?? entry?.courseInfo ?? entry?.eduCourse ?? entry ?? {};
  return {
    id: String(item.courseId ?? entry?.courseId ?? item.id ?? ''),
    title: String(item.title || item.courseTitle || item.courseName || entry?.courseTitle || '未命名课程'),
    cover: imageURL(item.cover || item.courseCover || entry?.courseCover),
    description: plainText(item.description || item.courseDescription || item.summary),
    price: item.price ?? item.coursePrice ?? entry?.price,
    lessons: item.lessonNum ?? item.lessonCount,
    duration: Number(item.duration),
  };
}

function readPage(payload, page, size) {
  const data = payload.data ?? {};
  const nested = data.page ?? data;
  const rows = Array.isArray(nested) ? nested :
    nested.items ?? nested.records ?? nested.rows ?? nested.list ?? nested.courseList ?? [];
  if (!Array.isArray(rows)) throw new Error('课程服务返回的列表格式无法识别。');
  const total = Number(nested.total ?? nested.count);
  const pages = Number(nested.pages ?? nested.totalPages);
  return {
    courses: rows.map(courseOf),
    total: Number.isFinite(total) ? total : null,
    pages: Number.isFinite(pages) ? Math.max(1, pages) : null,
    hasNext: nested.hasNext ?? (Number.isFinite(pages) ? page < pages :
      Number.isFinite(total) ? page * size < total : rows.length === size),
  };
}

function formatPrice(value) {
  if (value === '' || value == null || !Number.isFinite(Number(value))) return '';
  return Number(value) === 0 ? '免费' : '¥' + new Intl.NumberFormat('zh-CN', {
    maximumFractionDigits: 2,
  }).format(Number(value));
}

function courseMetadata(course) {
  const chunks = [];
  if (Number(course.lessons) > 0) chunks.push(course.lessons + ' 节课');
  if (course.duration >= 60) {
    const mins = Math.round(course.duration / 60);
    chunks.push(mins >= 60 ? Math.floor(mins / 60) + ' 小时' + (mins % 60 ? ' ' + mins % 60 + ' 分钟' : '') : mins + ' 分钟');
  }
  return chunks.join(' · ');
}

function statusPanel({ title, message = '', symbol = 'book', action = '' }) {
  return '<div class="status-panel">' + icon(symbol) + '<h3>' + safe(title) + '</h3>' +
    (message ? '<p>' + safe(message) + '</p>' : '') + action + '</div>';
}

let sessionCheck;
let checkedToken;
function checkSession() {
  const value = CourseAPI.token();
  if (value !== checkedToken) { sessionCheck = null; checkedToken = value; }
  if (!sessionCheck) {
    const pending = CourseAPI.check().catch(error => {
      if (sessionCheck === pending) sessionCheck = null;
      throw error;
    });
    sessionCheck = pending;
  }
  return sessionCheck;
}

async function findCourses(page, filters, mine, signal) {
  if (mine) {
    await checkSession();
    return readPage(await CourseAPI.mine(page, signal), page, 8);
  }

  const body = {};
  if (filters.parent || filters.subject) {
    body.subjectId = filters.subject?.trim() || '';
    body.subjectParentId = filters.parent?.trim() || '';
  }
  const keyword = filters.keywords?.trim().toLocaleLowerCase();
  if (!keyword) return readPage(await CourseAPI.courses(page, body, signal), page, 12);

  const first = readPage(await CourseAPI.courses(1, body, signal), 1, 12);
  const all = first.courses.slice();
  let next = first.hasNext;
  for (let current = 2; next; current++) {
    const batch = readPage(await CourseAPI.courses(current, body, signal), current, 12);
    all.push(...batch.courses);
    next = batch.hasNext;
  }
  const matches = all.filter(course => course.title.toLocaleLowerCase().includes(keyword));
  return {
    courses: matches.slice((page - 1) * 12, page * 12),
    total: matches.length,
    pages: Math.max(1, Math.ceil(matches.length / 12)),
    hasNext: page * 12 < matches.length,
  };
}

