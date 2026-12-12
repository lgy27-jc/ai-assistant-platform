import { salesCourses } from "./sales-courses.js";
import { courses } from "./config.js";
import { courseCatalog } from "./course-catalog.js";
import { escape, icon } from "./ui.js";

export function enableParallax(region) {
  const pointerMotion = window.matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
  let frame;

  function reset() {
    cancelAnimationFrame(frame);
    region.style.removeProperty("--shift-x");
    region.style.removeProperty("--shift-y");
  }

  region.addEventListener("pointermove", ({ clientX, clientY, pointerType }) => {
    if (!pointerMotion.matches || pointerType !== "mouse") return;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      if (!region.isConnected) return;
      const box = region.getBoundingClientRect();
      region.style.setProperty("--shift-x", `${((clientX - box.left) / box.width - 0.5) * -18}px`);
      region.style.setProperty("--shift-y", `${((clientY - box.top) / box.height - 0.5) * -14}px`);
    });
  });
  pointerMotion.addEventListener("change", reset);
  region.addEventListener("pointerleave", reset);
  region.addEventListener("pointercancel", reset);
}

// The public catalog and the student practice fixtures have different course IDs.
const artwork = new Map([
  ["人工智能", { id: "c_python", english: "Artificial Intelligence" }],
  ["前端开发", { id: "c_frontend", english: "Frontend Development" }],
  ["后端开发", { id: "c_java", english: "Backend Development" }],
  ["数据库开发", { id: "c_db", english: "Database Development" }],
]);

function buildDirections() {
  const grouped = new Map([...artwork.keys()].map(name => [name, []]));
  for (const course of salesCourses) {
    if (!course.direction) continue;
    if (!grouped.has(course.direction)) grouped.set(course.direction, []);
    grouped.get(course.direction).push(course);
  }
  const directions = [];
  for (const [name, items] of grouped) {
    if (!items.length) continue;
    const theme = artwork.get(name);
    const art = courseCatalog.find(({ id }) => id === theme?.id);
    directions.push({
      name, items, selectedIndex: 0,
      art: art ? { ...theme, image: art.image } : { id: "general", image: "learning-hero.webp" },
    });
  }
  return directions;
}

