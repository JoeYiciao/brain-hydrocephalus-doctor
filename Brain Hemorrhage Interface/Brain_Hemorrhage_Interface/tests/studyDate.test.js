import assert from "node:assert/strict";
import test from "node:test";

import { formatStudyDate } from "../src/utils/studyDate.js";

const options = {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
};

test("formats an ISO study timestamp through the requested locale", () => {
  const source = new Date(2026, 7, 25, 6, 58, 0);
  assert.equal(formatStudyDate(source.toISOString(), "en-US"), source.toLocaleString("en-US", options));
});

test("normalizes a localized Taiwan meridiem timestamp", () => {
  const source = new Date(2026, 7, 25, 18, 58, 0);
  assert.equal(
    formatStudyDate("2026/08/25 下午 06:58", "en-US"),
    source.toLocaleString("en-US", options),
  );
});

test("normalizes Taiwan morning timestamps including the 12 AM boundary", () => {
  const morning = new Date(2026, 7, 25, 6, 58, 0);
  const midnight = new Date(2026, 7, 25, 0, 18, 0);
  assert.equal(
    formatStudyDate("2026/08/25 上午 06:58", "en-US"),
    morning.toLocaleString("en-US", options),
  );
  assert.equal(
    formatStudyDate("2026/08/25 上午 12:18", "en-US"),
    midnight.toLocaleString("en-US", options),
  );
});

test("keeps invalid source labels and handles missing timestamps", () => {
  assert.equal(formatStudyDate("legacy-import"), "legacy-import");
  assert.equal(formatStudyDate(null), "");
});
