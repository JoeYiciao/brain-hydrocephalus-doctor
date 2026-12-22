import { getVentricleReasonText } from "./ventricleReasonPresentation.js";

const TEXT = {
    zh: {
        title: "第三／第四腦室體積與表面積估計",
        method: "出血訊號還原 CT 後重新分割",
        research: "體積與網格表面積皆為研究性估計，不是腦室、腦室內出血或總腦脊髓液臨床真值。",
        ventricle: "三／四腦室重建體積",
        hemorrhage: "腦室內血塊體積估計",
        csf: "腦脊髓液體積估計",
        surface: "腦室網格表面積估計",
        unionExterior: "第三／第四腦室聯集外表面",
        surfaceUnavailable: "不可用",
        surfaceNotCalculated: "這份既有分析尚未計算表面積。",
        third: "第三腦室",
        fourth: "第四腦室",
        unavailable: "目前無法建立出血訊號還原 CT 的腦室體積估計",
    },
    en: {
        title: "Third/fourth ventricle volume and surface area estimates",
        method: "Blood-restored re-segmentation",
        research: "Volume and mesh surface area are research estimates, not clinical ground truth for ventricles, IVH, or total CSF.",
        ventricle: "Reconstructed ventricle volume",
        hemorrhage: "Estimated intraventricular clot volume",
        csf: "Estimated CSF volume",
        surface: "Ventricle mesh surface area estimate",
        unionExterior: "Third/fourth ventricle union exterior",
        surfaceUnavailable: "Unavailable",
        surfaceNotCalculated: "Surface area was not calculated for this existing analysis.",
        third: "Third ventricle",
        fourth: "Fourth ventricle",
        unavailable: "The blood-restored ventricle estimate is unavailable",
    },
};

const LATERAL_TEXT = {
    zh: {
        title: "左右側腦室體積與表面積估計",
        method: "出血訊號還原 CT 後重新分割",
        research: "體積與網格表面積皆為研究性估計，不是左右側腦室、腦室內出血或總腦脊髓液臨床真值。",
        ventricle: "左右側腦室重建體積",
        hemorrhage: "腦室內血塊體積估計",
        csf: "腦脊髓液體積估計",
        surface: "側腦室網格表面積估計",
        unionExterior: "左右側腦室聯集外表面",
        surfaceUnavailable: "不可用",
        surfaceNotCalculated: "這份既有分析尚未計算表面積。",
        left: "左側腦室",
        right: "右側腦室",
        unavailable: "目前無法建立完整的左右側腦室體積估計",
    },
    en: {
        title: "Lateral ventricle volume and surface area estimates",
        method: "Blood-restored re-segmentation",
        research: "Volume and mesh surface area are research estimates, not clinical ground truth for lateral ventricles, IVH, or total CSF.",
        ventricle: "Reconstructed lateral ventricle volume",
        hemorrhage: "Estimated intraventricular clot volume",
        csf: "Estimated CSF volume",
        surface: "Lateral ventricle mesh surface area estimate",
        unionExterior: "Left/right lateral ventricle union exterior",
        surfaceUnavailable: "Unavailable",
        surfaceNotCalculated: "Surface area was not calculated for this existing analysis.",
        left: "Left lateral ventricle",
        right: "Right lateral ventricle",
        unavailable: "The complete lateral ventricle estimate is unavailable",
    },
};

const finiteVolume = (value) => {
    const number = Number(value);
    return Number.isFinite(number) && number >= 0 ? number : 0;
};

export const formatVentricleVolumeMl = (value) => {
    const volume = finiteVolume(value);
    if (volume >= 10) return `${volume.toFixed(1)} mL`;
    if (volume >= 1) return `${volume.toFixed(2)} mL`;
    return `${volume.toFixed(3)} mL`;
};

export const formatVentricleVolumeMm3 = (value) => (
    `${finiteVolume(value).toLocaleString(undefined, { maximumFractionDigits: 1 })} mm³`
);

export const formatVentricleSurfaceAreaMm2 = (value) => {
    const area = Number(value);
    if (!Number.isFinite(area) || area <= 0) return "-";
    return `${area.toLocaleString(undefined, {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
    })} mm²`;
};

const formatMetricPair = (details, prefix) => (
    `${formatVentricleVolumeMl(details?.[`${prefix}_volume_ml`])} / ${formatVentricleVolumeMm3(details?.[`${prefix}_volume_mm3`])}`
);

const getVolumePresentation = (status, language, textByLocale, structureKeys) => {
    if (!status) return null;
    const locale = language?.startsWith("en") ? "en" : "zh";
    const text = textByLocale[locale];
    const available = status.available === true;
    const groups = [
        ["ventricle", text.ventricle],
        ["intraventricular_hemorrhage", text.hemorrhage],
        ["csf", text.csf],
    ];
    const total = status.total || {};
    const totals = groups.map(([key, label]) => ({
        key,
        label,
        volumeMl: finiteVolume(total[`${key}_volume_ml`]),
        formatted: formatVentricleVolumeMl(total[`${key}_volume_ml`]),
        formattedMm3: formatVentricleVolumeMm3(total[`${key}_volume_mm3`]),
    }));
    const surface = status.surface_area_estimate;
    const surfaceAreaAvailable = surface?.available === true;
    const surfaceAreaReason = surface
        ? getVentricleReasonText(surface.reason, locale)
        : text.surfaceNotCalculated;
    if (available) {
        totals.push({
            key: "surface_area",
            label: text.surface,
            formatted: surfaceAreaAvailable
                ? formatVentricleSurfaceAreaMm2(surface?.total?.surface_area_mm2)
                : text.surfaceUnavailable,
            formattedMm3: surfaceAreaAvailable ? text.unionExterior : surfaceAreaReason,
        });
    }
    const structures = structureKeys(text).map(([key, label]) => {
        const details = status[key] || {};
        const surfaceArea = surfaceAreaAvailable
            ? formatVentricleSurfaceAreaMm2(surface?.[key]?.surface_area_mm2)
            : text.surfaceUnavailable;
        const metrics = [
            formatMetricPair(details, "ventricle"),
            formatMetricPair(details, "intraventricular_hemorrhage"),
            formatMetricPair(details, "csf"),
            surfaceArea,
        ];
        return {
            key,
            label,
            ventricle: metrics[0],
            hemorrhage: metrics[1],
            csf: metrics[2],
            surfaceArea,
            metrics,
        };
    });
    return {
        available,
        title: text.title,
        method: text.method,
        researchNote: text.research,
        unavailableLabel: text.unavailable,
        reason: status.reason ? getVentricleReasonText(status.reason, locale) : "",
        surfaceAreaAvailable,
        surfaceAreaReason,
        totals,
        structures,
        warnings: Array.isArray(status.warnings) ? status.warnings : [],
    };
};

export const getVentricleVolumePresentation = (status, language = "zh") => (
    getVolumePresentation(
        status,
        language,
        TEXT,
        (text) => [
            ["third_ventricle", text.third],
            ["fourth_ventricle", text.fourth],
        ],
    )
);

export const getLateralVentricleVolumePresentation = (status, language = "zh") => (
    getVolumePresentation(
        status,
        language,
        LATERAL_TEXT,
        (text) => [
            ["left_lateral_ventricle", text.left],
            ["right_lateral_ventricle", text.right],
        ],
    )
);
