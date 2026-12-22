import test from "node:test";
import assert from "node:assert/strict";

import {
    formatVentricleSurfaceAreaMm2,
    formatVentricleVolumeMl,
    getLateralVentricleVolumePresentation,
    getVentricleVolumePresentation,
} from "../src/utils/ventricleVolumePresentation.js";


test("presents volume and surface totals with per-ventricle details", () => {
    const status = {
        available: true,
        surface_area_estimate: {
            available: true,
            total: { available: true, surface_area_mm2: 812.25, aggregation: "union_exterior" },
            third_ventricle: { available: true, surface_area_mm2: 312.5 },
            fourth_ventricle: { available: true, surface_area_mm2: 504.75 },
        },
        total: {
            ventricle_volume_ml: 3.25,
            ventricle_volume_mm3: 3250,
            intraventricular_hemorrhage_volume_ml: 0.125,
            intraventricular_hemorrhage_volume_mm3: 125,
            csf_volume_ml: 3.125,
            csf_volume_mm3: 3125,
        },
        third_ventricle: {
            ventricle_volume_ml: 1.25,
            ventricle_volume_mm3: 1250,
            intraventricular_hemorrhage_volume_ml: 0.125,
            intraventricular_hemorrhage_volume_mm3: 125,
            csf_volume_ml: 1.125,
            csf_volume_mm3: 1125,
        },
        fourth_ventricle: {
            ventricle_volume_ml: 2,
            ventricle_volume_mm3: 2000,
            intraventricular_hemorrhage_volume_ml: 0,
            intraventricular_hemorrhage_volume_mm3: 0,
            csf_volume_ml: 2,
            csf_volume_mm3: 2000,
        },
        warnings: [],
    };

    const presentation = getVentricleVolumePresentation(status, "zh-TW");

    assert.equal(presentation.available, true);
    assert.deepEqual(
        presentation.totals.map((item) => item.formatted),
        ["3.25 mL", "0.125 mL", "3.13 mL", "812.3 mm²"],
    );
    assert.equal(presentation.totals[0].formattedMm3, "3,250 mm³");
    assert.equal(presentation.structures[0].hemorrhage, "0.125 mL / 125 mm³");
    assert.equal(presentation.structures[1].csf, "2.00 mL / 2,000 mm³");
    assert.equal(presentation.structures[0].surfaceArea, "312.5 mm²");
    assert.equal(presentation.surfaceAreaAvailable, true);
    assert.match(presentation.researchNote, /研究性估計/);
});

test("maps unavailable reasons without fabricating volumes", () => {
    const presentation = getVentricleVolumePresentation(
        { available: false, reason: "totalsegmentator_output_geometry_mismatch" },
        "en-US",
    );

    assert.equal(presentation.available, false);
    assert.match(presentation.reason, /geometry/);
    assert.deepEqual(presentation.totals.map((item) => item.volumeMl), [0, 0, 0]);
    assert.equal(formatVentricleVolumeMl(Number.NaN), "0.000 mL");
    assert.equal(formatVentricleSurfaceAreaMm2(Number.NaN), "-");
});

test("presents left, right, and total lateral ventricle estimates", () => {
    const details = (ventricle, hemorrhage, csf) => ({
        ventricle_volume_ml: ventricle / 1000,
        ventricle_volume_mm3: ventricle,
        intraventricular_hemorrhage_volume_ml: hemorrhage / 1000,
        intraventricular_hemorrhage_volume_mm3: hemorrhage,
        csf_volume_ml: csf / 1000,
        csf_volume_mm3: csf,
    });
    const presentation = getLateralVentricleVolumePresentation({
        available: true,
        surface_area_estimate: {
            available: true,
            total: { available: true, surface_area_mm2: 2100, aggregation: "union_exterior" },
            left_lateral_ventricle: { available: true, surface_area_mm2: 1000 },
            right_lateral_ventricle: { available: true, surface_area_mm2: 1100 },
        },
        total: details(11000, 750, 10250),
        left_lateral_ventricle: details(5000, 500, 4500),
        right_lateral_ventricle: details(6000, 250, 5750),
    }, "zh-TW");

    assert.equal(presentation.title, "左右側腦室體積與表面積估計");
    assert.deepEqual(
        presentation.structures.map((item) => item.label),
        ["左側腦室", "右側腦室"],
    );
    assert.deepEqual(
        presentation.totals.map((item) => item.formatted),
        ["11.0 mL", "0.750 mL", "10.3 mL", "2,100.0 mm²"],
    );
    assert.equal(presentation.structures[0].hemorrhage, "0.500 mL / 500 mm³");
    assert.equal(presentation.structures[1].surfaceArea, "1,100.0 mm²");
});

test("keeps valid volumes visible when only surface area is unavailable", () => {
    const details = (ventricle, hemorrhage, csf) => ({
        ventricle_volume_ml: ventricle / 1000,
        ventricle_volume_mm3: ventricle,
        intraventricular_hemorrhage_volume_ml: hemorrhage / 1000,
        intraventricular_hemorrhage_volume_mm3: hemorrhage,
        csf_volume_ml: csf / 1000,
        csf_volume_mm3: csf,
    });
    const presentation = getLateralVentricleVolumePresentation({
        available: true,
        total: details(11000, 750, 10250),
        left_lateral_ventricle: details(5000, 500, 4500),
        right_lateral_ventricle: details(6000, 250, 5750),
        surface_area_estimate: {
            available: false,
            reason: "mask_touches_volume_boundary",
        },
    }, "zh-TW");

    assert.equal(presentation.available, true);
    assert.equal(presentation.surfaceAreaAvailable, false);
    assert.equal(presentation.totals[0].formatted, "11.0 mL");
    assert.equal(presentation.totals[3].formatted, "不可用");
    assert.match(presentation.surfaceAreaReason, /影像邊界/);
});

test("explains a fail-closed lateral estimate without showing missing-side volumes", () => {
    const presentation = getLateralVentricleVolumePresentation({
        available: false,
        reason: "missing_reconstructed_lateral_ventricle",
        warnings: ["right_lateral_ventricle_not_segmented"],
    }, "en-US");

    assert.equal(presentation.available, false);
    assert.match(presentation.reason, /both left and right/i);
    assert.deepEqual(presentation.warnings, ["right_lateral_ventricle_not_segmented"]);
});
