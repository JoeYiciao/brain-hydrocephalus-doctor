import {
    LuActivity,
    LuCircleAlert,
    LuCircleCheck,
    LuMaximize2,
    LuMinimize2,
    LuMove,
    LuScanLine,
} from "react-icons/lu";
import { useCallback, useEffect, useRef, useState } from "react";
import BrainViewer from "../3d/BrainViewer";
import HydrocephalusScreening from "../HydrocephalusScreening";
import SliceViewer from "../viewers/SliceViewer";
import { getMidlineShiftPresentation } from "../../utils/midlineShiftPresentation";
import { getIntracranialVolumePresentation } from "../../utils/intracranialVolumePresentation";
import {
    buildEvansSliceNavigationRequest,
    getEvansIndexPresentation,
    selectEvansIndexEstimate,
} from "../../utils/evansIndexPresentation";
import {
    getLateralVentricleVolumePresentation,
    getVentricleVolumePresentation,
} from "../../utils/ventricleVolumePresentation";
import {
    ANALYSIS_VIEW_MODES,
    getAnalysisViewPresentation,
    selectAnalysisViewMode,
    toggleAnalysisViewMode,
} from "../../utils/analysisViewMode";
import {
    fitSliceDockOffset,
    getSliceDockKeyboardDelta,
    shouldResetSliceDockOffset,
} from "../../utils/sliceDockPosition";
import { formatStudyDate } from "../../utils/studyDate";

const VentricleVolumeCard = ({ presentation }) => (
    <section className={`ventricle-volume-card ${presentation.available ? "available" : "unavailable"}`}>
        <div className="ventricle-volume-heading">
            <div>
                <small>{presentation.method}</small>
                <b>{presentation.title}</b>
            </div>
            <span>{presentation.available ? "RESEARCH" : "UNAVAILABLE"}</span>
        </div>
        {presentation.available ? (
            <>
                <div className="ventricle-volume-totals">
                    {presentation.totals.map((item) => (
                        <div key={item.key}>
                            <small>{item.label}</small>
                            <b>{item.formatted}</b>
                            <span>{item.formattedMm3}</span>
                        </div>
                    ))}
                </div>
                <div className="ventricle-volume-breakdown" role="table" aria-label={presentation.title}>
                    <div className="ventricle-volume-breakdown-header" role="row">
                        <span aria-hidden="true" />
                        {presentation.totals.map((item) => (
                            <b key={item.key} role="columnheader">{item.label}</b>
                        ))}
                    </div>
                    {presentation.structures.map((item) => (
                        <div key={item.key} role="row">
                            <b role="rowheader">{item.label}</b>
                            {item.metrics.map((metric, index) => (
                                <span
                                    key={presentation.totals[index].key}
                                    role="cell"
                                    data-label={presentation.totals[index].label}
                                >
                                    {metric}
                                </span>
                            ))}
                        </div>
                    ))}
                </div>
                {!presentation.surfaceAreaAvailable && (
                    <p className="ventricle-surface-warning">
                        {presentation.totals[3].label}：{presentation.surfaceAreaReason}
                    </p>
                )}
            </>
        ) : (
            <p>
                {presentation.unavailableLabel}：
                {presentation.reason}
            </p>
        )}
        <small className="ventricle-volume-note">
            {presentation.researchNote}
        </small>
    </section>
);

const IntracranialVolumeCard = ({ presentation }) => (
    <section className={`ventricle-volume-card intracranial-volume-card ${presentation.available ? "available" : "unavailable"}`}>
        <div className="ventricle-volume-heading">
            <div>
                <small>{presentation.method}</small>
                <b>{presentation.title}</b>
            </div>
            <span>{presentation.available ? "RESEARCH" : "UNAVAILABLE"}</span>
        </div>
        {presentation.available ? (
            <div className="ventricle-volume-totals">
                {presentation.metrics.map((item) => (
                    <div key={item.key}>
                        <small>{item.label}</small>
                        <b>{item.formatted}</b>
                        <span>{item.detail}</span>
                    </div>
                ))}
            </div>
        ) : (
            <p>
                {presentation.unavailableLabel}：
                {presentation.reason}
            </p>
        )}
        {presentation.coverageWarning && (
            <p className="ventricle-surface-warning">{presentation.coverageWarning}</p>
        )}
        <small className="ventricle-volume-note">
            {presentation.researchNote}
        </small>
    </section>
);

