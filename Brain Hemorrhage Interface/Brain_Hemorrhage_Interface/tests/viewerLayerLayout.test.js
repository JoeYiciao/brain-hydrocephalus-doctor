import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const brainViewerSource = readFileSync(
    new URL("../src/components/3d/BrainViewer.jsx", import.meta.url),
    "utf8",
);
const maskLayerGroupsSource = readFileSync(
    new URL("../src/components/common/MaskLayerGroups.jsx", import.meta.url),
    "utf8",
);
const workspaceCss = readFileSync(
    new URL("../src/styles/clinical-workspace.css", import.meta.url),
    "utf8",
);

test("3D lesion remains standalone while anatomy uses the shared mask groups", () => {
    assert.match(brainViewerSource, /import MaskLayerGroups from "\.\.\/common\/MaskLayerGroups"/);
    assert.match(brainViewerSource, /useMaskGroupExpansion\(\)/);
    assert.match(brainViewerSource, /className={`layer-toggle-button lesion/);
    assert.match(brainViewerSource, /<MaskLayerGroups/);
    assert.match(brainViewerSource, /groups=\{maskLayerGroups\}/);
    assert.match(brainViewerSource, /className="layer-shelf-heading"/);
    assert.match(brainViewerSource, /className="layer-shelf-actions"/);
});

test("shared mask groups expose separate disclosure and tri-state visibility controls", () => {
    assert.match(maskLayerGroupsSource, /aria-expanded=\{expanded\}/);
    assert.match(maskLayerGroupsSource, /role="checkbox"/);
    assert.match(maskLayerGroupsSource, /aria-checked=\{selection\.indeterminate \? "mixed" : selection\.checked\}/);
    assert.match(maskLayerGroupsSource, /aria-label=\{`\$\{label\}:/);
    assert.match(maskLayerGroupsSource, /selection\.visibleCount/);
    assert.match(maskLayerGroupsSource, /selection\.totalCount/);
});

test("3D layer controls occupy the fixed left shelf from the approved workspace", () => {
    assert.match(
        workspaceCss,
        /\.analysis-page\.neuroflow-analysis \.brain-viewer-workspace\s*\{[^}]*grid-template-columns:\s*218px minmax\(0, 1fr\);/,
    );
    assert.match(
        workspaceCss,
        /\.brain-viewer-workspace \.layer-toggle-panel\s*\{[^}]*grid-column:\s*1;/,
    );
    assert.match(
        workspaceCss,
        /\.brain-viewer-workspace \.brain-canvas-container\s*\{[^}]*grid-column:\s*2;/,
    );
});

test("left layer shelf uses the same Morandi surfaces in both themes", () => {
    assert.match(workspaceCss, /\.layer-toggle-panel\s*\{[^}]*background:\s*var\(--workspace-surface-soft\);/);
    assert.match(workspaceCss, /\.layer-toggle-button\.active\s*\{[^}]*background:\s*var\(--workspace-accent-soft\);/);
    assert.match(workspaceCss, /html\[data-theme="dark"\][^}]*\.layer-toggle-panel/);
});

test("left layer shelf keeps its actions visible while anatomy layers scroll", () => {
    assert.match(brainViewerSource, /className="layer-toggle-section anatomy-layer-section"/);
    assert.match(
        workspaceCss,
        /\.analysis-page\.neuroflow-analysis \.brain-viewer-workspace \.anatomy-layer-section\s*\{[^}]*flex:\s*1 1 auto;[^}]*grid-template-rows:\s*minmax\(0, 1fr\);/,
    );
    assert.match(
        workspaceCss,
        /\.analysis-page\.neuroflow-analysis \.brain-viewer-workspace \.anatomy-layer-section \.mask-layer-groups\s*\{[^}]*min-height:\s*0;[^}]*overflow-y:\s*auto;[^}]*overscroll-behavior-y:\s*contain;/,
    );
});
