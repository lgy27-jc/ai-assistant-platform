import { maintenanceReply } from "./api.js";
import { newId } from "./config.js";
import { openCourseDialog } from "./sales-course-dialog.js";
import { openLeadDialog } from "./sales-lead-dialog.js";
import { salesActions, salesMessage, salesOptions } from "./sales-reply.js";
import { empty, escape, formatDate, icon, loadingIndicator, notice, retry, workspace, xiaocongAvatar } from "./ui.js";

const chatContent = {
  teaching: {
    title: "小聪助教",
    description: "说说你在课程里没弄懂的知识点。",
    label: "你的问题",
    placeholder: "例如，Python 列表和元组有什么区别？",
    prompts: ["什么是多态？", "怎么理解神经网络？", "如何处理 Python 异常？"],
  },
  sales: {
    title: "小聪",
    greeting: "你好！我是小聪～您想学点什么呢？还没想好方向的话，也可以跟我聊聊您的编程基础和学习目标。",
    label: "你的学习目标",
    placeholder: "例如，我想学编程。",
    prompts: ["零基础应该学什么？", "我想学前端开发", "有哪些 Java基础 课程？"],
  },
};

// 网络可能把多个增量合并送达。首段立即显示，积压越多每次显示越多，隐藏页直接跟上。
function progressiveReply(signal, render) {
  const animate = globalThis.matchMedia?.("(prefers-reduced-motion: no-preference)").matches;
  let text = "";
  let shown = 0;
  let flushing;
  async function flush() {
    while (shown < text.length && !signal.aborted) {
      if (document.hidden) shown = text.length;
      else shown += Math.ceil((text.length - shown) / 6);
      // 避免从一个 emoji 的代理对中间切开。
      if (/[\uD800-\uDBFF]/.test(text[shown - 1]) && shown < text.length) shown++;
      render(text.slice(0, shown));
      await new Promise(resolve => setTimeout(resolve, 20));
    }
    flushing = undefined;
  }
  return {
    onText(value) {
      if (signal.aborted || !value || value === text) return;
      if (!animate) return render(value);
      text = value;
      flushing ??= flush();
    },
    finish: () => flushing,
  };
}

export function messageMarkup(reply, assistantAuthor, active, table = active ? reply.table : null, index = -1, kind = "sales") {
  const { role, message, sources, retryable } = reply;
  const isUser = role === "user";
  const teaching = kind === "teaching";
  return `<li class="message ${isUser ? "message-user" : ""}" data-chat-index="${index}">
    <span class="message-author">${isUser ? "你" : assistantAuthor}</span>
    <div class="message-body">
      <p class="preserve-lines">${escape(message)}</p>
      ${teaching && sources?.length ? `<div class="sources"><strong>课件出处</strong>
        <ul>${sources.map((source) => `<li>${escape(source.headingPath || source.chapterTitle || source.chapterId)}</li>`).join("")}</ul>
      </div>` : ""}
      ${teaching ? "" : salesOptions(reply, table && reply.table === table) + salesActions(reply, active, table)}
    </div>
    ${active && retryable ? '<button class="message-retry" type="button" data-action="retry-message">重新发送</button>' : ""}
  </li>`;
}

