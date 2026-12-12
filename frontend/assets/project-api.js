(() => {
  'use strict';
  const storage = window.localStorage;
  const base = storage.getItem('project_api_base') || 'http://127.0.0.1:8000/api/v1';
  const studentId = storage.getItem('project_student_id') || 'stu_1';

  async function request(path, options = {}) {
    const response = await fetch(base.replace(/\/$/, '') + path, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
      body: options.body && typeof options.body !== 'string'
        ? JSON.stringify(options.body)
        : options.body,
    });
    let payload = null;
    try { payload = await response.json(); } catch (_) { /* non-json */ }
    if (!response.ok || (payload && payload.code !== 0)) {
      const error = new Error((payload && payload.message) || ('请求失败：' + response.status));
      error.status = response.status;
      error.code = payload && payload.code;
      error.traceId = payload && payload.traceId;
      throw error;
    }
    return payload ? payload.data : null;
  }

  window.ProjectAPI = {
    base,
    studentId,
    request,
    get: (path) => request(path),
    post: (path, body) => request(path, { method: 'POST', body }),
  };
})();
