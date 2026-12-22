import { useCallback, useEffect, useRef, useState } from "react";
import "./index.css";
import { normalizeLanguage } from "./i18n";
import { useTranslation } from "react-i18next";

import Header from "./components/layout/Header";
import RecentAnalysisWorkbar from "./components/layout/RecentAnalysisWorkbar";
import CacheNotification from "./components/common/CacheNotification";
import UploadPage from "./components/pages/UploadPage";
import ModelPage from "./components/pages/ModelPage";
import AnalysisPage from "./components/pages/AnalysisPage";

import { exportAnalysisToPDF } from "./utils/pdfExport";
import {
  generateCacheKey,
  saveCacheData,
  getCacheData,
} from "./utils/cacheManager";

const LATEST_ANALYSIS_KEY = "braining_latest_analysis_v3";
const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const ANALYSIS_ESTIMATE_KEY = "braining_analysis_estimate_ms_v1";
const DEFAULT_ANALYSIS_ESTIMATE_MS = 5 * 60 * 1000;
const MIN_ANALYSIS_ESTIMATE_MS = 90 * 1000;
const MAX_ANALYSIS_ESTIMATE_MS = 15 * 60 * 1000;
const DELETE_UPLOAD_TIMEOUT_MS = 15 * 1000;
const MAX_CONCURRENT_BATCH_ANALYSES = 1;
const DEFAULT_CONFIG = {
  theme: "light",
  language: "zh",
};

const normalizeConfig = (config = {}) => ({
  theme: config?.theme === "dark" ? "dark" : "light",
  language: normalizeLanguage(config?.language),
});

const readInitialConfig = () => {
  try {
    const savedConfig = localStorage.getItem("braining_config");
    if (!savedConfig) return DEFAULT_CONFIG;

    const parsedConfig = normalizeConfig(JSON.parse(savedConfig));
    localStorage.setItem("braining_config", JSON.stringify(parsedConfig));
    return parsedConfig;
  } catch (error) {
    console.warn("Failed to restore workspace settings:", error);
    return DEFAULT_CONFIG;
  }
};

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

const fetchWithTimeout = async (url, options = {}, timeoutMs = DELETE_UPLOAD_TIMEOUT_MS) => {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      ...options,
      signal: controller.signal,
    });
  } finally {
    window.clearTimeout(timeoutId);
  }
};

const summarizeAnalysisError = (error, t) => {
  const message = String(error?.message || error || "").trim();
  if (error?.failureCode === "ichseg_cpu_fallback_failed") {
    return t("clinical.model.batchErrors.gpuMemory");
  }
  if (error?.failureCode === "ichseg_inference_failed") {
    return t("clinical.model.batchErrors.inferenceFailed");
  }
  if (/failed to fetch|networkerror|network request failed/i.test(message)) {
    return t("clinical.model.batchErrors.backendUnavailable");
  }
  return message.split(/\r?\n/, 1)[0] || t("clinical.model.batchErrors.unknown");
};

const analysisErrorFromResponse = (payload, response) => {
  const error = new Error(payload?.message || `Analysis failed (${response.status})`);
  error.failureCode = payload?.failure_code;
  return error;
};

const readAnalysisEstimateMs = () => {
  try {
    const stored = Number(localStorage.getItem(ANALYSIS_ESTIMATE_KEY));
    if (Number.isFinite(stored) && stored > 0) {
      return clamp(stored, MIN_ANALYSIS_ESTIMATE_MS, MAX_ANALYSIS_ESTIMATE_MS);
    }
  } catch {
    return DEFAULT_ANALYSIS_ESTIMATE_MS;
  }
  return DEFAULT_ANALYSIS_ESTIMATE_MS;
};

const rememberAnalysisDuration = (durationMs) => {
  if (!Number.isFinite(durationMs) || durationMs <= 0) return;
  try {
    const previous = readAnalysisEstimateMs();
    const nextEstimate = clamp(
      Math.round(previous * 0.35 + durationMs * 0.65),
      MIN_ANALYSIS_ESTIMATE_MS,
      MAX_ANALYSIS_ESTIMATE_MS,
    );
    localStorage.setItem(ANALYSIS_ESTIMATE_KEY, String(nextEstimate));
  } catch {
    return;
  }
};

