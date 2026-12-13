'use strict';

(() => {
  const API = window.ProjectAPI;
  const params = new URLSearchParams(window.location.search);
  const mode = params.get('mode') === 'chapter' ? 'chapter' : 'practice';
  const $ = (id) => document.getElementById(id);
  const state = { videos: [], selected: new Set(), questions: [], practiceId: null };

  const typeLabels = { indefinite: '不定项选择', essay: '论述题', code: '代码填空', scenario: '场景分析' };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }

  function showError(message) {
    const node = $('setup-error');
    node.textContent = message;
    node.hidden = false;
  }

  function clearError() { $('setup-error').hidden = true; }

  function setModeUi() {
    $('student-label').textContent = '学员：' + API.studentId;
    document.querySelectorAll('[data-mode]').forEach((link) => {
      if (link.dataset.mode === mode) link.setAttribute('aria-current', 'page');
    });
    if (mode === 'chapter') {
      $('page-title').textContent = '章节考试';
      $('page-subtitle').textContent = '选择同一章节的视频摘要，生成固定题量考试。';
      $('picker-title').textContent = '选择章节视频';
      $('generate-button').textContent = '生成章节考试';
    }
  }

  function renderVideos() {
    const picker = $('video-picker');
    if (!state.videos.length) {
      picker.innerHTML = '<p class="muted">当前没有可练习视频。</p>';
      $('generate-button').disabled = true;
      return;
    }
    const groups = new Map();
    state.videos.forEach((video) => {
      const key = video.chapterId || '未分章';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(video);
    });
    picker.innerHTML = [...groups.entries()].map(([chapter, videos]) => {
      const items = videos.map((video) => {
        const id = escapeHtml(video.videoId);
        const missing = video.contentMissing ? ' <span class="missing">内容待补</span>' : '';
        const summary = video.summary || video.contentMd || '';
        const hint = summary ? summary.slice(0, 48) : '无摘要';
        return '<label class="video-option"><input type="checkbox" value="' + id + '" data-chapter="' + escapeHtml(chapter) + '">' +
          '<span><b>' + escapeHtml(video.title || video.videoId) + '</b><small>' + escapeHtml(hint) + '</small></span>' + missing + '</label>';
      }).join('');
      return '<details class="video-group" open><summary>' + escapeHtml(chapter) + ' · ' + videos.length + ' 个视频</summary>' + items + '</details>';
    }).join('');
    picker.querySelectorAll('input[type="checkbox"]').forEach((input) => {
      input.addEventListener('change', () => {
        if (input.checked) state.selected.add(input.value); else state.selected.delete(input.value);
        $('selection-count').textContent = state.selected.size ? '已选择 ' + state.selected.size + ' 个视频' : '未选择视频';
        $('generate-button').disabled = state.selected.size === 0;
      });
    });
  }

  async function loadChapterCourses() {
    $('video-picker').innerHTML = '<p class="muted">正在加载已购课程…</p>';
    try {
      const data = await API.get('/practice/courses', { query: { studentId: API.studentId } });
      const courses = (data && Array.isArray(data.courses)) ? data.courses : [];
      if (!courses.length) {
        $('video-picker').innerHTML = '<p class="muted">没有找到已购课程。</p>';
        return;
      }
      const select = $('chapter-course');
      select.innerHTML = courses.map((course) => (
        '<option value="' + escapeHtml(course.courseId || '') + '">' +
        escapeHtml(course.title || course.courseId || '未命名课程') + '</option>'
      )).join('');
      $('chapter-course-row').hidden = false;
      await loadVideos();
    } catch (error) {
      $('video-picker').innerHTML = '<p class="muted">课程列表加载失败。</p>';
      showError(API.describeError(error));
    }
  }

  async function loadVideos() {
    clearError();
    $('video-picker').innerHTML = '<p class="muted">正在加载可练习视频…</p>';
    $('generate-button').disabled = true;
    state.selected.clear();
    $('selection-count').textContent = '未选择视频';
    const query = { studentId: API.studentId };
    if (mode === 'chapter') {
      const courseId = ($('chapter-course').value || '').trim();
      if (!courseId) {
        $('video-picker').innerHTML = '<p class="muted">没有可用的已购课程。</p>';
        return;
      }
      query.courseId = courseId;
      query.scope = 'course';
    }
    try {
      const data = await API.get('/practice/available-videos', { query });
      state.videos = Array.isArray(data && data.videos) ? data.videos : [];
      renderVideos();
    } catch (error) {
      state.videos = [];
      $('video-picker').innerHTML = '<p class="muted">视频加载失败。</p>';
      showError(API.describeError(error));
    }
  }

  function selectedVideos() {
    return state.videos.filter((video) => state.selected.has(video.videoId));
  }

  function buildDocument(videos) {
    const parts = [];
    videos.forEach((video) => {
      if (video.contentMd) parts.push('# ' + (video.title || video.videoId) + '\n' + video.contentMd);
      else if (video.summary) parts.push('# ' + (video.title || video.videoId) + '\n' + video.summary);
    });
    return parts.join('\n\n');
  }

  async function generate() {
    clearError();
    const videos = selectedVideos();
    if (!videos.length) { showError('请选择至少一个视频。'); return; }
    const documentText = buildDocument(videos);
    if (!documentText.trim()) { showError('所选视频没有 contentMd 或 summary，无法出题。'); return; }
    $('generate-button').disabled = true;
    $('generate-button').textContent = '生成中…';
    try {
      let data;
      if (mode === 'chapter') {
        const chapters = new Set(videos.map((video) => video.chapterId || ''));
        if (chapters.size !== 1 || ![...chapters][0]) { showError('章节考试只能选择同一章节的视频。'); return; }
        const chapterId = [...chapters][0];
        const select = $('chapter-course');
        const courseId = (select.value || '').trim();
        if (!courseId) { showError('没有可用的已购课程。'); return; }
        const option = select.selectedOptions[0];
        const courseTitle = option ? option.textContent.trim() : courseId;
        data = await API.post('/practice/chapter-exam', {
          studentId: API.studentId,
          chapterId,
          courseId,
          courseTitle,
          videos: videos.map((video) => ({
            videoId: video.videoId,
            title: video.title || video.videoId,
            summary: (video.summary || video.contentMd || '').slice(0, 1200),
          })),
        });
      } else {
        data = await API.post('/practice/generate', {
          studentId: API.studentId,
          courseDocument: documentText,
          videos: videos.map((video) => ({ videoId: video.videoId })),
        });
      }
      state.questions = Array.isArray(data && data.questions) ? data.questions : [];
      state.practiceId = data && data.practiceId;
      if (!state.questions.length) throw new Error('没有生成题目。');
      renderQuestions(data);
      $('practice-panel').hidden = false;
      $('practice-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (error) {
      showError(API.describeError(error));
    } finally {
      $('generate-button').disabled = false;
      $('generate-button').textContent = mode === 'chapter' ? '生成章节考试' : '生成题目';
    }
  }

  function renderQuestions(data) {
    $('practice-title').textContent = mode === 'chapter' ? '章节考试题目' : '练习题目';
    $('practice-id').textContent = state.practiceId || '';
    const warnings = Array.isArray(data.warnings) ? data.warnings : [];
    $('practice-warnings').hidden = warnings.length === 0;
    $('practice-warnings').textContent = warnings.join('；');
    $('question-list').innerHTML = state.questions.map((question, index) => {
      const options = (question.options || []).map((option, optionIndex) => (
        '<label class="option"><input type="checkbox" value="' + optionIndex + '" data-choice="' + escapeHtml(question.id) + '">' +
        '<span><b>' + escapeHtml(option.label) + '.</b> ' + escapeHtml(option.text) + '</span></label>'
      )).join('');
      let fields = '';
      if (question.type === 'indefinite') fields = '<div class="option-list">' + options + '</div>';
      if (question.type === 'essay' || question.type === 'scenario') {
        fields = '<textarea data-text="' + escapeHtml(question.id) + '" placeholder="在这里作答…"></textarea>';
      }
      if (question.type === 'code') {
        const blanks = Math.max(Number(question.blanks) || 0, 1);
        fields = '<div class="code-block">' + escapeHtml(question.code || '') + '</div><div class="code-inputs">' +
          Array.from({ length: blanks }, (_, i) => '<label>第 ' + (i + 1) + ' 空<input data-blank="' + escapeHtml(question.id) + '" data-index="' + i + '"></label>').join('') + '</div>';
      }
      return '<article class="question" data-question="' + escapeHtml(question.id) + '">' +
        '<div class="question-head"><strong>' + (index + 1) + '. ' + escapeHtml(question.stem) + '</strong><span>' +
        escapeHtml(typeLabels[question.type] || question.type) + ' · ' + Number(question.points || 0).toFixed(1) + ' 分</span></div>' +
        (question.scenario ? '<p class="question-stem">' + escapeHtml(question.scenario) + '</p>' : '') + fields + '</article>';
    }).join('');
    $('question-form').hidden = false;
    $('submit-button').disabled = false;
    $('submit-note').textContent = '共 ' + state.questions.length + ' 题';
    $('result-list').hidden = true;
    $('result-list').innerHTML = '';
  }

  function collectAnswers() {
    return state.questions.map((question) => {
      if (question.type === 'indefinite') {
        const checked = [...document.querySelectorAll('input[data-choice="' + CSS.escape(question.id) + '"]:checked')].map((node) => Number(node.value));
        return { questionId: question.id, answer: checked };
      }
      if (question.type === 'code') {
        const values = [...document.querySelectorAll('input[data-blank="' + CSS.escape(question.id) + '"]')].map((node) => node.value);
        return { questionId: question.id, answer: values };
      }
      const textarea = document.querySelector('textarea[data-text="' + CSS.escape(question.id) + '"]');
      return { questionId: question.id, answer: textarea ? textarea.value : '' };
    });
  }

  async function submit(event) {
    event.preventDefault();
    if (!state.practiceId) return;
    $('submit-button').disabled = true;
    $('submit-button').textContent = '判分中…';
    let succeeded = false;
    try {
      const data = await API.post('/practice/grade', {
        practiceId: state.practiceId,
        studentId: API.studentId,
        answers: collectAnswers(),
      });
      renderResults(data);
      succeeded = true;
    } catch (error) {
      showError(API.describeError(error));
    } finally {
      $('submit-button').disabled = succeeded;
      $('submit-button').textContent = succeeded ? '已提交' : '重新提交';
    }
  }

  function renderResults(data) {
    const results = Array.isArray(data && data.results) ? data.results : [];
    const byId = new Map(results.map((item) => [item.questionId, item]));
    document.querySelectorAll('.question').forEach((node) => {
      const result = byId.get(node.dataset.question);
      if (!result) return;
      const cls = result.needsManualReview ? 'manual' : (result.isCorrect ? 'ok' : 'bad');
      const summary = result.needsManualReview
        ? '待人工复核'
        : (result.isCorrect ? '答对' : '答错') + ' · ' + Number(result.score || 0).toFixed(1) + ' / ' + Number(result.maxScore || 0).toFixed(1) + ' 分';
      const line = document.createElement('div');
      line.className = 'result-row ' + cls;
      line.innerHTML = '<strong>' + summary + '</strong><span>' + escapeHtml(result.feedback || '') + '</span>';
      node.appendChild(line);
    });
    $('submit-note').textContent = '总分 ' + Number(data.totalScore || 0).toFixed(1) + ' / ' + Number(data.fullScore || 0).toFixed(1) +
      ' · 答对 ' + data.correctCount + ' / ' + data.questionCount;
    $('result-list').hidden = false;
    $('result-list').innerHTML = '<p class="muted">判分完成，可回个人中心查看历史记录。</p>';
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!API.studentId) { window.location.replace('login.html'); return; }
    setModeUi();
    $('chapter-course').addEventListener('change', () => { if (mode === 'chapter') loadVideos(); });
    $('generate-button').addEventListener('click', generate);
    $('question-form').addEventListener('submit', submit);
    if (mode === 'chapter') loadChapterCourses();
    else loadVideos();
  });
})();