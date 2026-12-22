import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { buildIntracranialVolumeReportRows } from "../src/utils/pdfExport.js";
import { getIntracranialVolumePresentation } from "../src/utils/intracranialVolumePresentation.js";


const artifactDirectory = new URL(
    "../../../docs/validation/artifacts/intracranial-volume-2026-10-22/",
    import.meta.url,
);
const summary = JSON.parse(readFileSync(new URL("summary.json", artifactDirectory), "utf8"));


test("fixed thin/thick intracranial measurements match analysis-page and PDF output", () => {
    assert.deepEqual(summary.cases.map(({ case_id: caseId }) => caseId), [
        "case4_thin_0_632mm",
        "case4_controlled_thick_5_000mm",
    ]);

    for (const caseSummary of summary.cases) {
        const fixedCase = JSON.parse(readFileSync(
            new URL(`${caseSummary.case_id}_metrics.json`, artifactDirectory),
            "utf8",
        ));
        const estimate = fixedCase.after.intracranial_volume_estimate;
        const page = getIntracranialVolumePresentation(estimate, "en");
        const pdf = buildIntracranialVolumeReportRows(estimate, false);

        assert.equal(page.available, true, caseSummary.case_id);
        assert.equal(page.ratioAvailable, true, caseSummary.case_id);
        assert.equal(
            page.rawRatio,
            caseSummary.ratio,
            `${caseSummary.case_id}:raw-ratio`,
        );
        assert.equal(
            pdf[0][1],
            `${page.metrics[0].formatted} / ${page.metrics[0].detail}`,
            `${caseSummary.case_id}:intracranial-format`,
        );
        assert.equal(
            pdf[1][1],
            `${page.metrics[1].formatted} / ${page.metrics[1].detail}`,
            `${caseSummary.case_id}:ventricle-format`,
        );
        assert.equal(
            pdf[2][1],
            `${page.metrics[2].formatted} (raw ratio ${caseSummary.ratio.toFixed(6)})`,
            `${caseSummary.case_id}:ratio-format`,
        );
    }
});
