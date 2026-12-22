import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const readSource = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

const appSource = readSource("../src/App.jsx");
const modelPageSource = readSource("../src/components/pages/ModelPage.jsx");
const headerSource = readSource("../src/components/layout/Header.jsx");
const recentSource = readSource("../src/components/layout/RecentAnalysisWorkbar.jsx");
const analysisSource = readSource("../src/components/pages/AnalysisPage.jsx");
const indexCss = readSource("../src/index.css");
const workspaceCss = readSource("../src/styles/clinical-workspace.css");
const chineseMessages = JSON.parse(readSource("../src/i18n/zh.json"));
const englishMessages = JSON.parse(readSource("../src/i18n/en.json"));

test("the clinical shell keeps only the three active destinations in the primary header", () => {
  for (const page of ["upload", "analysis", "model"]) {
    assert.match(headerSource, new RegExp(`page:\\s*"${page}"`));
  }
  assert.doesNotMatch(headerSource, /page:\s*"results"/);
  assert.doesNotMatch(headerSource, /page:\s*"settings"/);
  assert.match(headerSource, /setActivePage/);
  assert.match(headerSource, /onToggleTheme/);
  assert.match(headerSource, /onExportReport/);
});

test("recent analyses is a collapsible global workbar and keeps case switching", () => {
  assert.match(recentSource, /recent-workbar/);
  assert.match(recentSource, /is-collapsed/);
  assert.match(recentSource, /setActiveModelId\(model\.id\)/);
  assert.match(recentSource, /setActivePage\(model\.result\s*\?\s*"analysis"\s*:\s*"model"\)/);
  assert.match(recentSource, /clinical\.sidebar\.recentAnalysis/);
  assert.doesNotMatch(recentSource, /role="listitem"/);
  assert.match(
    workspaceCss,
    /\.recent-workbar\.is-collapsed\s*\{[^}]*position:\s*fixed;[^}]*right:\s*24px;[^}]*width:\s*auto;/,
  );
});

