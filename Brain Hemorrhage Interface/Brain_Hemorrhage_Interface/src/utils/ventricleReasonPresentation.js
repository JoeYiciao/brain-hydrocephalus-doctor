const VENTRICLE_REASON_TEXT = {
    hemorrhage_mask_unavailable: {
        zh: "缺少來源血塊遮罩。",
        en: "The source hemorrhage mask is unavailable.",
    },
    hemorrhage_mask_shape_mismatch: {
        zh: "血塊遮罩與來源 CT 幾何不相容。",
        en: "The hemorrhage mask does not match the source CT geometry.",
    },
    totalsegmentator_unavailable: {
        zh: "TotalSegmentator 目前不可用。",
        en: "TotalSegmentator is unavailable.",
    },
    totalsegmentator_ventricle_parts_failed: {
        zh: "TotalSegmentator 腦室分割失敗。",
        en: "TotalSegmentator ventricle segmentation failed.",
    },
    totalsegmentator_output_unreadable: {
        zh: "無法讀取 TotalSegmentator 腦室輸出。",
        en: "The TotalSegmentator ventricle output could not be read.",
    },
    totalsegmentator_output_geometry_mismatch: {
        zh: "TotalSegmentator 腦室輸出幾何不一致。",
        en: "The TotalSegmentator ventricle output geometry does not match.",
    },
    totalsegmentator_output_shape_mismatch: {
        zh: "TotalSegmentator 腦室輸出維度不一致。",
        en: "The TotalSegmentator ventricle output shape does not match.",
    },
    empty_reconstructed_ventricle_mask: {
        zh: "出血訊號還原 CT 後仍未取得第三或第四腦室遮罩。",
        en: "No third or fourth ventricle mask was found after blood restoration.",
    },
    missing_reconstructed_lateral_ventricle: {
        zh: "血轉水後未同時取得左、右側腦室遮罩，因此不顯示左右比較。",
        en: "Both left and right lateral ventricle masks are required for this estimate.",
    },
    missing_reconstructed_third_fourth_ventricle: {
        zh: "血轉水後未同時取得第三、第四腦室遮罩。",
        en: "Both third and fourth ventricle masks are required for this estimate.",
    },
    missing_reconstructed_ventricle: {
        zh: "缺少完整的血轉水後四腦室重建結果。",
        en: "The complete blood-restored four-ventricle reconstruction is unavailable.",
    },
    missing_brain_mask: {
        zh: "TotalSegmentator 未提供有效 brain 遮罩。",
        en: "TotalSegmentator did not provide a valid brain mask.",
    },
    missing_skull_mask: {
        zh: "TotalSegmentator 未提供有效 skull 遮罩。",
        en: "TotalSegmentator did not provide a valid skull mask.",
    },
    input_geometry_mismatch: {
        zh: "brain／skull 分割與來源 CT 幾何不一致。",
        en: "The brain/skull segmentation does not match the source CT geometry.",
    },
    reconstructed_ventricle_geometry_mismatch: {
        zh: "四腦室重建遮罩與來源 CT 幾何不一致。",
        en: "The reconstructed four-ventricle mask does not match the source CT geometry.",
    },
    reconstructed_ventricle_outside_intracranial_mask: {
        zh: "四腦室重建範圍超出顱內估計遮罩，因此不顯示占比。",
        en: "The reconstructed four-ventricle mask extends outside the intracranial estimate, so the ratio is unavailable.",
    },
    empty_intracranial_mask: {
        zh: "無法從 brain／skull 分割建立有效顱內範圍。",
        en: "No valid intracranial region could be built from the brain/skull segmentation.",
    },
    incomplete_cranial_coverage: {
        zh: "顱內範圍碰到來源影像邊界，掃描可能未完整涵蓋顱腔。",
        en: "The intracranial region touches the source image boundary, so cranial coverage may be incomplete.",
    },
    intracranial_volume_unavailable: {
        zh: "顱內容積不可用，因此無法計算占比。",
        en: "The intracranial volume is unavailable, so the ratio cannot be calculated.",
    },
    invalid_mask_shape: {
        zh: "重建遮罩的維度無法建立三維網格。",
        en: "The reconstructed mask shape cannot form a 3D mesh.",
    },
    empty_mask: {
        zh: "必要的重建腦室遮罩為空白。",
        en: "A required reconstructed ventricle mask is empty.",
    },
    missing_exterior_background: {
        zh: "遮罩缺少可辨識的外部背景。",
        en: "The mask has no identifiable exterior background.",
    },
    mask_touches_volume_boundary: {
        zh: "遮罩碰到原始影像邊界，無法確認完整外表面。",
        en: "The mask touches the source image boundary, so the complete exterior is unknown.",
    },
    invalid_or_unknown_spatial_geometry: {
        zh: "影像實體幾何或空間單位無效。",
        en: "The image physical geometry or spatial unit is invalid.",
    },
    mesh_generation_failed: {
        zh: "無法從重建遮罩建立有效三角網格。",
        en: "A valid triangular mesh could not be built from the reconstructed mask.",
    },
    invalid_surface_area: {
        zh: "網格表面積不是有效的正值。",
        en: "The mesh surface area is not a valid positive value.",
    },
    not_calculated: {
        zh: "這份既有分析尚未計算表面積。",
        en: "Surface area was not calculated for this existing analysis.",
    },
};

export const getVentricleReasonText = (reason, language = "zh") => {
    const reasonKey = reason || "not_calculated";
    const locale = language?.startsWith("en") ? "en" : "zh";
    return VENTRICLE_REASON_TEXT[reasonKey]?.[locale] || reasonKey;
};
