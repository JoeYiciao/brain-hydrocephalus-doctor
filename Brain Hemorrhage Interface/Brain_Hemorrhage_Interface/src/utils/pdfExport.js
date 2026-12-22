import jsPDF from "jspdf";
import html2canvas from "html2canvas";
import { getVentricleReasonText } from "./ventricleReasonPresentation.js";
import {
    INTRACRANIAL_RESEARCH_TEXT,
    formatIntracranialPercentage,
    formatIntracranialRawRatio,
    formatIntracranialVolumeMl,
    formatIntracranialVolumeMm3,
    getIntracranialCoverageWarning,
} from "./intracranialVolumePresentation.js";
import {
    EVANS_RESEARCH_TEXT,
    formatEvansRatio,
    formatEvansUnavailableReason,
    formatEvansWidth,
    selectEvansIndexEstimate,
} from "./evansIndexPresentation.js";

const appendText = (parent, tag, text, className) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    parent.appendChild(element);
    return element;
};

const formatNumber = (value, digits = 2) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return "-";
    return number.toLocaleString(undefined, {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
    });
};

const formatOptionalNumber = (value, digits = 2, suffix = "") => {
    const number = Number(value);
    if (!Number.isFinite(number)) return "-";
    return `${formatNumber(number, digits)}${suffix}`;
};

export const formatVentricleVolumePairForPdf = (details, prefix) => {
    if (!details) return "-";
    return `${formatOptionalNumber(details[`${prefix}_volume_ml`], 3, " mL")} / ${formatOptionalNumber(details[`${prefix}_volume_mm3`], 1, " mm³")}`;
};

export const formatVentricleSurfaceAreaForPdf = (details) => {
    if (!details?.available) return "-";
    const area = Number(details.surface_area_mm2);
    if (!Number.isFinite(area) || area <= 0) return "-";
    return formatOptionalNumber(area, 1, " mm²");
};

export const formatVentricleUnavailableReasonForPdf = (reason, useChinese) => {
    const locale = useChinese ? "zh" : "en";
    const explanation = getVentricleReasonText(reason, locale);
    return `${useChinese ? "不可用" : "Unavailable"}: ${explanation}`;
};

export const formatEvansUnavailableReasonForPdf = (reason, useChinese) => {
    const language = useChinese ? "zh-TW" : "en-US";
    const label = useChinese ? "不可用" : "Unavailable";
    return `${label}: ${formatEvansUnavailableReason(reason, language)}`;
};

const buildVentricleVolumeRows = (estimate, useChinese, copy, structures) => {
    if (!estimate?.available) return [];
    const total = estimate.total;
    const pair = formatVentricleVolumePairForPdf;
    const surface = estimate.surface_area_estimate;
    const surfaceValue = surface?.available
        ? formatVentricleSurfaceAreaForPdf(surface.total)
        : formatVentricleUnavailableReasonForPdf(surface?.reason, useChinese);
    return [
        [useChinese ? copy.zh.totalVentricle : copy.en.totalVentricle, pair(total, "ventricle")],
        [useChinese ? copy.zh.totalHemorrhage : copy.en.totalHemorrhage, pair(total, "intraventricular_hemorrhage")],
        [useChinese ? copy.zh.totalCsf : copy.en.totalCsf, pair(total, "csf")],
        [useChinese ? copy.zh.totalSurface : copy.en.totalSurface, surfaceValue],
        ...structures.map(({ key, zh, en }) => {
            const details = estimate[key];
            const area = formatVentricleSurfaceAreaForPdf(surface?.[key]);
            return [
                useChinese ? zh : en,
                `${pair(details, "ventricle")} / ${pair(details, "intraventricular_hemorrhage")} / ${pair(details, "csf")} / ${area}`,
            ];
        }),
    ];
};

