import { AssistantUnavailableError } from "./api.js";
import { newId } from "./config.js";
import { empty, escape, formatDate, icon, notice, retry, workspace } from "./ui.js";

const chatContent = {
  teaching: {
    title: "智能助教",
    description: "贴上代码或说说你卡在哪一步。",
    label: "你的问题",
    placeholder: "例如，这段 Python 代码为什么报错？",
    prompts: ["什么是多态？", "Python 列表和元组有什么区别？", "如何处理 Python 异常？"],
  },
  sales: {
    title: "小聪助手",
    greeting: "你好！告诉我你的编程基础和想学的方向。",
    label: "你的学习目标",
    placeholder: "例如，我想从零开始做一个网站。",
    prompts: ["零基础应该学什么？", "我想学前端开发", "有哪些 Java基础 课程？"],
  },
};

const xiaocongAvatar = `<svg class="xc-avatar" width="40" height="30" viewBox="0 -6 192 144" aria-hidden="true"><use href="#xc-helmet"/></svg>`;

function salesOptions(table, active) {
  if (!table?.rows?.length) return "";
  return `<ul class="course-suggestions sales-options">
    ${table.rows.map((row, index) => `<li>
      <button type="button" data-action="select-option" data-index="${index}" ${active ? "" : "disabled"}>
        <strong>${escape(row.number)}. ${escape(row.name)}</strong>
        ${table.kind !== "course" && row.description ? `<small>${escape(row.description)}</small>` : ""}
      </button>
    </li>`).join("")}
  </ul>`;
}

export function messageMarkup({ role, message, sources, courses, table, faqSources, leadCaptured, handoffRecorded, retryable }, assistantAuthor, active) {
  const isUser = role === "user";
  return `<li class="message ${isUser ? "message-user" : ""}">
    <span class="message-author">${isUser ? "你" : assistantAuthor}</span>
    <div class="message-body">
      <p class="preserve-lines">${escape(message)}</p>
      ${sources?.length ? `<div class="sources"><strong>课件出处</strong>
        <ul>${sources.map((source) => `<li>${escape(source.headingPath || source.chapterTitle || source.chapterId)}</li>`).join("")}</ul>
      </div>` : ""}
      ${salesOptions(table, active)}
      ${courses?.length > 1 && !table ? `<ul class="course-suggestions">
        ${courses.map((course) => `<li><strong>${escape(course.title)}</strong></li>`).join("")}
      </ul>` : ""}
      ${faqSources?.length ? `<p class="sources">参考资料 · ${escape(faqSources.join("、"))}</p>` : ""}
      ${leadCaptured ? '<p class="sources">联系方式已登记</p>' : ""}
      ${handoffRecorded ? '<p class="sources">已记录人工咨询需求</p>' : ""}
    </div>
    ${active && retryable ? '<button class="message-retry" type="button" data-action="retry-message">重新发送</button>' : ""}
  </li>`;
}

// 课件模型预热按登录态共享：登录成功后就开始轮询 /teaching/warmup，
// 之后进入助教页直接复用同一份进度，不再等点到页面才加载。
const warmup = { started: false, ready: false, seconds: 0, beganAt: 0, listeners: new Set() };

export function resetTeachingWarmUp() {
  warmup.started = false;
  warmup.ready = false;
  warmup.seconds = 0;
  warmup.beganAt = 0;
  warmup.listeners.clear();
}

export function teachingWarmUpStatus() {
  return { started: warmup.started, ready: warmup.ready, seconds: warmup.seconds };
}