test("theme switching preserves uncommitted settings and persists only the committed theme", () => {
  const handler = appSource.match(/const handleThemeToggle = \(\) => \{([\s\S]*?)\n {2}\};/);
  assert.ok(handler, "theme toggle handler must exist");
  assert.match(handler[1], /setTempConfig\(\(current\) => \(\{ \.\.\.current, theme \}\)\)/);
  assert.match(handler[1], /setConfig\(\(current\) => \{/);
  assert.match(handler[1], /\.\.\.current,\s*theme/);
  assert.doesNotMatch(handler[1], /\.\.\.tempConfig/);
});

test("analysis header exposes observed volume and maximum septum normal displacement without diagnostic confidence", () => {
  assert.match(analysisSource, /analysis-quick-facts/);
  assert.match(analysisSource, /analysis-quick-fact/);
  assert.match(analysisSource, /formattedVolume/);
  assert.doesNotMatch(analysisSource, /confidenceGauge/);
  assert.doesNotMatch(analysisSource, /hemorrhage_classification/);
  assert.match(analysisSource, /midlinePresentation/);
  assert.match(analysisSource, /<BrainViewer/);
  assert.match(analysisSource, /<SliceViewer/);
});

test("the multi-case queue runs the complete analysis pipeline one case at a time", () => {
  assert.match(appSource, /const MAX_CONCURRENT_BATCH_ANALYSES = 1;/);
  assert.match(appSource, /const selectedModels = Array\.from\(batchSelection\)/);
  assert.match(modelPageSource, /batchParallelism = 1/);
  assert.match(chineseMessages.clinical.model.batchTitle, /依序分析/);
  assert.match(chineseMessages.clinical.model.batchDescription, /一次只分析 1 個案例/);
  assert.match(chineseMessages.clinical.header.batchRunningDetail, /一次處理 1 個病例/);
  assert.match(englishMessages.clinical.model.batchDescription, /one case at a time/i);
  assert.match(englishMessages.clinical.header.batchRunningDetail, /one case at a time/i);
  assert.match(appSource, /setActivePage\("analysis"\)/);
  assert.match(appSource, /setActiveModelId\(lastSuccessfulModelId\)/);
  assert.doesNotMatch(modelPageSource, /t\("button\.analyze"\)/);
  assert.doesNotMatch(modelPageSource, /onClick=\{handleAnalyze\}/);
});

test("failed queue rows expose the real failure instead of a generic review label", () => {
  assert.notEqual(chineseMessages.clinical.model.batchStatus.failed, "需檢視");
  assert.doesNotMatch(JSON.stringify(chineseMessages), /需檢視/);
  assert.match(modelPageSource, /batchJob\.error/);
  assert.match(modelPageSource, /job\.error/);
  assert.match(appSource, /payload\?\.failure_code/);
  assert.match(appSource, /clinical\.model\.batchErrors/);
  assert.doesNotMatch(appSource, /alert\(t\("alerts\.serverError"\)\)/);
});

test("analysis exposes blood-restored lateral and third/fourth ventricle estimates as research evidence", () => {
  assert.match(analysisSource, /third_fourth_ventricle_volume_estimate/);
  assert.match(analysisSource, /lateral_ventricle_volume_estimate/);
  assert.match(analysisSource, /intracranial_volume_estimate/);
  assert.match(analysisSource, /getIntracranialVolumePresentation/);
  assert.match(analysisSource, /IntracranialVolumeCard/);
  assert.match(analysisSource, /ventricle-volume-card/);
  assert.match(analysisSource, /surfaceAreaAvailable/);
  assert.match(analysisSource, /item\.metrics\.map/);
  assert.match(workspaceCss, /repeat\(4,\s*minmax\(170px,\s*1fr\)\)/);
  assert.match(analysisSource, /presentation\.totals/);
  assert.match(analysisSource, /presentation\.structures/);
  assert.match(workspaceCss, /\.ventricle-volume-stack\s*\{[^}]*grid-column:\s*1\s*\/\s*-1;[^}]*grid-row:\s*3;/);
});

test("detailed evidence removes redundant output blocks and prioritizes readable clinical evidence", () => {
  assert.doesNotMatch(analysisSource, /telemetry-risk-card/);
  assert.doesNotMatch(analysisSource, /perfusionRiskAssessment/);
  assert.doesNotMatch(analysisSource, /telemetry-histogram-box/);
  assert.doesNotMatch(analysisSource, /className="analysis-actions"/);
  assert.doesNotMatch(analysisSource, /HistogramChart/);
  assert.match(
    workspaceCss,
    /\.result-content\s*\{[^}]*grid-template-columns:\s*repeat\(12,\s*minmax\(0,\s*1fr\)\);/,
  );
  assert.match(
    workspaceCss,
    /\.telemetry-primary-card\s*\{[^}]*grid-column:\s*1\s*\/\s*span\s*6;[^}]*grid-row:\s*1;/,
  );
  assert.doesNotMatch(analysisSource, /telemetry-gauge-card/);
  assert.doesNotMatch(analysisSource, /candidate-evidence-card/);
  assert.doesNotMatch(analysisSource, /ventricle_candidate/);
  assert.match(
    workspaceCss,
    /\.midline-shift-card\s*\{[^}]*grid-column:\s*1\s*\/\s*-1;[^}]*grid-row:\s*2;/,
  );
  assert.match(analysisSource, /without-midline-shift/);
  assert.match(
    workspaceCss,
    /@media\s*\(max-width:\s*640px\)\s*\{[\s\S]*?\.ventricle-volume-breakdown-header\s*\{[^}]*display:\s*none;/,
  );
  assert.match(analysisSource, /ventricle-volume-breakdown-header/);
  assert.match(analysisSource, /role="columnheader"/);
  assert.match(analysisSource, /data-label=/);
});

test("current measurement copy names the completely flat theoretical plane", () => {
  const chineseAnalysis = chineseMessages.clinical.analysis;
  const englishAnalysis = englishMessages.clinical.analysis;
  assert.match(chineseAnalysis.midlineMeasurementPath, /理論中線平面/);
  assert.doesNotMatch(chineseAnalysis.midlineMeasurementPath, /參考面/);
  assert.match(englishAnalysis.midlineMeasurementPath, /theoretical midline plane/i);
  assert.doesNotMatch(englishAnalysis.midlineMeasurementPath, /reference surface/i);
  assert.equal(chineseAnalysis.candidateSurfaceReferenceNote, undefined);
  assert.equal(englishAnalysis.candidateSurfaceReferenceNote, undefined);
});

test("analysis view matches the approved C2 spatial workspace composition", () => {
  assert.match(analysisSource, /className="viewer-sync-status"/);
  assert.match(analysisSource, /className="analysis-summary-ribbon"/);
  assert.match(analysisSource, /className="analysis-summary-cell"/);
  assert.match(analysisSource, /className="analysis-detail-disclosure"/);
  assert.match(workspaceCss, /\.analysis-summary-ribbon\s*\{[^}]*grid-template-columns:\s*1\.05fr 1\.15fr 1\.6fr;/);
  assert.match(workspaceCss, /\.analysis-view-mode-bar\s*\{[^}]*position:\s*absolute;/);
  assert.match(
    workspaceCss,
    /\.analysis-page\.neuroflow-analysis \.visuals-column\.focus-slice \.slice-precision-panel\s*\{[^}]*position:\s*absolute;/,
  );
  assert.doesNotMatch(analysisSource, /onOpenResults/);
  assert.doesNotMatch(appSource, /setActivePage\("results"\)/);
});

