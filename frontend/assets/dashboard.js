'use strict';

(() => {
  const $ = (id) => document.getElementById(id);
  const API = window.ProjectAPI;
  const profileKey = 'project_profile_v1';

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function formatDateTime(value) {
    if (!value) return '暂无';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString('zh-CN', { hour12: false });
  }

  function localDateKey(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '';
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + d;
  }

  function startOfWeek(date) {
    const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    const day = copy.getDay() || 7;
    copy.setDate(copy.getDate() - day + 1);
    return copy;
  }

  function loadProfile() {
    const fallback = {
      name: '张同学', phone: '13800008000', registeredAt: '2026-12-09',
    };
    try {
      return { ...fallback, ...(JSON.parse(localStorage.getItem(profileKey) || '{}') || {}) };
    } catch (_) { return fallback; }
  }

  function renderProfile(profile) {
    $('profile-name').textContent = profile.name || '学员';
    $('profile-phone').textContent = profile.phone || '未填写';
    $('profile-avatar').textContent = (profile.name || '学').trim().slice(0, 1) || '学';
    $('profile-student-id').textContent = '当前学员：' + API.studentId;
    $('name-input').value = profile.name || '';
    $('phone-input').value = profile.phone || '';
    $('registered-input').value = profile.registeredAt || '';
  }

  function toast(message) {
    const node = document.createElement('div');
    node.className = 'toast';
    node.textContent = message;
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 2600);
  }

  function bindProfile(profile) {
    $('save-profile').addEventListener('click', () => {
      const next = {
        ...profile,
        name: $('name-input').value.trim() || '学员',
        phone: $('phone-input').value.trim(),
      };
      localStorage.setItem(profileKey, JSON.stringify(next));
      renderProfile(next);
      toast('基本信息已保存到本浏览器');
    });
  }

  function setBar(id, value, max) {
    const bar = $(id);
    if (bar) bar.style.width = Math.min(100, Math.max(4, (value / Math.max(max, 1)) * 100)) + '%';
  }

  async function loadLearning(profile) {
    let sessions = [];
    try {
      const data = await API.get('/practice/history?studentId=' + encodeURIComponent(API.studentId));
      sessions = Array.isArray(data && data.sessions) ? data.sessions : [];
    } catch (error) {
      $('latest-activity').innerHTML = '<strong>学习记录暂时无法加载</strong><p>' + escapeHtml(error.message) + '</p>';
    }

    const now = new Date();
    const today = localDateKey(now);
    const weekStart = startOfWeek(now);
    const month = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0');
    let todayCount = 0, weekCount = 0, monthCount = 0;
    sessions.forEach((session) => {
      const raw = session.startedAt || session.submittedAt;
      if (!raw) return;
      const date = new Date(raw);
      if (Number.isNaN(date.getTime())) return;
      if (localDateKey(raw) === today) todayCount += 1;
      if (date >= weekStart) weekCount += 1;
      if (localDateKey(raw).startsWith(month)) monthCount += 1;
    });

    $('today-count').textContent = todayCount;
    $('week-count').textContent = weekCount;
    $('month-count').textContent = monthCount;
    $('total-sessions').textContent = sessions.length;
    setBar('today-bar', todayCount, 3);
    setBar('week-bar', weekCount, 7);
    setBar('month-bar', monthCount, 20);

    if (sessions.length) {
      const latest = sessions[0];
      $('latest-activity').innerHTML =
        '<strong>' + escapeHtml(latest.courseTitle || latest.sessionType || '最近练习') + '</strong>' +
        '<p>' + (latest.sessionType === 'chapter_exam' ? '章节考试' : '自主练习') +
        ' · ' + Number(latest.totalScore || 0).toFixed(1) + ' / ' + Number(latest.fullScore || 100).toFixed(1) + ' 分</p>' +
        '<p class="activity-time">' + escapeHtml(formatDateTime(latest.submittedAt)) + '</p>';
    } else {
      $('latest-activity').innerHTML = '<strong>新的一天</strong><p>加油哦学习哦！(^_^)</p>';
    }

    try {
      const report = await API.get('/analytics/student/' + encodeURIComponent(API.studentId));
      const data = (report && report.profile) || {};
      $('overall-accuracy').textContent = data.overallAccuracy == null
        ? '--' : Math.round(Number(data.overallAccuracy) * 100) + '%';
      $('last-active').textContent = formatDateTime(data.lastActiveAt);
    } catch (error) {
      $('overall-accuracy').textContent = '--';
      $('last-active').textContent = '接口不可用';
    }
  }

  function init() {
    const profile = loadProfile();
    renderProfile(profile);
    bindProfile(profile);
    loadLearning(profile);
  }

  document.addEventListener('DOMContentLoaded', init);
})();
