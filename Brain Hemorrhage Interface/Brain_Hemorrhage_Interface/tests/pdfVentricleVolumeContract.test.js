import test from "node:test";
import assert from "node:assert/strict";

import {
    buildEvansIndexReportRows,
    buildIntracranialVolumeReportRows,
    buildLateralVentricleVolumeReportRows,
    buildVentricleVolumeReportRows,
    formatEvansUnavailableReasonForPdf,
    formatVentricleSurfaceAreaForPdf,
    formatVentricleUnavailableReasonForPdf,
    formatVentricleVolumePairForPdf,
} from "../src/utils/pdfExport.js";


const details = (ventricle, hemorrhage, csf) => ({
    ventricle_volume_ml: ventricle / 1000,
    ventricle_volume_mm3: ventricle,
    intraventricular_hemorrhage_volume_ml: hemorrhage / 1000,
    intraventricular_hemorrhage_volume_mm3: hemorrhage,
    csf_volume_ml: csf / 1000,
    csf_volume_mm3: csf,
});


test("PDF volume rows keep the shared total and per-structure contract", () => {
    const estimate = {
        available: true,
        surface_area_estimate: {
            available: true,
            total: { available: true, surface_area_mm2: 812.25 },
            third_ventricle: { available: true, surface_area_mm2: 312.5 },
            fourth_ventricle: { available: true, surface_area_mm2: 504.75 },
        },
        total: details(3250, 125, 3125),
        third_ventricle: details(1250, 125, 1125),
        fourth_ventricle: details(2000, 0, 2000),
    };

    const rows = buildVentricleVolumeReportRows(estimate, true);

    assert.equal(rows.length, 6);
    assert.deepEqual(rows.map(([label]) => label), [
        "三／四腦室重建體積（總計）",
        "腦室內血塊體積估計（總計）",
        "腦脊髓液體積估計（總計）",
        "腦室網格表面積估計（聯集外表面）",
        "第三腦室：重建／血塊／腦脊髓液／表面積",
        "第四腦室：重建／血塊／腦脊髓液／表面積",
    ]);
    assert.equal(rows[0][1], "3.250 mL / 3,250.0 mm³");
    assert.equal(rows[3][1], "812.3 mm²");
    assert.match(rows[4][1], /0.125 mL \/ 125.0 mm³/);
    assert.match(rows[4][1], /312.5 mm²/);
    assert.equal(formatVentricleVolumePairForPdf(null, "ventricle"), "-");
    assert.equal(formatVentricleSurfaceAreaForPdf(null), "-");
});

test("PDF omits measurement rows for an unavailable estimate", () => {
    assert.deepEqual(buildVentricleVolumeReportRows({ available: false }, false), []);
    assert.deepEqual(buildLateralVentricleVolumeReportRows({ available: false }, false), []);
    assert.equal(
        formatVentricleUnavailableReasonForPdf("totalsegmentator_unavailable", false),
        "Unavailable: TotalSegmentator is unavailable.",
    );
    assert.equal(
        formatVentricleUnavailableReasonForPdf("totalsegmentator_unavailable", true),
        "不可用: TotalSegmentator 目前不可用。",
    );
});

test("PDF includes left, right, and total lateral ventricle estimates", () => {
    const estimate = {
        available: true,
        surface_area_estimate: {
            available: true,
            total: { available: true, surface_area_mm2: 2100 },
            left_lateral_ventricle: { available: true, surface_area_mm2: 1000 },
            right_lateral_ventricle: { available: true, surface_area_mm2: 1100 },
        },
        total: details(11000, 750, 10250),
        left_lateral_ventricle: details(5000, 500, 4500),
        right_lateral_ventricle: details(6000, 250, 5750),
    };

    const rows = buildLateralVentricleVolumeReportRows(estimate, true);

    assert.equal(rows.length, 6);
    assert.deepEqual(rows.map(([label]) => label), [
        "左右側腦室重建體積（總計）",
        "側腦室內血塊體積估計（總計）",
        "側腦室腦脊髓液體積估計（總計）",
        "左右側腦室網格表面積估計（聯集外表面）",
        "左側腦室：重建／血塊／腦脊髓液／表面積",
        "右側腦室：重建／血塊／腦脊髓液／表面積",
    ]);
    assert.equal(rows[0][1], "11.000 mL / 11,000.0 mm³");
    assert.equal(rows[3][1], "2,100.0 mm²");
    assert.match(rows[5][1], /0.250 mL \/ 250.0 mm³/);
    assert.match(rows[5][1], /1,100.0 mm²/);
});

