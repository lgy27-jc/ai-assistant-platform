import { courses } from "./config.js";
import { courseCatalog } from "./course-catalog.js";
import { empty, escape, icon, notice, retry, workspace } from "./ui.js";

function courseTitle({ courseId, title }) {
  return title?.trim() || (Object.hasOwn(courses, courseId) ? courses[courseId] : `课程 ${courseId}`);
}

function duration(seconds) {
  if (!(seconds > 0)) return "";
  const minutes = Math.ceil(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return [hours && `${hours} 小时`, minutes % 60 && `${minutes % 60} 分钟`].filter(Boolean).join(" ");
}

function coverUrl(cover, baseUrl) {
  if (!cover) return "";
  try {
    const url = new URL(cover, `${baseUrl}/`);
    if (["http:", "https:"].includes(url.protocol)) return url.href;
  } catch {
    // An unusable remote cover falls back to the local artwork.
  }
  return "";
}

function courseCard(course, index, baseUrl) {
  const art = courseCatalog.find(({ id }) => id === course.courseId);
  const cover = coverUrl(course.cover, baseUrl);
  const loading = index < 4 ? "eager" : "lazy";
  const details = [
    course.chapterCount > 0 && `${course.chapterCount} 章`,
    course.videoCount > 0 && `${course.videoCount} 节课`,
    duration(course.durationSeconds),
  ].filter(Boolean);
  return `<li>
    <button type="button" class="owned-card" data-index="${index}" aria-haspopup="dialog">
      <span class="owned-art ${art?.id ?? ""}" aria-hidden="true">
        ${art ? `<img class="owned-illustration" src="./assets/${art.image}" alt="" loading="${loading}">` : icon("library")}
        ${cover ? `<img class="owned-cover" src="${escape(cover)}" alt="" loading="${loading}" referrerpolicy="no-referrer">` : ""}
      </span>
      <span class="owned-copy">
        <strong>${escape(courseTitle(course))}</strong>
        ${details.length ? `<span class="owned-meta">${details.map((text) => `<span>${escape(text)}</span>`).join(" · ")}</span>` : ""}
        <span class="owned-open">查看目录 ${icon("arrow")}</span>
      </span>
    </button>
  </li>`;
}

function lessonList(videos) {
  if (!videos.length) return empty("这门课暂时没有可展示的课时。");
  const groups = new Map();
  for (const video of videos) {
    const key = video.chapterId || video.chapterTitle || "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(video);
  }
  return Array.from(groups, ([key, lessons], index) => {
    const heading = lessons[0].chapterTitle || (key ? `第 ${index + 1} 章` : "课程内容");
    return `<h3>${escape(heading)}</h3>
      <ul class="chapter-videos">
        ${lessons.map((lesson) => `<li>
          ${icon("play")}
          <span class="lesson-name"><strong>${escape(lesson.title || lesson.videoId)}</strong>
            ${lesson.summary ? `<small>${escape(lesson.summary)}</small>` : ""}
          </span>
          <span class="video-length">${duration(lesson.durationSeconds)}</span>
        </li>`).join("")}
      </ul>`;
  }).join("");
}

export function mountMyCourses(container, api, baseUrl) {
  container.innerHTML = workspace("我的课程", "查看已购买的课程和课时目录。", `
    <div class="owned-toolbar">
      <h2>已购课程 <span class="owned-count"></span></h2>
      <a href="#courses">浏览课程 ${icon("arrow")}</a>
    </div>
    <div class="owned-list"></div>
    <dialog class="owned-dialog" aria-labelledby="owned-title">
      <header>
        <h2 id="owned-title"></h2>
        <form method="dialog"><button class="button secondary" aria-label="关闭课程目录">${icon("close")}</button></form>
      </header>
      <div class="owned-lessons"></div>
    </dialog>`);
  const list = container.querySelector(".owned-list");
  const count = container.querySelector(".owned-count");
  const dialog = container.querySelector(".owned-dialog");
  const lessons = dialog.querySelector(".owned-lessons");
  let purchased = [];
  let current;
  let request = 0;

  async function load() {
    list.innerHTML = notice("正在加载已购课程…");
    try {
      const result = await api.purchasedCourses();
      if (!list.isConnected) return;
      if (!Array.isArray(result?.courses)) throw new Error("未收到已购课程列表，请检查接口设置。");
      purchased = result.courses;
      count.textContent = `${purchased.length} 门`;
      list.innerHTML = purchased.length
        ? `<ul class="owned-grid">${purchased.map((course, index) => courseCard(course, index, baseUrl)).join("")}</ul>`
        : `<div class="owned-empty">${icon("library")}<p>还没有购买课程</p>
            <a class="button primary" href="#courses">去选课 ${icon("arrow")}</a></div>`;
    } catch (error) {
      if (list.isConnected) list.innerHTML = notice(error.message, "error") + retry("reload-courses");
    }
  }

  async function openDirectory(course) {
    current = course;
    const id = ++request;
    dialog.querySelector("h2").textContent = courseTitle(course);
    lessons.innerHTML = notice("正在加载课时…");
    if (!dialog.open) dialog.showModal();
    lessons.scrollTop = 0;
    try {
      const result = await api.availableVideos(course.courseId, "course");
      if (id !== request || !dialog.open) return;
      const description = course.description ? `<p class="subtle">${escape(course.description)}</p>` : "";
      lessons.innerHTML = description + lessonList(result.videos ?? []);
    } catch (error) {
      if (id === request && dialog.open) lessons.innerHTML = notice(error.message, "error") + retry("reload-lessons");
    }
  }

  list.addEventListener("error", ({ target }) => {
    if (target.matches(".owned-cover")) target.remove();
  }, true);
  list.addEventListener("click", ({ target }) => {
    const card = target.closest(".owned-card");
    if (card) void openDirectory(purchased[card.dataset.index]);
    if (target.closest('[data-action="reload-courses"]')) void load();
  });
  lessons.addEventListener("click", ({ target }) => {
    if (target.closest('[data-action="reload-lessons"]')) void openDirectory(current);
  });
  void load();
}
