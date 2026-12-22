const clamp = (value, minimum, maximum) => {
  if (minimum > maximum) return (minimum + maximum) / 2;
  return Math.min(Math.max(value, minimum), maximum);
};

const fitAxisOffset = ({
  currentOffset,
  desiredOffset,
  dockStart,
  dockSize,
  boundsStart,
  boundsEnd,
  safeGap,
}) => {
  const baseStart = dockStart - currentOffset;
  const minimum = boundsStart + safeGap - baseStart;
  const maximum = boundsEnd - safeGap - (baseStart + dockSize);
  return clamp(desiredOffset, minimum, maximum);
};

export const fitSliceDockOffset = ({
  currentOffset,
  desiredOffset,
  dockRect,
  boundsRect,
  safeGap = 8,
}) => ({
  x: fitAxisOffset({
    currentOffset: currentOffset.x,
    desiredOffset: desiredOffset.x,
    dockStart: dockRect.left,
    dockSize: dockRect.width ?? dockRect.right - dockRect.left,
    boundsStart: boundsRect.left,
    boundsEnd: boundsRect.right,
    safeGap,
  }),
  y: fitAxisOffset({
    currentOffset: currentOffset.y,
    desiredOffset: desiredOffset.y,
    dockStart: dockRect.top,
    dockSize: dockRect.height ?? dockRect.bottom - dockRect.top,
    boundsStart: boundsRect.top,
    boundsEnd: boundsRect.bottom,
    safeGap,
  }),
});

export const getSliceDockKeyboardDelta = (key, accelerated = false) => {
  const direction = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  }[key];
  if (!direction) return null;
  const step = accelerated ? 32 : 16;
  return { x: direction[0] * step, y: direction[1] * step };
};

export const shouldResetSliceDockOffset = (viewportWidth, stackedBreakpoint = 900) => (
  viewportWidth <= stackedBreakpoint
);
