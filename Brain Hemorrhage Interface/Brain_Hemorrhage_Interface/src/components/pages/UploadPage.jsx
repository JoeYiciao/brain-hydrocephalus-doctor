const UploadPage = ({ onIconClick, t }) => {
    return (
        <main className="upload-page clinical-intake-page">
            <header className="upload-page-header clinical-page-header">
                <div className="clinical-page-heading">
                    <p className="page-eyebrow">{t("clinical.upload.eyebrow")}</p>
                    <h2>{t("clinical.upload.title")}</h2>
                    <p className="clinical-page-description">
                        {t("clinical.upload.description")}
                    </p>
                </div>

                <div className="upload-page-status clinical-status-chip" role="status">
                    <span className="clinical-status-light" aria-hidden="true" />
                    <div>
                        <b>{t("clinical.upload.secureWorkspace")}</b>
                        <small>{t("clinical.upload.readyForStudy")}</small>
                    </div>
                </div>
            </header>

            <section className="upload-layout clinical-intake-grid" aria-label={t("clinical.upload.intakeAria")}>
                <button
                    type="button"
                    className="upload-drop-card clinical-upload-surface"
                    onClick={onIconClick}
                    aria-describedby="upload-supported-format"
                >
                    <span className="upload-visual-field" aria-hidden="true">
                        <span className="upload-orbit orbit-one" />
                        <span className="upload-orbit orbit-two" />
                        <span className="precision-brain-mark">
                            <span className="precision-brain-mark-core" />
                            <span className="precision-brain-mark-signal signal-one" />
                            <span className="precision-brain-mark-signal signal-two" />
                        </span>
                    </span>

                    <span className="upload-drop-copy clinical-upload-copy">
                        <strong>{t("upload.clickBrain")}</strong>
                        <small id="upload-supported-format">{t("upload.support")}</small>
                    </span>

                    <span className="upload-action-label clinical-action-label">
                        {t("clinical.upload.chooseFile")}
                        <span className="clinical-direction-mark" aria-hidden="true" />
                    </span>
                </button>

                <aside className="upload-info-panel clinical-protocol-panel" aria-label={t("clinical.upload.protocol")}>
                    <div className="upload-panel-heading clinical-panel-heading">
                        <p>{t("clinical.upload.protocol")}</p>
                        <span>01 / 03</span>
                    </div>
                    <h3>{t("clinical.upload.protocolTitle")}</h3>
                    <p className="upload-panel-copy">
                        {t("clinical.upload.protocolDescription")}
                    </p>

                    <div className="upload-protocol-list clinical-protocol-list" role="list">
                        <div className="clinical-protocol-item" role="listitem">
                            <span className="protocol-index" aria-hidden="true">01</span>
                            <p>
                                <b>{t("clinical.upload.volume")}</b>
                                <small>.nii or .nii.gz</small>
                            </p>
                        </div>
                        <div className="clinical-protocol-item" role="listitem">
                            <span className="protocol-index" aria-hidden="true">02</span>
                            <p>
                                <b>{t("clinical.upload.inference")}</b>
                                <small>{t("clinical.upload.metrics")}</small>
                            </p>
                        </div>
                        <div className="clinical-protocol-item" role="listitem">
                            <span className="protocol-index" aria-hidden="true">03</span>
                            <p>
                                <b>{t("clinical.upload.retention")}</b>
                                <small>{t("clinical.upload.policy")}</small>
                            </p>
                        </div>
                    </div>
                </aside>
            </section>

            <section className="upload-footer-grid clinical-workflow-steps" aria-label={t("clinical.upload.intakeAria")}>
                <article className="clinical-workflow-step">
                    <span aria-hidden="true">01</span>
                    <div>
                        <b>{t("clinical.upload.load")}</b>
                        <small>{t("clinical.upload.loadDescription")}</small>
                    </div>
                </article>
                <article className="clinical-workflow-step">
                    <span aria-hidden="true">02</span>
                    <div>
                        <b>{t("clinical.upload.analyse")}</b>
                        <small>{t("clinical.upload.analyseDescription")}</small>
                    </div>
                </article>
                <article className="clinical-workflow-step">
                    <span aria-hidden="true">03</span>
                    <div>
                        <b>{t("clinical.upload.review")}</b>
                        <small>{t("clinical.upload.reviewDescription")}</small>
                    </div>
                </article>
            </section>
        </main>
    );
};

export default UploadPage;
