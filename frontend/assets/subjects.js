'use strict';

// 分类 ID 只用于接口调用，用户始终通过名称选择。
function mountSubjectFilters(host, onChange) {
  let tree = [];
  const selection = { parent: '', subject: '' };

  function renderLevel(level, title, options) {
    const row = document.createElement('fieldset');
    row.className = 'subject-row';
    const legend = document.createElement('legend');
    legend.textContent = title;
    row.append(legend);

    const choices = document.createElement('div');
    choices.className = 'subject-choices';
    function show(query = '') {
      const letters = Array.from(query.trim().normalize('NFKC').toLocaleLowerCase());
      function matches(label) {
        let position = 0;
        const text = label.normalize('NFKC').toLocaleLowerCase();
        return letters.every(letter => {
          const at = text.indexOf(letter, position);
          position = at + 1;
          return at !== -1;
        });
      }
      choices.replaceChildren();
      const matching = options.filter(option => matches(option.title));
      const entries = query.trim() ? matching : [{ id: '', title: '全部' }, ...matching];
      for (const entry of entries) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'subject-chip';
        button.textContent = entry.title;
        button.setAttribute('aria-label', entry.title);
        const selected = selection[level] === entry.id;
        button.setAttribute('aria-pressed', String(selected));
        button.addEventListener('click', () => {
          if (selected) return;
          selection[level] = entry.id;
          if (level === 'parent') selection.subject = '';
          draw(level);
          onChange({ ...selection });
        });
        choices.append(button);
      }
      if (!entries.length) {
        const empty = document.createElement('span');
        empty.className = 'muted';
        empty.setAttribute('role', 'status');
        empty.textContent = '没有匹配的分类，请换个关键词。';
        choices.append(empty);
      }
    }
    if (options.length > 5) {
      const input = document.createElement('input');
      input.type = 'search';
      input.className = 'subject-search';
      input.placeholder = '搜索' + title;
      input.setAttribute('aria-label', input.placeholder);
      input.addEventListener('input', () => show(input.value));
      row.append(input);
    }
    row.dataset.level = level;
    row.append(choices);
    show();
    return row;
  }

  function draw(focusLevel) {
    host.replaceChildren(renderLevel('parent', '课程方向', tree));
    const children = tree.find(item => item.id === selection.parent)?.children;
    if (children?.length) host.append(renderLevel('subject', '细分分类', children));
    if (focusLevel) {
      host.querySelector('[data-level="' + focusLevel + '"] [aria-pressed="true"]')?.focus({ preventScroll: true });
    }
  }

  async function load() {
    host.textContent = '正在加载分类…';
    try {
      tree = await CourseAPI.subjects();
      if (host.isConnected && tree.length) draw();
      else if (host.isConnected) host.textContent = '暂无课程分类';
    } catch {
      if (!host.isConnected) return;
      host.innerHTML = '<p>课程分类暂时无法加载。<button class="text-button" type="button">重试分类</button></p>';
      host.querySelector('button').addEventListener('click', load);
    }
  }
  load();
}
