import { salesCourses } from "./sales-courses.js";
import { courses } from "./config.js";
import { courseCover } from "./course-cover.js";
import { groupCourses } from "./course-catalog.js";
import { courseMotion } from "./landing-motion.js";
import { courseDuration, enableBackdropClose, escape, icon } from "./ui.js";

function metadata(course) {
  const lessons = course.lessonCount > 0 ? `${course.lessonCount} 节课` : "";
  const duration = courseDuration(course.minutes) || "时长暂未公布";
  return [lessons, duration].filter(Boolean).join(" · ");
}

function card(course) {
  // Let the card wrap between technical terms without changing the course name.
  const title = escape(course.title).replace(/国产大模型|算力架构设计/g, '<span class="title-term">$&</span>');
  return `<li>
    <a class="catalog-card" href="#courses/${encodeURIComponent(course.id)}" aria-haspopup="dialog">
      ${courseCover(course)}
      <strong>${title}</strong>
      <span class="catalog-meta">${metadata(course)} ${icon("arrow")}</span>
    </a>
  </li>`;
}

// Both sets of filters are also navigable without tabbing through every option.
function enableFilter(row, select) {
  row.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button) select(Number(button.dataset.index));
  });
  row.addEventListener("keydown", event => {
    const buttons = row.querySelectorAll("button");
    const index = Number(event.target.dataset.index);
    const target = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: buttons.length - 1 }[event.key];
    if (!Number.isInteger(target)) return;
    event.preventDefault();
    const next = (target + buttons.length) % buttons.length;
    buttons[next].focus({ preventScroll: true });
    select(next);
  });
}

export function mountCourseShowcase(root, { onDetailClose, reducedMotion }) {
  const layout = root.querySelector(".course-layout");
  const options = root.querySelector(".direction-options");
  const picker = root.querySelector(".course-picker");
  const marker = document.createElement("span");
  marker.className = "picker-marker";
  const grid = root.querySelector(".catalog-grid");
  const motion = courseMotion(layout, reducedMotion);
  const pager = root.querySelector(".course-pager");
  const previous = pager.querySelector("[data-prev]");
  const next = pager.querySelector("[data-next]");
  const dialog = root.querySelector(".course-detail");
  const compact = matchMedia("(max-width: 660px)");
  const pageSize = () => compact.matches ? 4 : 6;
  const directions = groupCourses(salesCourses).map(group => ({ ...group, job: null, first: 0 }));
  let current;
  let visibleCourses = [];

  enableBackdropClose(dialog);
  dialog.addEventListener("close", onDetailClose);

  options.innerHTML = directions.map(({ id, name, icon: directionIcon, unclassified }, index) => `
    <button type="button" data-index="${index}" class="${id}${unclassified ? " unclassified" : ""}" aria-controls="catalog-grid">
      ${directionIcon ? `<img src="./assets/directions/${directionIcon}" alt="">` : icon("library")}
      ${escape(name)}
    </button>`).join("");

  const filtered = () => current.job ? current.items.filter(course => course.job === current.job) : current.items;

  function renderPage() {
    const items = filtered();
    const size = pageSize();
    const page = Math.floor(current.first / size);
    const pages = Math.ceil(items.length / size);
    const start = page * size;
    visibleCourses = items.slice(start, start + size);
    grid.innerHTML = visibleCourses.map(card).join("");
    root.querySelector(".course-list-heading small").textContent = `共 ${items.length} 门`;
    pager.hidden = pages <= 1;
    previous.disabled = page === 0;
    next.disabled = page + 1 === pages;
    pager.querySelector(".course-position").textContent = `${page + 1} / ${pages}`;
    for (const button of picker.children) {
      const selected = button.dataset.job === (current.job ?? "");
      button.setAttribute("aria-pressed", selected);
      if (selected) button.append(marker);
    }
  }

  function selectDirection(direction) {
    current = direction;
    layout.className = `course-layout ${current.id}`;
    for (const button of options.children) {
      button.setAttribute("aria-pressed", directions[button.dataset.index] === current);
    }
    root.querySelector(".direction-copy").innerHTML = `
      <h3>${escape(current.name)}</h3>
      <p lang="en">${escape(current.english)}</p>
      <p class="direction-intro">${escape(current.intro)}</p>`;
    picker.hidden = !current.jobs.length;
    picker.innerHTML = ["", ...current.jobs].map((job, index) => `
      <button type="button" data-index="${index}" data-job="${escape(job)}" aria-controls="catalog-grid">${escape(job || "全部")}</button>`).join("");
    renderPage();
  }

  if (directions.length) selectDirection(directions[0]);
  else layout.textContent = "暂无可展示的课程。";

  enableFilter(options, index => {
    if (directions[index] === current) return;
    motion.change(() => selectDirection(directions[index]), index - directions.indexOf(current), true);
  });
  enableFilter(picker, index => {
    const job = current.jobs[index - 1] ?? null;
    if (job === current.job) return;
    const previousIndex = current.jobs.indexOf(current.job) + 1;
    motion.change(() => {
      current.job = job;
      current.first = 0;
      renderPage();
    }, index - previousIndex);
  });
  function turnPage(step) {
    motion.change(() => {
      const size = pageSize();
      current.first = (Math.floor(current.first / size) + step) * size;
      renderPage();
    }, step);
  }
  previous.addEventListener("click", () => turnPage(-1));
  next.addEventListener("click", () => turnPage(1));
  compact.addEventListener("change", () => { if (current) renderPage(); });

  return {
    enter: motion.enter,
    showCourse(course) {
      if (!course) {
        if (dialog.open) dialog.close();
        return;
      }
      // A shared link can arrive before the user has chosen a direction or a page.
      if (!visibleCourses.includes(course)) {
        const group = directions.find(entry => entry.items.includes(course));
        if (group) {
          group.job = null;
          group.first = group.items.indexOf(course);
          selectDirection(group);
        }
      }
      const path = [course.direction, course.job].filter(Boolean).join(" / ");
      dialog.querySelector(".detail-body").innerHTML = `
        <div class="detail-summary">
          ${courseCover(course)}
          <div>
            <small>${escape(path || course.english || "其他课程")}</small>
            <h3>${escape(course.title || courses[course.id])}</h3>
            <span>${metadata(course)}</span>
          </div>
        </div>
        <h3>课程介绍</h3>
        <p>${escape(course.description || "课程介绍待更新。")}</p>
        ${course.topics ? `<ul>${course.topics.map(topic => `<li>${escape(topic)}</li>`).join("")}</ul>` : ""}`;
      if (!dialog.open) dialog.showModal();
      dialog.scrollTop = 0;
    },
  };
}
