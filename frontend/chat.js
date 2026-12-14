import { newId, readLocal, writeLocal } from "./config.js";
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
    label: "你的学习目标",
    placeholder: "例如，我想从零开始做一个网站。",
    prompts: ["零基础应该学什么？", "我想学前端开发", "有哪些 Java基础 课程？"],
  },
};

function salesOptions(table, active) {
  if (!table?.rows?.length) return "";
  return `<ul class="course-suggestions sales-options">
    ${table.rows.map((row, index) => `<li>
      <button type="button" data-action="select-option" data-index="${index}" ${active ? "" : "disabled"}>
        <strong>${escape(row.number)}. ${escape(row.name)}</strong>
        ${row.description ? `<small>${escape(row.description)}</small>` : ""}
      </button>
    </li>`).join("")}
  </ul>`;
}

// 模型输出的答案带 Markdown（粗体、行内码、列表），只做转义会让 `**`、`- `、反引号原样
// 出现在学生眼前。这里只认四种最常见、且不改变排版的写法，不做完整 Markdown 解析：
// 先整体 `escape` 再做替换，所以模型输出里的 `<script>` 早已变成实体，不存在注入。
// 用户自己的提问不走这里（贴代码时被转成列表会更难读），仍按纯文本保留换行。
function inlineMarkup(text) {
  return text
    .split(/(`[^`]+`)/)
    .map((part, index) => {
      if (index % 2) return `<code>${part.slice(1, -1)}</code>`;
      return part.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    })
    .join("");
}

function messageMarkdown(message) {
  const lines = escape(message).split("\n");
  const blocks = [];
  let list = null;
  let code = null;
  const flushList = () => {
    if (!list) return;
    blocks.push(`<${list.tag}>${list.items.map((item) => `<li>${inlineMarkup(item)}</li>`).join("")}</${list.tag}>`);
    list = null;
  };
  for (const raw of lines) {
    const line = raw.trimEnd();
    if (line.trimStart().startsWith("```")) {
      flushList();
      if (code) {
        blocks.push(`<pre><code>${code.join("\n")}</code></pre>`);
        code = null;
      } else {
        code = [];
      }
      continue;
    }
    if (code) {
      code.push(line);
      continue;
    }
    const unordered = line.match(/^\s*[-*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (unordered || ordered) {
      const tag = unordered ? "ul" : "ol";
      if (list?.tag !== tag) {
        flushList();
        list = { tag, items: [] };
      }
      list.items.push((unordered || ordered)[1]);
      continue;
    }
    flushList();
    if (line.trim()) blocks.push(`<p>${inlineMarkup(line)}</p>`);
  }
  flushList();
  if (code) blocks.push(`<pre><code>${code.join("\n")}</code></pre>`);
  return blocks.join("");
}

// 会话标题只放得下一行，全文塞进 DOM 会让屏幕阅读器把整段答案读一遍。
function clip(text, max = 40) {
  const value = String(text ?? "").replace(/\s+/g, " ").trim();
  return value.length > max ? `${value.slice(0, max)}…` : value;
}

function messageMarkup({ role, message, sources, courses, table, faqSources, leadCaptured, handoffRecorded }, assistantName, active) {
  const isUser = role === "user";
  return `<li class="message ${isUser ? "message-user" : ""}">
    <span class="message-author">${isUser ? "你" : assistantName}</span>
    <div class="message-body">
      ${isUser
        ? `<p class="preserve-lines">${escape(message)}</p>`
        : `<div class="message-text">${messageMarkdown(message)}</div>`}
      ${sources?.length ? `<div class="sources"><strong>课件出处</strong>
        <ul>${sources.map((source) => `<li>${escape(source.headingPath || source.chapterTitle || source.chapterId)}</li>`).join("")}</ul>
      </div>` : ""}
      ${salesOptions(table, active)}
      ${courses?.length && table?.kind !== "course" ? `<ul class="course-suggestions">
        ${courses.map((course) => `<li><strong>${escape(course.title)}</strong>
          ${course.description ? `<p>${escape(course.description)}</p>` : ""}
          ${course.durationMinutes ? `<p>${escape(course.durationMinutes)} 分钟</p>` : ""}
        </li>`).join("")}
      </ul>` : ""}
      ${faqSources?.length ? `<p class="sources">参考资料 · ${escape(faqSources.join("、"))}</p>` : ""}
      ${leadCaptured ? '<p class="sources">联系方式已登记</p>' : ""}
      ${handoffRecorded ? '<p class="sources">已记录人工咨询需求</p>' : ""}
    </div>
  </li>`;
}

export function createChatView(kind, api, userId) {
  const teaching = kind === "teaching";
  const content = chatContent[kind];
  let root;
  // 刷新会把内存里的 id 清掉，学生只能从历史里翻回来。teaching 存一份到 localStorage，
  // 刷新后接着上一轮；sales 是访客咨询，本来就不该跨刷新保留。
  const conversationKey = teaching ? "teaching:conversation" : null;
  const storedConversation = conversationKey ? readLocal(conversationKey, null) : null;
  let conversationId = storedConversation || newId();
  const remember = () => {
    if (conversationKey) writeLocal(conversationKey, conversationId);
  };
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
  let historyError = "";
  let historyRequest = 0;
  let confirming = false;
  let warmReady = false;
  let warmSeconds = 0;

  function warmupHint() {
    if (!teaching || warmReady) return "";
    return `<p class="notice warmup-notice">课件模型正在加载（已 ${warmSeconds} 秒），加载完成后即可提问。</p>`;
  }

  async function watchWarmUp() {
    if (!teaching || warmReady) return;
    const began = Date.now();
    while (root?.isConnected && !warmReady) {
      try {
        const state = await api.warmup();
        if (state?.status === "done") {
          warmReady = true;
          showConversation();
          root?.querySelector("textarea")?.focus();
          return;
        }
        if (state?.status === "failed" || Date.now() - began > 600000) {
          warmReady = true; // 不让加载失败或超时把输入框永久锁死
          showConversation();
          return;
        }
      } catch {
        // 状态接口不可用时按可提问处理，交给第一问暴露真实错误。
        warmReady = true;
        showConversation();
        return;
      }
      warmSeconds = Math.round((Date.now() - began) / 1000);
      showConversation();
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  }

  function showConversation(scrollBottom = false) {
    if (!root?.isConnected) return;
    const log = root.querySelector(".chat-log");
    const busy = awaitingReply || loadingMessages || confirming;

    root.querySelector(".message-region").innerHTML = `
      ${moreMessages ? '<button type="button" data-action="earlier" class="button secondary">加载更早消息</button>' : ""}
      ${messages.length ? `<ol class="message-list">${messages.map((message, index) => messageMarkup(message, teaching ? "码聪学" : content.title, !busy && index === messages.length - 1)).join("")}</ol>` : ""}
      ${!messages.length && !loadingMessages && !error
        ? `<div class="chat-welcome">
          ${teaching ? `<img src="./assets/teaching.svg" width="94" height="80" alt=""><h2>今天想弄懂什么？</h2>` : '<p class="consult-greeting">你好！告诉我你的编程基础和想学的方向。</p>'}
          <div class="prompts">${content.prompts.map((prompt) => `<button class="button secondary" type="button" data-prompt="${escape(prompt)}">${escape(prompt)}${teaching ? icon("arrow") : ""}</button>`).join("")}</div>
        </div>` : ""}
      ${loadingMessages ? notice("正在加载会话…") : ""}
      ${awaitingReply ? notice("正在准备回答…") : ""}
      ${warmupHint()}
    `;
    root.querySelector(".chat-error").innerHTML = error ? notice(error, "error") : "";
    const form = root.querySelector(".chat-form");
    const warming = teaching && !warmReady;
    form.querySelector("button").disabled = busy || warming;
    form.querySelector("textarea").readOnly = busy || warming;
    form.querySelector("textarea").value = draft;
    root.querySelector('[data-action="new"]').disabled = busy;
    if (scrollBottom) log.scrollTop = messages.length ? log.scrollHeight : 0;
  }

  function showHistory() {
    if (!teaching || !root?.isConnected) return;
    root.querySelector(".history-body").innerHTML = `
      <h2>${icon("history")}会话历史</h2>
      ${historyStatus === "loading" ? notice("正在加载会话…") : ""}
      ${historyStatus === "error" ? notice(historyError, "error") + retry("reload-history") : ""}
      ${historyStatus === "ready" ? `
        ${historyRows.length ? `<ul class="conversation-list">
          ${historyRows.map((item) => `<li>
            <button type="button" class="conversation-choice" data-action="conversation" data-id="${escape(item.conversationId)}" aria-pressed="${item.conversationId === conversationId}" title="${escape(item.lastMessage || "")}" ${awaitingReply || loadingMessages ? "disabled" : ""}>
              <strong>${escape(clip(item.lastMessage) || "未命名会话")}</strong>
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
    } catch (failure) {
      if (request !== historyRequest) return;
      historyStatus = "error";
      historyError = failure.message;
    }
    showHistory();
  }

  function newConversation() {
    conversationId = newId();
    remember();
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

  async function loadMessages(id, earlier = false, silent = false) {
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
        remember();
        messagePage = lastPage;
        messages = latest.items;
        draft = "";
      }
      moreMessages = messagePage > 1;
    } catch (failure) {
      // 恢复上次会话时失败（会话被删、换了学生、后端没起）不该甩一条错误给学生，
      // 留在空白的新会话即可，下一次发问会自然建出新会话。
      if (!silent) error = failure.message;
    } finally {
      loadingMessages = false;
      showConversation(!earlier);
      showHistory();
    }
  }

  async function send(optionIndex) {
    if (awaitingReply || loadingMessages || confirming) return;
    const table = messages.at(-1)?.table;
    const row = table?.rows?.[optionIndex];
    if (optionIndex !== undefined && !row) return;
    const question = row ? row.name : draft.trim();
    if (!question) return;
    const id = conversationId;
    if (!teaching) {
      const selection = row ? { tableId: table.tableId, itemId: row.itemId } : undefined;
      // Reuse the idempotency key only when retrying the same text and option.
      if (!pendingTurn || pendingTurn.message !== question
          || pendingTurn.selection?.tableId !== selection?.tableId
          || pendingTurn.selection?.itemId !== selection?.itemId) {
        pendingTurn = { message: question, selection, clientMessageId: newId() };
      }
    }
    const message = teaching ? question : question.replace(/(^|\D)(1[3-9]\d)\d{4}(\d{4})(?!\d)/g, "$1$2****$3");
    messages.push({ role: "user", message });
    if (!row) draft = "";
    error = "";
    awaitingReply = true;
    showConversation(true);
    showHistory();
    try {
      const result = await (teaching ? api.ask(id, question) : api.consult(id, userId, pendingTurn));
      pendingTurn = undefined;
      conversationId = result.conversationId ?? id;
      remember();
      messages.push({ ...result, role: "assistant", message: result.answer });
    } catch (failure) {
      messages.pop();
      if (!row) draft = question;
      error = failure.message;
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
        ${teaching ? `<button class="button secondary history-toggle" type="button" data-action="toggle-history" aria-expanded="false" aria-controls="teaching-history">${icon("history")} 会话历史</button>` : `<h2 id="consultation-heading">${content.title}</h2>`}
        <div class="chat-header-actions">
          <button class="button secondary" type="button" data-action="new">${icon("plus")} 新建会话</button>
          ${teaching ? "" : `<button class="button secondary close-consultation" type="button" data-close-consultation aria-label="关闭${content.title}">${icon("close")}</button>`}
        </div>
      </header>
      <div class="chat-log" role="log" aria-label="对话消息"><div class="message-region"></div></div>
      <div class="chat-error"></div>
      <form class="chat-form" novalidate>
        <label class="sr-only" for="${kind}-input">${content.label}</label>
        <textarea id="${kind}-input" maxlength="2000" rows="2" aria-required="true" placeholder="${content.placeholder}"></textarea>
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
      if (storedConversation) void loadMessages(storedConversation, false, true);
      void loadHistory();
      void watchWarmUp();
    }
  };
}
