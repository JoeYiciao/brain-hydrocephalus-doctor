import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  getSliceControlsPresentation,
  toggleSliceControls,
} from "../src/utils/sliceControlsPresentation.js";

const sliceViewerSource = readFileSync(
  new URL("../src/components/viewers/SliceViewer.jsx", import.meta.url),
  "utf8",
);
const workspaceCss = readFileSync(
  new URL("../src/styles/clinical-workspace.css", import.meta.url),
  "utf8",
);

test("split 2D controls start collapsed and toggle into a right-side drawer", () => {
  assert.deepEqual(getSliceControlsPresentation({ isFocused: false, requestedOpen: false }), {
    drawerOpen: false,
    placement: "right",
    toggleVisible: true,
  });

  assert.deepEqual(getSliceControlsPresentation({
    isFocused: false,
    requestedOpen: toggleSliceControls(false),
  }), {
    drawerOpen: true,
    placement: "right",
    toggleVisible: true,
  });
});

test("focused 2D controls stay open in a left-side rail", () => {
  assert.deepEqual(getSliceControlsPresentation({ isFocused: true, requestedOpen: false }), {
    drawerOpen: true,
    placement: "left",
    toggleVisible: false,
  });
});

test("SliceViewer exposes an accessible 2D tools toggle and drawer", () => {
  assert.match(sliceViewerSource, /getSliceControlsPresentation/);
  assert.match(sliceViewerSource, /className="slice-tools-toggle"/);
  assert.match(sliceViewerSource, /aria-expanded=\{controlsPresentation\.drawerOpen\}/);
  assert.match(sliceViewerSource, /className="slice-tools-drawer"/);
  assert.match(sliceViewerSource, /className="slice-view-content"/);
});

test("2D hemorrhage remains standalone while anatomy uses independent shared mask groups", () => {
  assert.match(sliceViewerSource, /import MaskLayerGroups from "\.\.\/common\/MaskLayerGroups"/);
  assert.match(sliceViewerSource, /useMaskGroupExpansion\(\)/);
  assert.match(sliceViewerSource, /buildMaskLayerGroups\(anatomyItems\)/);
  assert.match(sliceViewerSource, /className={`slice-mask-toggle \$\{showMask \? "active" : ""\}`}/);
  assert.match(sliceViewerSource, /<MaskLayerGroups/);
  assert.match(sliceViewerSource, /visibleKeys=\{visibleAnatomyKeys\}/);
  assert.match(sliceViewerSource, /variant="slice"/);
});

test("split and focused 2D modes place controls beside the image", () => {
  assert.match(
    workspaceCss,
    /\.visuals-column\[data-view-mode="split"\][\s\S]*?\.slice-tools-drawer\s*\{[\s\S]*?right:\s*0;[\s\S]*?overflow:\s*hidden;/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\.focus-slice[\s\S]*?\.slice-view-box\.slice-controls-left\s*\{[\s\S]*?grid-template-columns:\s*218px minmax\(0, 1fr\);/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\.focus-slice[\s\S]*?\.slice-tools-drawer\s*\{[\s\S]*?position:\s*static;[\s\S]*?grid-column:\s*1;/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\[data-view-mode="split"\] \.slice-tools-drawer\[hidden\]\s*\{[^}]*display:\s*none;/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\.focus-slice \.slice-image-container\s*\{[^}]*min-height:\s*0;[^}]*flex:\s*1 1 0;/,
  );
});
