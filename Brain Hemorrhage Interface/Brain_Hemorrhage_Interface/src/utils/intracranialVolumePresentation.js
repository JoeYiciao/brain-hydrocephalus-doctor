import { getVentricleReasonText } from "./ventricleReasonPresentation.js";


export const INTRACRANIAL_RESEARCH_TEXT = {
    zh: "顱內容積與占比皆為研究性估計，由自動流程產生；不是人工解剖真值、腦實質體積或腦室擴大診斷。",
    en: "Intracranial volume and ratio are automated research estimates, not manual anatomical ground truth, brain-parenchyma volume, or a diagnosis of ventricular enlargement.",
};

const COVERAGE_WARNING = {
    zh: "顱內遮罩碰到 CT 邊界。數值依影像內的遮罩估算，顱內容積可能有誤。",
    en: "The intracranial mask touches the CT boundary. The volume is estimated from the mask within the scan and may be inaccurate.",
};

export const getIntracranialCoverageWarning = (status, language = "zh") => {
    const warnings = status?.warnings;
    return Array.isArray(warnings) && warnings.includes("intracranial_mask_touches_ct_boundary")
        ? COVERAGE_WARNING[language?.startsWith("en") ? "en" : "zh"]
        : "";
};

const TEXT = {
    zh: {
        title: "顱內容積與重建腦室占比估計",
        method: "brain_skull 分割與 2 mm 實體擴張",
        intracranial: "顱內容積估計",
        ventricles: "四腦室重建聯集體積",
        ratio: "重建腦室－顱內容積比",
        rawRatio: "原始比例",
        unavailable: "不可用",
        unavailableTitle: "目前無法建立顱內容積估計",
        research: INTRACRANIAL_RESEARCH_TEXT.zh,
    },
    en: {
        title: "Intracranial volume and reconstructed ventricle ratio estimates",
        method: "brain_skull segmentation with 2 mm physical expansion",
        intracranial: "Intracranial volume estimate",
        ventricles: "Reconstructed four-ventricle union volume",
        ratio: "Reconstructed ventricle-to-intracranial ratio",
        rawRatio: "Raw ratio",
        unavailable: "Unavailable",
        unavailableTitle: "The intracranial volume estimate is unavailable",
        research: INTRACRANIAL_RESEARCH_TEXT.en,
    },
};


const finiteNonNegative = (value) => {
    const number = Number(value);
    return Number.isFinite(number) && number >= 0 ? number : null;
};


export const formatIntracranialVolumeMl = (value) => {
    const number = finiteNonNegative(value);
    if (number === null) return "-";
    const digits = number >= 100 ? 1 : number >= 1 ? 2 : 3;
    return `${number.toLocaleString(undefined, {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
    })} mL`;
};


export const formatIntracranialVolumeMm3 = (value) => {
    const number = finiteNonNegative(value);
    if (number === null) return "-";
    return `${number.toLocaleString(undefined, { maximumFractionDigits: 1 })} mm³`;
};


export const formatIntracranialPercentage = (value) => {
    const number = finiteNonNegative(value);
    return number === null ? "-" : `${number.toFixed(3)}%`;
};


export const formatIntracranialRawRatio = (value) => {
    const number = finiteNonNegative(value);
    return number === null ? "-" : number.toFixed(6);
};


export const getIntracranialVolumePresentation = (status, language = "zh") => {
    if (!status) return null;
    const locale = language?.startsWith("en") ? "en" : "zh";
    const text = TEXT[locale];
    const available = status.available === true;
    const ratio = status.reconstructed_ventricle_ratio || {};
    const ratioAvailable = ratio.available === true;
    const rawRatio = finiteNonNegative(ratio.ratio);
    const percentage = finiteNonNegative(ratio.percentage);
    const ratioReason = ratioAvailable
        ? ""
        : getVentricleReasonText(ratio.reason, locale);
    const metrics = available ? [
        {
            key: "intracranial_volume",
            label: text.intracranial,
            formatted: formatIntracranialVolumeMl(status.volume_ml),
            detail: formatIntracranialVolumeMm3(status.volume_mm3),
        },
        {
            key: "ventricle_union_volume",
            label: text.ventricles,
            formatted: ratioAvailable
                ? formatIntracranialVolumeMl(ratio.ventricle_volume_ml)
                : text.unavailable,
            detail: ratioAvailable
                ? formatIntracranialVolumeMm3(ratio.ventricle_volume_mm3)
                : ratioReason,
        },
        {
            key: "ventricle_ratio",
            label: text.ratio,
            formatted: ratioAvailable && percentage !== null
                ? formatIntracranialPercentage(percentage)
                : text.unavailable,
            detail: ratioAvailable && rawRatio !== null
                ? `${text.rawRatio} ${formatIntracranialRawRatio(rawRatio)}`
                : ratioReason,
        },
    ] : [];
    return {
        available,
        ratioAvailable,
        rawRatio,
        title: text.title,
        method: text.method,
        researchNote: text.research,
        unavailableLabel: text.unavailableTitle,
        reason: available ? "" : getVentricleReasonText(status.reason, locale),
        ratioReason,
        metrics,
        coverageWarning: getIntracranialCoverageWarning(status, locale),
        warnings: Array.isArray(status.warnings) ? status.warnings : [],
    };
};
