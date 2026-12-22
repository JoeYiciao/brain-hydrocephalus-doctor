import assert from "node:assert/strict";
import test from "node:test";

import {
  fitSliceDockOffset,
  getSliceDockKeyboardDelta,
  shouldResetSliceDockOffset,
} from "../src/utils/sliceDockPosition.js";

const boundsRect = { left: 0, top: 0, right: 1000, bottom: 800 };
const dockRect = { left: 600, top: 100, right: 900, bottom: 500, width: 300, height: 400 };

test("keeps an existing dock offset when it remains inside all four bounds", () => {
  assert.deepEqual(fitSliceDockOffset({
    currentOffset: { x: 100, y: 20 },
    desiredOffset: { x: 100, y: 20 },
    dockRect,
    boundsRect,
  }), { x: 100, y: 20 });
});

test("clamps the dock against the left and top safe gaps", () => {
  assert.deepEqual(fitSliceDockOffset({
    currentOffset: { x: 100, y: 20 },
    desiredOffset: { x: -1000, y: -1000 },
    dockRect,
    boundsRect,
  }), { x: -492, y: -72 });
});

test("clamps the dock against the right and bottom safe gaps", () => {
  assert.deepEqual(fitSliceDockOffset({
    currentOffset: { x: 100, y: 20 },
    desiredOffset: { x: 1000, y: 1000 },
    dockRect,
    boundsRect,
  }), { x: 192, y: 312 });
});

test("re-fits a previously valid offset after the desktop bounds shrink", () => {
  assert.deepEqual(fitSliceDockOffset({
    currentOffset: { x: -492, y: -72 },
    desiredOffset: { x: -492, y: -72 },
    dockRect: { left: -192, top: 8, right: 108, bottom: 408, width: 300, height: 400 },
    boundsRect: { left: 0, top: 0, right: 700, bottom: 650 },
  }), { x: -292, y: -72 });
});

test("maps keyboard movement to normal and accelerated steps", () => {
  assert.deepEqual(getSliceDockKeyboardDelta("ArrowLeft"), { x: -16, y: 0 });
  assert.deepEqual(getSliceDockKeyboardDelta("ArrowDown", true), { x: 0, y: 32 });
  assert.equal(getSliceDockKeyboardDelta("Enter"), null);
});

test("resets transformed offsets in the stacked responsive layout", () => {
  assert.equal(shouldResetSliceDockOffset(900), true);
  assert.equal(shouldResetSliceDockOffset(901), false);
});