const buildAnalysisProgress = (startedAt, estimateMs) => {
  const elapsedMs = Math.max(0, Date.now() - startedAt);
  const effectiveEstimateMs = Math.max(estimateMs, elapsedMs * 1.08);
  const percent = clamp(Math.round((elapsedMs / effectiveEstimateMs) * 100), 3, 97);
  const remainingMs = Math.max(0, Math.round(effectiveEstimateMs - elapsedMs));
  const ratio = elapsedMs / Math.max(estimateMs, 1);
  let stageKey = "status.analysisStagePreparing";
  if (ratio >= 0.15 && ratio < 0.68) {
    stageKey = "status.analysisStageInference";
  } else if (ratio >= 0.68 && ratio < 1) {
    stageKey = "status.analysisStageAnatomy";
  } else if (ratio >= 1) {
    stageKey = "status.analysisStageFinishing";
  }
  return {
    startedAt,
    estimateMs,
    elapsedMs,
    remainingMs,
    percent,
    stageKey,
    overEstimate: elapsedMs > estimateMs,
  };
};

const createAnalysisModelFromSnapshot = (snapshot) => {
  if (!snapshot?.result) return null;
  const savedFileName = snapshot.savedFileName || snapshot.result?.source_id || null;
  const id = snapshot.id || (savedFileName ? `saved-${savedFileName}` : `analysis-${Date.now()}`);

  return {
    id,
    name: snapshot.name || snapshot.result?.original_upload_name || savedFileName || "NIfTI",
    file: null,
    savedFileName,
    uploadedAt: snapshot.uploadedAt || snapshot.result?.created_at || new Date().toISOString(),
    fileSize: snapshot.fileSize || 0,
    result: snapshot.result,
    brain3D: snapshot.brain3D || snapshot.result?.brain_model || null,
    lesion3D: snapshot.lesion3D || snapshot.result?.lesion_model || null,
    skull3D: snapshot.skull3D || snapshot.result?.skull_model || null,
    intracranial3D: snapshot.intracranial3D || snapshot.result?.intracranial_model || null,
    anatomy3D: snapshot.anatomy3D || snapshot.result?.anatomy_models || [],
    anatomyStatus: snapshot.anatomyStatus || snapshot.result?.anatomy_status || {},
    dimensions: snapshot.dimensions || snapshot.result?.dimensions || [0, 0, 0],
    spacing: snapshot.spacing || snapshot.result?.spacing || [1, 1, 1],
    outputMaskPath: snapshot.outputMaskPath || snapshot.result?.output_mask_path,
    outputBlendPath: snapshot.outputBlendPath || snapshot.result?.output_blend_path,
    fromSavedUpload: Boolean(savedFileName),
    fromCache: true,
  };
};

const stripHeavyAnalysisResult = (result) => {
  if (!result) return null;
  const heavyModelKeys = new Set([
    "brain_model",
    "lesion_model",
    "skull_model",
    "intracranial_model",
    "anatomy_models",
  ]);
  return Object.fromEntries(
    Object.entries(result).filter(([key]) => !heavyModelKeys.has(key)),
  );
};

const restoreInitialAnalysisModel = () => {
  try {
    localStorage.removeItem("braining_latest_analysis");
    localStorage.removeItem("braining_latest_analysis_v2");
    const savedLatest = localStorage.getItem(LATEST_ANALYSIS_KEY);
    if (!savedLatest) return null;

    return createAnalysisModelFromSnapshot(JSON.parse(savedLatest));
  } catch (error) {
    console.warn("Failed to restore latest analysis:", error);
    localStorage.removeItem(LATEST_ANALYSIS_KEY);
    return null;
  }
};