export function mountCourseShowcase(root, { consultAbout, onOutlineClose }) {
  const tablist = root.querySelector(".course-tabs");
  const stage = root.querySelector(".course-stage");
  const details = root.querySelector(".course-details");
  const outline = root.querySelector(".course-outline");
  const outlineTitle = outline.querySelector("h2");
  const outlineDescription = outline.querySelector("p");
  const outlineTopics = outline.querySelector("ol");
  const directions = buildDirections();
  const track = root.querySelector(".course-track");
  const position = root.querySelector(".course-position");
  if (!directions.length) {
    root.querySelector(".course-picker").hidden = true;
    details.textContent = "暂无可展示的课程。";
  }
  let current = -1;
  let touchStart;

  tablist.innerHTML = directions.map(({ name, art }, index) => `
    <button class="course-tab ${art.id}" type="button" aria-controls="course-track course-details"
      data-index="${index}">${escape(name)}</button>`).join("");
  stage.innerHTML = directions.map(({ art }, index) => `
    <div class="course-art ${art.id}" ${index ? "hidden" : ""}>
      <img src="./assets/${art.image}" alt="" width="1440" height="960" loading="lazy" draggable="false">
    </div>`).join("");

  const tabs = [...tablist.children];
  const covers = [...stage.children];
  const previous = root.querySelector("[data-course-prev]");
  const next = root.querySelector("[data-course-next]");
  previous.innerHTML = icon("arrow");
  next.innerHTML = icon("arrow");
  enableParallax(stage);
  const observer = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.intersectionRatio > 0)) return;
    root.classList.add("in-view");
    for (const image of stage.querySelectorAll("img")) image.loading = "eager";
    observer.disconnect();
  }, { threshold: 0.025 });
  observer.observe(root);
  outline.addEventListener("close", onOutlineClose);

  const activeCourse = () => directions[current].items[directions[current].selectedIndex];

  function renderCourse() {
    const { art } = directions[current];
    const course = activeCourse();
    const prefix = course.title.match(/^第[一二三四五六七八九十百\d]+模块[:：]\s*/)?.[0] || "";
    const edition = course.title.match(/[（(][^（）()]+[）)]$/)?.[0] || "";
    const name = course.title.slice(prefix.length, course.title.length - edition.length);
    const size = Array.from(name).reduce((width, char) => width + (char.charCodeAt(0) < 128 ? 0.56 : 1), 0);
    const summary = course.description?.match(/^.{20,55}?[。！？]/u)?.[0] || course.description;
    const title = [
      prefix && `<span class="course-module">${escape(prefix)}</span>`,
      escape(name),
      edition && `<span class="course-edition">${escape(edition)}</span>`,
    ].join("");
    details.innerHTML = `
      <article class="course-copy ${art.id}">
        <h3 class="${size > 10 ? "long-title" : size > 7 ? "medium-title" : ""}">${title}</h3>
        <p class="course-english" lang="en">${escape(art.english || "Courses")}</p>
        <p class="course-description">${escape(summary || "课程介绍待更新。")}</p>
        <div class="course-links">
          <a class="button secondary" href="#courses/${encodeURIComponent(course.id)}">${icon("book")} 课程大纲</a>
          <button class="button secondary" type="button" data-consult-course>${icon("teaching")} 咨询这门课</button>
        </div>
      </article>`;
  }

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let titleMotion;

  function centerSelection(move = 0) {
    const button = track.children[directions[current].selectedIndex];
    const left = button.offsetLeft - (track.clientWidth - button.offsetWidth) / 2;
    const target = Math.max(0, Math.min(left, track.scrollWidth - track.clientWidth));
    const travel = target - track.scrollLeft;
    const animate = move !== 0 && !reducedMotion.matches;
    // Bring the new end of a long list in from the requested side on wraparound.
    const jump = Math.abs(travel) > track.clientWidth || travel * move < -1;
    const glide = animate && !jump;

    titleMotion?.cancel();
    track.classList.toggle("is-gliding", glide);
    track.style.setProperty("--marker-x", button.offsetLeft + "px");
    track.style.setProperty("--marker-width", button.offsetWidth + "px");
    track.scrollTo({ left: target, behavior: glide ? "smooth" : "instant" });
    if (!animate) return;

    // A short row may already fit, so let the new title roll into place as well.
    const entering = jump ? track : button.firstElementChild;
    const shift = Math.sign(move) * (jump ? 36 : 14);
    titleMotion = entering.animate(
      [{ opacity: 0.45, transform: `translateX(${shift}px)` }, { opacity: 1, transform: "none" }],
      { duration: 340, easing: "cubic-bezier(.2,.72,.2,1)" },
    );
  }

  function select(directionIndex, courseIndex = directions[directionIndex].selectedIndex, stepDirection) {
    const direction = directions[directionIndex];
    const move = directionIndex === current ? stepDirection ?? (courseIndex - direction.selectedIndex) : 0;
    if (directionIndex !== current) {
      root.dataset.direction = directionIndex < current ? "previous" : "next";
      if (current >= 0) covers[current].hidden = true;
      current = directionIndex;
      covers[current].hidden = false;
      tabs.forEach((button, index) => button.setAttribute("aria-pressed", String(index === current)));
      track.className = "course-track " + direction.art.id;
      track.innerHTML = direction.items.map(({ title }, index) =>
        `<button type="button" data-index="${index}" aria-controls="course-details"><span>${escape(title)}</span></button>`
      ).join("");
    } else if (courseIndex === direction.selectedIndex) {
      centerSelection();
      return;
    }
    direction.selectedIndex = courseIndex;
    previous.disabled = next.disabled = direction.items.length < 2;
    position.textContent = `${courseIndex + 1} / ${direction.items.length}`;
    for (const button of track.children) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.index) === courseIndex));
    }
    centerSelection(move);
    renderCourse();
  }

  if (directions.length) {
    select(0);
    new ResizeObserver(() => centerSelection()).observe(track);
  }

  function step(offset) {
    const direction = directions[current];
    if (!direction) return;
    const count = direction.items.length;
    select(current, (direction.selectedIndex + offset + count) % count, offset);
  }

  for (const row of [tablist, track]) {
    const choose = (index, offset) => row === track ? select(current, index, offset) : select(index);
    row.addEventListener("click", ({ target }) => {
      const button = target.closest("button");
      if (button) choose(Number(button.dataset.index));
    });
    row.addEventListener("keydown", (event) => {
      const count = row.children.length;
      const index = Number(event.target.dataset.index);
      const target = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: count - 1 }[event.key];
      if (!Number.isInteger(target)) return;
      event.preventDefault();
      const nextIndex = (target + count) % count;
      choose(nextIndex, target - index);
      row.children[nextIndex].focus({ preventScroll: true });
    });
  }
  previous.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  details.addEventListener("click", ({ target }) => {
    if (target.closest("[data-consult-course]")) consultAbout(`我想了解《${activeCourse().title}》。`);
  });
  stage.addEventListener("pointerdown", (event) => {
    if (event.pointerType === "touch" && event.isPrimary && event.target.closest(".course-art")) {
      touchStart = { id: event.pointerId, x: event.clientX, y: event.clientY };
    }
  });
  stage.addEventListener("pointerup", (event) => {
    if (touchStart?.id !== event.pointerId) return;
    const dx = event.clientX - touchStart.x;
    const dy = event.clientY - touchStart.y;
    touchStart = undefined;
    if (Math.abs(dx) >= 42 && Math.abs(dx) > Math.abs(dy) * 1.4) step(dx < 0 ? 1 : -1);
  });
  stage.addEventListener("pointercancel", () => { touchStart = undefined; });

  return {
    showOutline(courseId) {
      const course = salesCourses.find(({ id }) => id === courseId);
      // Keep existing links to demo outlines working for enrolled students.
      const demo = courseCatalog.find(({ id }) => id === courseId);
      if (!course && !demo) {
        if (outline.open) outline.close();
        return;
      }
      if (course?.direction) {
        const index = directions.findIndex(entry => entry.name === course.direction);
        select(index, directions[index].items.indexOf(course));
      }
      outlineTitle.textContent = course?.title ?? courses[courseId];
      outline.querySelector(".outline-meta").textContent = course
        ? [course.direction, course.job, course.minutes && `${course.minutes} 分钟`].filter(Boolean).join(" · ")
        : "课程大纲";
      outlineDescription.textContent = (course || demo).description || "课程介绍待更新。";
      outline.querySelector(".outline-empty").hidden = Boolean(demo);
      outlineTopics.hidden = !demo;
      outlineTopics.innerHTML = demo ? demo.topics.map((topic) => `<li>${escape(topic)}</li>`).join("") : "";
      if (!outline.open) outline.showModal();
    },
  };
}
