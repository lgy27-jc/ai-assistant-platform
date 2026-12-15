import { dialogFrames, flightFrames } from "./consultation-flight.js";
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

// Keep the launcher clickable. Prefer the original size above or below it, then
// use the side with the most room. The header controls need room on narrow screens.
export function dialogPlacement(area, anchor, { width, height }, saved) {
  const left = clamp(saved?.left ?? anchor.right - width, area.left, area.right - width);
  const top = clamp(saved?.top ?? anchor.bottom - height, area.top, area.bottom - height);
  if (saved && (left + width + edge <= anchor.left || left >= anchor.right + edge
    || top + height + edge <= anchor.top || top >= anchor.bottom + edge)) {
    return { left, top, width, height };
  }
  const above = Math.min(height, anchor.top - edge - area.top);
  const below = Math.min(height, area.bottom - anchor.bottom - edge);
  const before = Math.min(width, anchor.left - edge - area.left);
  const after = Math.min(width, area.right - anchor.right - edge);
  const candidates = [
    { left, top: anchor.top - edge - above, width, height: above },
    { left, top: anchor.bottom + edge, width, height: below },
    { left: anchor.left - edge - before, top, width: before, height },
    { left: anchor.right + edge, top, width: after, height },
  ];
  return candidates.filter(box => box.width >= Math.min(320, width))
    .sort((a, b) => b.width * b.height - a.width * a.height)[0];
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
  let chat;
  const chatView = projectedPanel(dialog, placeDialog);
  const greeting = projectedPanel(welcome, placeWelcome);

  // Keep each wrapper at its final size. Only its artwork and contents animate.
  function projectedPanel(panel, place) {
    const [surface, beam, projection] = panel.children;
    let visible = false;
    let animations;

    function keyframes() {
      const frames = dialogFrames(sprite, panel.getBoundingClientRect());
      projection.dataset.sweep = frames.direction;
      beam.style.inset = frames.beamInset;
      beam.style.setProperty("--source", frames.source);
      return frames.layers;
    }

    function refresh() {
      if (!animations) return;
      keyframes().forEach((frames, i) => animations[i].effect?.setKeyframes?.(frames));
    }

    function finish() {
      animations?.forEach(animation => animation.cancel());
      animations = undefined;
      panel.hidden = !visible;
    }

    function transition(opening, immediate = false) {
      if (opening === visible && !immediate) return;
      visible = opening;
      panel.inert = !opening;
      if (opening) {
        panel.hidden = false;
        place();
      }
      if (immediate || motion.matches || !surface.animate) {
        finish();
        return;
      }
      if (animations) {
        // Reversing at time zero would jump straight to the opposite keyframe.
        if (animations[0].currentTime > 0) animations.forEach(animation => animation.reverse());
        else finish();
        return;
      }
      const timing = {
        direction: opening ? "normal" : "reverse",
        duration: opening ? 660 : 380,
        fill: "both",
      };
      const frames = keyframes();
      const layers = [surface, beam, projection].map((node, i) => node.animate(frames[i], timing));
      animations = layers;
      layers[0].onfinish = () => {
        if (animations === layers) finish();
      };
    }

    return { get visible() { return visible; }, transition, refresh, finish };
  }

  function placeDialog() {
    if (dialog.hidden) return;
    const view = viewport();
    const area = {
      left: view.left + edge, right: view.left + view.width - edge,
      top: Math.max(view.top, header.getBoundingClientRect().bottom) + edge,
      bottom: view.top + view.height - edge,
    };
    dialog.style.setProperty("--available-height", `${area.bottom - area.top + 2 * edge}px`);
    dialog.style.setProperty("--available-width", `${view.width}px`);
    const anchor = launcher.getBoundingClientRect();
    const box = dialogPlacement(area, anchor, dialog.getBoundingClientRect(), windowPosition);
    dialog.style.setProperty("--available-height", `${box.height + 2 * edge}px`);
    dialog.style.setProperty("--available-width", `${box.width + 2 * edge}px`);
    position(dialog, box.left, box.top);
    chatView.refresh();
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
    greeting.refresh();
  }

  function dismissWelcome({ restoreFocus = false, immediate = false } = {}) {
    clearTimeout(welcomeTimer);
    if (restoreFocus) launcher.focus({ preventScroll: true });
    greeting.transition(false, immediate);
  }

  function finishIntro(showWelcome) {
    if (!introActive) return;
    introActive = false;
    flight?.cancel();
    flight = undefined;
    launcher.classList.remove("is-flying");
    if (showWelcome && dialog.hidden) {
      welcomeScrollY = window.scrollY;
      greeting.transition(true);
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
    dismissWelcome({ immediate: true });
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
    if (launcher.hidden || chatView.visible) return;
    finishIntro(false);
    dismissWelcome();
    launcher.setAttribute("aria-expanded", "true");
    chatView.transition(true);
    dialog.querySelector("[data-minimize-consultation]").focus({ preventScroll: true });
  }

  function close(restoreFocus = true) {
    if (!chatView.visible) return;
    if (restoreFocus && !launcher.hidden) launcher.focus({ preventScroll: true });
    launcher.setAttribute("aria-expanded", "false");
    chatView.transition(false, launcher.hidden);
  }

  function setVisible(visible) {
    if (launcher.hidden === !visible) return;
    launcher.hidden = !visible;
    if (visible) {
      reposition();
      return;
    }
    finishIntro(false);
    dismissWelcome({ immediate: true });
    if (chatView.visible) close(false);
    else chatView.finish();
  }

  enableDrag(launcher, () => true, (point) => {
    launcherPosition = point;
    windowPosition = undefined;
    greeting.finish();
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
    dismissWelcome({ immediate: true });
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
    if (chatView.visible) close();
    else open();
  });

  enableDrag(dialog, (target) => Boolean(target.closest(".consult-drag-handle") && !target.closest("button")), (point) => {
    windowPosition = point;
  }, placeDialog);
  dialog.addEventListener("click", ({ target }) => {
    if (target.closest("[data-minimize-consultation], [data-close-consultation]")) close();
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
  welcome.querySelector(".welcome-close").addEventListener("click", () => dismissWelcome({ restoreFocus: true }));
  // Keep the greeting on arrival, but clear the reading area when browsing begins.
  window.addEventListener("scroll", () => {
    if (greeting.visible && !welcome.contains(document.activeElement) && Math.abs(window.scrollY - welcomeScrollY) > 24) {
      dismissWelcome();
    }
  }, { passive: true });
  document.addEventListener("click", event => {
    const path = event.composedPath();
    if (chatView.visible && !path.includes(dialog) && !path.includes(launcher) && !path.includes(welcome)) {
      // 点击页面其他区域与关闭按钮一样结束会话，同时保留外部点击的焦点。
      chat?.endConversation();
      close(false);
    }
    if (greeting.visible && event.target.closest("main, .site-header")) dismissWelcome();
  });
  window.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || document.querySelector("dialog[open]")) return;
    if (chatView.visible) {
      event.preventDefault();
      close();
    } else if (greeting.visible) {
      event.preventDefault();
      dismissWelcome({ restoreFocus: welcome.contains(document.activeElement) });
    } else if (introActive) {
      event.preventDefault();
      finishIntro(true);
    }
  });
  motion.addEventListener("change", () => {
    if (motion.matches) {
      finishIntro(true);
      greeting.finish();
      chatView.finish();
    }
  });
  window.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("scroll", reposition);

  return {
    setVisible,
    introduce,
    open,
    mount: (mountChat) => {
      chat = mountChat(dialog.firstElementChild);
      placeDialog();
    },
  };
}
