import assert from "node:assert/strict";
import test from "node:test";

import {
  buildMaskLayerGroups,
  DEFAULT_EXPANDED_MASK_GROUP_KEYS,
  getMaskGroupSelectionState,
  toggleMaskGroupVisibility,
} from "../src/utils/maskLayerGroups.js";

const anatomyItems = [
  { key: "blood_restored_fourth_ventricle" },
  { key: "skull" },
  { key: "midline_shift_measurement" },
  { key: "evans_anterior_horn_measurement" },
  { key: "evans_intracranial_width_measurement" },
  { key: "ventricle_l" },
  { key: "future_structure" },
  { key: "theoretical_midline_plane" },
  { key: "blood_restored_left_lateral_ventricle" },
  { key: "ventricle_r" },
];

test("遮罩依保留的檢視目的分成固定順序的三個群組", () => {
  const groups = buildMaskLayerGroups(anatomyItems);

  assert.deepEqual(groups.map((group) => group.key), [
    "originalAnatomy",
    "midlineMeasurement",
    "bloodRestored",
  ]);
  assert.deepEqual(groups[0].items.map((item) => item.key), [
    "ventricle_l",
    "ventricle_r",
    "skull",
    "future_structure",
  ]);
  assert.deepEqual(groups[1].items.map((item) => item.key), [
    "theoretical_midline_plane",
    "midline_shift_measurement",
    "evans_anterior_horn_measurement",
    "evans_intracranial_width_measurement",
  ]);
  assert.deepEqual(groups[2].items.map((item) => item.key), [
    "blood_restored_left_lateral_ventricle",
    "blood_restored_fourth_ventricle",
  ]);
  assert.equal(groups.flatMap((group) => group.items).some((item) => item.key.includes("candidate")), false);
});

test("原始解剖是唯一預設展開的遮罩群組", () => {
  assert.deepEqual(DEFAULT_EXPANDED_MASK_GROUP_KEYS, ["originalAnatomy"]);
});

test("群組狀態分辨全選、未選與半選", () => {
  const items = [{ key: "ventricle_l" }, { key: "ventricle_r" }];

  assert.deepEqual(getMaskGroupSelectionState(items, []), {
    checked: false,
    indeterminate: false,
    visibleCount: 0,
    totalCount: 2,
  });
  assert.deepEqual(getMaskGroupSelectionState(items, ["ventricle_l"]), {
    checked: false,
    indeterminate: true,
    visibleCount: 1,
    totalCount: 2,
  });
  assert.deepEqual(getMaskGroupSelectionState(items, ["ventricle_l", "ventricle_r"]), {
    checked: true,
    indeterminate: false,
    visibleCount: 2,
    totalCount: 2,
  });
});

test("半選或未選群組點擊後全開，全選群組點擊後全關", () => {
  const items = [{ key: "ventricle_l" }, { key: "ventricle_r" }];

  assert.deepEqual(
    toggleMaskGroupVisibility(items, ["ventricle_l", "skull"]),
    ["ventricle_l", "skull", "ventricle_r"],
  );
  assert.deepEqual(
    toggleMaskGroupVisibility(items, ["ventricle_l", "ventricle_r", "skull"]),
    ["skull"],
  );
});