export const buildVentricleVolumeReportRows = (estimate, useChinese = false) => (
    buildVentricleVolumeRows(
        estimate,
        useChinese,
        {
            zh: {
                totalVentricle: "三／四腦室重建體積（總計）",
                totalHemorrhage: "腦室內血塊體積估計（總計）",
                totalCsf: "腦脊髓液體積估計（總計）",
                totalSurface: "腦室網格表面積估計（聯集外表面）",
            },
            en: {
                totalVentricle: "Reconstructed ventricle volume (total)",
                totalHemorrhage: "Estimated intraventricular clot volume (total)",
                totalCsf: "Estimated CSF volume (total)",
                totalSurface: "Ventricle mesh surface area estimate (union exterior)",
            },
        },
        [
            { key: "third_ventricle", zh: "第三腦室：重建／血塊／腦脊髓液／表面積", en: "Third ventricle: reconstructed/clot/CSF/surface area" },
            { key: "fourth_ventricle", zh: "第四腦室：重建／血塊／腦脊髓液／表面積", en: "Fourth ventricle: reconstructed/clot/CSF/surface area" },
        ],
    )
);

export const buildLateralVentricleVolumeReportRows = (estimate, useChinese = false) => (
    buildVentricleVolumeRows(
        estimate,
        useChinese,
        {
            zh: {
                totalVentricle: "左右側腦室重建體積（總計）",
                totalHemorrhage: "側腦室內血塊體積估計（總計）",
                totalCsf: "側腦室腦脊髓液體積估計（總計）",
                totalSurface: "左右側腦室網格表面積估計（聯集外表面）",
            },
            en: {
                totalVentricle: "Reconstructed lateral ventricle volume (total)",
                totalHemorrhage: "Estimated lateral intraventricular clot volume (total)",
                totalCsf: "Estimated lateral ventricle CSF volume (total)",
                totalSurface: "Lateral ventricle mesh surface area estimate (union exterior)",
            },
        },
        [
            { key: "left_lateral_ventricle", zh: "左側腦室：重建／血塊／腦脊髓液／表面積", en: "Left lateral ventricle: reconstructed/clot/CSF/surface area" },
            { key: "right_lateral_ventricle", zh: "右側腦室：重建／血塊／腦脊髓液／表面積", en: "Right lateral ventricle: reconstructed/clot/CSF/surface area" },
        ],
    )
);

export const buildIntracranialVolumeReportRows = (estimate, useChinese = false) => {
    if (!estimate?.available) return [];
    const ratio = estimate.reconstructed_ventricle_ratio || {};
    const volumePair = (volumeMl, volumeMm3) => (
        `${formatIntracranialVolumeMl(volumeMl)} / ${formatIntracranialVolumeMm3(volumeMm3)}`
    );
    const ratioValue = ratio.available
        ? `${formatIntracranialPercentage(ratio.percentage)}${useChinese ? "（原始比例 " : " (raw ratio "}${formatIntracranialRawRatio(ratio.ratio)}${useChinese ? "）" : ")"}`
        : formatVentricleUnavailableReasonForPdf(ratio.reason, useChinese);
    const rows = [
        [
            useChinese ? "顱內容積估計" : "Intracranial volume estimate",
            volumePair(estimate.volume_ml, estimate.volume_mm3),
        ],
        [
            useChinese ? "四腦室重建聯集體積" : "Reconstructed four-ventricle union volume",
            ratio.available
                ? volumePair(ratio.ventricle_volume_ml, ratio.ventricle_volume_mm3)
                : "-",
        ],
        [
            useChinese ? "重建腦室－顱內容積比" : "Reconstructed ventricle-to-intracranial ratio",
            ratioValue,
        ],
    ];
    const warning = getIntracranialCoverageWarning(estimate, useChinese ? "zh" : "en");
    if (warning) rows.push([useChinese ? "量測提醒" : "Measurement warning", warning]);
    return rows;
};

