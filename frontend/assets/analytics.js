'use strict';

(() => {
  const API = window.ProjectAPI;
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function pct(value) {
    if (value == null || Number.isNaN(Number(value))) return '--';
    return Math.round(Number(value) * 100) + '%';
  }

  function dateTime(value) {
    if (!value) return '暂无';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString('zh-CN', { hour12: false });
  }

  function metric(label, value, hint) {
    return '<article class="metric"><span>' + escapeHtml(label) + '</span><strong>' + escapeHtml(value) +
      '</strong><small>' + escapeHtml(hint || '') + '</small></article>';
  }

  function renderProfile(profile) {
    const item = profile || {};
    $('analytics-profile').innerHTML =
      metric('课程数', item.courseCount == null ? '--' : item.courseCount, '已购课程') +
      metric('视频总数', item.totalVideoCount == null ? '--' : item.totalVideoCount, '课程目录元数据') +
      metric('已看完', '不采集', '不读取观看进度') +
      metric('整体正确率', pct(item.overallAccuracy), '仅 auto + 有效分') +
      metric('主观题均分', pct(item.subjectiveAverageScore), '0~1 得分率') +
      '<article class="metric"><span>最近活跃</span><strong style="font-size:15px;margin-top:14px">' +
      escapeHtml(dateTime(item.lastActiveAt)) + '</strong><small>仅已交卷记录</small></article>';
  }

  function renderTrend(items) {
    if (!Array.isArray(items) || !items.length) {
      $('trend-list').innerHTML = '<p class="empty-state">暂无可统计的章节趋势。</p>';
      return;
    }
    $('trend-list').innerHTML = items.map((item) => (
      '<div class="trend-row"><span>' + escapeHtml(item.periodDate || '') + '</span>' +
      '<div><div class="trend-bar"><i style="width:' + (Math.max(0, Math.min(1, Number(item.accuracy) || 0)) * 100) + '%"></i></div>' +
      '<small>' + escapeHtml(item.chapterTitle || item.chapterId || '未分章') + '</small></div>' +
      '<b>' + pct(item.accuracy) + '</b></div>'
    )).join('');
  }

  function renderWeak(items) {
    if (!Array.isArray(items) || !items.length) {
      $('weak-list').innerHTML = '<p class="empty-state">暂无薄弱章节，继续保持。</p>';
      return;
    }
    $('weak-list').innerHTML = items.map((item) => (
      '<article class="weak-item"><div class="weak-title"><span>' + escapeHtml(item.chapterTitle || item.chapterId || '未分章') +
      '</span><b>' + pct(item.accuracy) + '</b></div><p>' + escapeHtml(item.reason || '建议回顾本章节并重新练习。') + '</p></article>'
    )).join('');
  }

  async function load() {
    $('analytics-student').textContent = '学员：' + API.studentId;
    try {
      const data = await API.get('/analytics/student/' + encodeURIComponent(API.studentId));
      renderProfile(data && data.profile);
      renderTrend(data && data.masteryTrend);
      renderWeak(data && data.weakPoints);
    } catch (error) {
      $('analytics-error').hidden = false;
      $('analytics-error').textContent = '学情数据加载失败：' + API.describeError(error);
      $('analytics-profile').innerHTML = '';
      $('trend-list').innerHTML = '<p class="empty-state">暂时无法加载。</p>';
      $('weak-list').innerHTML = '<p class="empty-state">暂时无法加载。</p>';
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!API.studentId) { window.location.replace('login.html'); return; }
    load();
  });
})();