test("the split view keeps the 2D viewer as a bounded draggable dock", () => {
  assert.match(analysisSource, /slice-dock-drag-handle/);
  assert.match(analysisSource, /sliceDockOffset/);
  assert.match(analysisSource, /onPointerDown=\{startSliceDockDrag\}/);
  assert.match(analysisSource, /onKeyDown=\{nudgeSliceDock\}/);
  assert.match(workspaceCss, /data-view-mode="split"[^}]*slice-precision-panel[^{]*\{[^}]*position:\s*absolute;/);
  assert.match(workspaceCss, /touch-action:\s*none;/);
});

test("the production clinical stylesheet is loaded last and defines the responsive workspace", () => {
  assert.match(indexCss, /@import "\.\/styles\/clinical-workspace\.css";\s*$/);
  assert.match(workspaceCss, /\.app-container\s*\{[^}]*display:\s*flex;[^}]*flex-direction:\s*column;/);
  assert.match(workspaceCss, /\.recent-workbar\.is-collapsed/);
  assert.match(workspaceCss, /\.visuals-column\[data-view-mode="split"\]\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\);/);
  assert.match(workspaceCss, /@media\s*\(max-width:\s*900px\)/);
  assert.match(workspaceCss, /@media\s*\(prefers-reduced-motion:\s*reduce\)/);
});

test("clinical evidence typography uses a readable hierarchy", () => {
  assert.match(workspaceCss, /\.telemetry-value-row\s+strong\s*\{[^}]*font-size:\s*36px;/);
  assert.doesNotMatch(analysisSource, /candidate-evidence-card/);
  assert.match(workspaceCss, /\.midline-shift-value\s+strong\s*\{[^}]*font-size:\s*34px;/);
  assert.match(workspaceCss, /\.ventricle-volume-totals\s+b\s*\{[^}]*font-size:\s*21px;/);
  assert.match(
    workspaceCss,
    /\.ventricle-volume-breakdown\s*>\s*div:not\(\.ventricle-volume-breakdown-header\)\s*>\s*span\s*\{[^}]*font-size:\s*13px;/,
  );
  assert.match(workspaceCss, /\.slice-header,/);
  assert.match(workspaceCss, /\.analysis-footer-metrics small,/);
  assert.match(workspaceCss, /\.header-notification-heading span,/);
  assert.match(workspaceCss, /\.header-notification-item span,/);
  assert.match(workspaceCss, /\.batch-row-status,/);
  assert.match(workspaceCss, /\.cache-notification,/);
  assert.match(workspaceCss, /\.clinical-empty-state p,/);
  assert.match(workspaceCss, /\.clinical-data-value,/);
  assert.match(workspaceCss, /font-size:\s*12px;/);
});

test("legacy 2D and 3D controls use the Morandi workspace palette", () => {
  for (const selector of [
    ".slice-tab.active",
    ".slice-mask-toggle.anatomy-toggle.active",
    ".slice-anatomy-chip.active",
    ".layer-toggle-check.active",
    ".layer-toggle-swatch.intracranial",
  ]) {
    assert.ok(workspaceCss.includes(selector), `${selector} must be themed by the production layer`);
  }
  assert.match(workspaceCss, /accent-color:\s*var\(--workspace-accent\)/);
});

test("the shell is connected only to active page modules", () => {
  assert.match(appSource, /<Header[\s\S]*setActivePage=\{setActivePage\}/);
  assert.match(appSource, /<RecentAnalysisWorkbar[\s\S]*models=\{models\}/);
  for (const component of ["UploadPage", "ModelPage", "AnalysisPage"]) {
    assert.match(appSource, new RegExp(`<${component}`));
  }
  assert.doesNotMatch(appSource, /ResultsPage/);
  assert.doesNotMatch(appSource, /SettingsPage/);
});

test("measurement collection is automatic and retention is manual", () => {
  assert.match(appSource, /\/measurement-log-status/);
  assert.match(modelPageSource, /measurementLogStatus/);
  assert.doesNotMatch(modelPageSource, /savedUploadLimit/);
  assert.doesNotMatch(recentSource, /savedUploadLimit/);
  assert.match(chineseMessages.models.retentionNote, /手動刪除/);
  assert.match(chineseMessages.models.csvSaved, /dataexcel\/data.csv/);
  assert.match(englishMessages.models.csvPending, /Close Excel/);
});
