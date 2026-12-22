import { useMemo, useState } from "react";
import {
    LuActivity,
    LuBell,
    LuCircleCheck,
    LuDownload,
    LuMaximize2,
    LuMoon,
    LuSun,
} from "react-icons/lu";

const navigation = [
    { page: "upload", labelKey: "menu.upload" },
    { page: "analysis", labelKey: "menu.analysis" },
    { page: "model", labelKey: "menu.models" },
];

const Header = ({
    activePage,
    setActivePage,
    activeModel,
    batchJobs = [],
    theme = "light",
    onToggleTheme,
    onExportReport,
    t,
}) => {
    const [notificationsOpen, setNotificationsOpen] = useState(false);
    const activeBatchJobs = useMemo(
        () => batchJobs.filter((job) => job.status === "queued" || job.status === "running"),
        [batchJobs],
    );
    const failedBatchJobs = useMemo(
        () => batchJobs.filter((job) => job.status === "failed"),
        [batchJobs],
    );
    const notificationItems = [
        {
            key: "engine",
            state: "ready",
            title: t("clinical.header.engineReady"),
            detail: t("clinical.header.engineReadyDetail"),
        },
        ...(activeModel
            ? [{
                key: "study",
                state: "study",
                title: t("clinical.header.activeStudy"),
                detail: activeModel.name,
            }]
            : []),
        ...(activeBatchJobs.length
            ? [{
                key: "batch",
                state: "running",
                title: t("clinical.header.batchRunning", { count: activeBatchJobs.length }),
                detail: t("clinical.header.batchRunningDetail"),
            }]
            : []),
        ...(failedBatchJobs.length
            ? [{
                key: "failed",
                state: "attention",
                title: t("clinical.header.batchNeedsReview", { count: failedBatchJobs.length }),
                detail: t("clinical.header.batchNeedsReviewDetail"),
            }]
            : []),
    ];
    const notificationBadgeCount = activeBatchJobs.length + failedBatchJobs.length;
    const isDark = theme === "dark";

    const toggleFullscreen = () => {
        if (!document.fullscreenEnabled) return;
        if (document.fullscreenElement) {
            document.exitFullscreen();
            return;
        }
        document.documentElement.requestFullscreen();
    };

    return (
        <header className="top-panel workspace-topbar" aria-label={t("clinical.header.workspace")}>
            <button
                type="button"
                className="workspace-brand"
                onClick={() => setActivePage("analysis")}
                aria-label={t("clinical.brand.workspaceAria")}
            >
                <span className="workspace-brand-mark" aria-hidden="true">
                    <LuActivity strokeWidth={1.7} />
                </span>
                <span className="workspace-brand-copy">
                    <strong>NEUROFLOW</strong>
                    <small>{t("clinical.brand.workbench")}</small>
                </span>
            </button>

            <nav className="workspace-primary-nav" aria-label={t("menu.title")}>
                {navigation.map(({ page, labelKey }) => (
                    <button
                        key={page}
                        type="button"
                        className={activePage === page ? "active" : ""}
                        onClick={() => setActivePage(page)}
                        aria-current={activePage === page ? "page" : undefined}
                    >
                        {t(labelKey)}
                    </button>
                ))}
            </nav>

            <div className="header-actions workspace-header-actions">
                <span className="engine-status" role="status">
                    <LuCircleCheck aria-hidden="true" strokeWidth={1.6} />
                    <span>{t("clinical.header.engineReady")}</span>
                </span>

                <button
                    type="button"
                    className="workspace-text-action"
                    onClick={onToggleTheme}
                    aria-label={isDark ? t("settings.themeLight") : t("settings.themeDark")}
                    title={isDark ? t("settings.themeLight") : t("settings.themeDark")}
                >
                    {isDark ? <LuSun aria-hidden="true" /> : <LuMoon aria-hidden="true" />}
                    <span>{isDark ? t("settings.themeLight") : t("settings.themeDark")}</span>
                </button>

                <button
                    type="button"
                    className="workspace-export-action"
                    onClick={onExportReport}
                    disabled={!activeModel?.result}
                >
                    <LuDownload aria-hidden="true" />
                    <span>{t("analysis.exportPDF")}</span>
                </button>

                <div className="header-notification-wrap">
                    <button
                        type="button"
                        className={`header-icon-button header-notification-button ${notificationsOpen ? "active" : ""}`}
                        onClick={() => setNotificationsOpen((open) => !open)}
                        aria-label={t("clinical.header.notifications")}
                        aria-expanded={notificationsOpen}
                        title={t("clinical.header.notifications")}
                    >
                        <LuBell strokeWidth={1.6} aria-hidden="true" />
                        {notificationBadgeCount > 0 && (
                            <span className="header-notification-badge" aria-hidden="true">
                                {notificationBadgeCount > 9 ? "9+" : notificationBadgeCount}
                            </span>
                        )}
                    </button>
                    {notificationsOpen && (
                        <section className="header-notification-popover" aria-label={t("clinical.header.notifications")}>
                            <div className="header-notification-heading">
                                <b>{t("clinical.header.notifications")}</b>
                                <span>{t("clinical.header.localStatus")}</span>
                            </div>
                            <div className="header-notification-list">
                                {notificationItems.map((item) => (
                                    <div className={`header-notification-item ${item.state}`} key={item.key}>
                                        <i aria-hidden="true" />
                                        <div>
                                            <b>{item.title}</b>
                                            <span>{item.detail}</span>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </section>
                    )}
                </div>

                <button
                    type="button"
                    className="header-icon-button workspace-fullscreen-action"
                    onClick={toggleFullscreen}
                    aria-label={t("clinical.header.fullscreen")}
                    title={t("clinical.header.fullscreen")}
                >
                    <LuMaximize2 aria-hidden="true" strokeWidth={1.6} />
                </button>
            </div>
        </header>
    );
};

export default Header;