test("PDF reports an unavailable surface without dropping valid volume rows", () => {
    const estimate = {
        available: true,
        total: details(3250, 125, 3125),
        third_ventricle: details(1250, 125, 1125),
        fourth_ventricle: details(2000, 0, 2000),
        surface_area_estimate: {
            available: false,
            reason: "mask_touches_volume_boundary",
        },
    };

    const rows = buildVentricleVolumeReportRows(estimate, false);

    assert.equal(rows[0][1], "3.250 mL / 3,250.0 mm³");
    assert.equal(rows[3][0], "Ventricle mesh surface area estimate (union exterior)");
    assert.match(rows[3][1], /Unavailable: The mask touches the source image boundary/);
});

test("PDF keeps intracranial volume and raw ratio in the shared contract", () => {
    const rows = buildIntracranialVolumeReportRows({
        available: true,
        volume_ml: 1440,
        volume_mm3: 1440000,
        reconstructed_ventricle_ratio: {
            available: true,
            ventricle_volume_ml: 14.256,
            ventricle_volume_mm3: 14256,
            ratio: 0.0099,
            percentage: 0.99,
        },
    }, true);

    assert.deepEqual(rows.map(([label]) => label), [
        "顱內容積估計",
        "四腦室重建聯集體積",
        "重建腦室－顱內容積比",
    ]);
    assert.equal(rows[0][1], "1,440.0 mL / 1,440,000 mm³");
    assert.equal(rows[1][1], "14.26 mL / 14,256 mm³");
    assert.equal(rows[2][1], "0.990%（原始比例 0.009900）");
});

test("PDF preserves intracranial volume when only the ratio is unavailable", () => {
    const rows = buildIntracranialVolumeReportRows({
        available: true,
        volume_ml: 1440,
        volume_mm3: 1440000,
        reconstructed_ventricle_ratio: {
            available: false,
            reason: "missing_reconstructed_lateral_ventricle",
        },
    }, false);

    assert.equal(rows[0][1], "1,440.0 mL / 1,440,000 mm³");
    assert.match(rows[2][1], /Unavailable/);
    assert.match(rows[2][1], /left and right lateral/i);
});

test("PDF keeps Evans numerator denominator range and raw ratio in one contract", () => {
    const rows = buildEvansIndexReportRows({
        available: true,
        anterior_horn_width: {
            width_mm: 36,
            source_slice_index: 17,
            anterior_fraction: 0.3,
            inferior_exclusion_fraction: 0.15,
        },
        intracranial_width: {
            width_mm: 120,
            source_slice_index: 13,
            range_description: "complete_intracranial_space",
        },
        ratio: 0.3,
        diagnostic_classification: null,
    }, true);

    assert.deepEqual(rows, [
        ["腦室前角寬度估計", "36.00 mm（軸位切片 18；前方 30%，排除最低 15%）"],
        ["顱內最大橫向寬度估計", "120.00 mm（軸位切片 14；完整顱內空間）"],
        ["三維 Evans index 估計", "0.3000"],
    ]);
});

test("Evans unavailable reasons use the Evans measurement vocabulary", () => {
    assert.equal(
        formatEvansUnavailableReasonForPdf("no_bilateral_anterior_horn_slice", false),
        "Unavailable: No same axial slice contains both filtered anterior horns.",
    );
    assert.equal(
        formatEvansUnavailableReasonForPdf("missing_intracranial_mask", true),
        "不可用: 缺少完整顱內空間遮罩",
    );
    assert.equal(
        formatEvansUnavailableReasonForPdf("missing_brain_mask", false),
        "Unavailable: TotalSegmentator did not provide a valid brain mask.",
    );
    assert.match(
        formatEvansUnavailableReasonForPdf("future_explicit_reason", false),
        /future_explicit_reason/,
    );
});
