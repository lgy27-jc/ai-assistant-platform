import { duration, layout, scenes } from "./hero-art.js";

// A tab draws without replacement, including the original scene on its first visit.
const sceneIds = Object.keys(scenes);
const sceneKey = "mabangzhi:hero-scenes";

export function pickScene(browser = window, random = Math.random) {
  let saved;
  try {
    saved = JSON.parse(browser.sessionStorage.getItem(sceneKey));
  } catch { /* Storage may be blocked or contain an outdated record. */ }

  const remaining = Array.isArray(saved?.rest)
    ? sceneIds.filter(id => id !== saved.last && saved.rest.includes(id))
    : [];
  const pool = remaining.length ? remaining : sceneIds;
  // At the start of a new round keep the previous scene for a later draw.
  const choices = pool.filter(id => id !== saved?.last);
  const selected = choices[Math.floor(random() * choices.length)];
  try {
    browser.sessionStorage.setItem(sceneKey, JSON.stringify({
      last: selected, rest: pool.filter(id => id !== selected),
    }));
  } catch { /* Without storage the next refresh makes an independent draw. */ }
  return selected;
}

function enableParallax(region) {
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
  window.addEventListener("blur", reset);
  return reset;
}

// The two canvases cover only the drawing regions. The photo stays on its own layer.
function surface(canvas, width, height, x, y) {
  const context = canvas.getContext("2d");
  if (!context) return;
  return {
    size(scale) {
      const density = Math.min(4, Math.max(1.75, window.devicePixelRatio * scale * 1.27));
      canvas.width = Math.round(width * density);
      canvas.height = Math.round(height * density);
      context.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
      context.translate(-x, -y);
    },
    paint(draw, time) {
      context.clearRect(x, y, width, height);
      draw(context, time);
    },
  };
}

// The app creates one landing page and reattaches it on return from the personal center.
export function mountHomeHero(region, reducedMotion) {
  const resetPointer = enableParallax(region);
  const art = region.querySelector(".hero-art");
  const desk = art.querySelector(".hero-desk");
  const photo = desk.querySelector("img");
  const button = desk.querySelector(".hero-screen");
  const diagrams = art.querySelector(".hero-sketch");
  const screen = surface(button.querySelector("canvas"), 448, 276, 1000, 154);
  const sketch = surface(diagrams, 700, 152, -390, -76);
  if (!screen || !sketch) return;
  const { drawScreen, drawSketch, description } = scenes[pickScene()];
  button.setAttribute("aria-description", description);
  const portrait = matchMedia("(max-aspect-ratio: 1/1)");
  let time = 0;
  let visible = false;
  let paused = false;
  let frame, previous;

  function paint() {
    screen.paint(drawScreen, time);
    sketch.paint(drawSketch, time);
  }

  function resize() {
    if (!art.clientWidth || !art.clientHeight) return;
    const { x, y, s, k, cx, cy } = layout(art.clientWidth, art.clientHeight, portrait.matches);
    Object.assign(desk.style, {
      left: x + "px", top: y + "px", width: 1838 * s + "px", height: 856 * s + "px",
    });
    diagrams.style.setProperty("--sketch-left", cx - 390 * k + "px");
    diagrams.style.setProperty("--sketch-top", cy - 76 * k + "px");
    diagrams.style.setProperty("--sketch-width", 700 * k + "px");
    screen.size(s);
    sketch.size(portrait.matches ? art.clientWidth / 700 : k);
    paint();
  }

  function tick(now) {
    if (previous != null) time = Math.min(duration, time + (now - previous) / 1000);
    previous = now;
    paint();
    if (time < duration) frame = requestAnimationFrame(tick);
    else sync();
  }

  function sync() {
    cancelAnimationFrame(frame);
    previous = undefined;
    if (reducedMotion.matches) {
      time = duration;
      paint();
    }
    button.disabled = reducedMotion.matches || !photo.naturalWidth;
    button.setAttribute("aria-label", time >= duration ? "重播动画" : paused ? "继续播放" : "暂停动画");
    button.classList.toggle("paused", paused && time < duration);
    if (visible && !document.hidden && !button.disabled && !paused && time < duration) {
      frame = requestAnimationFrame(tick);
    }
  }

  button.addEventListener("click", () => {
    if (time >= duration) {
      time = 0;
      paused = false;
    } else {
      paused = !paused;
    }
    sync();
  });
  new ResizeObserver(resize).observe(art);
  new IntersectionObserver(entries => {
    visible = entries.at(-1).isIntersecting;
    if (!visible) resetPointer();
    sync();
  }, { threshold: 0.01, rootMargin: "-68px 0px 0px" }).observe(region);
  photo.addEventListener("load", sync);
  document.addEventListener("visibilitychange", sync);
  reducedMotion.addEventListener("change", sync);
  portrait.addEventListener("change", resize);
  sync();
}