const EvansIndexCard = ({ presentation, onOpenMeasurement }) => (
    <section className={`ventricle-volume-card evans-index-card ${presentation.available ? "available" : "unavailable"}`}>
        <div className="ventricle-volume-heading">
            <div>
                <small>{presentation.method}</small>
                <b>{presentation.title}</b>
            </div>
            <span>{presentation.available ? "RESEARCH" : "UNAVAILABLE"}</span>
        </div>
        {presentation.available ? (
            <>
                <div className="ventricle-volume-totals">
                    {presentation.metrics.map((item) => (
                        <div key={item.key}>
                            <small>{item.label}</small>
                            <b>{item.formatted}</b>
                            {item.detail && <span>{item.detail}</span>}
                        </div>
                    ))}
                </div>
                <div className="evans-index-actions">
                    <button type="button" onClick={() => onOpenMeasurement("anterior_horn")}>
                        <LuScanLine aria-hidden="true" />
                        {presentation.anteriorButtonLabel}
                    </button>
                    <button type="button" onClick={() => onOpenMeasurement("intracranial")}>
                        <LuScanLine aria-hidden="true" />
                        {presentation.intracranialButtonLabel}
                    </button>
                </div>
            </>
        ) : (
            <p>
                {presentation.unavailableLabel}：
                {presentation.reason}
            </p>
        )}
        {presentation.warnings.length > 0 && (
            <ul className="midline-shift-warnings">
                {presentation.warnings.map((warning, index) => (
                    <li key={`${warning}-${index}`}>
                        <LuCircleAlert aria-hidden="true" /> {warning}
                    </li>
                ))}
            </ul>
        )}
        <small className="ventricle-volume-note">
            {presentation.researchNote}
        </small>
    </section>
);

