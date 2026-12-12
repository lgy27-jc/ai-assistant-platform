'use strict';

(() => {
  const $ = (id) => document.getElementById(id);
  const API = window.ProjectAPI;
  const profileKey = 'project_profile_v1';
  const studyKey = 'project_mbz_study';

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

  function readJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (_) { return null; }
  }

  function minutes(value) {
    if (value == null || value === '' || Number.isNaN(Number(value))) return null;
    return Math.max(0, Math.round(Number(value) / 60));
  }

  function setMinutes(id, rankId, seconds, rank, max) {
    const value = minutes(seconds);
    $(id).textContent = value == null ? '--' : value.toLocaleString('zh-CN');
    const em = $(rankId);
    if (em) em.textContent = rank ? '第 ' + rank + ' 名' : '暂无排名';
    const bar = $(id.replace('-minutes', '-bar'));
    if (bar && value != null) bar.style.width = Math.min(100, Math.max(4, value / max * 100)) + '%';
  }

  function renderProfile(profile) {
    $('profile-name').textContent = profile.name || '学员';
    $('profile-phone').textContent = profile.phone || '未填写';
    $('profile-avatar').textContent = (profile.name || '学').trim().slice(0, 1) || '学';
    $('profile-student-id').textContent = '学员标识：' + (API.studentId || '未登录');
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

  async function refreshStudy(profile) {
    const cached = readJson(studyKey) || {};
    try {
      if (window.CourseAPI && CourseAPI.token()) {
        const fresh = await CourseAPI.study();
        localStorage.setItem(studyKey, JSON.stringify(fresh));
        return fresh;
      }
    } catch (_) {
      // 保留上一次本地快照；页面不伪造分钟数。
    }
    return cached;
  }

  function renderStudy(study) {
    setMinutes('today-minutes', 'today-rank', study.dayStudyTime, study.preDayRank, 60);
    setMinutes('week-minutes', 'week-rank', study.weekStudyTime, study.preWeekRank, 300);
    setMinutes('month-minutes', 'month-rank', study.monthStudyTime, study.preMonthRank, 1200);
  }

  function bind(profile) {
    $('save-profile').addEventListener('click', () => {
      const next = { ...profile, name: $('name-input').value.trim() || '学员', phone: $('phone-input').value.trim() };
      localStorage.setItem(profileKey, JSON.stringify(next));
      renderProfile(next);
      toast('基本信息已保存到本浏览器');
    });
    $('logout-button').addEventListener('click', () => {
      if (window.CourseAPI) CourseAPI.setToken('');
      ['project_student_id', 'project_profile_v1', 'project_mbz_study', 'project_login_at'].forEach((key) => localStorage.removeItem(key));
      window.location.href = 'login.html';
    });
  }

  async function loadLearning() {
    let sessions = [];
    try {
      const data = await API.get('/practice/history?studentId=' + encodeURIComponent(API.studentId));
      sessions = Array.isArray(data && data.sessions) ? data.sessions : [];
    } catch (_) { /* 保留空历史，不伪造 */ }

    $('total-sessions').textContent = sessions.length;
    if (sessions.length) {
      const latest = sessions[0];
      $('latest-activity').innerHTML =
        '<strong>' + escapeHtml(latest.courseTitle || latest.sessionType || '最近练习') + '</strong>' +
        '<p>' + (latest.sessionType === 'chapter_exam' ? '章节考试' : '自主练习') +
        ' · ' + Number(latest.totalScore || 0).toFixed(1) + ' / ' + Number(latest.fullScore || 100).toFixed(1) + ' 分</p>' +
        '<p class="activity-time">' + escapeHtml(formatDateTime(latest.submittedAt)) + '</p>';
    } else {
      $('latest-activity').innerHTML = '<strong>暂无学习动态</strong><p>完成一次练习或章节考试后，这里会显示最近记录。</p>';
    }

    try {
      const report = await API.get('/analytics/student/' + encodeURIComponent(API.studentId));
      const data = (report && report.profile) || {};
      $('overall-accuracy').textContent = data.overallAccuracy == null ? '--' : Math.round(Number(data.overallAccuracy) * 100) + '%';
      $('last-active').textContent = formatDateTime(data.lastActiveAt);
    } catch (_) {
      $('overall-accuracy').textContent = '--';
      $('last-active').textContent = '接口不可用';
    }
  }

  async function init() {
    if (!API.studentId) { window.location.replace('login.html'); return; }
    const profile = readJson(profileKey) || { name: '学员', phone: API.studentId, registeredAt: '' };
    renderProfile(profile);
    bind(profile);
    renderStudy(await refreshStudy(profile));
    await loadLearning();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
