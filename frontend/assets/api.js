'use strict';

const CourseAPI = (() => {
  const origin = 'https://www.mbz-edu.cn';
  const cookieName = 'gj_token';

  const channel = location.protocol !== 'file:' && typeof BroadcastChannel === 'function'
    ? new BroadcastChannel('day64-academy-auth') : null;
  let observed;
  function watchSession(onChange) {
    observed = token();
    function refresh() {
      if (document.visibilityState === 'hidden' || observed === token()) return;
      observed = token();
      onChange();
    }
    channel?.addEventListener('message', refresh);
    window.addEventListener('pageshow', refresh);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
  }

  function token() {
    const entry = document.cookie.split('; ').find(item => item.startsWith(cookieName + '='));
    try {
      return entry ? decodeURIComponent(entry.slice(cookieName.length + 1)) : '';
    } catch {
      return '';
    }
  }

  function setToken(value) {
    const domainScope = '; Path=/; SameSite=Lax';
    const secure = location.protocol === 'https:' ? '; Secure' : '';
    const expiration = value ? '' : '; Max-Age=0';
    document.cookie = cookieName + '=' + encodeURIComponent(value) + domainScope + secure + expiration;
    observed = token();
    channel?.postMessage('session-change');
  }

  async function request(path, { body, authenticated = false, signal } = {}) {
    const headers = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (authenticated) {
      const value = token();
      if (!value) throw Object.assign(new Error('请先登录'), { unauthorized: true });
      headers.token = value;
    }
    let response;
    try {
      response = await fetch(origin + path, {
        method: body === undefined ? 'GET' : 'POST',
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        credentials: 'omit',
        signal: signal || AbortSignal.timeout(12000),
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new Error('无法连接课程服务，请检查网络后重试。');
    }

    const payload = await response.json().catch(() => null);
    const message = typeof payload?.message === 'string' ? payload.message : '';
    if (!response.ok || !payload || payload.success === false ||
        (payload.code != null && Number(payload.code) !== 20000)) {
      const unauthorized = response.status === 401 || (authenticated &&
        ([401, 20003, 20081].includes(Number(payload?.code)) ||
         /未登[录陆]|请(重新|先)?登[录陆]|登[录陆].{0,5}(过期|失效)|token.{0,12}(过期|无效|失效)/i.test(message)));
      throw Object.assign(new Error(message || '课程服务暂时不可用，请稍后重试。'), { unauthorized });
    }
    return payload;
  }

  return {
    token,
    setToken,
    watchSession,
    async login(mobile, password) {
      const result = await request('/educenter/member/login', { body: { mobile, password } });
      const value = result.data?.token ?? result.token ??
        (typeof result.data === 'string' ? result.data : '');
      if (typeof value !== 'string' || !value.trim()) throw new Error('登录接口未返回有效令牌。');
      setToken(value);
      if (token() !== value) throw new Error('浏览器无法保存登录状态。请通过本地 HTTP 地址打开项目并允许 Cookie。');
    },
    check: () => request('/educenter/member/loginCredentials', { authenticated: true }),
    async profile() {
      const result = await request('/educenter/member/getMemberInfo', { authenticated: true });
      return result.data?.userInfo ?? result.data?.memberInfo ?? result.data?.member ??
        result.data?.user ?? result.data ?? {};
    },
    async subjects() {
      const result = await request('/eduservice/subject/getAllSubject');
      if (!Array.isArray(result.data?.list)) throw new Error('分类列表格式异常');
      return result.data.list;
    },
    async study() {
      const result = await request('/educenter/member/getUcenterInfo', { authenticated: true });
      return result.data?.userInfo ?? result.data ?? result;
    },
    async notice() {
      const result = await request('/educenter/notice/get', { authenticated: true });
      return result.data?.notice;
    },
    courses: (page, body = {}, signal) => request(
      '/eduservice/coursefront/getFrontCourseList/' + page + '/12/undefined', { body, signal }
    ),
    async detail(id, signal) {
      const result = await request('/eduservice/coursefront/getFrontCourseInfo/' + encodeURIComponent(id), { signal });
      if (!result.data?.courseWebVo?.title) throw new Error('课程详情暂未提供。');
      return { course: result.data.courseWebVo, lessons: Array.isArray(result.data.videoList) ? result.data.videoList : [] };
    },
    mine: (page, signal) => request('/eduservice/coursefront/getUsersCourseList/' + page + '/8', {
      body: {}, authenticated: true, signal,
    }),
  };
})();
