import { getAnatomyKey } from "./anatomyVisibility.js";

const ORIGINAL_ANATOMY_KEYS = [
  "ventricle_l",
  "ventricle_r",
  "third_ventricle",
  "fourth_ventricle",
  "septum_pellucidum",
  "venous_sinuses",
  "skull",
];

const MIDLINE_MEASUREMENT_KEYS = [
  "theoretical_midline_plane",
  "midline_shift_measurement",
  "evans_anterior_horn_measurement",
  "evans_intracranial_width_measurement",
];

const BLOOD_RESTORED_KEYS = [
  "blood_restored_left_lateral_ventricle",
  "blood_restored_right_lateral_ventricle",
  "blood_restored_third_ventricle",
  "blood_restored_fourth_ventricle",
  "blood_restored_lateral_ventricle_hemorrhage",
];

export const MASK_LAYER_GROUP_DEFINITIONS = Object.freeze([
  {
    key: "originalAnatomy",
    labelKey: "analysis.maskGroups.originalAnatomy",
    fallbackLabel: "Original anatomy",
    itemKeys: ORIGINAL_ANATOMY_KEYS,
  },
  {
    key: "midlineMeasurement",
    labelKey: "analysis.maskGroups.midlineMeasurement",
    fallbackLabel: "Midline and displacement measurement",
    itemKeys: MIDLINE_MEASUREMENT_KEYS,
  },
  {
    key: "bloodRestored",
    labelKey: "analysis.maskGroups.bloodRestored",
    fallbackLabel: "Blood-restored reconstruction",
    itemKeys: BLOOD_RESTORED_KEYS,
  },
]);

export const DEFAULT_EXPANDED_MASK_GROUP_KEYS = Object.freeze(["originalAnatomy"]);

const groupKeyByItemKey = new Map();
const itemOrderByKey = new Map();

MASK_LAYER_GROUP_DEFINITIONS.forEach((group) => {
  group.itemKeys.forEach((itemKey, itemIndex) => {
    groupKeyByItemKey.set(itemKey, group.key);
    itemOrderByKey.set(itemKey, itemIndex);
  });
});

const getItemKey = (item, index = 0) => getAnatomyKey(item, index);

export const buildMaskLayerGroups = (items) => {
  const groups = MASK_LAYER_GROUP_DEFINITIONS.map((definition) => ({
    key: definition.key,
    labelKey: definition.labelKey,
    fallbackLabel: definition.fallbackLabel,
    items: [],
  }));
  const groupByKey = new Map(groups.map((group) => [group.key, group]));

  (Array.isArray(items) ? items : []).forEach((item, sourceIndex) => {
    const itemKey = getItemKey(item, sourceIndex);
    const groupKey = groupKeyByItemKey.get(itemKey) || "originalAnatomy";
    groupByKey.get(groupKey).items.push({ item, itemKey, sourceIndex });
  });

  groups.forEach((group) => {
    group.items = group.items
      .sort((left, right) => {
        const leftOrder = itemOrderByKey.get(left.itemKey);
        const rightOrder = itemOrderByKey.get(right.itemKey);
        if (leftOrder === undefined && rightOrder === undefined) {
          return left.sourceIndex - right.sourceIndex;
        }
        if (leftOrder === undefined) return 1;
        if (rightOrder === undefined) return -1;
        return leftOrder - rightOrder;
      })
      .map(({ item }) => item);
  });

  return groups;
};

export const getMaskGroupSelectionState = (items, visibleKeys) => {
  const visible = new Set(Array.isArray(visibleKeys) ? visibleKeys : []);
  const groupKeys = (Array.isArray(items) ? items : []).map(getItemKey);
  const visibleCount = groupKeys.filter((key) => visible.has(key)).length;
  const totalCount = groupKeys.length;

  return {
    checked: totalCount > 0 && visibleCount === totalCount,
    indeterminate: visibleCount > 0 && visibleCount < totalCount,
    visibleCount,
    totalCount,
  };
};

export const toggleMaskGroupVisibility = (items, visibleKeys) => {
  const current = Array.isArray(visibleKeys) ? visibleKeys : [];
  const state = getMaskGroupSelectionState(items, current);
  const groupKeys = (Array.isArray(items) ? items : []).map(getItemKey);
  const groupKeySet = new Set(groupKeys);

  if (state.checked) {
    return current.filter((key) => !groupKeySet.has(key));
  }

  const next = [...current];
  const nextSet = new Set(next);
  groupKeys.forEach((key) => {
    if (!nextSet.has(key)) {
      next.push(key);
      nextSet.add(key);
    }
  });
  return next;
};
