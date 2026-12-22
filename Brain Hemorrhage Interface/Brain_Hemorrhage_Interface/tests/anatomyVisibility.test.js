import assert from "node:assert/strict";
import test from "node:test";

import {
    defaultVisibleAnatomyKeys,
    toggleAnatomyVisibilityKey,
    toggleLayerVisible,
} from "../src/utils/anatomyVisibility.js";
import { getAnatomyColor } from "../src/utils/anatomyColors.js";

const evidenceLayers = [
    { key: "theoretical_midline_plane", default_enabled: true },
    { key: "midline_shift_measurement", default_enabled: true },
];

test("midline review layers are independently visible by default", () => {
    const visible = defaultVisibleAnatomyKeys(evidenceLayers);

    assert.deepEqual(visible, [
        "theoretical_midline_plane",
        "midline_shift_measurement",
    ]);
    assert.deepEqual(
        toggleAnatomyVisibilityKey(visible, "theoretical_midline_plane"),
        ["midline_shift_measurement"],
    );
    assert.deepEqual(
        toggleAnatomyVisibilityKey(visible, "midline_shift_measurement"),
        ["theoretical_midline_plane"],
    );
});

test("disabled anatomy layers stay hidden until independently toggled", () => {
    const hiddenByDefault = defaultVisibleAnatomyKeys([
        ...evidenceLayers,
        { key: "optional_layer", default_enabled: false },
    ]);

    assert.deepEqual(hiddenByDefault, [
        "theoretical_midline_plane",
        "midline_shift_measurement",
    ]);
    assert.deepEqual(
        toggleAnatomyVisibilityKey(hiddenByDefault, "optional_layer"),
        [
            "theoretical_midline_plane",
            "midline_shift_measurement",
            "optional_layer",
        ],
    );
});

test("3D hemorrhage-mask visibility toggles independently from anatomy layers", () => {
    const anatomyVisible = defaultVisibleAnatomyKeys(evidenceLayers);

    assert.equal(toggleLayerVisible(true), false);
    assert.equal(toggleLayerVisible(false), true);
    assert.deepEqual(anatomyVisible, [
        "theoretical_midline_plane",
        "midline_shift_measurement",
    ]);
});

test("blood-restored third and fourth ventricles are distinct opt-in layers", () => {
    const restoredLayers = [
        { key: "blood_restored_third_ventricle", default_enabled: false },
        { key: "blood_restored_fourth_ventricle", default_enabled: false },
    ];

    assert.deepEqual(defaultVisibleAnatomyKeys([...evidenceLayers, ...restoredLayers]), [
        "theoretical_midline_plane",
        "midline_shift_measurement",
    ]);
    assert.equal(getAnatomyColor(restoredLayers[0]), "#2dd4bf");
    assert.equal(getAnatomyColor(restoredLayers[1]), "#14b8a6");
});

test("blood-restored lateral ventricles and their hemorrhage evidence are opt-in layers", () => {
    const restoredLayers = [
        { key: "blood_restored_left_lateral_ventricle", default_enabled: false, color: "#a78bfa" },
        { key: "blood_restored_right_lateral_ventricle", default_enabled: false, color: "#fb7185" },
        { key: "blood_restored_lateral_ventricle_hemorrhage", default_enabled: false, color: "#ef4444" },
    ];

    assert.deepEqual(defaultVisibleAnatomyKeys([...evidenceLayers, ...restoredLayers]), [
        "theoretical_midline_plane",
        "midline_shift_measurement",
    ]);
    assert.deepEqual(restoredLayers.map(getAnatomyColor), ["#a78bfa", "#fb7185", "#ef4444"]);
});

test("Evans numerator and denominator markers are separate opt-in layers", () => {
    const measurementLayers = [
        { key: "evans_anterior_horn_measurement", default_enabled: false },
        { key: "evans_intracranial_width_measurement", default_enabled: false },
    ];
    const visible = defaultVisibleAnatomyKeys([...evidenceLayers, ...measurementLayers]);

    assert.equal(visible.includes("evans_anterior_horn_measurement"), false);
    assert.equal(visible.includes("evans_intracranial_width_measurement"), false);
    const withAnterior = toggleAnatomyVisibilityKey(visible, measurementLayers[0].key);
    assert.equal(withAnterior.includes("evans_anterior_horn_measurement"), true);
    assert.equal(withAnterior.includes("evans_intracranial_width_measurement"), false);
    assert.deepEqual(measurementLayers.map(getAnatomyColor), ["#f59e0b", "#22c55e"]);
});
