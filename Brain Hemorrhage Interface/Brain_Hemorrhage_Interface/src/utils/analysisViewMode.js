export const ANALYSIS_VIEW_MODES = Object.freeze({
    SPLIT: "split",
    MODEL: "model",
    SLICE: "slice",
});

const isAnalysisViewMode = (mode) => Object.values(ANALYSIS_VIEW_MODES).includes(mode);
const normalizeAnalysisViewMode = (mode) => (
    isAnalysisViewMode(mode) ? mode : ANALYSIS_VIEW_MODES.SPLIT
);

export const selectAnalysisViewMode = (currentMode, requestedMode) => (
    isAnalysisViewMode(requestedMode)
        ? requestedMode
        : normalizeAnalysisViewMode(currentMode)
);

export const toggleAnalysisViewMode = (currentMode, requestedMode) => {
    const normalizedCurrentMode = normalizeAnalysisViewMode(currentMode);
    if (!isAnalysisViewMode(requestedMode)) return normalizedCurrentMode;
    return normalizedCurrentMode === requestedMode
        ? ANALYSIS_VIEW_MODES.SPLIT
        : requestedMode;
};

export const getAnalysisViewPresentation = (mode = ANALYSIS_VIEW_MODES.SPLIT) => {
    if (mode === ANALYSIS_VIEW_MODES.MODEL) {
        return {
            mode,
            modelVisible: true,
            sliceVisible: false,
            telemetryVisible: false,
            focusClass: "is-focused focus-model",
        };
    }

    if (mode === ANALYSIS_VIEW_MODES.SLICE) {
        return {
            mode,
            modelVisible: false,
            sliceVisible: true,
            telemetryVisible: false,
            focusClass: "is-focused focus-slice",
        };
    }

    return {
        mode: ANALYSIS_VIEW_MODES.SPLIT,
        modelVisible: true,
        sliceVisible: true,
        telemetryVisible: true,
        focusClass: "",
    };
};
