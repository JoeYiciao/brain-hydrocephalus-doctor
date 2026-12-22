import test from "node:test";
import assert from "node:assert/strict";

import {
    buildEvansSliceNavigationRequest,
    getEvansIndexPresentation,
    selectEvansIndexEstimate,
} from "../src/utils/evansIndexPresentation.js";


const availableEstimate = {
    available: true,
    method: "same_axial_slice_plane_distance_ratio",
    version: "evans_index_v1",
    anterior_horn_width: {
        source: "blood_restored_lateral_ventricles",
        source_slice_index: 17,
        left_distance_mm: 18.5,
        right_distance_mm: 17.5,
        width_mm: 36,
        anterior_fraction: 0.3,
        inferior_exclusion_fraction: 0.15,
    },
    intracranial_width: {
        source: "intracranial_volume_v1_mask",
        source_slice_index: 13,
        left_distance_mm: 61,
        right_distance_mm: 59,
        width_mm: 120,
        range_description: "complete_intracranial_space",
    },
    ratio: 0.3,
    diagnostic_classification: null,
    warnings: [],
};


test("presents traceable Evans measurements without diagnostic classification", () => {
    const presentation = getEvansIndexPresentation(availableEstimate, "zh-TW");

    assert.equal(presentation.available, true);
    assert.equal(presentation.title, "三維 Evans index 估計");
    assert.equal(presentation.metrics[0].formatted, "36.00 mm");
    assert.match(presentation.metrics[0].detail, /前方 30%/);
    assert.equal(presentation.metrics[1].formatted, "120.00 mm");
    assert.match(presentation.metrics[1].detail, /完整顱內空間/);
    assert.equal(presentation.metrics[2].formatted, "0.3000");
    assert.equal(presentation.diagnosticClassification, null);
    assert.doesNotMatch(presentation.researchNote, /正常|異常|診斷為/);
});


test("builds separate axial navigation requests for numerator and denominator", () => {
    assert.deepEqual(
        buildEvansSliceNavigationRequest(availableEstimate, "anterior_horn", "case.nii.gz", 4),
        {
            sourceId: "case.nii.gz",
            axis: "z",
            index: 17,
            anatomyKey: "evans_anterior_horn_measurement",
            token: 5,
        },
    );
    assert.deepEqual(
        buildEvansSliceNavigationRequest(availableEstimate, "intracranial", "case.nii.gz", 5),
        {
            sourceId: "case.nii.gz",
            axis: "z",
            index: 13,
            anatomyKey: "evans_intracranial_width_measurement",
            token: 6,
        },
    );
});


test("explains a fail-closed estimate without fabricating zero", () => {
    const presentation = getEvansIndexPresentation({
        available: false,
        reason: "no_bilateral_anterior_horn_slice",
    }, "en-US");

    assert.equal(presentation.available, false);
    assert.deepEqual(presentation.metrics, []);
    assert.match(presentation.reason, /same axial slice/i);
});


test("selects one persisted Evans contract for analysis and report consumers", () => {
    assert.equal(
        selectEvansIndexEstimate({
            result: {
                anatomy_status: { evans_index_estimate: availableEstimate },
            },
        }),
        availableEstimate,
    );
    assert.equal(selectEvansIndexEstimate({ result: {} }), null);
});


test("preserves upstream unavailable reasons in user-facing Evans evidence", () => {
    assert.equal(
        getEvansIndexPresentation({
            available: false,
            reason: "totalsegmentator_unavailable",
        }, "en-US").reason,
        "TotalSegmentator is unavailable.",
    );
    assert.equal(
        getEvansIndexPresentation({
            available: false,
            reason: "missing_venous_sinuses_mask",
        }, "zh-TW").reason,
        "缺少靜脈竇／大腦鐮候選遮罩",
    );
    assert.match(
        getEvansIndexPresentation({
            available: false,
            reason: "future_explicit_reason",
        }, "en-US").reason,
        /future_explicit_reason/,
    );
});
