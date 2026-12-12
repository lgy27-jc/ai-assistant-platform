'use strict';

const main = document.querySelector('#main');
const account = document.querySelector('#header-account');
const dialog = document.querySelector('#course-dialog');
const routes = { courses: '全部课程', 'my-courses': '我的课程', profile: '个人中心', login: '登录' };
let route = 'courses';
let returnRoute = 'courses';
let routeState;
let requestState;
let loginMessage = '';
let visibleCourses = [];
let cardOrigin;

function panelHeading(title, message) {
  return '<div class="page-band"><div class="wrap">' +
    '<h1>' + safe(title) + '</h1><p>' + safe(message) + '</p></div></div>';
}

function updateAccount() {
  const loggedIn = Boolean(CourseAPI.token());
  account.textContent = loggedIn ? '退出登录' : '登录';
  account.href = loggedIn ? '#' : '#login';
  account.toggleAttribute('data-logout', loggedIn);
}

function endSession(expired) {
  CourseAPI.setToken('');
  ['project_student_id', 'project_profile_v1', 'project_mbz_study', 'project_login_at']
    .forEach((key) => localStorage.removeItem(key));
  sessionCheck = null;
  if (expired) {
    returnRoute = route;
    loginMessage = '登录状态已失效，请重新登录。';
  }
  go(expired ? 'login' : 'courses');
}

function go(next) {
  if (location.hash === '#' + next) render();
  else location.hash = next;
}

function render(focus = true) {
  routeState?.abort();
  requestState?.abort();
  routeState = new AbortController();
  if (dialog.open) dialog.close();
  const view = location.hash.slice(1);
  route = Object.hasOwn(routes, view) ? view : 'courses';
  document.title = routes[route] + ' | 码帮智 · 课程学习平台';
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === route) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  updateAccount();
  if (route === 'courses') {
    renderCatalog();
  } else if (route === 'login') {
    renderLogin();
  } else if (!CourseAPI.token()) {
    renderGate();
  } else if (route === 'my-courses') {
    main.innerHTML = panelHeading('我的课程', '查看你已购买的课程。') +
      '<section class="wrap section" aria-label="已购课程"><p class="result-line" id="result" role="status"></p>' +
      '<div id="course-list"></div><div id="pagination"></div></section>';
    loadCourses(1, {}, true);
  } else {
    main.innerHTML = panelHeading('个人中心', '账号资料、学习记录与学院公告') +
      '<section class="wrap section" id="profile-panel" aria-label="账号资料"></section>';
    loadProfile(routeState.signal);
  }
  if (focus) main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

function renderCatalog() {
  main.innerHTML = `
    <section class="hero" aria-labelledby="hero-title">
      <div class="wrap hero-inner">
        <h1 id="hero-title">在线课程中心</h1>
        <form class="search-form" id="search-form" role="search">
          <label class="search-field">
            ${icon('search')}<span class="sr-only">课程关键词</span>
            <input id="keywords" name="keywords" placeholder="输入课程名称或关键词" type="search" autocomplete="off">
          </label>
          <button type="submit" class="button button-gold">搜索</button>
        </form>
      </div>
    </section>
    <section class="wrap section" aria-labelledby="catalog-title">
      <div class="catalog-head">
        <h2 id="catalog-title" tabindex="-1">全部课程</h2>
        <p class="result-line" id="result" role="status"></p>
      </div>
      <div class="subject-panel" id="subjects" aria-label="课程分类" role="group"></div>
      <div id="course-list"></div>
      <div id="pagination"></div>
    </section>`;
  const form = document.querySelector('#search-form');
  let selected = {};
  let keywords = '';
  const apply = () => loadCourses(1, { ...selected, keywords });
  mountSubjectFilters(document.querySelector('#subjects'), next => {
    selected = next;
    keywords = form.elements.keywords.value.trim();
    apply();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    keywords = form.elements.keywords.value.trim();
    apply();
    const title = document.querySelector('#catalog-title');
    title.focus({ preventScroll: true });
    title.scrollIntoView({ block: 'nearest' });
  });
  loadCourses(1);
}

function renderGate() {
  const isProfile = route === 'profile';
  main.innerHTML = panelHeading(routes[route], isProfile ? '查看你的学习账号资料。' : '查看你已购买的课程。') +
    '<section class="wrap section">' + statusPanel({
      title: '请先登录',
      message: isProfile ? '登录后即可查看个人资料。' : '登录后即可查看已购课程。',
      symbol: 'lock',
      action: '<a class="button button-dark" data-login-next="' + route + '" href="#login">前往登录</a>',
    }) + '</section>';
}

