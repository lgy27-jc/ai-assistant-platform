'use strict';

(() => {
  const $ = (id) => document.getElementById(id);
  const pageSize = 9;
  let courses = [];
  let filtered = [];
  let page = 1;

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function price(value) {
    if (value == null || value === '' || Number.isNaN(Number(value))) return '价格待定';
    return Number(value) === 0 ? '免费' : '¥' + Number(value).toLocaleString('zh-CN');
  }

  function duration(value) {
    const minutes = Math.round(Number(value || 0) / 60);
    if (!minutes) return '';
    return minutes >= 60 ? Math.floor(minutes / 60) + ' 小时' + (minutes % 60 ? ' ' + minutes % 60 + ' 分钟' : '') : minutes + ' 分钟';
  }

  function meta(course) {
    return [course.lessonNum ? course.lessonNum + ' 节课' : '', duration(course.duration)].filter(Boolean).join(' · ');
  }

  function render() {
    const total = filtered.length;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    page = Math.min(page, pages);
    const rows = filtered.slice((page - 1) * pageSize, page * pageSize);
    $('result').textContent = total ? '共 ' + total + ' 门课程' : '没有找到匹配课程';
    if (!rows.length) {
      $('course-list').innerHTML = '<p class="catalog-empty">没有找到匹配课程。</p>';
      $('pagination').innerHTML = '';
      return;
    }
    $('course-list').innerHTML = '<div class="course-grid">' + rows.map((course) => (
      '<article class="course-card"><button class="course-link" type="button" data-id="' + escapeHtml(course.id) + '">' +
      '<div class="course-cover">' + (course.cover ? '<img src="./' + escapeHtml(course.cover) + '" alt="" loading="lazy">' : '') + '</div>' +
      '<div class="course-content"><h3>' + escapeHtml(course.title) + '</h3><p>' + escapeHtml(course.description || meta(course) || '查看课程信息') + '</p>' +
      '<div class="course-foot"><span class="course-price">' + escapeHtml(price(course.price)) + '</span><span>查看课程 →</span></div></div></button></article>'
    )).join('') + '</div>';
    $('pagination').innerHTML = pages > 1
      ? '<nav class="pagination" aria-label="课程分页"><button class="button button-light" data-step="-1" type="button" ' + (page === 1 ? 'disabled' : '') + '>上一页</button><span>第 ' + page + ' / ' + pages + ' 页</span><button class="button button-light" data-step="1" type="button" ' + (page === pages ? 'disabled' : '') + '>下一页</button></nav>'
      : '';
    document.querySelectorAll('[data-step]').forEach((button) => button.addEventListener('click', () => {
      page += Number(button.dataset.step);
      render();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }));
    document.querySelectorAll('[data-id]').forEach((button) => button.addEventListener('click', () => openCourse(button.dataset.id)));
  }

  function openCourse(id) {
    const course = courses.find((item) => item.id === id);
    if (!course) return;
    const dialog = $('course-dialog');
    dialog.innerHTML = '<button class="dialog-close" type="button" aria-label="关闭">×</button>' +
      '<div class="dialog-cover">' + (course.cover ? '<img src="./' + escapeHtml(course.cover) + '" alt="">' : '') + '</div>' +
      '<div class="dialog-content"><h2 id="dialog-title">' + escapeHtml(course.title) + '</h2>' +
      '<p class="dialog-meta">' + escapeHtml(meta(course) || '课程详情') + '</p>' +
      '<p>' + escapeHtml(course.description || '暂无课程简介。') + '</p>' +
      '<p class="dialog-price">' + escapeHtml(price(course.price)) + '</p></div>';
    dialog.querySelector('.dialog-close').addEventListener('click', () => dialog.close());
    dialog.showModal();
  }

  async function load() {
    try {
      const response = await fetch('./data/courses.json', { cache: 'no-store' });
      if (!response.ok) throw new Error('课程快照不存在');
      const data = await response.json();
      courses = Array.isArray(data.courses) ? data.courses : [];
      filtered = courses.slice();
      if (localStorage.getItem('project_student_id')) $('account-link').textContent = '个人中心';
      render();
    } catch (error) {
      $('result').textContent = '课程快照加载失败';
      $('course-list').innerHTML = '<p class="catalog-empty">' + escapeHtml(error.message) + '。请先执行本地课程同步。</p>';
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('search-form').addEventListener('submit', (event) => {
      event.preventDefault();
      const keyword = $('keywords').value.trim().toLocaleLowerCase();
      filtered = keyword ? courses.filter((course) => (course.title || '').toLocaleLowerCase().includes(keyword) || (course.description || '').toLocaleLowerCase().includes(keyword)) : courses.slice();
      page = 1;
      render();
    });
    load();
  });
})();
