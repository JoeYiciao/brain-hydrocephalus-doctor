import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const workspaceCss = readFileSync(
  new URL("../src/styles/clinical-workspace.css", import.meta.url),
  "utf8",
);

test("split 2D dock lets the viewport and image shrink without clipping", () => {
  assert.match(
    workspaceCss,
    /\.analysis-page\.neuroflow-analysis \.visuals-column\[data-view-mode="split"\] \.slice-precision-panel > \.slice-view-box\s*\{[^}]*min-height:\s*0;/,
  );
  assert.match(
    workspaceCss,
    /\.analysis-page\.neuroflow-analysis \.visuals-column\[data-view-mode="split"\] \.slice-image-container\s*\{[^}]*min-height:\s*0;[^}]*flex:\s*1 1 0;/,
  );
});

test("split and focused viewers share one full inspection-stage height", () => {
  assert.match(
    workspaceCss,
    /--inspection-stage-height:\s*clamp\(680px, calc\(100dvh - 178px\), 920px\);/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\[data-view-mode="split"\][\s\S]*?min-height:\s*var\(--inspection-stage-height\);/,
  );
  assert.match(
    workspaceCss,
    /\.visuals-column\.is-focused\s*\{[^}]*min-height:\s*var\(--inspection-stage-height\);/,
  );
});
