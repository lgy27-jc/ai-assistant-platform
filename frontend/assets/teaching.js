'use strict';

(() => {
  const API = window.ProjectAPI;
  const $ = (id) => document.getElementById(id);
  const key = 'project_teaching_conversation';
  let conversationId = localStorage.getItem(key) || ('conv_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8));
  localStorage.setItem(key, conversationId);

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function scrollBottom() {
    const box = $('chat-messages');
    box.scrollTop = box.scrollHeight;
  }

  function addMessage(role, text, sources) {
    const empty = $('chat-messages').querySelector('.chat-empty');
    if (empty) empty.remove();
    const node = document.createElement('div');
    node.className = 'msg ' + role;
    const sourceHtml = Array.isArray(sources) && sources.length
      ? '<ul class="sources">' + sources.map((s) => '<li>' +
          escapeHtml([s.chapterTitle, s.headingPath].filter(Boolean).join(' · ') || s.chapterId || '来源') +
          '</li>').join('') + '</ul>'
      : '';
    node.innerHTML = '<div class="msg-avatar">' + (role === 'user' ? '我' : '助') + '</div>' +
      '<div class="msg-body">' + (role === 'assistant' ? '<h4>码帮智助教</h4>' : '') +
      escapeHtml(text || '') + sourceHtml + '</div>';
    $('chat-messages').appendChild(node);
    scrollBottom();
    return node;
  }

  function setHint(text, error = false) {
    $('chat-hint').textContent = text;
    $('chat-hint').classList.toggle('error', error);
  }

  async function loadConversation() {
    $('chat-student').textContent = API.studentId;
    $('conversation-label').textContent = '会话：' + conversationId;
    try {
      const data = await API.get(
        '/teaching/conversations/' + encodeURIComponent(conversationId),
        { query: { studentId: API.studentId, page: 1, pageSize: 50 } },
      );
      const items = Array.isArray(data && data.items) ? data.items : [];
      if (!items.length) return;
      $('chat-messages').innerHTML = '';
      items.forEach((item) => addMessage(item.role === 'user' ? 'user' : 'assistant', item.message, item.sources));
    } catch (_) {
      // 新会话 404 是正常情况
    }
  }

  function resetConversation() {
    conversationId = 'conv_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    localStorage.setItem(key, conversationId);
    $('chat-messages').innerHTML = '<div class="chat-empty"><strong>你好，我是码帮智助教</strong><p>可以问我课程知识点、学习路线或练习题。回答会尽量给出处。</p></div>';
    $('conversation-label').textContent = '会话：' + conversationId;
    setHint('回车发送，Shift+Enter 换行；回答为 AI 生成，请核对来源。');
  }

  async function send(event) {
    event.preventDefault();
    const text = $('chat-input').value.trim();
    if (!text) return;
    $('chat-input').value = '';
    $('send-button').disabled = true;
    addMessage('user', text);
    const pending = addMessage('assistant', '正在检索课件并组织回答…');
    setHint('检索中…');
    try {
      const data = await API.post('/teaching/ask', {
        conversationId,
        studentId: API.studentId,
        question: text,
      });
      pending.remove();
      addMessage('assistant', data.answer || '暂时没有回答。', data.sources || []);
      setHint('回答完成。来源供参考，请结合课件核对。');
    } catch (error) {
      pending.remove();
      addMessage('assistant', '暂时无法回答：' + API.describeError(error));
      setHint('请求失败，请稍后重试。', true);
    } finally {
      $('send-button').disabled = false;
      $('chat-input').focus();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!API.studentId) { window.location.replace('login.html'); return; }
    $('new-chat').addEventListener('click', resetConversation);
    $('chat-form').addEventListener('submit', send);
    loadConversation();
  });
})();