function renderLogin() {
  if (CourseAPI.token()) {
    main.innerHTML = panelHeading('账号登录', '当前浏览器已登录。') +
      '<section class="wrap section">' + statusPanel({
        title: '你已登录',
        symbol: 'user',
        action: '<a class="button button-dark" href="#my-courses">查看我的课程</a>',
      }) + '</section>';
    return;
  }
  main.innerHTML = `
    <section class="wrap login-section">
      <div class="login-card">
        <div class="login-art"><span class="brand-mark" aria-hidden="true">学</span><strong>课程学习平台</strong></div>
        <form class="login-form" id="login-form">
          <h1>账号登录</h1>
          <p class="muted">使用码帮主学院账号登录。</p>
          <label for="mobile">手机号</label>
          <input id="mobile" name="mobile" type="tel" inputmode="tel" autocomplete="username" maxlength="30" required>
          <label for="password">密码</label>
          <div class="password-field">
            <input id="password" name="password" type="password" autocomplete="current-password" required>
            <button class="text-button" id="show-password" type="button" aria-controls="password">显示密码</button>
          </div>
          <p class="form-error" id="login-error" role="alert">${safe(loginMessage)}</p>
          <button class="button button-dark login-submit" type="submit">登录</button>
        </form>
      </div>
    </section>`;
  loginMessage = '';
  const form = document.querySelector('#login-form');
  const password = document.querySelector('#password');
  const reveal = document.querySelector('#show-password');
  reveal.addEventListener('click', () => {
    const hidden = password.type === 'password';
    password.type = hidden ? 'text' : 'password';
    reveal.textContent = hidden ? '隐藏密码' : '显示密码';
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const errorText = form.querySelector('#login-error');
    const submit = form.querySelector('[type="submit"]');
    const destination = returnRoute;
    errorText.textContent = '';
    submit.disabled = true;
    submit.textContent = '正在登录…';
    const mobile = form.elements.mobile.value.trim();
    try {
      if (!mobile) throw new Error('请输入手机号。');
      await CourseAPI.login(mobile, password.value);
      try {
        const [profile, study] = await Promise.all([
          CourseAPI.profile(),
          CourseAPI.study().catch(() => null),
        ]);
        const normalized = {
          name: profile.nickname || profile.nickName || profile.name || profile.username || '学员',
          phone: profile.mobile || profile.phone || mobile,
          registeredAt: profile.gmtCreate || profile.createTime || '',
          avatar: profile.avatar || profile.headImg || profile.avatarUrl || '',
          vip: profile.isVip,
        };
        localStorage.setItem('project_student_id', normalized.phone || mobile);
        localStorage.setItem('project_profile_v1', JSON.stringify(normalized));
        if (study) localStorage.setItem('project_mbz_study', JSON.stringify(study));
      } catch (_) { /* 学院资料失败不阻塞登录 */ }
      sessionCheck = null;
      updateAccount();
      if (form.isConnected) {
        returnRoute = 'courses';
        go(destination);
      }
    } catch (error) {
      errorText.textContent = error.message;
    } finally {
      password.value = '';
      submit.disabled = false;
      submit.textContent = '登录';
    }
  });
}

function courseCard(course, index, mine) {
  const price = mine ? '已购' : formatPrice(course.price);
  const meta = courseMetadata(course);
  return `<article class="course-card">
    <button class="course-link" type="button" data-course="${index}" aria-label="查看课程：${safe(course.title)}">
      <div class="course-cover">${course.cover ? `<img src="${safe(course.cover)}" alt="" loading="lazy">` : ''}</div>
      <div class="course-content">
        <h3>${safe(course.title)}</h3>
        <p>${safe(course.description || meta || '查看课程信息')}</p>
        <div class="course-foot"><span class="course-price">${safe(price)}</span><span>查看课程 ${icon('arrow')}</span></div>
      </div>
    </button>
  </article>`;
}