export function prewarmTeaching(api) {
  if (warmup.started) return;
  warmup.started = true;
  warmup.beganAt = Date.now();
  const notify = () => {
    for (const listener of [...warmup.listeners]) listener();
  };
  void (async () => {
    while (!warmup.ready) {
      try {
        const state = await api.warmup();
        if (state?.status === "done") {
          warmup.ready = true;
          break;
        }
        if (state?.status === "failed" || Date.now() - warmup.beganAt > 600000) {
          warmup.ready = true; // 不让加载失败或超时把输入框永久锁死
          break;
        }
      } catch {
        // 状态接口不可用时按可提问处理，交给第一问暴露真实错误。
        warmup.ready = true;
        break;
      }
      warmup.seconds = Math.round((Date.now() - warmup.beganAt) / 1000);
      notify();
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
    notify();
  })();
}

export function createChatView(kind, api, userId) {
  const teaching = kind === "teaching";
  const content = chatContent[kind];
  const assistantAuthor = teaching
    ? '<span class="assistant-avatar" aria-hidden="true"></span>码聪学'
    : `${xiaocongAvatar}${content.title}`;
  let root;
  let conversationId = newId();
  let messages = [];
  let draft = "";
  let error = "";
  let awaitingReply = false;
  let pendingTurn;
  let loadingMessages = false;
  let messagePage = 1;
  let moreMessages = false;
  let historyPage = 1;
  let historyRows = [];
  let historyTotal = 0;
  let historyStatus = "loading";
  let historyRequest = 0;
  let confirming = false;

  function warmupHint() {
    if (!teaching || warmup.ready) return "";
    return `<p class="notice warmup-notice">课件模型正在加载（已 ${warmup.seconds} 秒），加载完成后即可提问。</p>`;
  }

  function showConversation(scrollBottom = false) {
    if (!root?.isConnected) return;
    const log = root.querySelector(".chat-log");
    const busy = awaitingReply || loadingMessages || confirming;
    if (!teaching) root.setAttribute("aria-busy", String(awaitingReply));

    root.querySelector(".message-region").innerHTML = `
      ${moreMessages ? '<button type="button" data-action="earlier" class="button secondary">加载更早消息</button>' : ""}
      ${messages.length ? `<ol class="message-list">${messages.map((message, index) => messageMarkup(message, assistantAuthor, !busy && index === messages.length - 1)).join("")}</ol>` : ""}
      ${!messages.length && !loadingMessages && !error
        ? `<div class="chat-welcome">
          ${teaching ? '<img src="./assets/teaching.svg" width="94" height="80" alt=""><h2>今天想弄懂什么？</h2>'
            : `<ol class="message-list">${messageMarkup({ role: "assistant", message: content.greeting }, assistantAuthor)}</ol>`}
          <div class="prompts">${content.prompts.map((prompt) => `<button class="button secondary" type="button" data-prompt="${escape(prompt)}">${escape(prompt)}${teaching ? icon("arrow") : ""}</button>`).join("")}</div>
        </div>` : ""}
      ${loadingMessages ? notice("正在加载会话…") : ""}
      ${awaitingReply ? '<p class="chat-thinking" role="status">正在思考</p>' : ""}
      ${warmupHint()}
    `;
    root.querySelector(".chat-error").innerHTML = error ? notice(error, "error") : "";
    const form = root.querySelector(".chat-form");
    const warming = teaching && !warmup.ready;
    form.querySelector("button").disabled = busy || warming;
    form.querySelector("textarea").readOnly = busy || warming;
    form.querySelector("textarea").value = draft;
    root.querySelector('[data-action="new"]').disabled = busy;
    if (scrollBottom) {
      const reply = log.querySelector(".message:last-child:not(.message-user)");
      // Keep short replies in context and start long replies at the author's name.
      if (reply) log.scrollTop += reply.getBoundingClientRect().top - log.getBoundingClientRect().top - 8;
      else log.scrollTop = messages.length ? log.scrollHeight : 0;
    }
  }

  function showHistory() {
    if (!teaching || !root?.isConnected) return;
    root.querySelector(".history-body").innerHTML = `
      <h2>${icon("history")}会话历史</h2>
      ${historyStatus === "loading" ? notice("正在加载会话…") : ""}
      ${historyStatus === "error" ? empty("暂时无法加载会话历史。") + retry("reload-history") : ""}
      ${historyStatus === "ready" ? `
        ${historyRows.length ? `<ul class="conversation-list">
          ${historyRows.map((item) => `<li>
            <button type="button" class="conversation-choice" data-action="conversation" data-id="${escape(item.conversationId)}" aria-pressed="${item.conversationId === conversationId}" ${awaitingReply || loadingMessages ? "disabled" : ""}>
              <strong>${escape(item.lastMessage || "未命名会话")}</strong>
              <small>${formatDate(item.updatedAt)}<span>${escape(item.messageCount)} 条</span></small>
            </button>
          </li>`).join("")}
        </ul>` : empty("发起提问后，会话会出现在这里。")}
        ${historyTotal > 20 ? `<nav class="pagination" aria-label="会话分页">
          <button type="button" class="button secondary" data-action="history-prev" ${historyPage === 1 ? "disabled" : ""}>上一页</button>
          <span>第 ${historyPage} 页</span>
          <button type="button" class="button secondary" data-action="history-next" ${historyPage * 20 >= historyTotal ? "disabled" : ""}>下一页</button>
        </nav>` : ""}
        ${historyRows.some((item) => item.conversationId === conversationId)
          ? `<button class="button danger-link" type="button" data-action="remove" ${awaitingReply || loadingMessages ? "disabled" : ""}>删除当前会话</button>` : ""}
      ` : ""}
    `;
  }

  async function loadHistory(page = historyPage) {
    if (!teaching) return;
    const request = ++historyRequest;
    historyStatus = "loading";
    historyPage = page;
    showHistory();
    try {
      const response = await api.conversations(page);
      if (request !== historyRequest) return;
      if (!response.items.length && page > 1 && response.total <= (page - 1) * 20) {
        return loadHistory(page - 1);
      }
      historyRows = response.items;
      historyTotal = response.total;
      historyStatus = "ready";
    } catch {
      if (request !== historyRequest) return;
      historyStatus = "error";
    }
    showHistory();
  }

  function newConversation() {
    conversationId = newId();
    messages = [];
    pendingTurn = undefined;
    draft = "";
    error = "";
    messagePage = 1;
    moreMessages = false;
    showConversation();
    showHistory();
    root?.querySelector("textarea").focus();
  }

  async function loadMessages(id, earlier = false) {
    if (loadingMessages || awaitingReply || confirming) return;
    loadingMessages = true;
    error = "";
    showConversation();
    showHistory();
    try {
      if (earlier) {
        const page = messagePage - 1;
        const previous = await api.messages(id, page);
        const known = new Set(messages.map(({ messageId }) => messageId));
        messages = [...previous.items.filter(({ messageId }) => !known.has(messageId)), ...messages];
        messagePage = page;
      } else {
        const first = await api.messages(id, 1);
        const lastPage = Math.max(1, Math.ceil(first.total / (first.pageSize || 20)));
        const latest = lastPage === 1 ? first : await api.messages(id, lastPage);
        conversationId = id;
        messagePage = lastPage;
        messages = latest.items;
        pendingTurn = undefined;
        draft = "";
      }
      moreMessages = messagePage > 1;
    } catch (failure) {
      error = failure.message;
    } finally {
      loadingMessages = false;
      showConversation(!earlier);
      showHistory();
    }
  }

  async function send(optionIndex, resend = false) {
    if (awaitingReply || loadingMessages || confirming || (teaching && !warmup.ready)) return;
    if (resend) {
      if (!pendingTurn || !messages.at(-1)?.retryable) return;
      messages.pop(); // Replace just the temporary reply, keeping the original question.
    } else {
      const table = messages.at(-1)?.table;
      const row = table?.rows?.[optionIndex];
      if (optionIndex !== undefined && !row) return;
      const question = row ? row.name : draft.trim();
      if (!question) return;
      const selection = row ? { tableId: table.tableId, itemId: row.itemId } : undefined;
      // Reuse the idempotency key only when retrying the same text and option.
      if (!pendingTurn || pendingTurn.message !== question
          || pendingTurn.selection?.tableId !== selection?.tableId
          || pendingTurn.selection?.itemId !== selection?.itemId) {
        pendingTurn = { message: question, selection, clientMessageId: newId() };
      }
      const message = teaching ? question : question.replace(/(^|\D)(1[3-9]\d)\d{4}(\d{4})(?!\d)/g, "$1$2****$3");
      messages.push({ role: "user", message });
      if (!row) draft = "";
    }
    const id = conversationId;
    error = "";
    awaitingReply = true;
    showConversation(true);
    showHistory();
    try {
      const result = await (teaching ? api.ask(id, pendingTurn.message) : api.consult(id, userId, pendingTurn));
      pendingTurn = undefined;
      conversationId = result.conversationId ?? id;
      messages.push({ ...result, role: "assistant", message: result.answer });
    } catch (failure) {
      if (failure instanceof AssistantUnavailableError) {
        messages.push({ role: "assistant", message: failure.message, retryable: true });
      } else {
        if (!resend) {
          messages.pop();
          if (!pendingTurn.selection) draft = pendingTurn.message;
        }
        error = failure.message;
      }
    } finally {
      awaitingReply = false;
      showConversation(true);
      if (teaching) void loadHistory(1);
    }
  }

  async function removeConversation(dialog) {
    confirming = true;
    error = "";
    showConversation();
    try {
      await api.removeConversation(conversationId);
      newConversation();
      void loadHistory();
    } catch (failure) {
      error = failure.message;
    } finally {
      confirming = false;
      dialog.close();
      showConversation();
    }
  }

  return function mount(container) {
    const panel = `<section class="panel chat-panel ${teaching ? "" : "consult-chat"}" aria-label="${content.title}对话">
      <header class="panel-header ${teaching ? "" : "consult-drag-handle"}">
        ${teaching ? `<button class="button secondary history-toggle" type="button" data-action="toggle-history" aria-expanded="false" aria-controls="teaching-history">${icon("history")} 会话历史</button>` : `<h2 id="consultation-heading">
          ${xiaocongAvatar}${content.title}
        </h2>`}
        <div class="chat-header-actions">
          <button class="button secondary" type="button" data-action="new">${icon("plus")} 新建会话</button>
          ${teaching ? "" : `
            <button class="button secondary" type="button" data-resize-consultation aria-label="展开窗口" title="展开窗口" aria-pressed="false">${icon("expand")}</button>
            <button class="button secondary" type="button" data-close-consultation aria-label="关闭${content.title}">${icon("close")}</button>`}
        </div>
      </header>
      <div class="chat-log" role="log" aria-label="对话消息"><div class="message-region"></div></div>
      <div class="chat-error"></div>
      <form class="chat-form">
        <label class="sr-only" for="${kind}-input">${content.label}</label>
        <textarea id="${kind}-input" maxlength="2000" rows="2" required title="Enter 发送，Shift + Enter 换行" placeholder="${content.placeholder}"></textarea>
        <button class="button primary" type="submit">发送 ${icon(teaching ? "send" : "arrow")}</button>
      </form>
    </section>`;
    container.innerHTML = teaching ? workspace(content.title, content.description, `
      <div class="chat-layout">
        ${panel}
        <aside id="teaching-history" class="chat-history" aria-label="会话历史">
          <button class="button secondary" type="button" data-action="toggle-history">${icon("previous")} 返回对话</button>
          <div class="history-body"></div>
        </aside>
        <dialog class="remove-dialog" aria-labelledby="remove-heading">
          <form>
            <h2 id="remove-heading">删除当前会话？</h2>
            <p class="subtle">该会话及其消息将从历史记录中删除。</p>
            <div class="button-row">
              <button type="button" class="button secondary" data-action="cancel-remove" autofocus>取消</button>
              <button type="submit" class="button danger">删除会话</button>
            </div>
          </form>
        </dialog>
      </div>`) : panel;
    root = container.firstElementChild;
    const input = root.querySelector("textarea");
    const form = root.querySelector(".chat-form");
    const dialog = root.querySelector(".remove-dialog");
    const historyToggle = root.querySelector(".history-toggle");
    function toggleHistory(open) {
      root.classList.toggle("show-history", open);
      historyToggle.setAttribute("aria-expanded", String(open));
      const destination = open ? root.querySelector(".chat-history button") : historyToggle;
      destination.focus({ preventScroll: true });
    }
    root.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && root.classList.contains("show-history") && !dialog?.open) {
        event.preventDefault();
        toggleHistory(false);
      }
    });
    input.addEventListener("input", () => { draft = input.value; });
    input.addEventListener("keydown", event => {
      if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) return;
      // Safari can finish an IME composition just before delivering the Enter key.
      if (event.isComposing || event.keyCode === 229) return;
      event.preventDefault();
      if (!input.readOnly && !event.repeat && input.value.trim()) form.requestSubmit();
    });
    form.addEventListener("submit", (event) => { event.preventDefault(); void send(); });
    dialog?.querySelector("form").addEventListener("submit", (event) => {
      event.preventDefault();
      if (!confirming) void removeConversation(dialog);
    });
    root.addEventListener("click", ({ target }) => {
      const button = target.closest("button");
      if (button?.dataset.prompt) {
        draft = button.dataset.prompt;
        input.value = draft;
        input.focus();
      }
      switch (button?.dataset.action) {
        case "new": newConversation(); break;
        case "retry-message": void send(undefined, true); break;
        case "select-option": void send(Number(button.dataset.index)); break;
        case "earlier": void loadMessages(conversationId, true); break;
        case "reload-history": void loadHistory(); break;
        case "history-prev": void loadHistory(historyPage - 1); break;
        case "history-next": void loadHistory(historyPage + 1); break;
        case "toggle-history": toggleHistory(!root.classList.contains("show-history")); break;
        case "conversation":
          if (root.classList.contains("show-history")) toggleHistory(false);
          void loadMessages(button.dataset.id);
          break;
        case "remove": dialog.showModal(); break;
        case "cancel-remove": if (!confirming) dialog.close(); break;
      }
    });

    showConversation(true);
    if (teaching) {
      // 登录后已由 app.js 提前触发；这里只监听进度（未触发时兜底启动）。
      const onWarmUp = () => {
        if (!root?.isConnected) {
          warmup.listeners.delete(onWarmUp);
          return;
        }
        showConversation();
        if (warmup.ready) root.querySelector("textarea")?.focus();
      };
      warmup.listeners.add(onWarmUp);
      prewarmTeaching(api);
      void loadHistory();
    }
  };
}
