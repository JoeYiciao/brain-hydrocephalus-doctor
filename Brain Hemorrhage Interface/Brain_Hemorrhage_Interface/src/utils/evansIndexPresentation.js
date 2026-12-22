import { getMidlineUnavailableReasonText } from "./midlineShiftPresentation.js";
import { getVentricleReasonText } from "./ventricleReasonPresentation.js";

export const EVANS_RESEARCH_TEXT = Object.freeze({
    zh: "本結果依血轉水後完整左右側腦室與顱內空間遮罩計算，僅供研究量測使用，不提供臨床分類或判讀。",
    en: "This result is a research measurement estimate derived from blood-restored lateral ventricles and the intracranial-space mask. It does not classify normality, abnormality, or NPH.",
});

const reasonText = {
    zh: {
        missing_reconstructed_left_lateral_ventricle: "缺少血轉水後左側腦室遮罩",
        missing_reconstructed_right_lateral_ventricle: "缺少血轉水後右側腦室遮罩",
        missing_reconstructed_lateral_ventricle: "缺少血轉水後左右側腦室遮罩",
        missing_intracranial_mask: "缺少完整顱內空間遮罩",
        missing_theoretical_midline_plane: "缺少目前的三維理論中線平面",
        invalid_theoretical_midline_plane: "三維理論中線平面資料無效",
        invalid_theoretical_midline_orientation: "三維理論中線平面方向不是可靠的矢狀面",
        invalid_or_unknown_spatial_geometry: "來源 CT 的實體空間幾何無效或未知",
        input_geometry_mismatch: "量測遮罩與來源 CT 幾何不一致",
        no_bilateral_anterior_horn_slice: "篩選後找不到左右前角同時出現的同一張 axial 切片",
        no_bilateral_intracranial_width_slice: "找不到顱內左右邊界同時出現的同一張 axial 切片",
        invalid_evans_ratio: "算出的 Evans index 比值無效",
        invalid_mask_shape: "量測遮罩不是有效的三維影像",
    },
    en: {
        missing_reconstructed_left_lateral_ventricle: "The blood-restored left lateral ventricle mask is unavailable.",
        missing_reconstructed_right_lateral_ventricle: "The blood-restored right lateral ventricle mask is unavailable.",
        missing_reconstructed_lateral_ventricle: "The blood-restored bilateral lateral ventricle masks are unavailable.",
        missing_intracranial_mask: "The complete intracranial-space mask is unavailable.",
        missing_theoretical_midline_plane: "The current 3D theoretical midline plane is unavailable.",
        invalid_theoretical_midline_plane: "The 3D theoretical midline plane is invalid.",
        invalid_theoretical_midline_orientation: "The 3D theoretical midline plane is not a reliable sagittal plane.",
        invalid_or_unknown_spatial_geometry: "The source CT physical geometry is invalid or unknown.",
        input_geometry_mismatch: "Measurement-mask geometry does not match the source CT.",
        no_bilateral_anterior_horn_slice: "No same axial slice contains both filtered anterior horns.",
        no_bilateral_intracranial_width_slice: "No same axial slice contains both intracranial boundaries.",
        invalid_evans_ratio: "The calculated Evans index ratio is invalid.",
        invalid_mask_shape: "A measurement mask is not a valid 3D image.",
    },
};

const localeText = {
    zh: {
        title: "三維 Evans index 估計",
        method: "同切片中線平面距離比",
        unavailable: "無法量測",
        anteriorHorn: "腦室前角寬度估計",
        intracranial: "顱內最大橫向寬度估計",
        ratio: "Evans index 比值",
        anteriorDetail: (slice) => `軸位切片 ${slice}；前方 30%，排除最低 15%`,
        intracranialDetail: (slice) => `軸位切片 ${slice}；完整顱內空間`,
        openAnterior: "查看前角量測",
        openIntracranial: "查看顱內寬度",
    },
    en: {
        title: "3D Evans index estimate",
        method: "Same-slice midline-plane distance ratio",
        unavailable: "Unavailable",
        anteriorHorn: "Anterior horn width estimate",
        intracranial: "Maximum intracranial transverse width estimate",
        ratio: "Evans index ratio",
        anteriorDetail: (slice) => `Axial slice ${slice}; anterior 30%, lowest 15% excluded`,
        intracranialDetail: (slice) => `Axial slice ${slice}; complete intracranial space`,
        openAnterior: "View anterior horn measurement",
        openIntracranial: "View intracranial width",
    },
};