function renderPageControls(target, page, data, onPage) {
  if (page === 1 && !data.hasNext) return;
  target.innerHTML = `<nav class="pagination" aria-label="课程分页">
    <button type="button" class="button button-light" data-step="-1" ${page === 1 ? 'disabled' : ''}>上一页</button>
    <span>第 ${page}${data.pages ? ' / ' + data.pages : ''} 页</span>
    <button type="button" class="button button-light" data-step="1" ${data.hasNext ? '' : 'disabled'}>下一页</button>
  </nav>`;
  target.querySelectorAll('[data-step]').forEach(button => button.addEventListener('click', () => {
    onPage(page + Number(button.dataset.step));
    document.querySelector('#catalog-title')?.scrollIntoView({ block: 'start' });
    document.querySelector('#catalog-title')?.focus({ preventScroll: true });
    if (route === 'my-courses') main.focus();
  }));
}

async function loadCourses(page, filters = {}, mine = false) {
  requestState?.abort();
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort('timeout'), 16000);
  requestState = controller;
  const result = document.querySelector('#result');
  const list = document.querySelector('#course-list');
  const pagination = document.querySelector('#pagination');
  const reload = next => loadCourses(next, filters, mine);
  result.textContent = '正在加载课程…';
  list.innerHTML = '<div class="skeletons" aria-hidden="true"><div></div><div></div><div></div></div>';
  list.setAttribute('aria-busy', 'true');
  pagination.innerHTML = '';
  visibleCourses = [];
  try {
    const data = await findCourses(page, filters, mine, controller.signal);
    if (!list.isConnected || requestState !== controller) return;
    visibleCourses = data.courses;
    result.textContent = data.total == null ? '本页 ' + data.courses.length + ' 门课程' : '共 ' + data.total + ' 门课程';
    list.innerHTML = data.courses.length ?
      '<div class="course-grid">' + data.courses.map((course, index) => courseCard(course, index, mine)).join('') + '</div>' :
      statusPanel({
        title: mine ? '暂无已购课程' : '没有找到课程',
        message: mine ? '购买的课程会显示在这里。' : '可以调整关键词或分类后重新搜索。',
        action: mine ? '<a class="button button-light" href="#courses">浏览全部课程</a>' : '',
      });
    renderPageControls(pagination, page, data, reload);
  } catch (error) {
    if (!list.isConnected || requestState !== controller) return;
    if (mine && error.unauthorized) {
      endSession(true);
      return;
    }
    result.textContent = '课程加载失败';
    list.innerHTML = statusPanel({
      title: '暂时无法加载课程',
      message: controller.signal.reason === 'timeout' ? '请求超时，请重试。' : error.message,
      action: '<button type="button" class="button button-light" id="retry">重新加载</button>',
    });
    list.querySelector('#retry').addEventListener('click', () => reload(page));
  } finally {
    window.clearTimeout(timeout);
    if (requestState === controller) list.removeAttribute('aria-busy');
  }
}

function openCourse(index, trigger) {
  const course = visibleCourses[index];
  if (!course) return;
  cardOrigin = trigger;
  const meta = [courseMetadata(course), route === 'my-courses' ? '已购' : formatPrice(course.price)].filter(Boolean);
  dialog.innerHTML = `<div class="dialog-head">
    <h2 id="dialog-title">${safe(course.title)}</h2>
    <form method="dialog"><button class="icon-button" type="submit" aria-label="关闭课程详情">${icon('close')}</button></form>
  </div>
  <div class="dialog-body">
    ${course.cover ? `<div class="dialog-cover"><img src="${safe(course.cover)}" alt=""></div>` : ''}
    ${meta.length ? `<p class="dialog-meta">${safe(meta.join(' · '))}</p>` : ''}
    <h3>课程简介</h3>
    <p>${safe(course.description || '课程暂未提供简介。')}</p>
  </div>`;
  dialog.showModal();
}

document.addEventListener('error', event => {
  if (event.target instanceof HTMLImageElement) event.target.hidden = true;
}, true);

document.addEventListener('click', event => {
  const link = event.target.closest('[data-login-next]');
  const button = event.target.closest('[data-course]');
  if (link) returnRoute = link.dataset.loginNext;
  if (button) openCourse(Number(button.dataset.course), button);
  if (event.target.closest('[data-logout]')) {
    event.preventDefault();
    returnRoute = 'courses';
    endSession(false);
  }
  if (event.target.closest('.skip-link')) {
    event.preventDefault();
    main.focus();
  }
});

dialog.addEventListener('close', () => {
  if (cardOrigin?.isConnected) cardOrigin.focus();
  cardOrigin = null;
});

window.addEventListener('hashchange', () => render());
CourseAPI.watchSession(() => render(false));
render(false);