export const buildEvansIndexReportRows = (estimate, useChinese = false) => {
    if (!estimate?.available) return [];
    const numerator = estimate.anterior_horn_width || {};
    const denominator = estimate.intracranial_width || {};
    const anteriorSlice = Number(numerator.source_slice_index);
    const intracranialSlice = Number(denominator.source_slice_index);
    const sliceLabel = (index) => (
        Number.isInteger(index) && index >= 0
            ? useChinese ? `軸位切片 ${index + 1}` : `axial slice ${index + 1}`
            : useChinese ? "軸位切片 -" : "axial slice -"
    );
    return [
        [
            useChinese ? "腦室前角寬度估計" : "Anterior horn width estimate",
            `${formatEvansWidth(numerator.width_mm)}${
                useChinese
                    ? `（${sliceLabel(anteriorSlice)}；前方 30%，排除最低 15%）`
                    : ` (${sliceLabel(anteriorSlice)}; anterior 30%, lowest 15% excluded)`
            }`,
        ],
        [
            useChinese ? "顱內最大橫向寬度估計" : "Maximum intracranial transverse width estimate",
            `${formatEvansWidth(denominator.width_mm)}${
                useChinese
                    ? `（${sliceLabel(intracranialSlice)}；完整顱內空間）`
                    : ` (${sliceLabel(intracranialSlice)}; complete intracranial space)`
            }`,
        ],
        [
            useChinese ? "三維 Evans index 估計" : "3D Evans index estimate",
            formatEvansRatio(estimate.ratio),
        ],
    ];
};

const normalizeVector = (value, fallback = []) => {
    if (!Array.isArray(value)) return fallback;
    return value.map((item) => Number(item)).filter((item) => Number.isFinite(item));
};

const getLargestLesion = (lesionStats = []) => {
    if (!Array.isArray(lesionStats) || lesionStats.length === 0) return null;
    return lesionStats.reduce((largest, lesion) => {
        const lesionVolume = Number(lesion?.volume_mm3 || lesion?.volume_cm3 * 1000 || 0);
        const largestVolume = Number(largest?.volume_mm3 || largest?.volume_cm3 * 1000 || 0);
        return lesionVolume > largestVolume ? lesion : largest;
    }, lesionStats[0]);
};

const formatCentroid = (centroid) => {
    const values = normalizeVector(centroid);
    if (values.length < 3) return "-";
    return `Z ${formatNumber(values[0], 1)}, Y ${formatNumber(values[1], 1)}, X ${formatNumber(values[2], 1)}`;
};

const formatLesionExtent = (bbox, spacing) => {
    if (!Array.isArray(bbox) || bbox.length < 2) return "-";
    const start = normalizeVector(bbox[0]);
    const end = normalizeVector(bbox[1]);
    if (start.length < 3 || end.length < 3 || spacing.length < 3) return "-";

    const extentZ = Math.max(0, end[0] - start[0] + 1) * spacing[2];
    const extentY = Math.max(0, end[1] - start[1] + 1) * spacing[1];
    const extentX = Math.max(0, end[2] - start[2] + 1) * spacing[0];
    return `X ${formatNumber(extentX, 1)} mm / Y ${formatNumber(extentY, 1)} mm / Z ${formatNumber(extentZ, 1)} mm`;
};

const buildTable = (parent, rows, t, className = "") => {
    const table = document.createElement("table");
    table.className = `pdf-table ${className}`.trim();
    table.innerHTML = `
        <thead>
            <tr>
                <th>${t?.("pdf.metric") || "Metric"}</th>
                <th>${t?.("pdf.value") || "Value"}</th>
            </tr>
        </thead>
        <tbody>
            ${rows
                .map(
                    ([label, value]) => `
                        <tr>
                            <td>${label}</td>
                            <td>${value}</td>
                        </tr>
                    `,
                )
                .join("")}
        </tbody>
    `;
    parent.appendChild(table);
    return table;
};

const appendResearchVolumeSection = ({
    body,
    estimate,
    useChinese,
    title,
    rows,
    disclaimer,
    formatUnavailableReason = (reason, chinese) => (
        formatVentricleUnavailableReasonForPdf(reason, chinese)
    ),
    t,
}) => {
    if (!estimate) return;
    appendText(
        body,
        "div",
        useChinese ? title.zh : title.en,
        "pdf-section-title",
    );
    buildTable(
        body,
        estimate.available
            ? rows(estimate, useChinese)
            : [[
                useChinese ? "狀態" : "Status",
                formatUnavailableReason(estimate.reason || "unknown", useChinese),
            ]],
        t,
        "pdf-table-compact",
    );
    appendText(
        body,
        "div",
        useChinese ? disclaimer.zh : disclaimer.en,
        "pdf-disclaimer",
    );
};

