'use strict';

/* 码帮智后端 API 适配层（唯一入口）。
 *
 * 契约：所有 /api/v1 接口返回 {code, message, data, traceId}；code=0 成功，
 * 非 0 为业务错误；HTTP 状态码与业务码同时有效（429/404/502 等）。
 * 字段名保持 camelCase，与后端 Pydantic/API 契约一致。
 */
(() => {
  const storage = window.localStorage;
  const DEFAULT_BASE = 'http://127.0.0.1:8000/api/v1';
  const DEFAULT_TIMEOUT_MS = 30000;

  // 业务码 -> 用户提示；不在表内时优先用后端 message。
  const CODE_MESSAGES = {
    40000: '请求参数有误，请检查输入后重试。',
    40100: '登录状态已失效，请重新登录。',
    40300: '没有权限查看或操作该内容。',
    40400: '请求的内容不存在。',
    40410: '视频课件内容缺失，请联系教研补录。',
    40500: '不支持该操作。',
    40900: '操作冲突，请刷新后重试。',
    40910: '该练习已提交，请勿重复提交。',
    40920: '批改尚未完成，请稍后查看。',
    42200: '提交内容不符合要求，请检查后重试。',
    42900: '今日出题次数已用完，请明天再试。',
    50000: '服务暂时不可用，请稍后重试。',
    50001: '智能服务暂时不可用，请稍后重试。',
    50200: '外部课程服务暂时不可用，请稍后重试。',
  };

  function currentBase() {
    return (storage.getItem('project_api_base') || DEFAULT_BASE).replace(/\/+$/, '');
  }

  function currentStudentId() {
    return storage.getItem('project_student_id') || '';
  }

  function buildQuery(query) {
    if (!query) return '';
    const params = new URLSearchParams();
    Object.entries(query).forEach(([key, value]) => {
      if (value === undefined || value === null || value === '') return;
      if (Array.isArray(value)) value.forEach((item) => params.append(key, String(item)));
      else params.append(key, String(value));
    });
    const text = params.toString();
    return text ? '?' + text : '';
  }

  function messageOf(payload, status) {
    if (payload && typeof payload.message === 'string' && payload.message.trim()) {
      return payload.message.trim();
    }
    if (CODE_MESSAGES[payload?.code]) return CODE_MESSAGES[payload.code];
    if (status === 404) return CODE_MESSAGES[40400];
    if (status === 429) return CODE_MESSAGES[42900];
    if (status >= 500) return CODE_MESSAGES[50000];
    if (status >= 400) return CODE_MESSAGES[40000];
    return '请求失败，请稍后重试。';
  }

  function createError(payload, status, traceId) {
    const code = payload && payload.code !== undefined ? Number(payload.code) : null;
    const error = new Error(messageOf(payload, status));
    error.name = 'ApiError';
    error.status = status;
    error.code = code;
    error.traceId = traceId || (payload && payload.traceId) || '';
    error.details = payload && payload.data !== undefined ? payload.data : null;
    error.unauthorized = status === 401 || code === 40100;
    error.forbidden = status === 403 || code === 40300;
    error.notFound = status === 404 || code === 40400;
    error.quotaExceeded = status === 429 || code === 42900;
    error.contentMissing = code === 40410;
    error.llmUnavailable = code === 50001;
    error.externalService = code === 50200;
    error.serverError = status >= 500;
    return error;
  }

  async function request(path, options = {}) {
    const {
      method = 'GET',
      query = null,
      body,
      headers = {},
      signal = null,
      timeoutMs = DEFAULT_TIMEOUT_MS,
    } = options;
    const url = currentBase() + (path.startsWith('/') ? path : '/' + path) + buildQuery(query);
    const controller = new AbortController();
    const onAbort = () => controller.abort(signal?.reason);
    if (signal) {
      if (signal.aborted) controller.abort(signal.reason);
      else signal.addEventListener('abort', onAbort, { once: true });
    }
    const timer = timeoutMs > 0
      ? window.setTimeout(() => controller.abort('timeout'), timeoutMs)
      : null;

    const init = {
      method,
      headers: { Accept: 'application/json', ...headers },
      signal: controller.signal,
    };
    if (body !== undefined && method !== 'GET' && method !== 'HEAD') {
      init.headers['Content-Type'] = 'application/json';
      init.body = typeof body === 'string' ? body : JSON.stringify(body);
    }

    let response;
    try {
      response = await fetch(url, init);
    } catch (error) {
      if (controller.signal.reason === 'timeout') {
        const timeoutError = new Error('请求超时，请检查网络或后端服务后重试。');
        timeoutError.name = 'ApiTimeoutError';
        timeoutError.timeout = true;
        throw timeoutError;
      }
      if (error.name === 'AbortError') throw error;
      const networkError = new Error('无法连接后端服务，请确认服务已启动且地址正确。');
      networkError.name = 'ApiNetworkError';
      networkError.network = true;
      throw networkError;
    } finally {
      if (timer !== null) window.clearTimeout(timer);
      if (signal) signal.removeEventListener('abort', onAbort);
    }

    const text = await response.text();
    let payload = null;
    if (text) {
      try { payload = JSON.parse(text); } catch (_) { /* 非 JSON 响应按错误处理 */ }
    }
    const traceId = response.headers.get('X-Trace-Id') || (payload && payload.traceId) || '';

    if (payload && typeof payload === 'object' && 'code' in payload) {
      if (Number(payload.code) !== 0 || !response.ok) {
        throw createError(payload, response.status, traceId);
      }
      return payload.data === undefined ? null : payload.data;
    }

    throw createError(
      { message: response.ok ? '后端响应格式不符合统一信封约定。' : undefined },
      response.status,
      traceId,
    );
  }

  function describeError(error) {
    if (!error) return '请求失败，请稍后重试。';
    if (typeof error.message === 'string' && error.message.trim()) return error.message;
    if (error.code !== undefined && CODE_MESSAGES[Number(error.code)]) {
      return CODE_MESSAGES[Number(error.code)];
    }
    return error.status === 404 ? CODE_MESSAGES[40400]
      : error.status === 429 ? CODE_MESSAGES[42900]
        : error.status >= 500 ? CODE_MESSAGES[50000]
          : '请求失败，请稍后重试。';
  }

  const api = {
    request,
    get: (path, options = {}) => request(path, { ...options, method: 'GET' }),
    post: (path, body, options = {}) => request(path, { ...options, method: 'POST', body }),
    del: (path, options = {}) => request(path, { ...options, method: 'DELETE' }),
    buildQuery,
    describeError,
    CODE_MESSAGES,
  };

  // 兼容旧代码读取 API.base / API.studentId；值始终取当前 localStorage。
  Object.defineProperties(api, {
    base: { get: currentBase },
    studentId: { get: currentStudentId },
  });

  window.ProjectAPI = api;
})();
