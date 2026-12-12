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
  region.addEventListener("pointerleave", reset);
  region.addEventListener("pointercancel", reset);
}

export function mountCourseShowcase(root, consultAbout) {
  const tablist = root.querySelector(".course-tabs");
  const stage = root.querySelector(".course-stage");
  let current = 0;
  let touchStart;

  tablist.innerHTML = courseCatalog.map(({ id, image }, index) => `
    <button class="course-tab" type="button" role="tab" id="tab-${id}"
      aria-selected="${index === 0}" aria-controls="panel-${id}" tabindex="${index === 0 ? 0 : -1}" data-index="${index}">
      <img src="./assets/${image}" alt="" width="52" height="37" loading="lazy">
      <span>${escape(courses[id])}</span>
    </button>`).join("");
  stage.innerHTML = courseCatalog.map(({ id, image, description, topics }, index) => `
    <article class="course-panel ${id}" id="panel-${id}" role="tabpanel" aria-labelledby="tab-${id}" tabindex="0" ${index ? "hidden" : ""}>
      <div class="course-copy">
        <h3>${escape(courses[id])}</h3>
        <p>${escape(description)}</p>
        <ul aria-label="学习内容">${topics.map((topic) => `<li>${escape(topic)}</li>`).join("")}</ul>
        <button class="button primary" type="button" data-consult-course>咨询这门课 ${icon("arrow")}</button>
      </div>
      <div class="course-art" aria-hidden="true">
        <img src="./assets/${image}" alt="" width="768" height="512" loading="lazy">
      </div>
    </article>`).join("");

  const tabs = [...tablist.querySelectorAll('[role="tab"]')];
  const panels = [...stage.querySelectorAll('[role="tabpanel"]')];
  const previous = root.querySelector("[data-course-prev]");
  const next = root.querySelector("[data-course-next]");
  previous.innerHTML = icon("arrow");
  next.innerHTML = icon("arrow");
  stage.querySelectorAll(".course-art").forEach(enableParallax);

  function select(index, focus = false) {
    const target = (index + tabs.length) % tabs.length;
    if (target !== current) {
      tabs[current].setAttribute("aria-selected", "false");
      tabs[current].tabIndex = -1;
      panels[current].hidden = true;
      current = target;
      tabs[current].setAttribute("aria-selected", "true");
      tabs[current].tabIndex = 0;
      panels[current].hidden = false;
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
  stage.addEventListener("click", ({ target }) => {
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
}
