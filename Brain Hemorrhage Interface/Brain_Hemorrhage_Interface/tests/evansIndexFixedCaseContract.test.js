import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
    buildEvansSliceNavigationRequest,
    getEvansIndexPresentation,
} from "../src/utils/evansIndexPresentation.js";
import { buildEvansIndexReportRows } from "../src/utils/pdfExport.js";


const artifactDirectory = new URL(
    "../../../docs/validation/artifacts/evans-index-2026-10-24/",
    import.meta.url,
);
const summary = JSON.parse(readFileSync(new URL("summary.json", artifactDirectory), "utf8"));


test("fixed thin/thick Evans measurements match analysis, navigation, and PDF output", () => {
    assert.equal(summary.all_invariants_passed, true);
    assert.deepEqual(summary.cases.map(({ case_id: caseId }) => caseId), [
        "case4_thin_0_632mm",
        "case4_controlled_thick_5_000mm",
    ]);

    for (const caseSummary of summary.cases) {
        const fixedCase = JSON.parse(readFileSync(
            new URL(`${caseSummary.case_id}_metrics.json`, artifactDirectory),
            "utf8",
        ));
        const estimate = fixedCase.after.evans_index_estimate;
        const page = getEvansIndexPresentation(estimate, "en");
        const pdf = buildEvansIndexReportRows(estimate, false);
        const anteriorNavigation = buildEvansSliceNavigationRequest(
            estimate,
            "anterior_horn",
            caseSummary.case_id,
            0,
        );
        const intracranialNavigation = buildEvansSliceNavigationRequest(
            estimate,
            "intracranial",
            caseSummary.case_id,
            1,
        );

        assert.equal(page.available, true, caseSummary.case_id);
        assert.equal(page.metrics[0].formatted, `${caseSummary.anterior_horn_width_mm.toFixed(2)} mm`);
        assert.equal(page.metrics[1].formatted, `${caseSummary.intracranial_width_mm.toFixed(2)} mm`);
        assert.equal(page.metrics[2].formatted, caseSummary.ratio.toFixed(4));
        assert.equal(pdf[2][1], page.metrics[2].formatted);
        assert.equal(anteriorNavigation.index, caseSummary.anterior_horn_slice);
        assert.equal(intracranialNavigation.index, caseSummary.intracranial_slice);
        assert.equal(anteriorNavigation.anatomyKey, "evans_anterior_horn_measurement");
        assert.equal(intracranialNavigation.anatomyKey, "evans_intracranial_width_measurement");
        assert.equal(estimate.diagnostic_classification, null);
    }
});
