import assert from "node:assert/strict";
import test from "node:test";

import {
    getMidlineShiftPresentation,
    resolveSliceNavigationRequest,
} from "../src/utils/midlineShiftPresentation.js";


test("formats the measured value, direction, source slice and warnings", () => {
    const presentation = getMidlineShiftPresentation({
        available: true,
        version: "falx-plane-v3",
        max_distance_mm: 4.257,
        direction: "left",
        p95_distance_mm: 3.901,
        source_slice_index: 18,
        warnings: ["透明隔遮罩包含多個不連續區塊；量測仍納入全部區塊。"],
        theoretical_midline_plane: {
            source: "totalsegmentator_venous_sinuses_dural_folds_falx_proxy",
            normal_physical_xyz: [0.998, 0.062, 0.002],
            inlier_fraction: 0.82,
            residual_p95_mm: 1.2,
            anterior_posterior_span_mm: 120,
            superior_inferior_span_mm: 64,
        },
    }, "zh-TW");

    assert.equal(presentation.value, "4.26 mm");
    assert.equal(presentation.direction, "向左偏移");
    assert.equal(presentation.p95, "P95 3.90 mm");
    assert.equal(presentation.slice, "第 19 張 axial 切片");
    assert.deepEqual(presentation.warnings, [
        "透明隔遮罩包含多個不連續區塊；量測仍納入全部區塊。",
    ]);
    assert.deepEqual(presentation.quality, [
        "來源：TotalSegmentator 靜脈竇／硬腦膜褶的大腦鐮候選區",
        "平面法線（病人左／後／上）0.998／0.062／0.002",
        "穩定支撐 82%",
        "擬合殘差 P95 1.20 mm",
        "支撐跨度 120.0 × 64.0 mm",
    ]);
});

test("does not present a legacy value as a new flat-plane measurement", () => {
    const presentation = getMidlineShiftPresentation({
        available: true,
        version: "bony-midline-v1",
        max_distance_mm: 4.36,
        direction: "left",
        warnings: [],
    }, "zh-TW");

    assert.equal(presentation.available, false);
    assert.equal(presentation.value, "無法量測");
    assert.equal(presentation.direction, "這是舊中線結果，請重新建立 3D 理論中線平面");
});

test("keeps unavailable measurements explicit instead of inventing a value", () => {
    const presentation = getMidlineShiftPresentation({
        available: false,
        reason: "missing_septum_pellucidum_mask",
        warnings: [],
    }, "zh-TW");

    assert.equal(presentation.value, "無法量測");
    assert.equal(presentation.direction, "缺少透明隔遮罩");
    assert.equal(presentation.slice, null);
    assert.equal(presentation.p95, null);
    assert.deepEqual(presentation.quality, []);
});

test("explains geometry mismatch and identifies affected inputs", () => {
    const presentation = getMidlineShiftPresentation({
        available: false,
        reason: "input_geometry_mismatch",
        geometry_mismatch_keys: ["skull", "septum_pellucidum"],
        warnings: [],
    }, "zh-TW");

    assert.equal(presentation.direction, "輸入遮罩與來源 CT 幾何不一致");
    assert.deepEqual(presentation.warnings, [
        "幾何不一致的輸入：skull、septum_pellucidum",
    ]);
});

test("explains why a 3D falx plane is unavailable without falling back", () => {
    const presentation = getMidlineShiftPresentation({
        available: false,
        reason: "insufficient_superior_inferior_span",
        warnings: [],
    }, "zh-TW");

    assert.equal(presentation.value, "無法量測");
    assert.equal(presentation.direction, "大腦鐮候選區的上下高度不足，無法建立 3D 中線平面");
});

test("explains when the mathematical plane cannot be rendered consistently in 3D", () => {
    const presentation = getMidlineShiftPresentation({
        available: false,
        reason: "midline_plane_rendering_failed",
        warnings: [],
    }, "zh-TW");

    assert.equal(presentation.value, "無法量測");
    assert.equal(presentation.direction, "理論中線平面無法建立為完整 3D 平面");
});

test("explains when raw falx support is too thick or split laterally", () => {
    const chinese = getMidlineShiftPresentation({
        available: false,
        reason: "excessive_falx_support_thickness",
        warnings: [],
    }, "zh-TW");
    const english = getMidlineShiftPresentation({
        available: false,
        reason: "excessive_falx_support_thickness",
        warnings: [],
    }, "en");

    assert.equal(chinese.direction, "大腦鐮候選區太厚或左右分離，無法建立可靠平面");
    assert.equal(
        english.direction,
        "Falx-proxy support is too thick or split laterally for a reliable plane",
    );
});

test("ignores a maximum-slice request that belongs to another source", () => {
    assert.equal(
        resolveSliceNavigationRequest(
            { sourceId: "case-a.nii.gz", index: 18 },
            "case-b.nii.gz",
            36,
        ),
        null,
    );
    assert.equal(
        resolveSliceNavigationRequest(
            { sourceId: "case-a.nii.gz", index: 18 },
            "case-a.nii.gz",
            36,
        ),
        18,
    );
});
