import { formatStudyDate } from "../../utils/studyDate";

const ModelPage = ({
    models,
    activeModelId,
    setActiveModelId,
    deleteModel,
    batchSelection = new Set(),
    toggleBatchSelection,
    handleAnalyzeBatch,
    batchJobs = [],
    batchRunning = false,
    batchParallelism = 1,
    measurementLogStatus,
    t,
    language,
}) => {
    const locale = language?.startsWith("en") ? "en-US" : "zh-TW";
    const batchJobById = new Map(batchJobs.map((job) => [job.id, job]));
    const selectedBatchCount = batchSelection.size;

    return (
        <main className="model-page clinical-library-page">
            <header className="model-page-heading clinical-page-header">
                <div className="clinical-page-heading">
                    <p className="page-eyebrow">{t("clinical.model.eyebrow")}</p>
                    <h2>{t("models.title")}</h2>
                    <p className="model-retention-note clinical-page-description">
                        {t("models.retentionNote")}
                    </p>
                    <p className="model-retention-note clinical-page-description"
                        role={measurementLogStatus?.csv_synced === false ? "alert" : "status"}>
                        {measurementLogStatus?.csv_synced === false
                            ? t("models.csvPending")
                            : t("models.csvSaved", { count: measurementLogStatus?.row_count || 0 })}
                    </p>
                </div>

                <div className="model-queue-status clinical-data-chip" aria-label={t("clinical.model.loadedStudiesAria", { count: models.length })}>
                    <span className="clinical-data-value">{models.length}</span>
                    <p>
                        <b>{t("clinical.model.loadedStudies")}</b>
                        <small>{t("clinical.model.chooseBeforeAnalysis")}</small>
                    </p>
                </div>
            </header>

            {models.length === 0 ? (
                <section className="empty-state model-empty-state clinical-empty-state" aria-live="polite">
                    <span className="clinical-empty-mark" aria-hidden="true">
                        <span />
                        <span />
                        <span />
                    </span>
                    <h3>{t("models.empty")}</h3>
                </section>
            ) : (
                <section className="model-scroll-area clinical-study-queue" aria-label={t("models.title")}>
                    <div className="model-list" role="list">
                        {models.map((model, index) => {
                            const isActive = model.id === activeModelId;
                            const isQueuedForBatch = batchSelection.has(model.id);
                            const batchJob = batchJobById.get(model.id);

                            return (
                                <article
                                    className={`model-row clinical-study-row ${isActive ? "is-selected" : ""}`}
                                    key={model.id}
                                    role="listitem"
                                >
                                    <button
                                        type="button"
                                        className={`model-item clinical-study-card ${isActive ? "active" : ""}`}
                                        onClick={() => setActiveModelId(model.id)}
                                        aria-pressed={isActive}
                                    >
                                        <span className="model-icon-box clinical-volume-mark" aria-hidden="true">
                                            <span className="clinical-volume-slice slice-one" />
                                            <span className="clinical-volume-slice slice-two" />
                                            <span className="clinical-volume-slice slice-three" />
                                        </span>
                                        <span className="model-info">
                                            <span className="model-name-line">
                                                <strong>{model.name}</strong>
                                                {model.fromSavedUpload && (
                                                    <span className="model-source-badge">
                                                        {t("models.saved")}
                                                    </span>
                                                )}
                                            </span>
                                            <span className="model-date">
                                                {formatStudyDate(model.uploadedAt, locale)}
                                            </span>
                                            {model.fileSize ? (
                                                <span className="model-date model-file-size">
                                                    {t("models.fileSize")}:{" "}
                                                    {(model.fileSize / 1024 / 1024).toFixed(1)} MB
                                                </span>
                                            ) : null}
                                        </span>
                                        <span className="clinical-row-index" aria-hidden="true">
                                            {String(index + 1).padStart(2, "0")}
                                        </span>
                                    </button>

                                    <div className="model-row-actions">
                                        <label
                                            className={`batch-case-toggle ${isQueuedForBatch ? "active" : ""}`}
                                            title={t("clinical.model.includeInBatch", { name: model.name })}
                                        >
                                            <input
                                                type="checkbox"
                                                checked={isQueuedForBatch}
                                                onChange={() => toggleBatchSelection?.(model.id)}
                                                disabled={batchRunning}
                                                aria-label={t("clinical.model.includeInBatch", { name: model.name })}
                                            />
                                            <span aria-hidden="true" />
                                        </label>

                                        {batchJob && (
                                            <span
                                                className={`batch-row-status ${batchJob.status}`}
                                                title={batchJob.status === "failed" ? batchJob.error : undefined}
                                            >
                                                <i aria-hidden="true" />
                                                <span>{t(`clinical.model.batchStatus.${batchJob.status}`)}</span>
                                                {batchJob.status === "running" && batchJob.progress && (
                                                    <b>{batchJob.progress.percent}%</b>
                                                )}
                                            </span>
                                        )}

                                        <button
                                            className="delete-btn-outside clinical-icon-button clinical-icon-button--coral"
                                            type="button"
                                            onClick={(event) => {
                                                event.preventDefault();
                                                event.stopPropagation();
                                                deleteModel(model.id);
                                            }}
                                            aria-label={t("button.deleteModel")}
                                            title={t("button.deleteModel")}
                                        >
                                            <span className="clinical-delete-mark" aria-hidden="true" />
                                        </button>
                                    </div>
                                </article>
                            );
                        })}
                    </div>
                </section>
            )}

            <section className="batch-analysis-panel" aria-label={t("clinical.model.batchTitle")}>
                <div className="batch-analysis-heading">
                    <div>
                        <p>{t("clinical.model.batchEyebrow")}</p>
                        <h3>{t("clinical.model.batchTitle")}</h3>
                        <span>{t("clinical.model.batchDescription", { parallelism: batchParallelism })}</span>
                    </div>
                    <div className="batch-selection-summary">
                        <b>{selectedBatchCount}</b>
                        <span>{t("clinical.model.selectedCases")}</span>
                    </div>
                </div>
                <button
                    type="button"
                    className="batch-analysis-button"
                    onClick={handleAnalyzeBatch}
                    disabled={batchRunning || selectedBatchCount === 0}
                >
                    {batchRunning ? t("clinical.model.batchRunningAction") : t("clinical.model.runSelectedCases", { count: selectedBatchCount })}
                </button>

                {batchJobs.length > 0 && (
                    <div className="batch-job-list" aria-live="polite">
                        {batchJobs.map((job) => (
                            <div className={`batch-job ${job.status}`} key={job.id}>
                                <div className="batch-job-copy">
                                    <i aria-hidden="true" />
                                    <span>{job.name}</span>
                                    {job.status === "failed" && job.error && (
                                        <small className="batch-job-error">{job.error}</small>
                                    )}
                                </div>
                                <b>
                                    {t(`clinical.model.batchStatus.${job.status}`)}
                                    {job.status === "running" && job.progress ? ` ${job.progress.percent}%` : ""}
                                </b>
                            </div>
                        ))}
                    </div>
                )}
            </section>
        </main>
    );
};

export default ModelPage;
