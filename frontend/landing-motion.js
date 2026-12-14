// Start while the leading edge is still mostly padding. Rearm only after a
// complete exit so reversing a partial swipe never replays the current page.
export function updateEntrance(section, visible, height) {
  const active = section.classList.contains("in-view");
  if (visible <= 1 && active) section.classList.remove("in-view");
  if (active || height <= 0 || visible <= Math.max(1, height * .06)) return false;
  section.classList.add("in-view");
  return true;
}

const ease = "cubic-bezier(.2,.72,.2,1)";
const cardStagger = 24;

// Only slide a retained card directly if it won't fly over another row.
export function nearbyCard(from, to) {
  return Math.abs(from.top - to.top) < to.height / 2 &&
    Math.abs(from.left - to.left) < to.width * 1.5;
}

export function courseMotion(layout, reducedMotion) {
  const grid = layout.querySelector(".catalog-grid");
  const copy = layout.querySelector(".direction-copy");
  const picker = layout.querySelector(".course-picker");
  const heading = layout.querySelector(".course-list-heading");
  const options = layout.querySelector(".direction-options");
  const label = layout.querySelector(".direction-label");
  const enabled = () => !reducedMotion.matches && layout.isConnected && !!layout.animate;
  const animations = new Set();
  let outgoing;

  function stop() {
    for (const animation of animations) animation.cancel();
    animations.clear();
    outgoing?.remove();
    outgoing = undefined;
  }
  reducedMotion.addEventListener("change", stop);

  function reveal(node, from, duration, delay = 0) {
    const effect = node.animate([from, {}], { duration, delay, easing: ease, fill: "backwards" });
    animations.add(effect);
    effect.onfinish = () => animations.delete(effect);
  }

  function introduce(first) {
    [...copy.children].forEach((node, i) => {
      reveal(node, { opacity: 0, translate: first ? "44px" : "22px" },
        first ? 540 : 320, first ? 140 + i * 120 : 115 + i * 40);
    });
    if (!picker.hidden) reveal(picker, { opacity: 0, translate: "0 9px" }, 360, first ? 440 : 75);
  }

  function revealCard(item, i, direction) {
    const delay = direction ? 85 + i * cardStagger : 160 + i * 56;
    reveal(item, { opacity: 0, translate: direction ? `${direction * 28}px` : "-38px 10px" },
      direction ? 340 : 520, delay);
    const art = item.querySelector(".cover-art");
    if (art) reveal(art, { transform: "translateX(14%) scale(.88)", opacity: 0 },
      direction ? 380 : 630, delay + 65);
  }

  function enter() {
    stop();
    if (!enabled()) return;
    introduce(true);
    reveal(heading, { opacity: 0, translate: "-32px" }, 460, 95);
    [...grid.children].forEach((item, i) => revealCard(item, i, 0));
    reveal(label, { opacity: 0, translate: "16px" }, 380, 420);
    reveal(options, { opacity: 0, translate: "24px" }, 450, 470);
  }

  function change(render, step, directionChanged = false) {
    if (!enabled()) return render();
    const sign = Math.sign(step);
    const controls = [heading, label, options];
    const marker = picker.querySelector(".picker-marker");
    if (!directionChanged && marker) controls.push(marker);
    const before = controls.map(node => node.getBoundingClientRect());
    const accent = getComputedStyle(layout).getPropertyValue("--accent");
    const oldCopy = directionChanged && {
      node: copy.cloneNode(true), box: copy.getBoundingClientRect(),
      opacity: getComputedStyle(copy.firstElementChild).opacity,
    };
    const cards = new Map([...grid.children].map((item, index) => [item.firstElementChild.href, {
      item, index, box: item.getBoundingClientRect(), opacity: getComputedStyle(item).opacity,
    }]));
    stop();
    render();

    // Measure the whole new layout before starting any animations.
    const origin = layout.getBoundingClientRect();
    const after = controls.map(node => node.getBoundingClientRect());
    const items = [...grid.children].map(item => ({ item, box: item.getBoundingClientRect() }));
    // The new controls and links work immediately. Only discarded content
    // stays in a non-interactive layer during the short fade out.
    const layer = document.createElement("div");
    layer.className = "course-outgoing";
    layer.style.setProperty("--accent", accent);
    layer.inert = true;
    layer.setAttribute("aria-hidden", "true");
    function retire(node, box, opacity, delay) {
      if (Number(opacity) < .05) return;
      Object.assign(node.style, {
        left: `${box.left - origin.left}px`, top: `${box.top - origin.top}px`,
        width: `${box.width}px`, height: `${box.height}px`, opacity,
      });
      layer.append(node);
      // Pair each exit with its replacement. Later cards remain visible
      // while the first ones arrive, avoiding a frame with an empty list.
      const fade = node.animate([{ opacity }, { opacity: 0, translate: `${-sign * 14}px` }],
        { duration: 105, delay, easing: "ease-out", fill: "both" });
      const remove = () => {
        node.remove();
        if (layer.childElementCount) return;
        layer.remove();
        if (outgoing === layer) outgoing = undefined;
      };
      fade.finished.then(remove, remove);
    }
    if (oldCopy) {
      oldCopy.node.removeAttribute("aria-live");
      retire(oldCopy.node, oldCopy.box, oldCopy.opacity, 25);
      introduce(false);
    }

    controls.forEach((node, i) => {
      const to = after[i];
      const from = before[i];
      const x = from.left - to.left;
      const y = from.top - to.top;
      if (node === marker && to.width && (x || y || from.width !== to.width)) {
        reveal(node, { transform: `translate(${x}px,${y}px) scaleX(${from.width / to.width})` }, 320);
      } else if (x || y) reveal(node, { translate: `${x}px ${y}px` }, 360);
    });
    items.forEach(({ item, box: to }, i) => {
      const key = item.firstElementChild.href;
      const previous = cards.get(key);
      if (!previous || !nearbyCard(previous.box, to)) return revealCard(item, i, sign);
      cards.delete(key);
      const { box, opacity } = previous;
      if (box.left !== to.left || box.top !== to.top || opacity !== "1") {
        reveal(item, { translate: `${box.left - to.left}px ${box.top - to.top}px`, opacity }, 400);
      }
    });
    for (const { item, box, opacity, index } of cards.values()) {
      retire(item.firstElementChild, box, opacity, index * cardStagger);
    }
    if (!layer.childElementCount) return;
    layout.append(layer);
    outgoing = layer;
  }

  return { enter, change };
}
