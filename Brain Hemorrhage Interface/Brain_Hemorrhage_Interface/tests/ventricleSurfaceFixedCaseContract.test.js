import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
    buildLateralVentricleVolumeReportRows,
    buildVentricleVolumeReportRows,
} from "../src/utils/pdfExport.js";
import {
    formatVentricleSurfaceAreaMm2,
    getLateralVentricleVolumePresentation,
    getVentricleVolumePresentation,
} from "../src/utils/ventricleVolumePresentation.js";


const summaryUrl = new URL(
    "../../../docs/validation/artifacts/ventricle-surface-area-2026-10-19/summary.json",
    import.meta.url,
);
const summary = JSON.parse(readFileSync(summaryUrl, "utf8"));

const GROUPS = [
    {
        field: "lateral_ventricle_volume_estimate",
        structures: ["left_lateral_ventricle", "right_lateral_ventricle"],
        presentation: getLateralVentricleVolumePresentation,
        pdfRows: buildLateralVentricleVolumeReportRows,
    },
    {
        field: "third_fourth_ventricle_volume_estimate",
        structures: ["third_ventricle", "fourth_ventricle"],
        presentation: getVentricleVolumePresentation,
        pdfRows: buildVentricleVolumeReportRows,
    },
];


test("fixed thin/thick persisted measurements match analysis-page and PDF output", () => {
    assert.deepEqual(summary.cases.map(({ case_id: caseId }) => caseId), [
        "thin_0_625mm",
        "thick_5_000mm",
    ]);

    for (const fixedCase of summary.cases) {
        const analysis = fixedCase.delivery_contract.persisted_report.analysis;
        for (const group of GROUPS) {
            const persisted = analysis[group.field];
            const page = group.presentation(persisted, "en");
            const pdf = group.pdfRows(persisted, false);
            const expectedTotal = formatVentricleSurfaceAreaMm2(
                persisted.surface_area_estimate.total.surface_area_mm2,
            );

            assert.equal(page.surfaceAreaAvailable, true, fixedCase.case_id);
            assert.equal(
                page.totals.find(({ key }) => key === "surface_area").formatted,
                expectedTotal,
                fixedCase.case_id,
            );
            assert.equal(pdf[3][1], expectedTotal, fixedCase.case_id);

            group.structures.forEach((structureKey, index) => {
                const expected = formatVentricleSurfaceAreaMm2(
                    persisted.surface_area_estimate[structureKey].surface_area_mm2,
                );
                assert.equal(
                    page.structures.find(({ key }) => key === structureKey).surfaceArea,
                    expected,
                    `${fixedCase.case_id}:${structureKey}`,
                );
                assert.ok(
                    pdf[index + 4][1].endsWith(expected),
                    `${fixedCase.case_id}:${structureKey}`,
                );
            });
        }
    }
});
