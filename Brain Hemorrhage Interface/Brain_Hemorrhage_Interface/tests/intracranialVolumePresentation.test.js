import test from "node:test";
import assert from "node:assert/strict";

import {
    getIntracranialVolumePresentation,
} from "../src/utils/intracranialVolumePresentation.js";


const availableEstimate = {
    available: true,
    method: "brain_mask_2mm_physical_dilation_excluding_skull",
    volume_ml: 1440,
    volume_mm3: 1440000,
    reconstructed_ventricle_ratio: {
        available: true,
        ventricle_volume_ml: 14.256,
        ventricle_volume_mm3: 14256,
        ratio: 0.0099,
        percentage: 0.99,
    },
};


test("presents intracranial volume and the unrounded reconstructed ventricle ratio", () => {
    const presentation = getIntracranialVolumePresentation(availableEstimate, "zh-TW");

    assert.equal(presentation.available, true);
    assert.equal(presentation.title, "顱內容積與重建腦室占比估計");
    assert.equal(presentation.metrics[0].formatted, "1,440.0 mL");
    assert.equal(presentation.metrics[0].detail, "1,440,000 mm³");
    assert.equal(presentation.metrics[1].formatted, "14.26 mL");
    assert.equal(presentation.metrics[2].formatted, "0.990%");
    assert.equal(presentation.metrics[2].detail, "原始比例 0.009900");
    assert.equal(presentation.rawRatio, 0.0099);
    assert.match(presentation.researchNote, /研究性估計/);
});


test("keeps valid intracranial volume visible when only the ratio is unavailable", () => {
    const presentation = getIntracranialVolumePresentation({
        ...availableEstimate,
        reconstructed_ventricle_ratio: {
            available: false,
            reason: "missing_reconstructed_lateral_ventricle",
        },
    }, "en-US");

    assert.equal(presentation.available, true);
    assert.equal(presentation.ratioAvailable, false);
    assert.equal(presentation.metrics[0].formatted, "1,440.0 mL");
    assert.equal(presentation.metrics[2].formatted, "Unavailable");
    assert.match(presentation.ratioReason, /left and right lateral/i);
});


test("explains a fail-closed intracranial estimate without fabricating zero", () => {
    const presentation = getIntracranialVolumePresentation({
        available: false,
        reason: "incomplete_cranial_coverage",
    }, "zh-TW");

    assert.equal(presentation.available, false);
    assert.deepEqual(presentation.metrics, []);
    assert.match(presentation.reason, /影像邊界/);
});
