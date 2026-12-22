import assert from "node:assert/strict";
import test from "node:test";

import {
  findPreferredResultFile,
  getResultFileName,
} from "../src/utils/resultSelection.js";

const windowsResultPath = [
  "C:",
  "result_unet",
  "report_55_5mm_20260828.json",
].join(String.fromCharCode(92));

test("extracts a report filename from Windows and POSIX result paths", () => {
  assert.equal(
    getResultFileName(windowsResultPath),
    "report_55_5mm_20260828.json",
  );
  assert.equal(
    getResultFileName("/result_unet/report_4_0_625mm_20260828.json"),
    "report_4_0_625mm_20260828.json",
  );
});

test("selects only the current report when it exists in the fetched archive", () => {
  const files = [
    { name: "report_other.json" },
    { name: "report_55_5mm_20260828.json" },
    { name: "pred_55_5mm_20260828.nii.gz" },
  ];

  assert.equal(
    findPreferredResultFile(files, windowsResultPath),
    "report_55_5mm_20260828.json",
  );
  assert.equal(findPreferredResultFile(files, "report_missing.json"), null);
  assert.equal(findPreferredResultFile(files, "pred_55_5mm_20260828.nii.gz"), null);
});
