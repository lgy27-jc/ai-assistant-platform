import { readLocal, writeLocal } from "./config.js";

const edge = 10;
const positionKey = "consultation-position";

function viewport() {
  const visual = window.visualViewport;
  return {
    left: visual?.offsetLeft ?? 0,
    top: visual?.offsetTop ?? 0,
    width: visual?.width ?? window.innerWidth,
    height: visual?.height ?? window.innerHeight,
  };
}

function clamp(value, minimum, maximum) {
  return Math.min(Math.max(value, minimum), Math.max(minimum, maximum));
}

function position(element, left, top) {
  const view = viewport();
  const rect = element.getBoundingClientRect();
  const point = {
    left: clamp(left, view.left + edge, view.left + view.width - rect.width - edge),
    top: clamp(top, view.top + edge, view.top + view.height - rect.height - edge),
  };
  Object.assign(element.style, {
    left: `${point.left}px`, top: `${point.top}px`, bottom: "auto", right: "auto",
  });
  return point;
}

function enableDrag(element, canStart, onMove, onFinish) {
  let active;
  element.addEventListener("pointerdown", (event) => {
    if (active || !event.isPrimary || event.button !== 0 || !canStart(event.target)) return;
    const rect = element.getBoundingClientRect();
    active = { id: event.pointerId, offsetX: event.clientX - rect.left, offsetY: event.clientY - rect.top, left: rect.left, top: rect.top, moved: false };
  });
  window.addEventListener("pointermove", (event) => {
    if (event.pointerId !== active?.id) return;
    const left = event.clientX - active.offsetX;
    const top = event.clientY - active.offsetY;
    if (!active.moved) {
      if (Math.hypot(left - active.left, top - active.top) < 6) return;
      active.moved = true;
      element.setPointerCapture(active.id);
      element.classList.add("is-dragging");
    }
    onMove(position(element, left, top));
  });

  function finish(event) {
    if (event.pointerId !== active?.id) return;
    const { moved } = active;
    active = undefined;
    element.classList.remove("is-dragging");
    if (moved) onFinish?.(event.type === "pointerup");
  }

  // A press can end outside the element before the pointer passes the drag threshold.
  window.addEventListener("pointerup", finish);
  window.addEventListener("pointercancel", finish);
  element.addEventListener("lostpointercapture", finish);
}

export function setupConsultation() {
  const launcher = document.querySelector("#consult-launcher");
  const dialog = document.querySelector("#consultation");
  let launcherPosition = readLocal(positionKey, null);
  let windowPosition;
  let draggedClick = false;

  function placeDialog() {
    if (dialog.hidden) return;
    const view = viewport();
    dialog.style.setProperty("--available-height", `${view.height}px`);
    dialog.style.setProperty("--available-width", `${view.width}px`);
    if (windowPosition) {
      position(dialog, windowPosition.left, windowPosition.top);
      return;
    }
    const anchor = launcher.getBoundingClientRect();
    const box = dialog.getBoundingClientRect();
    const above = anchor.top - box.height - edge;
    const below = anchor.bottom + edge;
    const top = above >= view.top + edge || below + box.height > view.top + view.height - edge
      ? above : below;
    position(dialog, anchor.right - box.width, top);
  }

  function reposition() {
    if (launcherPosition) position(launcher, launcherPosition.left, launcherPosition.top);
    placeDialog();
  }

  function open() {
    if (!dialog.hidden) return;
    dialog.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    const sprite = launcher.querySelector("img");
    sprite.classList.remove("greeting");
    // Restart the greeting when the window opens again.
    void sprite.offsetWidth;
    sprite.classList.add("greeting");
    placeDialog();
    dialog.querySelector("[data-close-consultation]").focus({ preventScroll: true });
  }

  function close() {
    dialog.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus({ preventScroll: true });
  }

  enableDrag(launcher, () => true, (point) => {
    launcherPosition = point;
    windowPosition = undefined;
    placeDialog();
  }, (released) => {
    draggedClick = released;
    writeLocal(positionKey, launcherPosition);
  });
  launcher.addEventListener("pointerdown", () => { draggedClick = false; });
  launcher.addEventListener("keydown", (event) => {
    const step = 24;
    const direction = {
      ArrowUp: [0, -step], ArrowDown: [0, step], ArrowLeft: [-step, 0], ArrowRight: [step, 0],
    }[event.key];
    if (!direction) return;
    event.preventDefault();
    const rect = launcher.getBoundingClientRect();
    launcherPosition = position(launcher, rect.left + direction[0], rect.top + direction[1]);
    windowPosition = undefined;
    placeDialog();
    writeLocal(positionKey, launcherPosition);
  });
  launcher.addEventListener("click", (event) => {
    if (event.detail && draggedClick) {
      draggedClick = false;
      return;
    }
    if (dialog.hidden) open();
    else close();
  });

  enableDrag(dialog, (target) => Boolean(target.closest(".consult-drag-handle") && !target.closest("button")), (point) => {
    windowPosition = point;
  });
  dialog.addEventListener("click", ({ target }) => {
    if (target.closest("[data-close-consultation]")) close();
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !dialog.hidden && !event.defaultPrevented && !document.querySelector("dialog[open]")) {
      event.preventDefault();
      close();
    }
  });
  window.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("scroll", reposition);
  reposition();

  return {
    open,
    mount: (mountChat) => {
      mountChat(dialog);
      placeDialog();
    },
  };
}
