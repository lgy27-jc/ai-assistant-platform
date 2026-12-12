'use strict';

(() => {
  const $ = (id) => document.getElementById(id);

  function setError(message) { $('login-error').textContent = message || ''; }

  function normalizeProfile(profile, mobile) {
    return {
      name: profile.nickname || profile.nickName || profile.name || profile.username || '学员',
      phone: profile.mobile || profile.phone || mobile || '',
      registeredAt: profile.gmtCreate || profile.createTime || '',
      avatar: profile.avatar || profile.headImg || profile.avatarUrl || '',
      vip: profile.isVip,
    };
  }

  async function persistMbzSession(mobile, password) {
    await CourseAPI.login(mobile, password);
    const [profile, study] = await Promise.all([
      CourseAPI.profile(),
      CourseAPI.study().catch(() => null),
    ]);
    const normalized = normalizeProfile(profile || {}, mobile);
    localStorage.setItem('project_student_id', normalized.phone || mobile);
    localStorage.setItem('project_profile_v1', JSON.stringify(normalized));
    if (study) localStorage.setItem('project_mbz_study', JSON.stringify(study));
    localStorage.setItem('project_login_at', new Date().toISOString());
    return normalized;
  }

  async function submit(event) {
    event.preventDefault();
    const button = $('login-button');
    const mobile = $('mobile').value.trim();
    const password = $('password').value;
    setError('');
    if (!mobile || !password) { setError('请输入码帮主学院手机号和密码。'); return; }
    button.disabled = true;
    button.textContent = '正在登录学院…';
    try {
      await persistMbzSession(mobile, password);
      button.textContent = '登录成功，正在进入…';
      window.location.href = 'index.html';
    } catch (error) {
      setError(error.message || '登录失败，请检查账号密码或网络。');
      button.disabled = false;
      button.textContent = '登录';
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('login-form').addEventListener('submit', submit);
    if (localStorage.getItem('project_student_id')) {
      $('login-error').textContent = '本地已有登录记录，可直接进入个人中心；重新登录会覆盖本地身份。';
    }
  });
})();
