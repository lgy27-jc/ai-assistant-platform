import { coursePreview, selectCourseLabel } from "./sales-course-dialog.js";
import { escape, icon } from "./ui.js";

const visibleOptions = 5;

export function salesMessage(text) {
  // 仅对聊天气泡脱敏，发送和断线重试均使用用户原文。长课程 ID 不应当作手机号。
  const normalized = text.normalize("NFKC");
  const masked = normalized
    .replace(/(?:微信(?:号)?|wechat|weixin|wx)\s*(?:是|为|:)?\s*[A-Za-z][\w-]{5,19}(?![\w-])/gi, "微信[已隐藏]")
    .replace(/(^|[^\w])(?:\+?86[ -]?)?(1[3-9]\d)[ -]?\d{4}[ -]?(\d{4})(?!\d)/g, "$1$2****$3");
  return normalized === masked ? text : masked;
}

export function salesOptions({ table, courses }, active) {
  const selectable = table?.rows?.length > 0;
  if (!selectable && courses?.length === 1) {
    return courses[0].courseId ? `<div class="sales-course">${coursePreview(courses[0], 0)}</div>` : "";
  }
  if (!selectable && !courses?.length) return "";
  const isCourse = table?.kind === "course" || !selectable;
  const heading = isCourse ? "课程与简介" : table.kind === "direction" ? "课程方向" : "课程分类";
  const byId = new Map((courses ?? []).filter(item => item.courseId).map(item => [item.courseId, item]));
  const withPreviews = isCourse && byId.size > 0;
  const rows = selectable ? table.rows : courses.map((course, index) => ({
    number: index + 1, name: course.title, itemId: course.courseId,
  }));
  // 根据原始 ID 关联详情。同名课程、课程详情顺序改变和“展开剩余”都不改变选择对象。
  const items = rows.map((row, index) => {
    const title = `<strong>${escape(row.number)}. ${escape(row.name)}</strong>`;
    if (withPreviews) {
      const course = byId.get(row.itemId);
      // 缺少 ID 的旧消息仍可按原行选择，不按标题或行号猜测详情。
      const preview = course ? coursePreview(course, index, row.number) : title;
      return `<tr><td>${preview}</td>
        ${selectable ? `<td class="sales-choice">
          <button type="button" class="button primary sales-select" data-action="select-option" data-index="${index}"
            ${active ? "" : "disabled"}>${selectCourseLabel}</button>
        </td>` : ""}
      </tr>`;
    }
    if (!selectable) return `<tr><td>${title}</td></tr>`;
    return `<tr><td>
      <button type="button" class="sales-browse" data-action="select-option" data-index="${index}" ${active ? "" : "disabled"}>
        <span class="sales-number">${escape(row.number)}</span>
        <span><strong>${escape(row.name)}</strong>
          ${!isCourse && row.description ? `<small class="sales-intro">${escape(row.description)}</small>` : ""}
        </span>
        ${icon("next")}
      </button>
    </td></tr>`;
  });
  function list(entries) {
    return `<table class="sales-options${isCourse ? "" : " sales-categories"}">
      <thead><tr>
        <th scope="col">${heading}</th>
        ${withPreviews && selectable ? '<th scope="col" class="sales-choice">意向课程</th>' : ""}
      </tr></thead>
      <tbody>${entries.join("")}</tbody>
    </table>`;
  }
  const first = list(items.slice(0, visibleOptions));
  if (items.length <= visibleOptions) return first;
  return `${first}
    <details class="more-options">
      <summary><span>展开剩余 ${items.length - visibleOptions} 项</span><span>收起</span>${icon("next")}</summary>
      ${list(items.slice(visibleOptions))}
    </details>`;
}

function canReturnToChoices(reply, table) {
  // 接口保留原表供后续按序号选择，转人工或登记成功的回执不再提示返回。
  if (reply.handoffRecorded || reply.leadCaptured || reply.table) return false;
  if (!reply.continueTableId || table?.tableId !== reply.continueTableId) return false;
  return new Set(table.rows?.map(row => row.itemId).filter(Boolean)).size > 1;
}

export function salesActions(reply, active, table) {
  const { handoffAvailable, handoffRecorded, canLeaveContact, leadCaptured } = reply;
  const actions = [];
  if (active) {
    if (canReturnToChoices(reply, table)) {
      actions.push(`<button type="button" class="button secondary" data-action="show-choices">${icon("back")}返回选项</button>`);
    }
    if (handoffAvailable && !handoffRecorded) {
      actions.push(`<button type="button" class="button secondary" data-action="request-human">${icon("headset")}联系顾问</button>`);
    }
    if (canLeaveContact && !leadCaptured && !handoffRecorded) {
      actions.push(`<button type="button" class="button primary" data-action="open-lead" aria-haspopup="dialog">${icon("edit")}填写联系方式</button>`);
    }
  }
  return `${leadCaptured ? '<p class="sources">联系方式已登记</p>' : ""}
    ${actions.length ? `<div class="button-row sales-actions">${actions.join("")}</div>` : ""}`;
}