const persistLatestAnalysisSnapshot = (snapshot) => {
  try {
    localStorage.setItem(
      LATEST_ANALYSIS_KEY,
      JSON.stringify({
        ...snapshot,
        result: stripHeavyAnalysisResult(snapshot.result),
        brain3D: null,
        lesion3D: null,
        skull3D: null,
        intracranial3D: null,
        anatomy3D: [],
      }),
    );
  } catch (storageError) {
    console.warn("Failed to persist latest analysis:", storageError);
  }
};

const hasRenderableMesh = (...models) =>
  models.some((model) => model?.vertices?.length && model?.faces?.length);

const hasRenderableAnatomy = (items = []) =>
  (Array.isArray(items) ? items : []).some((item) =>
    hasRenderableMesh(item?.mesh || item),
  );

const hasUsableAnalysisModel = (model) =>
  Boolean(
    model?.result &&
    Array.isArray(model.dimensions) &&
    Number(model.dimensions[0]) > 1 &&
    (
      hasRenderableMesh(model.lesion3D, model.result?.lesion_model) ||
      hasRenderableAnatomy(model.anatomy3D || model.result?.anatomy_models)
    ),
  );

function App() {
  const { t, i18n } = useTranslation();
  const fileInputRef = useRef(null);
  const [initialSession] = useState(() => ({
    restoredModel: restoreInitialAnalysisModel(),
  }));
  const initialRestoredModel = initialSession.restoredModel;

  const [activePage, setActivePage] = useState(() =>
    initialRestoredModel ? "analysis" : "upload",
  );
  const [models, setModels] = useState(() =>
    initialRestoredModel ? [initialRestoredModel] : [],
  );
  const [activeModelId, setActiveModelId] = useState(() => initialRestoredModel?.id || null);
  const [batchSelection, setBatchSelection] = useState(() => new Set());
  const [batchJobs, setBatchJobs] = useState([]);
  const [batchRunning, setBatchRunning] = useState(false);
  const [restoringAnalysisSourceId, setRestoringAnalysisSourceId] = useState(null);
  const [cacheMessage, setCacheMessage] = useState(null);
  const [measurementLogStatus, setMeasurementLogStatus] = useState(null);
  const hydratingAnalysisRef = useRef(new Set());
  const hydrationAttemptedRef = useRef(new Set());
  const cacheMessageTimerRef = useRef(null);

  const [config, setConfig] = useState(readInitialConfig);
  const [tempConfig, setTempConfig] = useState(() => config);

  useEffect(() => {
    void i18n.changeLanguage(normalizeLanguage(config.language));
  }, [config.language, i18n]);

  useEffect(() => {
    const language = normalizeLanguage(i18n.resolvedLanguage || i18n.language);
    document.documentElement.lang = language === "zh" ? "zh-Hant" : "en";
  }, [i18n.language, i18n.resolvedLanguage]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", tempConfig.theme);
  }, [tempConfig.theme]);

  const hasRunningBatchJob = batchJobs.some((job) => job.status === "running");

  useEffect(() => {
    let cancelled = false;
    const refresh = async () => {
      try {
        const response = await fetch(API_BASE_URL + "/measurement-log-status");
        const payload = await response.json();
        if (!cancelled) setMeasurementLogStatus(
          response.ok ? payload : { csv_synced: false, pending_reason: payload.message },
        );
      } catch {
        if (!cancelled) setMeasurementLogStatus({ csv_synced: false });
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 10000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, []);

  useEffect(() => {
    if (!hasRunningBatchJob) return undefined;
    const timerId = window.setInterval(() => {
      setBatchJobs((current) =>
        current.map((job) =>
          job.status === "running"
            ? { ...job, progress: buildAnalysisProgress(job.startedAt, job.estimateMs) }
            : job,
        ),
      );
    }, 1000);
    return () => window.clearInterval(timerId);
  }, [hasRunningBatchJob]);

  const createSavedUploadModel = useCallback((fileMeta) => ({
    id: `saved-${fileMeta.saved_name}`,
    name: fileMeta.original_name || fileMeta.saved_name,
    file: null,
    savedFileName: fileMeta.saved_name,
    uploadedAt: fileMeta.created_at || new Date().toISOString(),
    fileSize: fileMeta.size,
    result: null,
    brain3D: null,
    lesion3D: null,
    skull3D: null,
    intracranial3D: null,
    anatomy3D: [],
    anatomyStatus: {},
    dimensions: [0, 0, 0],
    spacing: [1, 1, 1],
    fromSavedUpload: true,
    fromCache: false,
  }), []);

  const showCacheMessage = useCallback((message) => {
    if (cacheMessageTimerRef.current) {
      window.clearTimeout(cacheMessageTimerRef.current);
    }
    setCacheMessage(message);
    cacheMessageTimerRef.current = window.setTimeout(() => {
      cacheMessageTimerRef.current = null;
      setCacheMessage(null);
    }, 4000);
  }, []);

  useEffect(() => () => {
    if (cacheMessageTimerRef.current) {
      window.clearTimeout(cacheMessageTimerRef.current);
    }
  }, []);

  const loadSavedUploads = useCallback(async (signal) => {
    try {
      const response = await fetch(`${API_BASE_URL}/saved-uploads`, { signal });
      if (!response.ok) return;
      const data = await response.json();
      if (signal?.aborted) return;
      const savedModels = (data.files || []).map(createSavedUploadModel);
      const savedNames = new Set(savedModels.map((model) => model.savedFileName));
      try {
        const latest = JSON.parse(localStorage.getItem(LATEST_ANALYSIS_KEY) || "null");
        if (latest?.savedFileName && !savedNames.has(latest.savedFileName)) {
          localStorage.removeItem(LATEST_ANALYSIS_KEY);
        }
      } catch {
        localStorage.removeItem(LATEST_ANALYSIS_KEY);
      }
      setModels((prev) => {
        const unsavedModels = prev.filter((model) => !model.fromSavedUpload);
        const analyzedSavedModels = prev.filter(
          (model) => model.fromSavedUpload && savedNames.has(model.savedFileName) && model.result,
        );
        const analyzedByName = new Map(
          analyzedSavedModels.map((model) => [model.savedFileName, model]),
        );
        return [
          ...unsavedModels,
          ...savedModels.map((model) => analyzedByName.get(model.savedFileName) || model),
        ];
      });
    } catch (error) {
      if (error?.name !== "AbortError") {
        console.warn("Unable to load saved uploads:", error);
      }
    }
  }, [createSavedUploadModel]);

  useEffect(() => {
    const controller = new AbortController();
    const timerId = window.setTimeout(() => {
      void loadSavedUploads(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timerId);
      controller.abort();
    };
  }, [loadSavedUploads]);

  useEffect(() => {
    if (!activeModelId) return;
    if (models.some((model) => model.id === activeModelId)) return;

    const nextModel = models[0] || null;
    const frameId = window.requestAnimationFrame(() => {
      setActiveModelId(nextModel?.id || null);
      if (!nextModel && activePage === "analysis") {
        setActivePage("model");
      }
    });
    return () => window.cancelAnimationFrame(frameId);
  }, [activeModelId, activePage, models]);

  useEffect(() => {
    if (activePage !== "analysis") return;

    const activeModel = models.find((model) => model.id === activeModelId);
    if (!activeModel?.savedFileName || hasUsableAnalysisModel(activeModel)) return;

    const sourceKey = activeModel.savedFileName;
    if (hydratingAnalysisRef.current.has(sourceKey)) return;
    if (hydrationAttemptedRef.current.has(sourceKey)) return;
    hydratingAnalysisRef.current.add(sourceKey);
    hydrationAttemptedRef.current.add(sourceKey);

    const hydrateLatestAnalysis = async () => {
      try {
        setRestoringAnalysisSourceId(sourceKey);
        const response = await fetch(
          `${API_BASE_URL}/latest-analysis/${encodeURIComponent(sourceKey)}`,
        );
        const data = await response.json();
        if (!response.ok || data.status === "error") {
          throw new Error(data.message || "Latest analysis unavailable");
        }

        const updatedModel = {
          ...activeModel,
          result: data,
          brain3D: data.brain_model,
          lesion3D: data.lesion_model,
          skull3D: data.skull_model,
          intracranial3D: data.intracranial_model,
        anatomy3D: data.anatomy_models || [],
        anatomyStatus: data.anatomy_status || {},
          dimensions: data.dimensions,
          spacing: data.spacing,
          outputMaskPath: data.output_mask_path,
          outputBlendPath: data.output_blend_path,
          fromSavedUpload: true,
          fromCache: true,
        };

        setModels((prev) =>
          prev.map((model) => (model.id === activeModel.id ? updatedModel : model)),
        );
        persistLatestAnalysisSnapshot({
          id: updatedModel.id,
          name: updatedModel.name,
          uploadedAt: updatedModel.uploadedAt,
          fileSize: updatedModel.fileSize,
          result: data,
          dimensions: data.dimensions,
          spacing: data.spacing,
          outputMaskPath: data.output_mask_path,
          outputBlendPath: data.output_blend_path,
          savedFileName: updatedModel.savedFileName,
          fromSavedUpload: true,
        });
      } catch (error) {
        console.warn("Unable to hydrate latest analysis:", error);
        const message = error?.message || "Unable to restore saved analysis";
        setModels((prev) =>
          prev.map((model) =>
            model.id === activeModel.id
              ? {
                ...model,
                restoreError: message,
              }
              : model,
          ),
        );
        if (/not found|404|saved upload/i.test(message)) {
          localStorage.removeItem(LATEST_ANALYSIS_KEY);
        }
      } finally {
        hydratingAnalysisRef.current.delete(sourceKey);
        setRestoringAnalysisSourceId((current) =>
          current === sourceKey ? null : current,
        );
      }
    };

    hydrateLatestAnalysis();
  }, [activePage, activeModelId, models]);

  const handleThemeToggle = () => {
    const theme = tempConfig.theme === "dark" ? "light" : "dark";
    setTempConfig((current) => ({ ...current, theme }));
    setConfig((current) => {
      const nextConfig = normalizeConfig({ ...current, theme });
      localStorage.setItem("braining_config", JSON.stringify(nextConfig));
      return nextConfig;
    });
  };

  const handleIconClick = () => {
    fileInputRef.current.click();
  };

  const handleFileChange = async (event) => {
    const file = event.target.files[0];
    if (!file) return;

    if (!file.name.endsWith(".nii") && !file.name.endsWith(".nii.gz")) {
      alert(t("alerts.extension"));
      return;
    }

    let savedFile = null;
    try {
      const uploadForm = new FormData();
      uploadForm.append("file", file);
      const saveResponse = await fetch(`${API_BASE_URL}/saved-uploads`, {
        method: "POST",
        body: uploadForm,
      });
      const saveData = await saveResponse.json();
      if (!saveResponse.ok || saveData.status !== "success") {
        throw new Error(saveData.message || "Save failed");
      }
      savedFile = saveData.file;
      if (Array.isArray(saveData.removed_old_uploads) && saveData.removed_old_uploads.length > 0) {
        const removed = new Set(saveData.removed_old_uploads);
        setModels((prev) => prev.filter((model) => !removed.has(model.savedFileName)));
        try {
          const latest = JSON.parse(localStorage.getItem(LATEST_ANALYSIS_KEY) || "null");
          if (removed.has(latest?.savedFileName)) {
            localStorage.removeItem(LATEST_ANALYSIS_KEY);
          }
        } catch {
          localStorage.removeItem(LATEST_ANALYSIS_KEY);
        }
      }
    } catch (error) {
      console.error("Save upload error:", error);
      alert(t("alerts.saveUploadFailed"));
      event.target.value = "";
      return;
    }

    const cacheKey = generateCacheKey(file);
    const cachedData = getCacheData(cacheKey);

    if (cachedData) {
      console.log("✅ Önbellekten yükleniyor:", file.name);
      const newModel = {
        id: `saved-${savedFile.saved_name}`,
        name: file.name,
        file: file,
        savedFileName: savedFile.saved_name,
        uploadedAt: new Date().toISOString(),
        fileSize: savedFile.size,
        result: cachedData.predictionResult,
        brain3D: cachedData.brainData,
        lesion3D: cachedData.lesionData,
        skull3D: cachedData.skullData || cachedData.predictionResult?.skull_model || null,
        intracranial3D: cachedData.intracranialData || cachedData.predictionResult?.intracranial_model || null,
        anatomy3D: cachedData.anatomyData || cachedData.predictionResult?.anatomy_models || [],
        anatomyStatus: cachedData.predictionResult?.anatomy_status || {},
        dimensions: cachedData.dimensions,
        spacing: cachedData.spacing,
        fromSavedUpload: true,
        fromCache: true,
      };
      setModels((prev) => [
        ...prev.filter((model) => model.savedFileName !== savedFile.saved_name),
        newModel,
      ]);
      setActiveModelId(newModel.id);
      setActivePage("analysis");
      persistLatestAnalysisSnapshot({
        id: newModel.id,
        name: newModel.name,
        uploadedAt: newModel.uploadedAt,
        fileSize: newModel.fileSize,
        result: newModel.result,
        dimensions: newModel.dimensions,
        spacing: newModel.spacing,
        savedFileName: newModel.savedFileName,
        fromSavedUpload: true,
      });

      showCacheMessage(t("modal.cacheLoaded"));
    } else {
      console.log("⚠️ Önbellekte yok, analiz gerekiyor:", file.name);
      const newModel = {
        id: `saved-${savedFile.saved_name}`,
        name: file.name,
        file: file,
        savedFileName: savedFile.saved_name,
        uploadedAt: new Date().toISOString(),
        fileSize: savedFile.size,
        result: null,
        brain3D: null,
        lesion3D: null,
        skull3D: null,
        intracranial3D: null,
        anatomy3D: [],
        anatomyStatus: {},
        dimensions: [0, 0, 0],
        spacing: [1, 1, 1],
        fromSavedUpload: true,
        fromCache: false,
      };
      setModels((prev) => [
        ...prev.filter((model) => model.savedFileName !== savedFile.saved_name),
        newModel,
      ]);
      setActiveModelId(newModel.id);
      setActivePage("model");
    }
    event.target.value = "";
  };

  const toggleBatchSelection = useCallback((modelId) => {
    setBatchSelection((current) => {
      const next = new Set(current);
      if (next.has(modelId)) next.delete(modelId);
      else next.add(modelId);
      return next;
    });
  }, []);

  const requestAnalysisForModel = useCallback(async (model) => {
    let response;
    if (model.file) {
      const formData = new FormData();
      formData.append("file", model.file);
      if (model.savedFileName) formData.append("saved_name", model.savedFileName);
      response = await fetch(`${API_BASE_URL}/analyze-instance`, {
        method: "POST",
        body: formData,
      });
    } else {
      response = await fetch(`${API_BASE_URL}/analyze-saved-upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ saved_name: model.savedFileName }),
      });
    }

    const payload = await response.json();
    if (!response.ok || payload.status === "error") {
      throw analysisErrorFromResponse(payload, response);
    }
    if (payload.segmentation_export?.status === "error") {
      alert(payload.segmentation_export.message);
    }
    return payload;
  }, []);

  const applyBatchResult = useCallback((model, predictData) => {
    if (predictData.measurement_log) setMeasurementLogStatus(predictData.measurement_log);
    const updatedModel = {
      ...model,
      result: predictData,
      brain3D: predictData.brain_model,
      lesion3D: predictData.lesion_model,
      skull3D: predictData.skull_model,
      intracranial3D: predictData.intracranial_model,
      anatomy3D: predictData.anatomy_models || [],
      anatomyStatus: predictData.anatomy_status || {},
      dimensions: predictData.dimensions,
      spacing: predictData.spacing,
      outputMaskPath: predictData.output_mask_path,
      outputBlendPath: predictData.output_blend_path,
      fromSavedUpload: Boolean(model.savedFileName),
    };

    setModels((current) =>
      current.map((item) => (item.id === model.id ? updatedModel : item)),
    );
    if (model.savedFileName) hydrationAttemptedRef.current.delete(model.savedFileName);

    if (model.id === activeModelId) {
      persistLatestAnalysisSnapshot({
        id: updatedModel.id,
        name: updatedModel.name,
        uploadedAt: updatedModel.uploadedAt,
        fileSize: updatedModel.fileSize,
        result: predictData,
        brain3D: predictData.brain_model,
        lesion3D: predictData.lesion_model,
        skull3D: predictData.skull_model,
        intracranial3D: predictData.intracranial_model,
        anatomy3D: predictData.anatomy_models || [],
        anatomyStatus: predictData.anatomy_status || {},
        dimensions: predictData.dimensions,
        spacing: predictData.spacing,
        outputMaskPath: predictData.output_mask_path,
        outputBlendPath: predictData.output_blend_path,
        savedFileName: updatedModel.savedFileName,
        fromSavedUpload: Boolean(updatedModel.savedFileName),
      });
    }

    if (model.file) {
      const cacheKey = generateCacheKey(model.file);
      saveCacheData(cacheKey, {
        fileName: model.name,
        brainData: predictData.brain_model,
        lesionData: predictData.lesion_model,
        skullData: predictData.skull_model,
        intracranialData: predictData.intracranial_model,
        anatomyData: predictData.anatomy_models || [],
        predictionResult: predictData,
        dimensions: predictData.dimensions,
        spacing: predictData.spacing,
      });
    }
  }, [activeModelId]);

  const handleAnalyzeBatch = async () => {
    if (batchRunning) return;
    const selectedModels = Array.from(batchSelection)
      .map((modelId) => models.find((model) => model.id === modelId))
      .filter((model) => model && (model.file || model.savedFileName));
    if (selectedModels.length === 0) {
      alert(t("clinical.model.selectCasesForBatch"));
      return;
    }

    const estimateMs = readAnalysisEstimateMs();
    setBatchJobs(selectedModels.map((model) => ({
      id: model.id,
      name: model.name,
      status: "queued",
      progress: null,
      error: null,
    })));
    setBatchRunning(true);

    let nextIndex = 0;
    let lastSuccessfulModelId = null;
    const updateJob = (modelId, patch) => {
      setBatchJobs((current) =>
        current.map((job) => (job.id === modelId ? { ...job, ...patch } : job)),
      );
    };
    const worker = async () => {
      while (nextIndex < selectedModels.length) {
        const model = selectedModels[nextIndex];
        nextIndex += 1;
        const startedAt = Date.now();
        updateJob(model.id, {
          status: "running",
          startedAt,
          estimateMs,
          progress: buildAnalysisProgress(startedAt, estimateMs),
        });
        try {
          const predictData = await requestAnalysisForModel(model);
          rememberAnalysisDuration(Date.now() - startedAt);
          applyBatchResult(model, predictData);
          lastSuccessfulModelId = model.id;
          updateJob(model.id, {
            status: "completed",
            completedAt: Date.now(),
            progress: { percent: 100 },
          });
        } catch (error) {
          console.error(`Batch analysis failed for ${model.name}:`, error);
          updateJob(model.id, {
            status: "failed",
            completedAt: Date.now(),
            error: summarizeAnalysisError(error, t),
          });
        }
      }
    };

    await Promise.all(
      Array.from(
        { length: Math.min(MAX_CONCURRENT_BATCH_ANALYSES, selectedModels.length) },
        () => worker(),
      ),
    );
    setBatchRunning(false);
    if (lastSuccessfulModelId) {
      setActiveModelId(lastSuccessfulModelId);
      setActivePage("analysis");
    }
  };

  const deleteSavedModel = async (id) => {
    const target = models.find((model) => model.id === id);
    const savedFileName = target?.savedFileName || target?.result?.source_id || null;

    if (savedFileName) {
      try {
        const response = await fetchWithTimeout(
          `${API_BASE_URL}/saved-uploads/${encodeURIComponent(savedFileName)}`,
          { method: "DELETE" },
        );
        const data = await response.json().catch(() => ({}));
        const message = data.message || "";
        const alreadyGone =
          response.status === 404 ||
          /not found|找不到|不存在/i.test(message);

        if ((!response.ok || data.status === "error") && !alreadyGone) {
          throw new Error(message || `Delete failed (${response.status})`);
        }
      } catch (error) {
        console.error("Unable to delete saved upload:", error);
        alert(
          `${t("alerts.deleteUploadFailed", "Unable to delete image data. Please confirm the backend is running.")}\n${error?.message || ""}`,
        );
        return;
      }
    }

    setModels((prev) => prev.filter((model) => model.id !== id));
    setBatchSelection((current) => {
      if (!current.has(id)) return current;
      const next = new Set(current);
      next.delete(id);
      return next;
    });
    if (savedFileName) {
      hydrationAttemptedRef.current.delete(savedFileName);
      hydratingAnalysisRef.current.delete(savedFileName);
    }
    if (activeModelId === id) setActiveModelId(null);

    try {
      const latest = JSON.parse(localStorage.getItem(LATEST_ANALYSIS_KEY) || "null");
      if (latest?.id === id || latest?.savedFileName === savedFileName) {
        localStorage.removeItem(LATEST_ANALYSIS_KEY);
      }
    } catch {
      localStorage.removeItem(LATEST_ANALYSIS_KEY);
    }
  };

  const handleExportPDF = () => {
    exportAnalysisToPDF(models, activeModelId, t);
  };

  const activeModel = models.find((model) => model.id === activeModelId) || null;

  const renderContent = () => {
    switch (activePage) {
      case "upload":
        return <UploadPage onIconClick={handleIconClick} t={t} />;

      case "model":
        return (
          <ModelPage
            models={models}
            activeModelId={activeModelId}
            setActiveModelId={setActiveModelId}
            deleteModel={deleteSavedModel}
            batchSelection={batchSelection}
            toggleBatchSelection={toggleBatchSelection}
            handleAnalyzeBatch={handleAnalyzeBatch}
            batchJobs={batchJobs}
            batchRunning={batchRunning}
            batchParallelism={MAX_CONCURRENT_BATCH_ANALYSES}
            measurementLogStatus={measurementLogStatus}
            t={t}
            language={normalizeLanguage(i18n.resolvedLanguage || i18n.language)}
          />
        );

      case "analysis":
        return (
          <AnalysisPage
            models={models}
            activeModelId={activeModelId}
            handleExportPDF={handleExportPDF}
            restoringAnalysisSourceId={restoringAnalysisSourceId}
            t={t}
            language={normalizeLanguage(i18n.resolvedLanguage || i18n.language)}
          />
        );

      default:
        return null;
    }
  };

  return (
    <div className="app-container">
      <CacheNotification message={cacheMessage} />

      <Header
        activePage={activePage}
        setActivePage={setActivePage}
        activeModel={activeModel}
        batchJobs={batchJobs}
        theme={tempConfig.theme}
        onToggleTheme={handleThemeToggle}
        onExportReport={handleExportPDF}
        t={t}
      />

      <RecentAnalysisWorkbar
        setActivePage={setActivePage}
        models={models}
        activeModelId={activeModelId}
        setActiveModelId={setActiveModelId}
        language={normalizeLanguage(i18n.resolvedLanguage || i18n.language)}
        t={t}
      />

      <main className="content-area">
        <input
          type="file"
          ref={fileInputRef}
          style={{ display: "none" }}
          onChange={handleFileChange}
          accept=".nii,.nii.gz"
        />
        {renderContent()}
      </main>
    </div>
  );
}

export default App;
