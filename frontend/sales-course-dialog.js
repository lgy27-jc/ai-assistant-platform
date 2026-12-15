import { courseCover } from "./course-cover.js";
import { courseDuration, enableBackdropClose, escape, icon } from "./ui.js";

function introPreview(text) {
  const limit = 36;
  const chars = Array.from(text.trim().replace(/\s+/gu, " "));
  return escape(chars.slice(0, limit).join("")) + (chars.length > limit ? "······" : "");
}

function cover(course) {
  // 目录封面优先。图片不可用时聊天窗口移除照片，显示同一课程 ID 的本地配图。
  const local = courseCover({ id: course.courseId, title: "课程" });
  let photo = "";
  if (course.coverUrl) {
    try {
      const url = new URL(course.coverUrl);
      if (["https:", "http:"].includes(url.protocol) && !url.username && !url.password) {
        photo = `<img class="sales-cover-photo" src="${escape(url.href)}" alt="" loading="lazy" referrerpolicy="no-referrer">`;
      }
    } catch {
      // 非法地址同样使用本地配图。
    }
  }
  return `<span class="sales-cover" aria-hidden="true">${local}${photo}</span>`;
}

const duration = course => courseDuration(course.durationMinutes) || "待确认";
const description = course => course.description?.trim() || "暂无课程简介";
export const selectCourseLabel = `选择这门课${icon("send")}`;

export function coursePreview(course, index, number) {
  return `<button type="button" class="sales-course-preview" aria-haspopup="dialog"
      data-action="course-detail" data-index="${index}">
    ${cover(course)}
    <strong>${number == null ? "" : escape(number) + ". "}${escape(course.title)}</strong>
    <small>时长 · ${duration(course)}</small>
    <span class="sales-course-intro">${introPreview(description(course))}</span>
    <span class="sales-view-detail">查看详情${icon("next")}</span>
  </button>`;
}

export function openCourseDialog(root, course, onChoose) {
  const dialog = document.createElement("dialog");
  dialog.className = "sales-course-dialog";
  dialog.setAttribute("aria-labelledby", "sales-course-heading");
  dialog.setAttribute("closedby", "any");
  dialog.innerHTML = `
    <header class="panel-header">
      <h2 id="sales-course-heading" tabindex="-1" autofocus>课程详情</h2>
      <button type="button" class="button secondary" data-close-course aria-label="关闭课程详情">${icon("close")}</button>
    </header>
    <div class="detail-body">
      <div class="detail-summary">
        ${cover(course)}
        <div><h3>${escape(course.title)}</h3><small>课程时长 · ${duration(course)}</small></div>
      </div>
      <h3>课程简介</h3>
      <p class="preserve-lines">${escape(description(course))}</p>
    </div>
    ${onChoose ? `<footer><button type="button" class="button sales-select primary" data-choose-course>${selectCourseLabel}</button></footer>` : ""}`;
  enableBackdropClose(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.querySelector("[data-close-course]").addEventListener("click", () => dialog.close());
  if (onChoose) {
    dialog.querySelector("[data-choose-course]").addEventListener("click", () => {
      if (!dialog.open) return;
      dialog.close();
      onChoose();
    });
  }
  root.append(dialog);
  dialog.showModal();
  // 部分浏览器可能把焦点移到首个按钮，打开时统一从标题开始阅读。
  const heading = dialog.querySelector("#sales-course-heading");
  if (document.activeElement !== heading) heading.focus({ preventScroll: true });
}
