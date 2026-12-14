// Allow a second wheel notch to arrive before starting a return. A gesture
// that has crossed halfway can glide immediately, without waiting for idle.
const WHEEL_IDLE = 260;

// Only the space between the two sections is paged. Taller content on
// either side still scrolls normally, including the footer.
export function pageDrag(y, coursesTop, height, delta) {
  const home = Math.max(0, coursesTop - height);
  if (y < home - 1 || y > coursesTop + 1 || height <= 0) return;
  if (delta > 0 ? y >= coursesTop - 1 : y <= home + 1) return;
  const start = y - home < coursesTop - y ? home : coursesTop;
  const end = start === home ? coursesTop : home;
  return {
    start,
    position: y,
    move(distance) {
      this.position = Math.max(home, Math.min(coursesTop, this.position + distance));
    },
    destination() {
      return Math.abs(this.position - start) > Math.abs(end - start) / 2 ? end : start;
    },
  };
}

export function enableLandingPaging(container, reducedMotion) {
  const header = document.querySelector(".site-header");
  const courses = container.querySelector(".course-showcase");
  const root = document.documentElement;
  let drag, touch, frame, timer, target, layout;
  let returning = false;
  let velocity = 0;
  let lastWheel = -Infinity;

  function bounds() {
    const top = header.getBoundingClientRect().bottom;
    return { coursesTop: scrollY + courses.getBoundingClientRect().top - top, height: innerHeight - top };
  }

  function stopMotion() {
    cancelAnimationFrame(frame);
    frame = target = undefined;
    returning = false;
  }

  function reset() {
    stopMotion();
    clearTimeout(timer);
    timer = drag = touch = layout = undefined;
    velocity = 0;
    root.classList.remove("landing-paging");
  }

  function slideTo(top, smooth = true) {
    // Keep native snap disabled throughout the handoff from drag to glide.
    stopMotion();
    const from = scrollY;
    const distance = top - from;
    if (!smooth || reducedMotion.matches || layout.height <= 0 || Math.abs(distance) < 1) {
      window.scrollTo(0, top);
      reset();
      return;
    }
    root.classList.add("landing-paging");
    returning = top === drag?.start;
    target = top;
    const fraction = Math.min(1, Math.abs(distance) / layout.height);
    const duration = 680 * Math.sqrt(fraction);
    // Carry the wheel's speed into the glide, then ease to a stop.
    const slope = Math.max(0, Math.min(2, velocity * duration / distance));
    const began = performance.now();
    function step(now) {
      const t = Math.min(1, Math.max(0, (now - began) / duration));
      const progress = t * t * (3 - 2 * t) + slope * t * (1 - t) ** 2;
      window.scrollTo(0, t === 1 ? top : from + distance * progress);
      if (t < 1) frame = requestAnimationFrame(step);
      else reset();
    }
    frame = requestAnimationFrame(step);
  }

  function begin(delta) {
    if (!container.isConnected || window.visualViewport?.scale > 1) return;
    const current = bounds();
    drag = pageDrag(scrollY, current.coursesTop, current.height, delta);
    if (drag) {
      stopMotion();
      layout = current;
      velocity = 0;
      root.classList.add("landing-paging");
    }
    return drag;
  }

  // Follow high-resolution trackpads but limit the visible speed of a
  // large mouse-wheel step. The final decision uses the full input distance.
  function followWheel() {
    stopMotion();
    let last = performance.now();
    let position = scrollY;
    const speed = layout.height / 600;
    function step(now) {
      const elapsed = Math.max(0, now - last);
      last = now;
      const remaining = drag.position - position;
      // A large notch can take longer than the idle interval to catch up.
      // Let it slow down before returning, keeping the full input meanwhile.
      if (now - lastWheel >= WHEEL_IDLE && Math.abs(remaining) < 2) {
        finishWheel();
        return;
      }
      const limit = elapsed * speed;
      const change = Math.max(-limit, Math.min(limit, remaining * (1 - Math.exp(-elapsed / 45))));
      velocity = elapsed ? change / elapsed : 0;
      position += change;
      window.scrollTo(0, position);
      frame = requestAnimationFrame(step);
    }
    frame = requestAnimationFrame(step);
  }

  function finishWheel() {
    // The glide may already be running. Do not restart it on inertia events.
    if (target === undefined) slideTo(drag.destination());
    drag = undefined;
  }

  function onWheel(event) {
    if (!container.isConnected || !event.cancelable || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey
        || Math.abs(event.deltaY) <= Math.abs(event.deltaX) || event.target.closest("dialog")) return;
    const now = performance.now();
    const tail = !drag && now - lastWheel < WHEEL_IDLE;
    if (touch || tail || (frame && !drag && !returning)) {
      event.preventDefault();
      lastWheel = now;
      return;
    }
    if (!drag && !begin(event.deltaY)) return;
    event.preventDefault();
    lastWheel = now;
    const unit = event.deltaMode === WheelEvent.DOM_DELTA_PAGE ? layout.height
      : event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 32 : 1;
    drag.move(event.deltaY * unit);
    clearTimeout(timer);
    // Keep tracking the net input during the glide so a deliberate reversal
    // across halfway still cancels the turn, even on a long trackpad gesture.
    const end = drag.destination();
    if (!reducedMotion.matches && end === drag.start) {
      if (!frame || target !== undefined) followWheel();
      return;
    }
    timer = setTimeout(finishWheel, WHEEL_IDLE);
    if (!reducedMotion.matches && target !== end) slideTo(end);
  }

  function onTouchStart(event) {
    if (!container.isConnected || event.touches.length !== 1 || event.target.closest("dialog")) {
      if (touch) finishTouch({ type: "touchcancel" });
      return;
    }
    if ((!frame || returning) && !drag) touch = event.touches[0];
  }

  function onTouchMove(event) {
    if (!touch || !event.cancelable || event.defaultPrevented) return;
    const point = event.touches[0];
    const dy = touch.clientY - point.clientY;
    if (!drag && (Math.abs(dy) <= Math.abs(touch.clientX - point.clientX) || !begin(dy))) {
      touch = undefined;
      return;
    }
    event.preventDefault();
    drag.move(dy);
    touch = point;
    if (!reducedMotion.matches) window.scrollTo(0, drag.position);
  }

  function finishTouch(event) {
    if (!touch) return;
    if (drag) slideTo(event.type === "touchcancel" ? drag.start : drag.destination());
    touch = drag = undefined;
  }

  for (const region of [container, header]) {
    region.addEventListener("wheel", onWheel, { passive: false });
    region.addEventListener("touchstart", onTouchStart, { passive: true });
    region.addEventListener("touchmove", onTouchMove, { passive: false });
    region.addEventListener("touchend", finishTouch);
    region.addEventListener("touchcancel", finishTouch);
  }
  window.addEventListener("resize", () => {
    if (!container.isConnected || !layout) return;
    const previous = layout;
    layout = bounds();
    if (layout.height === previous.height && layout.coursesTop === previous.coursesTop) return;
    // Preserve the chosen section even when the viewport changes mid-glide.
    const end = target ?? drag.destination();
    const updated = end === previous.coursesTop ? layout.coursesTop
      : end === 0 ? 0 : Math.max(0, layout.coursesTop - layout.height);
    clearTimeout(timer);
    drag = touch = undefined;
    if (updated !== target) slideTo(updated);
  });
  return {
    reset,
    goTo(page, smooth) {
      layout = bounds();
      slideTo(page === "courses" ? layout.coursesTop : 0, smooth);
    },
  };
}
