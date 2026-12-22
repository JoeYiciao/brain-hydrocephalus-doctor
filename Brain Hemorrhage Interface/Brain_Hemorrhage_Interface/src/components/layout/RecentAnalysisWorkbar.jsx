import { useState } from "react";
import { LuBox, LuChevronLeft, LuChevronRight, LuFolderOpen } from "react-icons/lu";
import { formatStudyDate } from "../../utils/studyDate";

const getSliceThickness = (model) => {
    const spacing = model?.spacing || model?.result?.spacing || [];
    const numeric = spacing.map(Number).filter((value) => Number.isFinite(value) && value > 0);
    if (numeric.length === 0) return null;
    return Math.max(...numeric);
};

const getShiftValue = (model) => {
    const shift = model?.anatomyStatus?.midline_shift || model?.result?.anatomy_status?.midline_shift;
    const value = Number(shift?.max_distance_mm ?? shift?.value_mm);
    return shift?.available !== false && Number.isFinite(value) ? value : null;
};

const RecentAnalysisWorkbar = ({
    setActivePage,
    models = [],
    activeModelId,
    setActiveModelId,
    language,
    t,
}) => {
    const [collapsed, setCollapsed] = useState(false);
    const recentModels = models.slice(0, 4);
    const locale = language?.startsWith("en") ? "en-US" : "zh-TW";
    const recentLabel = t("clinical.sidebar.recentAnalysis");

    return (
        <section
            className={`recent-workbar ${collapsed ? "is-collapsed" : ""}`}
            aria-label={recentLabel}
        >
            <div className="recent-workbar-heading">
                <strong>{recentLabel}</strong>
                <span>{t("clinical.sidebar.chooseStudy")}</span>
            </div>

            <div className="recent-case-track">
                {recentModels.map((model) => {
                    const thickness = getSliceThickness(model);
                    const shiftValue = getShiftValue(model);
                    return (
                        <button
                            key={model.id}
                            type="button"
                            className={`recent-case ${model.id === activeModelId ? "active" : ""}`}
                            onClick={() => {
                                setActiveModelId(model.id);
                                setActivePage(model.result ? "analysis" : "model");
                            }}
                            aria-current={model.id === activeModelId ? "true" : undefined}
                            title={model.name}
                        >
                            <span className="recent-case-thickness" aria-label={t("clinical.analysis.acquisition")}>
                                {thickness ? thickness.toFixed(thickness < 1 ? 2 : 1) : "N/A"}
                            </span>
                            <span className="recent-case-copy">
                                <strong>{model.name}</strong>
                                <small>
                                    {model.result
                                        ? t("clinical.sidebar.analyzedStudy")
                                        : t("clinical.sidebar.savedStudy")}
                                    {model.uploadedAt ? ` / ${formatStudyDate(model.uploadedAt, locale)}` : ""}
                                </small>
                            </span>
                            <span className="recent-case-shift">
                                {shiftValue === null ? t("clinical.sidebar.awaitingAnalysis") : `${shiftValue.toFixed(2)} mm`}
                            </span>
                        </button>
                    );
                })}

                <button
                    type="button"
                    className="recent-case recent-library-action"
                    onClick={() => setActivePage("model")}
                >
                    <span className="recent-case-thickness" aria-hidden="true">
                        <LuFolderOpen />
                    </span>
                    <span className="recent-case-copy">
                        <strong>{t("clinical.sidebar.openLibrary")}</strong>
                        <small>{t("clinical.sidebar.savedCount", { count: models.length })}</small>
                    </span>
                    <LuBox className="recent-library-icon" aria-hidden="true" />
                </button>
            </div>

            <button
                type="button"
                className="recent-workbar-toggle"
                onClick={() => setCollapsed((value) => !value)}
                aria-expanded={!collapsed}
                aria-label={collapsed
                    ? t("clinical.sidebar.expandRecent")
                    : t("clinical.sidebar.collapseRecent")}
            >
                {collapsed ? (
                    <span>{recentLabel}</span>
                ) : (
                    <>
                        <span>{t("clinical.sidebar.collapseRecentLabel")}</span>
                        <LuChevronLeft aria-hidden="true" />
                    </>
                )}
                {collapsed && <LuChevronRight className="recent-toggle-direction" aria-hidden="true" />}
            </button>
        </section>
    );
};

export default RecentAnalysisWorkbar;
