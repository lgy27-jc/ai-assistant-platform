export function flightFrames(sprite, view) {
  // Measure the untransformed button so resizing mid-flight keeps the same landing point.
  const anchor = sprite.offsetParent.getBoundingClientRect();
  const homeX = anchor.left + sprite.offsetLeft + sprite.offsetWidth / 2;
  const homeY = anchor.top + sprite.offsetTop + sprite.offsetHeight / 2;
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
