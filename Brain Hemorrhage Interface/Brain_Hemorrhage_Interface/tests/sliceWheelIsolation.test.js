import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const sliceViewerSource = readFileSync(
  new URL("../src/components/viewers/SliceViewer.jsx", import.meta.url),
  "utf8",
);
const workspaceCss = readFileSync(
  new URL("../src/styles/clinical-workspace.css", import.meta.url),
  "utf8",
);

test("2D wheel zoom cancels native page scrolling at the image boundary", () => {
  assert.match(
    sliceViewerSource,
    /addEventListener\("wheel",\s*handleWheel,\s*\{\s*passive:\s*false\s*\}\)/,
  );
  assert.match(
    sliceViewerSource,
    /removeEventListener\("wheel",\s*handleWheel\)/,
  );
  assert.doesNotMatch(sliceViewerSource, /onWheel=\{handleSliceWheel\}/);
  assert.match(
    workspaceCss,
    /\.analysis-page\.neuroflow-analysis \.slice-image-container\s*\{[^}]*overscroll-behavior:\s*contain;/,
  );
});
