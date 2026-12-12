'use strict';

function accountDetails(person) {
  const name = person.nickname || person.nickName || person.name || person.username || '学习账号';
  const avatar = imageURL(person.avatar || person.headImg || person.avatarUrl);
  const vip = person.isVip;
  const membership = [1, '1', true].includes(vip) ? 'VIP 学员' :
    [0, '0', false].includes(vip) ? '普通学员' : '暂无记录';
  const fields = [
    ['手机号', person.mobile || person.phone],
    ['注册日期', person.gmtCreate || person.createTime],
    ['会员身份', membership],
  ];
  for (const [label, value] of [
    ['邮箱', person.email], ['真实姓名', person.realName], ['生日', person.birthday],
    ['学校', person.schoolName], ['班级', person.className], ['个人简介', person.sign || person.description],
  ]) {
    if (value != null && value !== '') fields.push([label, value]);
  }
  return `<article class="account-sheet">
    <div class="account-banner">
      <div class="avatar">${icon('user')}${avatar ? `<img src="${safe(avatar)}" alt="">` : ''}</div>
      <div><p>学习账号</p><h2>${safe(name)}</h2></div>
    </div>
    <dl class="account-facts">${fields.map(([label, value]) =>
      '<div><dt>' + safe(label) + '</dt><dd>' + safe(value ?? '暂无记录') + '</dd></div>'
    ).join('')}</dl>
    <a class="button button-light account-courses" href="#my-courses">查看我的课程 ${icon('arrow')}</a>
  </article>`;
}

function studySummary(record) {
  const periods = [
    ['今日', 'dayStudyTime', '昨日排名', 'preDayRank'],
    ['本周', 'weekStudyTime', '上周排名', 'preWeekRank'],
    ['本月', 'monthStudyTime', '上月排名', 'preMonthRank'],
  ];
  function number(value) {
    if (value == null || value === '' || !Number.isFinite(Number(value)) || Number(value) < 0) return null;
    return Number(value);
  }
  const items = periods.map(([label, timeKey, rankLabel, rankKey]) => {
    const seconds = number(record[timeKey]);
    const rank = number(record[rankKey]);
    const time = seconds === null ? '<span class="missing">暂无记录</span>' :
      '<strong>' + Math.round(seconds / 60).toLocaleString('zh-CN') + '</strong><small>分钟</small>';
    return `<div class="study-period"><h3>${label}</h3><p class="study-time">${time}</p>
      <div class="study-rank"><span>${rankLabel}</span><span>${rank ? '第 ' + rank + ' 名' : '暂无排名'}</span></div></div>`;
  });
  return '<div class="study-periods">' + items.join('') + '</div>';
}

async function loadProfile(signal) {
  const panel = document.querySelector('#profile-panel');
  panel.innerHTML = '<p class="result-line" role="status">正在加载个人资料…</p>';
  try {
    await checkSession();
  } catch (error) {
    if (signal.aborted) return;
    if (error.unauthorized) return endSession(true);
    panel.innerHTML = statusPanel({ title: '无法验证登录状态', message: error.message,
      action: '<button type="button" class="button button-light">重试</button>' });
    panel.querySelector('button').onclick = () => loadProfile(signal);
    return;
  }
  if (signal.aborted) return;
  panel.innerHTML = `<div class="profile-layout">
    <div id="account-summary"><p role="status">正在加载账号资料…</p></div>
    <div class="profile-sections">
      <section class="profile-section"><h2>学习记录</h2><div id="study-summary"><p role="status">正在加载学习记录…</p></div></section>
      <section class="profile-section"><h2>学院公告</h2><div id="notice-summary"><p role="status">正在加载公告…</p></div></section>
    </div></div>`;

  let basic = {};
  let study = {};
  const accountBox = panel.querySelector('#account-summary');
  const studyBox = panel.querySelector('#study-summary');
  const noticeBox = panel.querySelector('#notice-summary');
  let accountError = false;
  function drawAccount() {
    accountBox.innerHTML = accountDetails({ ...basic, ...Object.fromEntries(
      Object.entries(study).filter(([, value]) => value != null && value !== '')
    ) });
    if (accountError) addRetry(accountBox, '基础资料暂时无法加载。', getAccount);
  }
  function addRetry(box, label, task) {
    const line = document.createElement('div');
    line.className = 'section-error';
    line.textContent = label + ' ';
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'text-button';
    retry.textContent = '重试';
    retry.onclick = () => { retry.disabled = true; task(); };
    line.append(retry);
    box.append(line);
  }
  function stale(error) {
    if (signal.aborted) return true;
    if (error.unauthorized) {
      endSession(true);
      return true;
    }
    return false;
  }
  async function getAccount() {
    try {
      const data = await CourseAPI.profile();
      if (signal.aborted) return;
      basic = data;
      accountError = false;
    } catch (error) {
      if (stale(error)) return;
      accountError = true;
    }
    drawAccount();
  }
  async function getStudy() {
    try {
      const data = await CourseAPI.study();
      if (signal.aborted) return;
      study = data;
      studyBox.innerHTML = studySummary(data);
      drawAccount();
    } catch (error) {
      if (stale(error)) return;
      studyBox.replaceChildren();
      addRetry(studyBox, '学习记录暂时无法加载。', getStudy);
    }
  }
  async function getNotice() {
    try {
      const notice = await CourseAPI.notice();
      if (signal.aborted) return;
      const title = plainText(notice?.title);
      const content = plainText(notice?.content);
      noticeBox.innerHTML = (title ? '<h3>' + safe(title) + '</h3>' : '') +
        (content ? '<p class="notice-text">' + safe(content) + '</p>' : '') ||
        '<p class="muted">暂无公告。</p>';
    } catch (error) {
      if (stale(error)) return;
      noticeBox.replaceChildren();
      addRetry(noticeBox, '公告暂时无法加载。', getNotice);
    }
  }
  await Promise.all([getAccount(), getStudy(), getNotice()]);
}