export function createChatView(kind, api, userId, { showCourse = openCourseDialog, showLead = openLeadDialog } = {}) {
  const teaching = kind === "teaching";
  const content = chatContent[kind];
  const unavailable = {
    role: "assistant",
    message: teaching ? maintenanceReply : "抱歉，小聪正在维修中。您的问题还在，稍后点「重新发送」就好。",
    retryable: true,
  };
  const assistantAuthor = xiaocongAvatar + content.title;
  let root;
  let conversationId = newId();
  let messages = [];
  let draft = "";
  let error = "";
  let awaitingReply = false;
  let pendingTurn;
  let activeRequest;
  let previewText = "";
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
    if (!warmup) return root.isConnected;
    if (await warmup) {
      const deadline = Date.now() + 600_000;
      while (root.isConnected && Date.now() < deadline && await isWarmingUp()) {
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
    }
    if (!root.isConnected) return false;
    warmup = false;
    root.querySelector(".chat-thinking").innerHTML = loadingIndicator("thinking");
    return true;
  }

  // 空分类没有新表，继续使用后端指定的原表快照，编号与按钮保持一致。
  function activeTable() {
    const last = messages.at(-1);
    if (last?.table) return last.table;
    if (last?.continueTableId) return messages.find(item => item.table?.tableId === last.continueTableId)?.table;
  }

  function previewMarkup(text) {
    return `<ol class="message-list">${messageMarkup({ role: "assistant", message: text }, assistantAuthor, false, null, -1, kind)}</ol>`;
  }

  function nearBottom(log) {
    return log.scrollHeight - log.scrollTop - log.clientHeight < 48;
  }

  function previewReply(text) {
    previewText = text;
    if (!root.isConnected) return;
    const log = root.querySelector(".chat-log");
    const follow = nearBottom(log);
    const body = root.querySelector(".chat-thinking .preserve-lines");
    if (body) body.textContent = text;
    else root.querySelector(".chat-thinking").innerHTML = previewMarkup(text);
    if (follow) log.scrollTop = log.scrollHeight;
  }

  function showConversation(scrollBottom = false) {
    if (!root?.isConnected) return;
    const log = root.querySelector(".chat-log");
    const busy = awaitingReply || loadingMessages || confirming;
    if (!teaching) root.setAttribute("aria-busy", String(awaitingReply));
    const table = busy ? null : activeTable();

    root.querySelector(".message-region").innerHTML = `
      ${moreMessages ? '<button type="button" data-action="earlier" class="button secondary">加载更早消息</button>' : ""}
      ${messages.length ? `<ol class="message-list">${messages.map((message, index) =>
        messageMarkup(message, assistantAuthor, !busy && index === messages.length - 1, table, index, kind)).join("")}</ol>` : ""}
      ${!messages.length && !loadingMessages
        ? `<div class="chat-welcome">
          ${teaching ? '<img src="./assets/teaching.svg" width="94" height="80" alt=""><h2>今天想弄懂什么？</h2>'
            : `<ol class="message-list">${messageMarkup({ role: "assistant", message: content.greeting }, assistantAuthor)}</ol>`}
          <div class="prompts">${content.prompts.map((prompt) => `<button class="button secondary" type="button" data-prompt="${escape(prompt)}">${escape(prompt)}${teaching ? icon("arrow") : ""}</button>`).join("")}</div>
        </div>` : ""}
      ${loadingMessages ? loadingIndicator("inline") : ""}
      ${awaitingReply ? `<div class="chat-thinking">${previewText ? previewMarkup(previewText) : loadingIndicator(warmup ? "inline" : "thinking")}</div>` : ""}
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
      ${historyStatus === "loading" ? loadingIndicator("inline") : ""}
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

  function newConversation(focus = true) {
    root?.querySelector(".sales-lead-dialog[open], .sales-course-dialog[open]")?.close();
    activeRequest?.abort();
    activeRequest = undefined;
    previewText = "";
    awaitingReply = false;
    conversationId = newId();
    messages = [];
    pendingTurn = undefined;
    draft = "";
    error = "";
    messagePage = 1;
    moreMessages = false;
    showConversation();
    showHistory();
    if (focus) root?.querySelector("textarea").focus();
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

  async function send({ optionIndex, resend = false, actionText, leadForm } = {}) {
    if (awaitingReply || loadingMessages || confirming) return;
    if (resend) {
      if (!pendingTurn || !messages.at(-1)?.retryable) return;
      messages.pop(); // Replace just the temporary reply, keeping the original question.
    } else {
      const table = activeTable();
      const row = table?.rows?.[optionIndex];
      if (optionIndex !== undefined && !row) return;
      const question = row && table.kind === "course"
        ? `我对《${row.name}》感兴趣`
        : row?.name ?? actionText ?? draft.trim();
      if (!question) return;
      const selection = row ? { tableId: table.tableId, itemId: row.itemId } : undefined;
      // Reuse the idempotency key only when retrying the same text and option.
      if (!pendingTurn || leadForm || pendingTurn.leadForm || pendingTurn.message !== question
          || pendingTurn.selection?.tableId !== selection?.tableId
          || pendingTurn.selection?.itemId !== selection?.itemId) {
        pendingTurn = { message: question, selection, ...(leadForm && { leadForm }), clientMessageId: newId() };
      }
      const message = teaching ? question : salesMessage(question);
      messages.push({ role: "user", message });
      if (!row && !actionText) draft = "";
    }
    const id = conversationId;
    const request = new AbortController();
    activeRequest = request;
    const preview = progressiveReply(request.signal, previewReply);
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
      const hooks = { signal: request.signal, onText: preview.onText };
      const result = await (teaching
        ? api.ask(id, pendingTurn.message, hooks)
        : api.consult(id, userId, pendingTurn, hooks));
      await preview.finish();
      if (request.signal.aborted) return;
      if (!teaching && result.conversationId && result.conversationId !== id) throw new Error();
      if (pendingTurn.leadForm) {
        if (!result.leadCaptured) throw new Error();
        // 接口仍使用固定动作名，收到成功回执后再更新原气泡，重发也只回显一次。
        messages.at(-1).message = "我刚刚提交了联系方式！";
      }
      // 已提交的降级查询要用新 ID，断网或断流则保留原 ID 以便重放回执。
      pendingTurn = !teaching && result.retryable ? { ...pendingTurn, clientMessageId: newId() } : undefined;
      conversationId = result.conversationId ?? id;
      messages.push({ ...result, role: "assistant", message: result.answer });
    } catch (failure) {
      if (!request.signal.aborted) {
        request.abort(); // 停止显示尚未绘制的片段。
        messages.push(failure?.invalidLeadForm
          ? { role: "assistant", message: "这次没能提交成功。麻烦您核对一下姓名、联系电话和微信号，再试一次。", canLeaveContact: true }
          : unavailable);
      }
    } finally {
      if (activeRequest === request) {
        activeRequest = undefined;
        awaitingReply = false;
        const log = root.querySelector(".chat-log");
        const streamed = Boolean(previewText);
        const follow = streamed && nearBottom(log);
        const hasOptions = !teaching && (messages.at(-1)?.table || messages.at(-1)?.courses?.length);
        previewText = "";
        showConversation(!streamed || (follow && hasOptions));
        if (follow && !hasOptions) log.scrollTop = log.scrollHeight;
        if (teaching && root.isConnected) void loadHistory(1);
      }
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
    const endConversation = () => newConversation(false);
    const panel = `<section class="panel chat-panel ${teaching ? "" : "consult-chat"}" aria-label="${content.title}对话">
      <header class="panel-header ${teaching ? "" : "consult-drag-handle"}">
        ${teaching ? `<button class="button secondary history-toggle" type="button" data-action="toggle-history" aria-expanded="false" aria-controls="teaching-history">${icon("history")} 会话历史</button>` : `<h2 id="consultation-heading">
          ${xiaocongAvatar}${content.title}
        </h2>`}
        <div class="chat-header-actions">
          <button class="button secondary" type="button" data-action="new">${icon("plus")} 新建会话</button>
          ${teaching ? "" : `
            <button class="button secondary" type="button" data-resize-consultation aria-label="展开窗口" title="展开窗口" aria-pressed="false">${icon("expand")}</button>
            <button class="button secondary" type="button" data-minimize-consultation aria-label="收起窗口" title="收起并保留当前会话">${icon("minimize")}</button>
            <button class="button secondary" type="button" data-action="end-consultation" data-close-consultation aria-label="关闭${content.title}并结束本次会话" title="关闭并结束本次会话">${icon("close")}</button>`}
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
      root.addEventListener("error", ({ target }) => {
        if (target.matches?.(".sales-cover-photo")) target.remove();
      }, true);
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
        case "end-consultation": endConversation(); break;
        case "show-choices": {
          const first = root.querySelector('[data-action="select-option"]:enabled');
          first?.focus({ preventScroll: true });
          first?.closest("table").scrollIntoView({ block: "start" });
          break;
        }
        case "open-lead": {
          if (teaching || awaitingReply || !messages.at(-1)?.canLeaveContact) break;
          const id = conversationId;
          showLead(root, fields => {
            if (conversationId === id) void send({ actionText: "提交联系方式", leadForm: fields });
          }, pendingTurn?.leadForm);
          break;
        }
        case "course-detail": {
          if (teaching) break;
          const index = Number(button.dataset.index);
          const owner = button.closest?.("[data-chat-index]");
          const reply = owner ? messages[Number(owner.dataset.chatIndex)] : messages.at(-1);
          const table = reply?.table;
          const row = table?.rows[index];
          const course = row ? reply.courses?.find(item => item.courseId === row.itemId) : reply?.courses?.[index];
          if (!course) break;
          // 详情只读取该条消息的完整资料。旧表可以回顾，不允许向新表发送旧编号。
          const id = conversationId;
          const choose = row && table === activeTable() && !awaitingReply
            ? () => {
              if (id === conversationId && table === activeTable()) void send({ optionIndex: index });
            }
            : undefined;
          showCourse(root, course, choose);
          break;
        }
        case "request-human": void send({ actionText: "我要联系顾问" }); break;
        case "retry-message": void send({ resend: true }); break;
        case "select-option": void send({ optionIndex: Number(button.dataset.index) }); break;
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
    return { endConversation };
  };
}
