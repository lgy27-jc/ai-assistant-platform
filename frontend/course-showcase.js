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

export function mountCourseShowcase(root, { consultAbout, onOutlineClose }) {
  const tablist = root.querySelector(".course-tabs");
  const stage = root.querySelector(".course-stage");
  const details = root.querySelector(".course-details");
  const outline = root.querySelector(".course-outline");
  const outlineTitle = outline.querySelector("h2");
  const outlineDescription = outline.querySelector("p");
  const outlineTopics = outline.querySelector("ol");
  let current = 0;
  let touchStart;

  tablist.innerHTML = courseCatalog.map(({ id, portrait }, index) => `
    <button class="course-tab ${id}" type="button" role="tab" id="tab-${id}"
      aria-selected="${index === 0}" aria-controls="panel-${id}" tabindex="${index === 0 ? 0 : -1}" data-index="${index}">
      <span class="course-portrait"><img src="./assets/${portrait}" alt="" width="72" height="72" loading="lazy"></span>
      <span>${escape(courses[id])}</span>
    </button>`).join("");
  stage.innerHTML = courseCatalog.map(({ id, image }, index) => `
    <div class="course-art ${id}" ${index ? "hidden" : ""}>
      <img src="./assets/${image}" alt="" width="1440" height="960" loading="lazy" draggable="false">
    </div>`).join("");
  details.innerHTML = courseCatalog.map(({ id, english, description }, index) => `
    <article class="course-panel course-copy ${id}" id="panel-${id}" role="tabpanel" aria-labelledby="tab-${id}" tabindex="0" ${index ? "hidden" : ""}>
      <h3>${escape(courses[id])}</h3>
      <p class="course-english" lang="en">${escape(english)}</p>
      <p class="course-description">${escape(description)}</p>
      <div class="course-links">
        <a class="button secondary" href="#courses/${id}">${icon("book")} 课程大纲</a>
        <button class="button secondary" type="button" data-consult-course>${icon("teaching")} 咨询这门课</button>
      </div>
    </article>`).join("");

  const tabs = [...tablist.querySelectorAll('[role="tab"]')];
  const panels = [...details.querySelectorAll('[role="tabpanel"]')];
  const covers = [...stage.querySelectorAll(".course-art")];
  const previous = root.querySelector("[data-course-prev]");
  const next = root.querySelector("[data-course-next]");
  previous.innerHTML = icon("arrow");
  next.innerHTML = icon("arrow");
  enableParallax(stage);
  // The two sections share an edge on load, even before the first scroll.
  const observer = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.intersectionRatio > 0)) return;
    root.classList.add("in-view");
    for (const image of stage.querySelectorAll("img")) image.loading = "eager";
    observer.disconnect();
  }, { threshold: 0.025 });
  observer.observe(root);
  outline.addEventListener("close", onOutlineClose);

  function select(index, focus = false) {
    const target = (index + tabs.length) % tabs.length;
    if (target !== current) {
      root.dataset.direction = index < current ? "previous" : "next";
      tabs[current].setAttribute("aria-selected", "false");
      tabs[current].tabIndex = -1;
      panels[current].hidden = true;
      covers[current].hidden = true;
      current = target;
      tabs[current].setAttribute("aria-selected", "true");
      tabs[current].tabIndex = 0;
      panels[current].hidden = false;
      covers[current].hidden = false;
    }
    if (focus) tabs[current].focus();
  }

  tablist.addEventListener("click", ({ target }) => {
    const tab = target.closest('[role="tab"]');
    if (tab) select(Number(tab.dataset.index));
  });
  tablist.addEventListener("keydown", (event) => {
    const target = { ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (!Number.isInteger(target)) return;
    event.preventDefault();
    select(target, true);
  });
  previous.addEventListener("click", () => select(current - 1));
  next.addEventListener("click", () => select(current + 1));
  details.addEventListener("click", ({ target }) => {
    if (target.closest("[data-consult-course]")) consultAbout(courseCatalog[current].question);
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
    if (Math.abs(dx) >= 42 && Math.abs(dx) > Math.abs(dy) * 1.4) select(current + (dx < 0 ? 1 : -1));
  });
  stage.addEventListener("pointercancel", () => { touchStart = undefined; });

  return {
    showOutline(courseId) {
      const index = courseCatalog.findIndex(({ id }) => id === courseId);
      if (index < 0) {
        if (outline.open) outline.close();
        return;
      }
      select(index);
      const { description, topics } = courseCatalog[index];
      outlineTitle.textContent = `${courses[courseId]}课程大纲`;
      outlineDescription.textContent = description;
      outlineTopics.innerHTML = topics.map((topic) => `<li>${escape(topic)}</li>`).join("");
      if (!outline.open) outline.showModal();
    },
  };
}
