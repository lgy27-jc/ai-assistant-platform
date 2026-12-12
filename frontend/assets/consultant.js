'use strict';

(() => {
  const API = window.ProjectAPI;
  const $ = (id) => document.getElementById(id);
  const key = 'project_sales_conversation';
  let conversationId = localStorage.getItem(key) || ('sales_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8));
  localStorage.setItem(key, conversationId);

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function scrollBottom() {
    const box = $('sales-messages');
    box.scrollTop = box.scrollHeight;
  }

  function addMessage(role, text, data) {
    const empty = $('sales-messages').querySelector('.chat-empty');
    if (empty) empty.remove();
    const node = document.createElement('div');
    node.className = 'msg ' + role;
    let extra = '';
    if (data) {
      const courses = Array.isArray(data.courses) ? data.courses : [];
      if (courses.length) {
        extra += '<div class="sales-block"><strong>推荐课程</strong><ul class="sales-courses">' +
          courses.map((c) => '<li><b>' + escapeHtml(c.title || c.courseId) + '</b> · ' +
            escapeHtml(c.durationMinutes == null ? '' : c.durationMinutes + ' 分钟') + '</li>').join('') + '</ul></div>';
      }
      const rows = data.table && Array.isArray(data.table.rows) ? data.table.rows : [];
      if (rows.length) {
        extra += '<div class="sales-block"><strong>可选信息</strong><ul class="sales-courses">' +
          rows.map((r) => '<li>' + escapeHtml(r.label || r.title || r.name || JSON.stringify(r)) + '</li>').join('') + '</ul></div>';
      }
      if (Array.isArray(data.faqSources) && data.faqSources.length) {
        extra += '<div class="sales-block"><strong>FAQ 来源</strong> ' +
          data.faqSources.map((s) => '<span class="sales-tag">' + escapeHtml(s) + '</span>').join('') + '</div>';
      }
      if (data.handoffAvailable || data.handoffRecorded) {
        extra += '<p class="sales-handoff">' + (data.handoffRecorded ? '已记录转人工请求。' : '可以继续转人工。') + '</p>';
      }
    }
    node.innerHTML = '<div class="msg-avatar">' + (role === 'user' ? '我' : '顾') + '</div>' +
      '<div class="msg-body">' + (role === 'assistant' ? '<h4>consultant-agent</h4>' : '') +
      escapeHtml(text || '') + extra + '</div>';
    $('sales-messages').appendChild(node);
    scrollBottom();
    return node;
  }

  function reset() {
    conversationId = 'sales_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    localStorage.setItem(key, conversationId);
    $('sales-conversation').textContent = '会话：' + conversationId;
    $('sales-messages').innerHTML = '<div class="chat-empty"><strong>你好，我是码帮智售前顾问</strong><p>可以问我课程方向、适合人群、报名流程或就业问题。</p></div>';
    $('sales-hint').textContent = '回答由 consultant-agent 生成；课程信息以学院为准。';
  }

  async function send(event) {
    event.preventDefault();
    const text = $('sales-input').value.trim();
    if (!text) return;
    $('sales-input').value = '';
    $('sales-send').disabled = true;
    addMessage('user', text);
    const pending = addMessage('assistant', '正在分析你的问题…');
    try {
      const data = await API.post('/sales/chat', {
        conversationId,
        userId: API.studentId,
        message: text,
        clientMessageId: 'client_' + Date.now().toString(36),
      });
      pending.remove();
      addMessage('assistant', data.answer || '暂时没有回答。', data);
      $('sales-hint').textContent = '意图：' + (data.intent || '未知') + '；回答由 consultant-agent 生成。';
    } catch (error) {
      pending.remove();
      addMessage('assistant', '暂时无法回答：' + (error.message || '售前服务不可用'));
      $('sales-hint').textContent = '请求失败，请检查 backend 与 sales 配置。';
    } finally {
      $('sales-send').disabled = false;
      $('sales-input').focus();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!API.studentId) { window.location.replace('login.html'); return; }
    $('sales-user').textContent = API.studentId;
    $('sales-conversation').textContent = '会话：' + conversationId;
    $('new-sales').addEventListener('click', reset);
    $('sales-form').addEventListener('submit', send);
  });
})();
