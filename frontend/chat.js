import { maintenanceReply } from "./api.js";
import { newId } from "./config.js";
import { empty, escape, formatDate, icon, notice, retry, workspace } from "./ui.js";

const chatContent = {
  teaching: {
    title: "智能助教",
    description: "说说你在课程里没弄懂的知识点。",
    label: "你的问题",
    placeholder: "例如，Python 列表和元组有什么区别？",
    prompts: ["什么是多态？", "怎么理解神经网络？", "如何处理 Python 异常？"],
  },
  sales: {
    title: "小聪助手",
    greeting: "你好！告诉我你的编程基础和想学的方向。",
    label: "你的学习目标",
    placeholder: "例如，我想学编程。",
    prompts: ["零基础应该学什么？", "我想学前端开发", "有哪些 Java基础 课程？"],
  },
};

const xiaocongAvatar = `<svg class="xc-avatar" width="40" height="30" viewBox="0 -6 192 144" aria-hidden="true"><use href="#xc-helmet"/></svg>`;

const visibleOptions = 5;
const unavailable = { role: "assistant", message: maintenanceReply, retryable: true };

function salesOptions(table, courses, active) {
  if (!table?.rows?.length && !(courses?.length > 1)) return "";
  // 先按完整快照编排按钮，展开后仍用原表的行号和索引。
  const items = table?.rows?.length
    ? table.rows.map((row, index) => `<li>
      <button type="button" data-action="select-option" data-index="${index}" ${active ? "" : "disabled"}>
        <strong>${escape(row.number)}. ${escape(row.name)}</strong>
        ${table.kind !== "course" && row.description ? `<small>${escape(row.description)}</small>` : ""}
      </button>
    </li>`)
    : courses.map(course => `<li><strong>${escape(course.title)}</strong></li>`);
  const list = rows => `<ul class="course-suggestions sales-options">${rows.join("")}</ul>`;
  const first = list(items.slice(0, visibleOptions));
  if (items.length <= visibleOptions) return first;
  return `${first}
    <details class="more-options">
      <summary><span>展开剩余 ${items.length - visibleOptions} 项</span><span>收起</span>${icon("next")}</summary>
      ${list(items.slice(visibleOptions))}
    </details>`;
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
      ${salesOptions(table, courses, active)}
      ${faqSources?.length ? `<p class="sources">参考资料 · ${escape(faqSources.join("、"))}</p>` : ""}
      ${leadCaptured ? '<p class="sources">联系方式已登记</p>' : ""}
      ${handoffRecorded ? '<p class="sources">已记录人工咨询需求</p>' : ""}
    </div>
    ${active && retryable ? '<button class="message-retry" type="button" data-action="retry-message">重新发送</button>' : ""}
  </li>`;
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
  let warmup;

  async function isWarmingUp() {
    try {
      const state = await api.warmup();
      return state?.status === "running" || state?.status === "idle";
    } catch {
      // 预热只是优化，状态接口异常时由正常问答接口处理。
      return false;
    }
  }

  async function waitForCourseware() {
    // 打字期间可能已经就绪。只在提交首问后仍需等待时轮询，不重绘消息或抢焦点。
    if (await warmup) {
      const deadline = Date.now() + 600_000;
      const hint = "正在准备课件…";
      while (root.isConnected && Date.now() < deadline && await isWarmingUp()) {
        const status = root.querySelector(".chat-thinking");
        if (status && status.textContent !== hint) status.textContent = hint;
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
      if (root.isConnected) {
        warmup = false;
        const status = root.querySelector(".chat-thinking");
        if (status?.textContent === hint) status.textContent = "正在思考";
      }
    }
    return root.isConnected;
  }

  function showConversation(scrollBottom = false) {
    if (!root?.isConnected) return;
    const log = root.querySelector(".chat-log");
    const busy = awaitingReply || loadingMessages || confirming;
    if (!teaching) root.setAttribute("aria-busy", String(awaitingReply));

    root.querySelector(".message-region").innerHTML = `
      ${moreMessages ? '<button type="button" data-action="earlier" class="button secondary">加载更早消息</button>' : ""}
      ${messages.length ? `<ol class="message-list">${messages.map((message, index) => messageMarkup(message, assistantAuthor, !busy && index === messages.length - 1)).join("")}</ol>` : ""}
      ${!messages.length && !loadingMessages
        ? `<div class="chat-welcome">
          ${teaching ? '<img src="./assets/teaching.svg" width="94" height="80" alt=""><h2>今天想弄懂什么？</h2>'
            : `<ol class="message-list">${messageMarkup({ role: "assistant", message: content.greeting }, assistantAuthor)}</ol>`}
          <div class="prompts">${content.prompts.map((prompt) => `<button class="button secondary" type="button" data-prompt="${escape(prompt)}">${escape(prompt)}${teaching ? icon("arrow") : ""}</button>`).join("")}</div>
        </div>` : ""}
      ${loadingMessages ? notice("正在加载会话…") : ""}
      ${awaitingReply ? '<p class="chat-thinking" role="status">正在思考</p>' : ""}
    `;
    root.querySelector(".chat-error").innerHTML = error ? notice(error) : "";
    const form = root.querySelector(".chat-form");
    form.querySelector("button").disabled = busy;
    form.querySelector("textarea").readOnly = busy;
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
    const disabled = awaitingReply || loadingMessages || confirming ? "disabled" : "";
    root.querySelector(".history-body").innerHTML = `
      <h2>${icon("history")}会话历史</h2>
      ${historyStatus === "loading" ? notice("正在加载会话…") : ""}
      ${historyStatus === "error" ? empty("暂时无法加载会话历史。") + retry("reload-history") : ""}
      ${historyStatus === "ready" ? `
        ${historyRows.length ? `<ul class="conversation-list">
          ${historyRows.map((item) => `<li>
            <button type="button" class="conversation-choice" data-action="conversation" data-id="${escape(item.conversationId)}" aria-pressed="${item.conversationId === conversationId}" ${disabled}>
              <strong>${escape(item.lastMessage || "未命名会话")}</strong>
              <small>${formatDate(item.updatedAt)}<span>${escape(item.messageCount)} 条</span></small>
            </button>
            <button type="button" class="conversation-remove" data-action="remove" data-id="${escape(item.conversationId)}"
              aria-label="删除会话「${escape(item.lastMessage || "未命名会话")}」" title="删除会话" ${disabled}>${icon("trash")}</button>
          </li>`).join("")}
        </ul>` : empty("发起提问后，会话会出现在这里。")}
        ${historyTotal > 20 ? `<nav class="pagination" aria-label="会话分页">
          <button type="button" class="button secondary" data-action="history-prev" ${historyPage === 1 ? "disabled" : ""}>上一页</button>
          <span>第 ${historyPage} 页</span>
          <button type="button" class="button secondary" data-action="history-next" ${historyPage * 20 >= historyTotal ? "disabled" : ""}>下一页</button>
        </nav>` : ""}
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
      if (!Array.isArray(response.items) || response.items.some(item => !item?.conversationId)) {
        throw new Error("Invalid conversation list");
      }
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

  async function messagePageData(id, page) {
    const data = await api.messages(id, page);
    if (!Array.isArray(data.items) || data.items.some(item =>
      typeof item?.message !== "string" || (item.sources != null && !Array.isArray(item.sources)))) {
      throw new Error("Invalid conversation messages");
    }
    return data;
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
        const previous = await messagePageData(id, page);
        const known = new Set(messages.map(({ messageId }) => messageId));
        messages = [...previous.items.filter(({ messageId }) => !known.has(messageId)), ...messages];
        messagePage = page;
      } else {
        const first = await messagePageData(id, 1);
        const lastPage = Math.max(1, Math.ceil(first.total / (first.pageSize || 20)));
        const latest = lastPage === 1 ? first : await messagePageData(id, lastPage);
        conversationId = id;
        messagePage = lastPage;
        messages = latest.items;
        pendingTurn = undefined;
        draft = "";
      }
      moreMessages = messagePage > 1;
    } catch {
      error = "暂时无法读取这段会话，请稍后重试。";
    } finally {
      loadingMessages = false;
      showConversation(!earlier);
      showHistory();
    }
  }

  async function send(optionIndex, resend = false) {
    if (awaitingReply || loadingMessages || confirming) return;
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
      if (teaching && !(await waitForCourseware())) {
        // Leaving before the first request keeps the question as an unsent draft.
        if (resend) messages.push(unavailable);
        else {
          messages.pop();
          draft = pendingTurn.message;
        }
        return;
      }
      const result = await (teaching ? api.ask(id, pendingTurn.message) : api.consult(id, userId, pendingTurn));
      pendingTurn = undefined;
      conversationId = result.conversationId ?? id;
      messages.push({ ...result, role: "assistant", message: result.answer });
    } catch {
      messages.push(unavailable);
    } finally {
      awaitingReply = false;
      showConversation(true);
      if (teaching && root.isConnected) void loadHistory(1);
    }
  }

  async function removeConversation(dialog) {
    const id = dialog.dataset.id;
    if (!id || !dialog.open || confirming || awaitingReply || loadingMessages) return;
    const status = dialog.querySelector('[role="status"]');
    const controls = dialog.querySelectorAll("button");
    confirming = true;
    controls.forEach(button => { button.disabled = true; });
    status.textContent = "正在删除…";
    try {
      const result = await api.removeConversation(id);
      if (!result.deleted || result.conversationId !== id) throw new Error();
    } catch {
      status.textContent = "暂时无法删除这段会话，请稍后重试。";
      return;
    } finally {
      confirming = false;
      controls.forEach(button => { button.disabled = false; });
      if (!dialog.isConnected) {
        showConversation();
        showHistory();
      }
    }
    dialog.close();
    if (id === conversationId) newConversation();
    void loadHistory();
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
            <h2 id="remove-heading">删除这段会话？</h2>
            <p class="remove-title"></p>
            <p class="subtle">会话及其消息将从历史记录中删除，删除后无法恢复。</p>
            <p role="status"></p>
            <div class="button-row">
              <button type="button" class="button secondary" data-action="cancel-remove" autofocus>取消</button>
              <button type="submit" class="button danger">删除会话</button>
            </div>
          </form>
        </dialog>
      </div>`) : panel;
    root = container.firstElementChild;
    if (!teaching) {
      root.addEventListener("toggle", ({ target }) => {
        if (target.matches(".more-options[open]")) target.scrollIntoView({ block: "nearest" });
      }, true);
    }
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
    dialog?.addEventListener("cancel", event => { if (confirming) event.preventDefault(); });
    dialog?.querySelector("form").addEventListener("submit", (event) => {
      event.preventDefault();
      void removeConversation(dialog);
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
        case "remove": {
          const item = historyRows.find(row => row.conversationId === button.dataset.id);
          if (!item || confirming || awaitingReply || loadingMessages) break;
          dialog.dataset.id = item.conversationId;
          dialog.querySelector(".remove-title").textContent = item.lastMessage || "未命名会话";
          dialog.querySelector('[role="status"]').textContent = "";
          dialog.showModal();
          break;
        }
        case "cancel-remove": if (!confirming) dialog.close(); break;
      }
    });

    showConversation(true);
    if (teaching) {
      void loadHistory();
      // 同一次页面访问复用检查结果，完整刷新后静默核实服务端状态。
      warmup ??= isWarmingUp();
    }
  };
}
