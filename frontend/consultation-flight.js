// Measure the resting position, independent of the robot's nod and hover.
// On small course pages only the text button is visible.
function spriteCenter(sprite) {
  if (!sprite.offsetParent) {
    const button = sprite.parentElement.getBoundingClientRect();
    return { x: button.left + button.width / 2, y: button.top + button.height / 2 };
  }
  const anchor = sprite.offsetParent.getBoundingClientRect();
  return {
    x: anchor.left + sprite.offsetLeft + sprite.offsetWidth / 2,
    y: anchor.top + sprite.offsetTop + sprite.offsetHeight / 2,
  };
}

// One moving edge controls the projected light, the luminous outline and the
// visible part of the chat. Coordinates are relative to the stationary dialog.
export function dialogFrames(sprite, box) {
  const { width, height } = box;
  const center = spriteCenter(sprite);
  const x = center.x - box.left, y = center.y - box.top;
  const horizontal = Math.max(-x, x - width) > Math.max(-y, y - height);
  const fromEnd = horizontal ? x > width / 2 : y > height / 2;
  const direction = horizontal ? (fromEnd ? "left" : "right") : (fromEnd ? "up" : "down");

  // Include the emitting point even when the launcher is outside the window.
  const left = Math.min(x, 0), top = Math.min(y, 0);
  const beamInset = `${top}px ${Math.min(width - x, 0)}px ${Math.min(height - y, 0)}px ${left}px`;
  const point = (a, b) => `${a - left}px ${b - top}px`;
  const source = point(x, y);
  const length = horizontal ? width : height;
  const span = horizontal ? height : width;
  const seed = Math.min(span, Math.max(0, horizontal ? y : x));

  function scan(offset, depth, spread, easing) {
    const edge = fromEnd ? length - depth : depth;
    const start = seed * (1 - spread), end = start + span * spread;
    const before = fromEnd ? edge : 0, after = fromEnd ? 0 : length - edge;
    const sides = horizontal ? [start, after, span - end, before] : [before, span - end, after, start];
    const inset = sides.map(value => value + "px").join(" ");
    const ray = cross => horizontal ? point(edge, cross) : point(cross, edge);
    const clipPath = `polygon(${source}, ${ray(start)}, ${ray(end)})`;
    return {
      beam: { offset, easing, clipPath },
      screen: { offset, easing, inset },
      shell: { offset, easing, clipPath: `inset(${inset} round 17px)` },
    };
  }

  const start = scan(0, 0, 0, "ease-out");
  const line = scan(.3, 3, 1, "cubic-bezier(.28,.1,.19,1)");
  const full = scan(.8, length, 1, "ease-out");
  const beam = [
    { ...start.beam, opacity: 0 }, { ...line.beam, opacity: 1 },
    { ...full.beam, opacity: .55 }, { offset: .91, opacity: 0 },
  ];
  const screen = [
    { ...start.screen, opacity: 0 }, { ...line.screen, opacity: 1 },
    { ...full.screen, opacity: .7 }, { offset: 1, opacity: 0 },
  ];
  // Resolve the text against an opaque panel before the last part of the scan.
  const shell = [
    { ...start.shell, opacity: 0 }, { ...line.shell, opacity: 0 },
    { offset: .65, opacity: 1 }, full.shell,
    { offset: 1, clipPath: "inset(-72px round 17px)", opacity: 1 },
  ];
  return { direction, source, beamInset, layers: [shell, beam, screen] };
}

export function flightFrames(sprite, view) {
  const { x: homeX, y: homeY } = spriteCenter(sprite);
  const centerX = view.left + view.width * 0.5;
  const centerY = view.top + view.height * 0.43;
  const radiusX = Math.min(view.width * 0.26, 336);
  const radiusY = Math.min(view.height * 0.18, 151);

  function frame(x, y, offset, tilt = 0, scale = 1) {
    return {
      offset,
      transform: `translate(${x - homeX}px, ${y - homeY}px) rotate(${tilt}deg) scale(${scale})`,
    };
  }

  const orbit = Array.from({ length: 17 }, (_, index) => {
    const progress = index / 16;
    const angle = progress * 2 * Math.PI - Math.PI / 2;
    return frame(
      centerX + radiusX * Math.cos(angle),
      centerY + radiusY * Math.sin(angle),
      0.26 + 0.51 * progress,
      -15 * Math.sin(angle),
      1.13,
    );
  });

  return [
    frame(centerX, centerY + radiusY * 0.35, 0, 0, 1.22),
    { ...frame(centerX, centerY + radiusY * 0.35, 0.11, 0, 1.22), easing: "ease-out" },
    ...orbit,
    { ...frame(homeX - Math.min(view.width * 0.16, 130), homeY - Math.min(view.height * 0.2, 130), 0.91, 18, 1.03), easing: "ease-out" },
    frame(homeX - 8, homeY - 10, 0.98, -4),
    frame(homeX, homeY, 1),
  ];
}
