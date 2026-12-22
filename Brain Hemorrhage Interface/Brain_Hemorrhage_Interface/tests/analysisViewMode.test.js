import assert from "node:assert/strict";
import test from "node:test";

import {
    getAnalysisViewPresentation,
    selectAnalysisViewMode,
    toggleAnalysisViewMode,
} from "../src/utils/analysisViewMode.js";


test("defaults to a dual view with both viewers and telemetry visible", () => {
    assert.deepEqual(getAnalysisViewPresentation(), {
        mode: "split",
        modelVisible: true,
        sliceVisible: true,
        telemetryVisible: true,
        focusClass: "",
    });
});

test("selects either viewer directly and exposes only the focused workspace", () => {
    const modelMode = selectAnalysisViewMode("split", "model");
    const sliceMode = selectAnalysisViewMode(modelMode, "slice");

    assert.deepEqual(getAnalysisViewPresentation(modelMode), {
        mode: "model",
        modelVisible: true,
        sliceVisible: false,
        telemetryVisible: false,
        focusClass: "is-focused focus-model",
    });
    assert.deepEqual(getAnalysisViewPresentation(sliceMode), {
        mode: "slice",
        modelVisible: false,
        sliceVisible: true,
        telemetryVisible: false,
        focusClass: "is-focused focus-slice",
    });
});

test("keeps the legacy viewer button behavior: focus once and restore on the second click", () => {
    assert.equal(toggleAnalysisViewMode("split", "model"), "model");
    assert.equal(toggleAnalysisViewMode("model", "model"), "split");
    assert.equal(toggleAnalysisViewMode("model", "slice"), "slice");
    assert.equal(toggleAnalysisViewMode("slice", "slice"), "split");
});

test("ignores unknown mode requests and falls back safely from an invalid current mode", () => {
    assert.equal(selectAnalysisViewMode("model", "unknown"), "model");
    assert.equal(toggleAnalysisViewMode("slice", "unknown"), "slice");
    assert.equal(selectAnalysisViewMode("unknown", "also-unknown"), "split");
});