const finiteNumber = (value) => {
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
};

const sliceNumber = (measurement) => {
    const index = finiteNumber(measurement?.source_slice_index);
    return Number.isInteger(index) && index >= 0 ? index + 1 : "-";
};

export const formatEvansWidth = (value) => {
    const number = finiteNumber(value);
    return number !== null && number > 0 ? `${number.toFixed(2)} mm` : "-";
};

export const formatEvansRatio = (value) => {
    const number = finiteNumber(value);
    return number !== null && number > 0 ? number.toFixed(4) : "-";
};

export const selectEvansIndexEstimate = (activeModel) => (
    activeModel?.anatomyStatus?.evans_index_estimate
    || activeModel?.result?.anatomy_status?.evans_index_estimate
    || activeModel?.result?.evans_index_estimate
    || null
);

export const formatEvansUnavailableReason = (reason, language = "zh-TW") => {
    const english = language?.startsWith("en");
    const localReason = reasonText[english ? "en" : "zh"][reason];
    if (localReason) return localReason;
    const ventricleReason = getVentricleReasonText(reason, language);
    if (ventricleReason && ventricleReason !== reason) return ventricleReason;
    const midlineReason = getMidlineUnavailableReasonText(reason, language);
    if (midlineReason && midlineReason !== reason) return midlineReason;
    const fallback = english ? "Measurement evidence is insufficient" : "量測證據不足";
    return reason ? `${fallback} (${reason})` : fallback;
};

export const getEvansIndexPresentation = (status, language = "zh-TW") => {
    const english = language?.startsWith("en");
    const locale = english ? "en" : "zh";
    const text = localeText[locale];
    const source = status || {};
    const available = source.available === true;
    const numerator = source.anterior_horn_width || {};
    const denominator = source.intracranial_width || {};
    const metrics = available ? [
        {
            key: "anterior_horn_width",
            label: text.anteriorHorn,
            formatted: formatEvansWidth(numerator.width_mm),
            detail: text.anteriorDetail(sliceNumber(numerator)),
        },
        {
            key: "intracranial_width",
            label: text.intracranial,
            formatted: formatEvansWidth(denominator.width_mm),
            detail: text.intracranialDetail(sliceNumber(denominator)),
        },
        {
            key: "evans_index",
            label: text.ratio,
            formatted: formatEvansRatio(source.ratio),
            detail: "",
        },
    ] : [];

    return {
        available,
        title: text.title,
        method: text.method,
        unavailableLabel: text.unavailable,
        reason: available ? "" : formatEvansUnavailableReason(source.reason, language),
        metrics,
        anteriorButtonLabel: text.openAnterior,
        intracranialButtonLabel: text.openIntracranial,
        diagnosticClassification: null,
        researchNote: EVANS_RESEARCH_TEXT[locale],
        warnings: Array.isArray(source.warnings) ? source.warnings : [],
    };
};

export const buildEvansSliceNavigationRequest = (
    estimate,
    measurement,
    sourceId,
    currentToken = 0,
) => {
    const isAnterior = measurement === "anterior_horn";
    const details = isAnterior
        ? estimate?.anterior_horn_width
        : estimate?.intracranial_width;
    const index = finiteNumber(details?.source_slice_index);
    if (!estimate?.available || !sourceId || !Number.isInteger(index) || index < 0) {
        return null;
    }
    return {
        sourceId,
        axis: "z",
        index,
        anatomyKey: isAnterior
            ? "evans_anterior_horn_measurement"
            : "evans_intracranial_width_measurement",
        token: Number(currentToken || 0) + 1,
    };
};
