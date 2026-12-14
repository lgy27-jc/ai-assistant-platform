import { flightFrames } from "./consultation-flight.js";
import { icon } from "./ui.js";

const edge = 10;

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
  const header = document.querySelector(".site-header");
  const launcher = document.querySelector("#consult-launcher");
  const dialog = document.querySelector("#consultation");
  const welcome = document.querySelector("#consult-welcome");
  const sprite = launcher.querySelector(".consult-sprite");
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let launcherPosition;
  let homeIntroduced = false;
  let introActive = false;
  let welcomeTimer;
  let flight;
  let windowPosition;
  let draggedClick = false;
  let welcomeScrollY;

  // If the window can't fit beside the launcher, keep just the avatar in its header.
  function syncLauncherOverlap() {
    const anchor = launcher.getBoundingClientRect();
    const box = dialog.getBoundingClientRect();
    launcher.classList.toggle("is-covered", anchor.left < box.right && anchor.right > box.left
      && anchor.top < box.bottom && anchor.bottom > box.top);
  }

  function placeDialog() {
    if (dialog.hidden) return;
    const view = viewport();
    // Keep navigation reachable when the default window would cover it.
    const topLimit = Math.max(view.top, header.getBoundingClientRect().bottom);
    const bottomLimit = view.top + view.height;
    dialog.style.setProperty("--available-height", `${bottomLimit - topLimit}px`);
    dialog.style.setProperty("--available-width", `${view.width}px`);
    if (windowPosition) {
      position(dialog, windowPosition.left, windowPosition.top);
      syncLauncherOverlap();
      return;
    }
    const anchor = launcher.getBoundingClientRect();
    const box = dialog.getBoundingClientRect();
    const above = anchor.top - box.height - edge;
    const below = anchor.bottom + edge;
    const top = above >= topLimit + edge || below + box.height > bottomLimit - edge
      ? Math.max(above, topLimit + edge) : below;
    position(dialog, anchor.right - box.width, top);
    syncLauncherOverlap();
  }

  function placeWelcome() {
    if (welcome.hidden) return;
    const view = viewport();
    welcome.style.setProperty("--available-width", `${view.width}px`);
    const anchor = launcher.getBoundingClientRect();
    // Leave room for both the invitation and the robot on narrow screens.
    const picker = document.querySelector(".course-picker")?.getBoundingClientRect();
    const nearPicker = picker && picker.top < anchor.bottom && picker.bottom > anchor.top;
    const boundary = nearPicker ? picker.right : view.left;
    welcome.style.setProperty("--beside-width", `${anchor.left - boundary - edge - 12}px`);
    const box = welcome.getBoundingClientRect();
    const left = anchor.left - box.width - 12;
    const beside = left >= view.left + edge;
    welcome.dataset.side = beside ? "left" : "above";
    let top = beside ? anchor.top + (anchor.height - box.height) / 2 : anchor.top - box.height - 12;
    if (nearPicker && left < picker.right + edge) top = picker.top - box.height - edge;
    position(welcome, beside ? left : anchor.right - box.width, top);
  }

  function dismissWelcome(restoreFocus = false) {
    clearTimeout(welcomeTimer);
    welcome.hidden = true;
    if (restoreFocus) launcher.focus({ preventScroll: true });
  }

  function finishIntro(showWelcome) {
    if (!introActive) return;
    introActive = false;
    flight?.cancel();
    flight = undefined;
    launcher.classList.remove("is-flying");
    if (showWelcome && dialog.hidden) {
      welcomeScrollY = window.scrollY;
      welcome.hidden = false;
      placeWelcome();
      if (location.hash.startsWith("#courses")) {
        requestAnimationFrame(placeWelcome);
        welcomeTimer = setTimeout(() => {
          if (!welcome.matches(":focus-within, :hover")) dismissWelcome();
        }, 6000);
      }
    }
  }

  function introduce(page) {
    if (launcher.hidden || !dialog.hidden || homeIntroduced) return;
    if (page === "home") homeIntroduced = true;
    if (introActive) return;
    dismissWelcome();
    introActive = true;
    if (motion.matches || typeof sprite.animate !== "function") {
      finishIntro(true);
      return;
    }
    // Mobile browsers can dispatch an initial visualViewport resize before first paint.
    requestAnimationFrame(() => {
      if (!introActive) return;
      launcher.classList.add("is-flying");
      flight = sprite.animate(flightFrames(sprite, viewport()), { duration: 3280 });
      flight.onfinish = () => finishIntro(true);
    });
  }

  function reposition() {
    if (launcher.hidden) return;
    // Viewport notifications also fire during page load. Keep the animation's current time.
    if (flight) flight.effect?.setKeyframes?.(flightFrames(sprite, viewport()));
    if (launcherPosition) position(launcher, launcherPosition.left, launcherPosition.top);
    placeWelcome();
    placeDialog();
  }

  function open() {
    if (launcher.hidden || !dialog.hidden) return;
    finishIntro(false);
    dismissWelcome();
    dialog.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    placeDialog();
    dialog.querySelector("[data-close-consultation]").focus({ preventScroll: true });
  }

  function close() {
    dialog.hidden = true;
    launcher.classList.remove("is-covered");
    launcher.setAttribute("aria-expanded", "false");
    if (!launcher.hidden) launcher.focus({ preventScroll: true });
  }

  function setVisible(visible) {
    if (launcher.hidden === !visible) return;
    launcher.hidden = !visible;
    if (visible) {
      reposition();
      return;
    }
    finishIntro(false);
    dismissWelcome();
    close();
  }

  enableDrag(launcher, () => true, (point) => {
    launcherPosition = point;
    windowPosition = undefined;
    placeDialog();
  }, (released) => {
    draggedClick = released;
  });
  launcher.addEventListener("pointerdown", () => {
    draggedClick = false;
    finishIntro(false);
    dismissWelcome();
  });
  launcher.addEventListener("keydown", (event) => {
    const step = 24;
    const direction = {
      ArrowUp: [0, -step], ArrowDown: [0, step], ArrowLeft: [-step, 0], ArrowRight: [step, 0],
    }[event.key];
    if (!direction) return;
    event.preventDefault();
    finishIntro(false);
    dismissWelcome();
    const rect = launcher.getBoundingClientRect();
    launcherPosition = position(launcher, rect.left + direction[0], rect.top + direction[1]);
    windowPosition = undefined;
    placeDialog();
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
    syncLauncherOverlap();
  });
  dialog.addEventListener("click", ({ target }) => {
    if (target.closest("[data-close-consultation]")) close();
    const resize = target.closest("[data-resize-consultation]");
    if (resize) {
      const expanded = dialog.classList.toggle("is-expanded");
      resize.title = expanded ? "还原窗口" : "展开窗口";
      resize.setAttribute("aria-label", resize.title);
      resize.setAttribute("aria-pressed", String(expanded));
      resize.innerHTML = icon(expanded ? "shrink" : "expand");
      placeDialog();
    }
  });
  welcome.querySelector("[data-open-consultation]").addEventListener("click", open);
  welcome.querySelector(".welcome-close").addEventListener("click", () => dismissWelcome(true));
  // Keep the greeting on arrival, but clear the reading area when browsing begins.
  window.addEventListener("scroll", () => {
    if (!welcome.hidden && !welcome.contains(document.activeElement) && Math.abs(window.scrollY - welcomeScrollY) > 24) {
      dismissWelcome();
    }
  }, { passive: true });
  document.addEventListener("click", ({ target }) => {
    if (!welcome.hidden && target.closest("main, .site-header")) dismissWelcome();
  });
  window.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || document.querySelector("dialog[open]")) return;
    if (!dialog.hidden) {
      event.preventDefault();
      close();
    } else if (!welcome.hidden) {
      event.preventDefault();
      dismissWelcome(welcome.contains(document.activeElement));
    } else if (introActive) {
      event.preventDefault();
      finishIntro(true);
    }
  });
  motion.addEventListener("change", () => {
    if (motion.matches) finishIntro(true);
  });
  window.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("scroll", reposition);

  return {
    setVisible,
    introduce,
    open,
    mount: (mountChat) => {
      mountChat(dialog);
      placeDialog();
    },
  };
}