const captureElementImage = async (selector) => {
    const element = document.querySelector(selector);
    if (!element) return null;

    try {
        const canvas = await html2canvas(element, {
            scale: 2,
            useCORS: true,
            backgroundColor: "#ffffff",
            logging: false,
        });
        return canvas.toDataURL("image/png");
    } catch (error) {
        console.error("PDF capture error:", error);
        return null;
    }
};

const createReportElement = async (activeModel, t) => {
    const result = activeModel.result || {};
    const voxelCount = Number(result?.voxel_count || 0);
    const hasBleeding = Boolean(result?.has_suspected_hemorrhage);
    const volumeMl =
        Number(result?.volume_cm3) || (Number(result?.volume_mm3) || 0) / 1000;
    const formattedVolume = volumeMl >= 10 ? volumeMl.toFixed(1) : volumeMl.toFixed(2);
    const cleanName = activeModel.name.replace(".nii.gz", "").replace(".nii", "");
    const reportNo = `BR-${Date.now().toString().slice(-8)}`;
    const dateText = activeModel.uploadedAt || result.created_at || new Date().toLocaleString();
    const resultText = hasBleeding
        ? t?.("results.suspectedBleeding") || "Suspected hemorrhage detected"
        : t?.("results.noSuspectedBleeding") || "No suspected hemorrhage detected";
    const spacing = normalizeVector(activeModel.spacing || result.spacing, [1, 1, 1]);
    const dimensions = normalizeVector(activeModel.dimensions || result.dimensions);
    const voxelSizeMm3 =
        spacing.length >= 3 ? spacing[0] * spacing[1] * spacing[2] : null;
    const lesionStats = Array.isArray(result.lesion_stats) ? result.lesion_stats : [];
    const largestLesion = getLargestLesion(lesionStats);
    const lesionCount = Number(result.num_lesions ?? lesionStats.length ?? 0);
    const ventricleVolumeEstimate =
        activeModel?.anatomyStatus?.third_fourth_ventricle_volume_estimate
        || result?.anatomy_status?.third_fourth_ventricle_volume_estimate
        || result?.third_fourth_ventricle_volume_estimate;
    const lateralVentricleVolumeEstimate =
        activeModel?.anatomyStatus?.lateral_ventricle_volume_estimate
        || result?.anatomy_status?.lateral_ventricle_volume_estimate
        || result?.lateral_ventricle_volume_estimate;
    const intracranialVolumeEstimate =
        activeModel?.anatomyStatus?.intracranial_volume_estimate
        || result?.anatomy_status?.intracranial_volume_estimate
        || result?.intracranial_volume_estimate;
    const evansIndexEstimate = selectEvansIndexEstimate(activeModel);
    const useChineseLabels = /[\u4e00-\u9fff]/.test(
        t?.("pdf.reportTitle") || "",
    );

    const page = document.createElement("div");
    page.className = "pdf-page";
    page.innerHTML = `
        <style>
            .pdf-page {
                width: 794px;
                min-height: 1123px;
                box-sizing: border-box;
                background: #ffffff;
                color: #111827;
                font-family: "Microsoft JhengHei", "Noto Sans TC", "PingFang TC", "Segoe UI", Arial, sans-serif;
                padding: 0;
                position: fixed;
                left: -10000px;
                top: 0;
                z-index: -1;
            }
            .pdf-header {
                background: #2563eb;
                color: #ffffff;
                padding: 26px 42px 22px;
                text-align: center;
            }
            .pdf-brand {
                font-size: 28px;
                font-weight: 800;
                letter-spacing: 0;
                margin-bottom: 8px;
            }
            .pdf-title {
                font-size: 18px;
                font-weight: 600;
            }
            .pdf-body {
                padding: 28px 62px 28px;
            }
            .pdf-section-title {
                font-size: 15px;
                font-weight: 800;
                margin: 0 0 10px;
            }
            .pdf-info-box {
                border: 1px solid #cbd5e1;
                padding: 14px 18px;
                margin-bottom: 18px;
                line-height: 1.75;
                font-size: 13px;
            }
            .pdf-status {
                color: #ffffff;
                text-align: center;
                font-size: 18px;
                font-weight: 800;
                padding: 12px;
                margin: 8px 0 16px;
                background: ${hasBleeding ? "#FF4D4D" : "#23C997"};
            }
            .pdf-table {
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 18px;
                font-size: 12.5px;
            }
            .pdf-table th {
                text-align: left;
                background: #f1f5f9;
                padding: 8px 12px;
                border-bottom: 1px solid #d1d5db;
            }
            .pdf-table td {
                padding: 8px 12px;
                border-bottom: 1px solid #d1d5db;
                vertical-align: top;
            }
            .pdf-table-compact {
                margin-bottom: 16px;
            }
            .pdf-two-column {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 16px;
                align-items: start;
            }
            .pdf-visual-grid {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 18px;
                margin-top: 10px;
            }
            .pdf-visual-card {
                border: 1px solid #d1d5db;
                background: #f8fafc;
                padding: 14px;
                min-height: 216px;
                box-sizing: border-box;
            }
            .pdf-card-title {
                font-size: 12.5px;
                font-weight: 800;
                margin-bottom: 10px;
            }
            .pdf-visual-img {
                width: 100%;
                height: 160px;
                object-fit: contain;
                background: #ffffff;
            }
            .pdf-chart {
                height: 160px;
                display: flex;
                align-items: flex-end;
                gap: 2px;
                padding: 12px 8px 0;
                border-left: 1px solid #475569;
                border-bottom: 1px solid #475569;
                background: #ffffff;
                box-sizing: border-box;
            }
            .pdf-chart-bar {
                flex: 1;
                min-width: 2px;
                background: #2563eb;
            }
            .pdf-chart-axis {
                text-align: center;
                margin-top: 6px;
                font-size: 10px;
            }
            .pdf-empty-chart {
                width: 100%;
                align-self: center;
                text-align: center;
                color: #64748b;
            }
            .pdf-disclaimer {
                background: #fff3cd;
                color: #7c2d12;
                padding: 14px 18px;
                font-size: 12px;
                line-height: 1.6;
                margin-top: 24px;
                text-align: center;
            }
            .pdf-footer {
                display: flex;
                justify-content: space-between;
                align-items: end;
                font-size: 11px;
                margin-top: 14px;
            }
            .pdf-signature {
                min-width: 150px;
                text-align: center;
                border-top: 1px solid #64748b;
                padding-top: 6px;
            }
        </style>
    `;

    const header = document.createElement("div");
    header.className = "pdf-header";
    appendText(header, "div", "BRAINING AI", "pdf-brand");
    appendText(header, "div", t?.("pdf.reportTitle") || "Brain Hemorrhage Analysis Report", "pdf-title");
    page.appendChild(header);

    const body = document.createElement("div");
    body.className = "pdf-body";
    page.appendChild(body);

    appendText(body, "div", t?.("pdf.patientInfo") || "Patient Information", "pdf-section-title");
    const info = document.createElement("div");
    info.className = "pdf-info-box";
    body.appendChild(info);
    appendText(info, "div", `${t?.("pdf.reportNumber") || "Report No"}: ${reportNo}`);
    appendText(info, "div", `${t?.("pdf.patientId") || "Patient ID"}: ${cleanName}`);
    appendText(info, "div", `${t?.("pdf.analysisDate") || "Analysis Date"}: ${dateText}`);
    appendText(body, "div", t?.("pdf.analysisResults") || "Analysis Results", "pdf-section-title");
    appendText(body, "div", resultText, "pdf-status");

    buildTable(
        body,
        [
            [t?.("analysis.hemorrhageVolume") || "Hemorrhage volume", `${hasBleeding ? formattedVolume : "0.00"} mL`],
            [t?.("analysis.maskVoxelCount") || "Mask voxel count", `${voxelCount.toLocaleString()} voxels`],
            [t?.("pdf.lesionCount") || "Lesion count", lesionCount.toLocaleString()],
        ],
        t,
        "pdf-table-compact",
    );

    appendResearchVolumeSection({
        body,
        estimate: intracranialVolumeEstimate,
        useChinese: useChineseLabels,
        title: {
            zh: "顱內容積與重建腦室占比估計",
            en: "Intracranial volume and reconstructed ventricle ratio estimates",
        },
        rows: buildIntracranialVolumeReportRows,
        disclaimer: {
            zh: INTRACRANIAL_RESEARCH_TEXT.zh,
            en: INTRACRANIAL_RESEARCH_TEXT.en,
        },
        t,
    });

    appendResearchVolumeSection({
        body,
        estimate: evansIndexEstimate,
        useChinese: useChineseLabels,
        title: {
            zh: "Evans index 量測估計",
            en: "Evans index measurement estimate",
        },
        rows: buildEvansIndexReportRows,
        disclaimer: {
            zh: EVANS_RESEARCH_TEXT.zh,
            en: EVANS_RESEARCH_TEXT.en,
        },
        formatUnavailableReason: formatEvansUnavailableReasonForPdf,
        t,
    });

    appendResearchVolumeSection({
        body,
        estimate: lateralVentricleVolumeEstimate,
        useChinese: useChineseLabels,
        title: {
            zh: "左右側腦室體積與表面積估計",
            en: "Lateral ventricle volume and surface area estimates",
        },
        rows: buildLateralVentricleVolumeReportRows,
        disclaimer: {
            zh: "體積與網格表面積皆為研究性估計，不是左右側腦室、腦室內出血或總腦脊髓液臨床真值。",
            en: "Volume and mesh surface area are research estimates, not clinical ground truth for lateral ventricles, IVH, or total CSF.",
        },
        t,
    });

    appendResearchVolumeSection({
        body,
        estimate: ventricleVolumeEstimate,
        useChinese: useChineseLabels,
        title: {
            zh: "第三／第四腦室體積與表面積估計",
            en: "Third/fourth ventricle volume and surface area estimates",
        },
        rows: buildVentricleVolumeReportRows,
        disclaimer: {
            zh: "體積與網格表面積皆為研究性估計，不是腦室、腦室內出血或總腦脊髓液臨床真值。",
            en: "Volume and mesh surface area are research estimates, not clinical ground truth for ventricles, IVH, or total CSF.",
        },
        t,
    });

    appendText(body, "div", t?.("pdf.technicalDetails") || "Imaging and Scan Parameters", "pdf-section-title");
    buildTable(
        body,
        [
            [t?.("pdf.imageMatrix") || "Image matrix", dimensions.length >= 3 ? `${dimensions[0]} x ${dimensions[1]} x ${dimensions[2]}` : "-"],
            [
                t?.("pdf.voxelSpacing") || "Voxel spacing",
                spacing.length >= 3
                    ? `X ${formatNumber(spacing[0], 2)} mm / Y ${formatNumber(spacing[1], 2)} mm / Z ${formatNumber(spacing[2], 2)} mm`
                    : "-",
            ],
            [t?.("pdf.sliceThicknessAxial") || "Axial slice thickness", formatOptionalNumber(spacing[2], 2, " mm")],
            [t?.("pdf.sliceThicknessCoronal") || "Coronal slice thickness", formatOptionalNumber(spacing[1], 2, " mm")],
            [t?.("pdf.sliceThicknessSagittal") || "Sagittal slice thickness", formatOptionalNumber(spacing[0], 2, " mm")],
            [t?.("pdf.voxelSize") || "Single voxel volume", formatOptionalNumber(voxelSizeMm3, 4, " mm3")],
        ],
        t,
        "pdf-table-compact",
    );

    const statsGrid = document.createElement("div");
    statsGrid.className = "pdf-two-column";
    body.appendChild(statsGrid);

    const lesionSection = document.createElement("div");
    statsGrid.appendChild(lesionSection);
    appendText(lesionSection, "div", t?.("pdf.lesionDetails") || "Lesion Statistics", "pdf-section-title");
    buildTable(
        lesionSection,
        [
            [t?.("pdf.lesionCount") || "Lesion count", lesionCount.toLocaleString()],
            [
                t?.("pdf.largestLesionVolume") || "Largest lesion volume",
                largestLesion
                    ? formatOptionalNumber(
                          Number(largestLesion.volume_cm3) || Number(largestLesion.volume_mm3 || 0) / 1000,
                          2,
                          " mL",
                      )
                    : "-",
            ],
            [
                t?.("pdf.largestLesionVoxels") || "Largest lesion voxels",
                largestLesion?.voxel_count ? Number(largestLesion.voxel_count).toLocaleString() : "-",
            ],
            [t?.("pdf.largestLesionCentroid") || "Largest lesion centroid", formatCentroid(largestLesion?.centroid)],
            [t?.("pdf.lesionExtent") || "Largest lesion extent", formatLesionExtent(largestLesion?.bbox, spacing)],
        ],
        t,
    );

    appendText(body, "div", t?.("pdf.visualizations") || "Visualizations", "pdf-section-title");
    const visualGrid = document.createElement("div");
    visualGrid.className = "pdf-visual-grid";
    body.appendChild(visualGrid);

    const viewCard = document.createElement("div");
    viewCard.className = "pdf-visual-card";
    appendText(viewCard, "div", t?.("pdf.visual3d") || t?.("analysis.renderTitle") || "3D visualization", "pdf-card-title");
    const imageData = await captureElementImage(".brain-canvas-container");
    if (imageData) {
        const img = document.createElement("img");
        img.className = "pdf-visual-img";
        img.src = imageData;
        viewCard.appendChild(img);
    }
    visualGrid.appendChild(viewCard);

    appendText(body, "div", t?.("pdf.disclaimer") || "", "pdf-disclaimer");
    const footer = document.createElement("div");
    footer.className = "pdf-footer";
    appendText(footer, "div", `${t?.("pdf.generatedAt") || "Generated at"}: ${new Date().toLocaleString()}`);
    appendText(footer, "div", t?.("pdf.doctorSignature") || "Doctor signature", "pdf-signature");
    body.appendChild(footer);

    return page;
};