const AnalysisPage = ({
    models,
    activeModelId,
    handleExportPDF,
    restoringAnalysisSourceId,
    t,
    language,
}) => {
    const [viewMode, setViewMode] = useState(ANALYSIS_VIEW_MODES.SPLIT);
    const [sliceNavigationRequest, setSliceNavigationRequest] = useState(null);
    const [sliceDockDragging, setSliceDockDragging] = useState(false);
    const [detailsOpen, setDetailsOpen] = useState(false);
    const visualsColumnRef = useRef(null);
    const sliceDockRef = useRef(null);
    const sliceDockOffset = useRef({ x: 0, y: 0 });
    const sliceDockDrag = useRef(null);
    const viewPresentation = getAnalysisViewPresentation(viewMode);
    const locale = language?.startsWith("en") ? "en-US" : "zh-TW";
    const activeModel = models.find((model) => model.id === activeModelId);
    const voxelCount = Number(activeModel?.result?.voxel_count || 0);
    const hemorrhageVolumeMl =
        Number(activeModel?.result?.volume_cm3) ||
        Number(activeModel?.result?.volume_mm3 || 0) / 1000;
    const formattedVolume = hemorrhageVolumeMl >= 10
        ? hemorrhageVolumeMl.toFixed(1)
        : hemorrhageVolumeMl.toFixed(2);
    const formattedVoxelCount = voxelCount.toLocaleString(locale);
    const lesionCount = Math.max(
        0,
        Number(activeModel?.result?.lesion_count)
        || Number(activeModel?.result?.lesion_stats?.length)
        || 0,
    );
    const hasBleeding = Boolean(activeModel?.result?.has_suspected_hemorrhage);
    const dims = activeModel?.dimensions || [32, 160, 160];
    const spacing = activeModel?.spacing || activeModel?.result?.spacing || [1, 1, 1];
    const sourceId = activeModel?.savedFileName || activeModel?.result?.source_id;
    const anatomyMeshes = activeModel?.anatomy3D || activeModel?.result?.anatomy_models || [];
    const anatomyStatus = activeModel?.anatomyStatus || activeModel?.result?.anatomy_status || {};
    const midlineShift = anatomyStatus?.midline_shift;
    const midlinePresentation = midlineShift
        ? getMidlineShiftPresentation(midlineShift, language)
        : null;
    const ventricleVolumeStatus = anatomyStatus?.third_fourth_ventricle_volume_estimate
        || activeModel?.result?.third_fourth_ventricle_volume_estimate;
    const ventricleVolumePresentation = ventricleVolumeStatus
        ? getVentricleVolumePresentation(ventricleVolumeStatus, language)
        : null;
    const lateralVentricleVolumeStatus = anatomyStatus?.lateral_ventricle_volume_estimate
        || activeModel?.result?.lateral_ventricle_volume_estimate;
    const lateralVentricleVolumePresentation = lateralVentricleVolumeStatus
        ? getLateralVentricleVolumePresentation(lateralVentricleVolumeStatus, language)
        : null;
    const intracranialVolumeStatus = anatomyStatus?.intracranial_volume_estimate
        || activeModel?.result?.intracranial_volume_estimate;
    const intracranialVolumePresentation = intracranialVolumeStatus
        ? getIntracranialVolumePresentation(intracranialVolumeStatus, language)
        : null;
    const evansIndexStatus = selectEvansIndexEstimate(activeModel);
    const evansIndexPresentation = evansIndexStatus
        ? getEvansIndexPresentation(evansIndexStatus, language)
        : null;
    const evidenceLayoutClass = [
        "result-content",
        midlinePresentation ? "with-midline-shift" : "without-midline-shift",
    ].filter(Boolean).join(" ");
    const hasAnatomyMesh = anatomyMeshes.some((item) => {
        const mesh = item?.mesh || item;
        return mesh?.vertices?.length && mesh?.faces?.length;
    });
    const has3DModel = Boolean(
        activeModel?.lesion3D?.vertices?.length ||
        activeModel?.result?.lesion_model?.vertices?.length ||
        hasAnatomyMesh,
    );
    const isRestoring3D = Boolean(sourceId && restoringAnalysisSourceId === sourceId);
    const displayResult = hasBleeding
        ? t("results.suspectedBleeding")
        : t("results.noSuspectedBleeding");
    const studyDate = formatStudyDate(activeModel?.uploadedAt, locale);
    const toggleFocusView = (view) => {
        setViewMode((current) => toggleAnalysisViewMode(current, view));
    };
    const getSliceDockBounds = () => (
        visualsColumnRef.current?.querySelector(".visualization-panel")
        || visualsColumnRef.current
    );
    const applySliceDockOffset = useCallback((nextOffset) => {
        sliceDockOffset.current = nextOffset;
        sliceDockRef.current?.style.setProperty("--slice-drag-x", `${nextOffset.x}px`);
        sliceDockRef.current?.style.setProperty("--slice-drag-y", `${nextOffset.y}px`);
    }, []);
    useEffect(() => {
        let frameId;
        const keepDockInBounds = () => {
            const dock = sliceDockRef.current;
            const bounds = visualsColumnRef.current?.querySelector(".visualization-panel")
                || visualsColumnRef.current;
            if (!dock) return;
            if (viewMode !== ANALYSIS_VIEW_MODES.SPLIT
                || shouldResetSliceDockOffset(window.innerWidth)) {
                applySliceDockOffset({ x: 0, y: 0 });
                return;
            }
            if (!bounds) return;
            applySliceDockOffset(fitSliceDockOffset({
                currentOffset: sliceDockOffset.current,
                desiredOffset: sliceDockOffset.current,
                dockRect: dock.getBoundingClientRect(),
                boundsRect: bounds.getBoundingClientRect(),
            }));
        };
        const scheduleFit = () => {
            window.cancelAnimationFrame(frameId);
            frameId = window.requestAnimationFrame(keepDockInBounds);
        };

        scheduleFit();
        window.addEventListener("resize", scheduleFit);
        const resizeObserver = typeof ResizeObserver === "undefined"
            ? null
            : new ResizeObserver(scheduleFit);
        if (resizeObserver) {
            if (sliceDockRef.current) resizeObserver.observe(sliceDockRef.current);
            const bounds = visualsColumnRef.current?.querySelector(".visualization-panel");
            if (bounds) resizeObserver.observe(bounds);
        }

        return () => {
            window.cancelAnimationFrame(frameId);
            window.removeEventListener("resize", scheduleFit);
            resizeObserver?.disconnect();
        };
    }, [activeModelId, applySliceDockOffset, viewMode]);
    const startSliceDockDrag = (event) => {
        if (viewMode !== ANALYSIS_VIEW_MODES.SPLIT || event.button !== 0) return;
        const dock = sliceDockRef.current;
        const bounds = getSliceDockBounds();
        if (!dock || !bounds) return;

        event.preventDefault();
        event.stopPropagation();
        event.currentTarget.setPointerCapture?.(event.pointerId);
        sliceDockDrag.current = {
            pointerId: event.pointerId,
            startX: event.clientX,
            startY: event.clientY,
            originX: sliceDockOffset.current.x,
            originY: sliceDockOffset.current.y,
            dockRect: dock.getBoundingClientRect(),
            boundsRect: bounds.getBoundingClientRect(),
        };
        setSliceDockDragging(true);
    };
    const moveSliceDock = (event) => {
        const drag = sliceDockDrag.current;
        if (!drag || drag.pointerId !== event.pointerId) return;
        const rawX = event.clientX - drag.startX;
        const rawY = event.clientY - drag.startY;
        applySliceDockOffset(fitSliceDockOffset({
            currentOffset: { x: drag.originX, y: drag.originY },
            desiredOffset: { x: drag.originX + rawX, y: drag.originY + rawY },
            dockRect: drag.dockRect,
            boundsRect: drag.boundsRect,
        }));
    };
    const finishSliceDockDrag = (event) => {
        const drag = sliceDockDrag.current;
        if (!drag || drag.pointerId !== event.pointerId) return;
        if (event.currentTarget.hasPointerCapture?.(event.pointerId)) {
            event.currentTarget.releasePointerCapture(event.pointerId);
        }
        sliceDockDrag.current = null;
        setSliceDockDragging(false);
    };
    const nudgeSliceDock = (event) => {
        if (viewMode !== ANALYSIS_VIEW_MODES.SPLIT) return;
        const delta = getSliceDockKeyboardDelta(event.key, event.shiftKey);
        if (!delta) return;

        const dock = sliceDockRef.current;
        const bounds = getSliceDockBounds();
        if (!dock || !bounds) return;
        event.preventDefault();
        applySliceDockOffset(fitSliceDockOffset({
            currentOffset: sliceDockOffset.current,
            desiredOffset: {
                x: sliceDockOffset.current.x + delta.x,
                y: sliceDockOffset.current.y + delta.y,
            },
            dockRect: dock.getBoundingClientRect(),
            boundsRect: bounds.getBoundingClientRect(),
        }));
    };
    const openMaximumShiftSlice = () => {
        const sourceSliceIndex = Number(midlineShift?.source_slice_index);
        if (!Number.isInteger(sourceSliceIndex) || sourceSliceIndex < 0) return;
        setSliceNavigationRequest((current) => ({
            sourceId,
            index: sourceSliceIndex,
            token: Number(current?.token || 0) + 1,
        }));
        setViewMode(ANALYSIS_VIEW_MODES.SLICE);
    };
    const openEvansMeasurementSlice = (measurement) => {
        const request = buildEvansSliceNavigationRequest(
            evansIndexStatus,
            measurement,
            sourceId,
            sliceNavigationRequest?.token,
        );
        if (!request) return;
        setSliceNavigationRequest(request);
        setViewMode(ANALYSIS_VIEW_MODES.SLICE);
    };

    if (!activeModel) {
        return (
            <div className="empty-analysis neuroflow-empty-analysis">
                <LuScanLine aria-hidden="true" />
                <h2>{t("analysis.selectPatient")}</h2>
                <p>{t("clinical.analysis.emptyDescription")}</p>
            </div>
        );
    }

    return (
        <div className="analysis-page neuroflow-analysis">
            <header className="analysis-page-header">
                <div className="analysis-title-block">
                    <p className="analysis-kicker">{t("clinical.analysis.kicker")}</p>
                    <h2>{activeModel.name}</h2>
                    <p className="analysis-study-meta">
                        {dims.join(" × ")} {t("clinical.analysis.voxelUnit")} <span>•</span> {spacing.map((value) => Number(value || 0).toFixed(2)).join(" / ")} mm <span>•</span> {studyDate || t("clinical.analysis.localAcquisition")}
                    </p>
                </div>
                <div className="analysis-header-actions">
                    <div className="analysis-sync-status">
                        <span><LuActivity aria-hidden="true" /></span>
                        <div>
                            <b>{activeModel.result ? t("clinical.analysis.modelSynchronized") : t("clinical.analysis.studyStaged")}</b>
                            <small>{sourceId || t("clinical.analysis.localStudySource")}</small>
                        </div>
                    </div>
                    <div
                        className="analysis-quick-facts"
                        aria-label={t("clinical.analysis.studySummary")}
                    >
                        <article className="analysis-quick-fact">
                            <span>{t("clinical.analysis.estimatedHemorrhageVolume")}</span>
                            <strong>
                                {hasBleeding ? formattedVolume : "0.00"}
                                <small>mL</small>
                            </strong>
                            <small>{t("clinical.analysis.automaticSegmentation")}</small>
                        </article>
                        <article className="analysis-quick-fact">
                            <span>{t("clinical.analysis.midlineShift")}</span>
                            <strong>{midlinePresentation?.value || t("clinical.analysis.unavailable")}</strong>
                            <small>{midlinePresentation?.direction || t("clinical.analysis.awaitingResult")}</small>
                        </article>
                    </div>
                </div>
            </header>

            <div className="analysis-workspace">
                <section
                    className={`visuals-column ${viewPresentation.focusClass}`.trim()}
                    data-view-mode={viewPresentation.mode}
                    aria-label={t("clinical.analysis.visualizationWorkspace")}
                    ref={visualsColumnRef}
                >
                    <div className="analysis-view-mode-bar">
                        <div className="analysis-view-mode-options" role="group" aria-label={t("analysis.viewMode")}>
                            {[
                                {
                                    mode: ANALYSIS_VIEW_MODES.SPLIT,
                                    badge: "3D + 2D",
                                    label: t("analysis.dualView"),
                                },
                                {
                                    mode: ANALYSIS_VIEW_MODES.MODEL,
                                    badge: "3D",
                                    label: t("analysis.enlarge3D"),
                                },
                                {
                                    mode: ANALYSIS_VIEW_MODES.SLICE,
                                    badge: "2D",
                                    label: t("analysis.enlarge2D"),
                                },
                            ].map((option) => (
                                <button
                                    key={option.mode}
                                    type="button"
                                    className={viewMode === option.mode ? "active" : ""}
                                    onClick={() => setViewMode((current) => (
                                        selectAnalysisViewMode(current, option.mode)
                                    ))}
                                    aria-pressed={viewMode === option.mode}
                                >
                                    <b aria-hidden="true">{option.badge}</b>
                                    <span>{option.label}</span>
                                </button>
                            ))}
                        </div>
                        <span className="viewer-sync-status">
                            {t("clinical.analysis.viewPositionsSynchronized")}
                        </span>
                    </div>

                    <section
                        className="visualization-panel"
                        aria-hidden={!viewPresentation.modelVisible}
                    >
                        <div className="visualization-titlebar">
                            <div>
                                <p>{t("clinical.analysis.volumetricOverlay")}</p>
                                <h3>{t("analysis.renderTitle")}</h3>
                            </div>
                            <div className="visualization-title-actions">
                                <span className={has3DModel ? "is-live" : ""}>
                                    <i /> {has3DModel ? t("clinical.analysis.interactiveModel") : t("clinical.analysis.awaitingGeometry")}
                                </span>
                                <button
                                    className={`viewer-focus-button ${viewMode === ANALYSIS_VIEW_MODES.MODEL ? "active" : ""}`}
                                    type="button"
                                    onClick={() => toggleFocusView("model")}
                                    aria-pressed={viewMode === ANALYSIS_VIEW_MODES.MODEL}
                                    aria-label={viewMode === ANALYSIS_VIEW_MODES.MODEL ? t("analysis.restoreView") : t("analysis.focusView")}
                                    title={viewMode === ANALYSIS_VIEW_MODES.MODEL ? t("analysis.restoreView") : t("analysis.focusView")}
                                >
                                    {viewMode === ANALYSIS_VIEW_MODES.MODEL ? <LuMinimize2 aria-hidden="true" /> : <LuMaximize2 aria-hidden="true" />}
                                    <span>{viewMode === ANALYSIS_VIEW_MODES.MODEL ? t("analysis.restoreView") : t("analysis.focusView")}</span>
                                </button>
                            </div>
                        </div>
                        <div className="precision-viewport">
                            {has3DModel ? (
                                <BrainViewer
                                    brainData={null}
                                    lesionData={activeModel.lesion3D || activeModel.result?.lesion_model}
                                    skullData={null}
                                    intracranialData={null}
                                    anatomyData={anatomyMeshes}
                                    anatomyStatus={anatomyStatus}
                                    sourceId={sourceId}
                                    dimensions={dims}
                                    spacing={spacing}
                                    lesionStats={activeModel.result?.lesion_stats || []}
                                    isVisible={viewPresentation.modelVisible}
                                    t={t}
                                    language={language}
                                />
                            ) : isRestoring3D ? (
                                <div className="loading-3d">
                                    <div className="scanner-line" />
                                    {t("status.restoring3d")}
                                </div>
                            ) : (
                                <div className="model-unavailable">
                                    <LuScanLine aria-hidden="true" />
                                    <strong>{t("status.modelUnavailable")}</strong>
                                    <span>{t("status.modelUnavailableHint")}</span>
                                    {activeModel.restoreError && <small>{activeModel.restoreError}</small>}
                                </div>
                            )}
                        </div>
                    </section>

                    <section
                        className={`slice-precision-panel ${sliceDockDragging ? "is-dragging" : ""}`.trim()}
                        aria-hidden={!viewPresentation.sliceVisible}
                        ref={sliceDockRef}
                    >
                        <button
                            type="button"
                            className="slice-dock-drag-handle"
                            tabIndex={viewMode === ANALYSIS_VIEW_MODES.SPLIT ? 0 : -1}
                            aria-disabled={viewMode !== ANALYSIS_VIEW_MODES.SPLIT}
                            aria-label={t("clinical.analysis.move2DViewer")}
                            title={t("clinical.analysis.move2DViewerHint")}
                            onPointerDown={startSliceDockDrag}
                            onPointerMove={moveSliceDock}
                            onPointerUp={finishSliceDockDrag}
                            onPointerCancel={finishSliceDockDrag}
                            onKeyDown={nudgeSliceDock}
                        >
                            <LuMove aria-hidden="true" />
                            <span>{t("clinical.analysis.move2DViewerLabel")}</span>
                        </button>
                        <SliceViewer
                            sourceId={sourceId}
                            dimensions={dims}
                            spacing={spacing}
                            anatomyData={anatomyMeshes}
                            navigationRequest={sliceNavigationRequest}
                            isFocused={viewMode === ANALYSIS_VIEW_MODES.SLICE}
                            onToggleFocus={() => toggleFocusView("slice")}
                            t={t}
                            language={language}
                        />
                    </section>

                    <div className="analysis-footer-metrics" aria-label={t("clinical.analysis.studyTelemetry")}>
                        <article>
                            <span className="metric-icon"><LuScanLine /></span>
                            <div><small>{t("clinical.analysis.acquisition")}</small><b>{spacing.map((value) => Number(value || 0).toFixed(2)).join(" / ")} mm</b></div>
                        </article>
                        <article className={hasBleeding ? "attention" : "stable"}>
                            <span className="metric-icon">{hasBleeding ? <LuCircleAlert /> : <LuCircleCheck />}</span>
                            <div><small>{t("clinical.analysis.clinicalStatus")}</small><b>{displayResult}</b></div>
                        </article>
                    </div>
                </section>

                <section className="analysis-summary-ribbon" aria-label={t("clinical.analysis.studySummary")}>
                    <article className="analysis-summary-cell">
                        <h3>{t("clinical.analysis.estimatedHemorrhageVolume")}</h3>
                        <strong className="analysis-summary-value risk">
                            {hasBleeding ? formattedVolume : "0.00"}
                            <small>mL</small>
                        </strong>
                        <p>{formattedVoxelCount} {t("clinical.analysis.voxels")} / {lesionCount} {t("clinical.analysis.lesions")}</p>
                    </article>
                    <article className="analysis-summary-cell">
                        <h3>{t("clinical.analysis.midlineShift")}</h3>
                        <strong className="analysis-summary-value risk">
                            {midlinePresentation?.value || t("clinical.analysis.unavailable")}
                        </strong>
                        <p>{midlinePresentation?.direction || t("clinical.analysis.awaitingResult")}</p>
                        {midlinePresentation?.slice && (
                            <button className="analysis-summary-primary" type="button" onClick={openMaximumShiftSlice}>
                                {t("clinical.analysis.openMeasurementSlice")}
                            </button>
                        )}
                    </article>
                    <article className="analysis-summary-cell analysis-summary-quality">
                        <h3>{t("clinical.analysis.measurementQuality")}</h3>
                        <div className="analysis-summary-warning">
                            {midlinePresentation?.warnings?.length
                                ? midlinePresentation.warnings.join(" ")
                                : t("clinical.analysis.noAdditionalMeasurementWarning")}
                        </div>
                        <div className="analysis-summary-actions">
                            <button type="button" onClick={handleExportPDF}>
                                {t("clinical.analysis.downloadReport")}
                            </button>
                        </div>
                        {activeModel?.result?.segmentation_export && (
                            <p role={activeModel.result.segmentation_export.status === "error" ? "alert" : "status"}>
                                {activeModel.result.segmentation_export.message}
                            </p>
                        )}
                    </article>
                </section>

                <HydrocephalusScreening
                    key={`${sourceId || activeModelId}-${activeModel?.result?.created_at || ""}`}
                    sourceId={sourceId}
                    initialResult={activeModel?.result?.hydrocephalus_screening}
                />

                <details
                    className="analysis-detail-disclosure"
                    open={detailsOpen}
                    onToggle={(event) => setDetailsOpen(event.currentTarget.open)}
                    hidden={!viewPresentation.telemetryVisible}
                >
                    <summary>{t("clinical.analysis.detailedClinicalEvidence")}</summary>
                    <aside
                        className={`result-panel neuroflow-telemetry ${hasBleeding ? "bleeding-detected" : "safe-detected"}`}
                    >
                    <div className="telemetry-heading">
                        <div>
                            <p>{t("clinical.analysis.liveTelemetry")}</p>
                            <h3>{t("clinical.analysis.clinicalAnalytics")}</h3>
                        </div>
                    </div>

                    {activeModel.result ? (
                        <div className={evidenceLayoutClass}>
                            <section className="telemetry-primary-card">
                                <div className="telemetry-card-label">
                                    <span>{t("clinical.analysis.estimatedHemorrhageVolume")}</span>
                                    <b className={hasBleeding ? "risk" : "normal"}>{hasBleeding ? t("clinical.analysis.attention") : t("results.noSuspectedBleeding")}</b>
                                </div>
                                <div className="telemetry-value-row">
                                    <strong>{hasBleeding ? formattedVolume : "0.00"}</strong><small>mL</small>
                                    {hasBleeding && <span>{t("clinical.analysis.activeFinding")}</span>}
                                </div>
                            </section>

                            <div className="telemetry-mini-grid">
                                <article><span>{t("clinical.analysis.voxels")}</span><strong>{formattedVoxelCount}</strong><small>{t("clinical.analysis.maskCount")}</small></article>
                            </div>

                            {midlinePresentation && (
                                <section className={`midline-shift-card ${midlinePresentation.available ? "available" : "unavailable"}`}>
                                    <div className="midline-shift-heading">
                                        <div>
                                            <small>{t("clinical.analysis.midlineShift")}</small>
                                            <b>{t("clinical.analysis.midlineMeasurementPath")}</b>
                                        </div>
                                        <span>{t("clinical.analysis.normalDistance3D")}</span>
                                    </div>
                                    <div className="midline-shift-value">
                                        <strong>{midlinePresentation.value}</strong>
                                        <span>{midlinePresentation.direction}</span>
                                    </div>
                                    {midlinePresentation.p95 && (
                                        <small className="midline-shift-p95">{midlinePresentation.p95}</small>
                                    )}
                                    {midlinePresentation.quality.length > 0 && (
                                        <div className="midline-shift-quality">
                                            {midlinePresentation.quality.map((item) => (
                                                <small key={item}>{item}</small>
                                            ))}
                                        </div>
                                    )}
                                    {midlinePresentation.slice && (
                                        <button type="button" onClick={openMaximumShiftSlice}>
                                            <LuScanLine aria-hidden="true" />
                                            {t("clinical.analysis.openNamedSlice", { slice: midlinePresentation.slice })}
                                        </button>
                                    )}
                                    {midlinePresentation.warnings.length > 0 && (
                                        <ul className="midline-shift-warnings">
                                            {midlinePresentation.warnings.map((warning, index) => (
                                                <li key={`${warning}-${index}`}>
                                                    <LuCircleAlert aria-hidden="true" /> {warning}
                                                </li>
                                            ))}
                                        </ul>
                                    )}
                                </section>
                            )}

                            {(evansIndexPresentation || intracranialVolumePresentation || lateralVentricleVolumePresentation || ventricleVolumePresentation) && (
                                <div className="ventricle-volume-stack">
                                    {evansIndexPresentation && (
                                        <EvansIndexCard
                                            presentation={evansIndexPresentation}
                                            onOpenMeasurement={openEvansMeasurementSlice}
                                        />
                                    )}
                                    {intracranialVolumePresentation && (
                                        <IntracranialVolumeCard presentation={intracranialVolumePresentation} />
                                    )}
                                    {lateralVentricleVolumePresentation && (
                                        <VentricleVolumeCard presentation={lateralVentricleVolumePresentation} />
                                    )}
                                    {ventricleVolumePresentation && (
                                        <VentricleVolumeCard presentation={ventricleVolumePresentation} />
                                    )}
                                </div>
                            )}


                        </div>
                    ) : (
                        <div className="telemetry-empty-state">
                            <LuScanLine />
                            <b>{t("clinical.analysis.analysisQueued")}</b>
                            <span>{t("clinical.analysis.analysisQueuedDescription")}</span>
                        </div>
                    )}
                    </aside>
                </details>
            </div>
        </div>
    );
};

export default AnalysisPage;