export const exportAnalysisToPDF = async (models, activeModelId, t = null) => {
    const btn = document.querySelector(".export-pdf-btn");
    const oldText = btn ? btn.innerText : "";
    let reportElement = null;

    try {
        const activeModel = models.find((m) => m.id === activeModelId);
        if (!activeModel || !activeModel.result) {
            alert(t?.("pdf.noData") || "Analysis results are required to generate a report.");
            return;
        }

        if (btn) btn.innerText = t?.("pdf.preparing") || "Preparing...";

        reportElement = await createReportElement(activeModel, t);
        document.body.appendChild(reportElement);

        const canvas = await html2canvas(reportElement, {
            scale: 2,
            useCORS: true,
            backgroundColor: "#ffffff",
            logging: false,
        });

        const pdf = new jsPDF("portrait", "mm", "a4");
        const imgData = canvas.toDataURL("image/png");
        const pageWidth = 210;
        const pageHeight = 297;
        const imgHeight = (canvas.height * pageWidth) / canvas.width;
        let position = 0;
        let remainingHeight = imgHeight;

        pdf.addImage(imgData, "PNG", 0, position, pageWidth, imgHeight);
        remainingHeight -= pageHeight;

        while (remainingHeight > 0) {
            position = remainingHeight - imgHeight;
            pdf.addPage();
            pdf.addImage(imgData, "PNG", 0, position, pageWidth, imgHeight);
            remainingHeight -= pageHeight;
        }

        const cleanName = activeModel.name.replace(".nii.gz", "").replace(".nii", "");
        const dateStr = new Date().toISOString().split("T")[0];
        pdf.save(`Braining_Report_${cleanName}_${dateStr}.pdf`);
    } catch (error) {
        console.error("PDF Generation Error:", error);
        alert((t?.("pdf.pdfError") || t?.("alerts.pdfError") || "PDF generation error") + ":\n" + error.message);
    } finally {
        if (reportElement?.parentNode) reportElement.parentNode.removeChild(reportElement);
        if (btn) btn.innerText = oldText || t?.("analysis.exportPDF") || "Download Report (PDF)";
    }
};
