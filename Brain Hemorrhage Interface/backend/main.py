# Brain Hemorrhage Segmentation Backend API - ICHSeg nnU-Net Model
# Enhanced with comprehensive analysis and visualization
import torch
from display_geometry import display_geometry
import asyncio
import numpy as np
from fastapi import FastAPI, UploadFile, File, Response, Body, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import tempfile
import os
import io
import json
import gzip
from PIL import Image
import SimpleITK as sitk
from skimage.measure import marching_cubes, label
from scipy.spatial import ConvexHull, QhullError
from scipy.ndimage import binary_closing, binary_dilation, binary_erosion, binary_fill_holes, binary_opening, distance_transform_edt
import trimesh
import base64
from pathlib import Path
import shutil
from datetime import datetime
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import hashlib
import uuid
from measurement_log import MeasurementLog, measurement_version
from segmentation_export import export_segmentation
from hydrocephalus_screening import screen as screen_hydrocephalus

from inference_pipeline import (
    IchsegInferenceError,
    MAX_RESULTS_PER_UPLOAD,
    MAX_SAVED_RESULT_RUNS,
    process_nifti_file,
)
from anatomy_pipeline import (
    ANATOMY_STRUCTURES,
    BLOOD_RESTORED_VENTRICLE_VERSION,
    CT_SKULL_FALLBACK_MASK_VERSION,
    EVANS_INDEX_ESTIMATE_FIELD,
    INTRACRANIAL_VOLUME_ESTIMATE_FIELD,
    INTRACRANIAL_VOLUME_VERSION,
    LATERAL_VENTRICLE_ESTIMATE_FIELD,
    MIDLINE_DERIVED_MASK_VERSION,
    SKULL_MASK_VERSION,
    THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD,
    anatomy_source_stem,
    build_anatomy_masks,
    discover_anatomy_assets,
    get_anatomy_runtime_status,
    resolve_plane_index_geometry,
    solve_plane_index_coordinates,
)

@asynccontextmanager
async def lifespan(_app):
    store = _get_measurement_log()
    store.recover_interrupted()
    store.start_retry()
    try:
        yield
    finally:
        store.stop_retry()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Device: {device}")

CURRENT_DATA = None
CURRENT_PREDICTION = None
CURRENT_DIMS = [0, 0, 0]
CURRENT_SPACING = [1.0, 1.0, 1.0]
SOURCE_VOLUME_CACHE = OrderedDict()
SOURCE_PREDICTION_CACHE = OrderedDict()
SOURCE_ANATOMY_CACHE = OrderedDict()
SOURCE_ANATOMY_MODEL_CACHE = OrderedDict()
LATEST_REPORT_CACHE = OrderedDict()
SLICE_IMAGE_CACHE = OrderedDict()
MAX_SOURCE_CACHE_ITEMS = 3
MAX_SLICE_CACHE_ITEMS = 180
PROJECT_ROOT = Path(__file__).resolve().parents[2]
INSTANCE_DIR = PROJECT_ROOT / "ICHSeg-main"
INSTANCE_TEST_DATA_DIR = INSTANCE_DIR / "test_data"
INSTANCE_RESULT_DIR = INSTANCE_DIR / "result_unet"
SAVED_UPLOAD_DIR = PROJECT_ROOT / "saved_uploads"
SAVED_UPLOAD_INDEX = SAVED_UPLOAD_DIR / "uploads_index.json"
MAX_SAVED_UPLOADS = None  # Research cases are removed manually.
MEASUREMENT_LOG = None
MEASUREMENT_VERSION_INFO = None
MAX_CONCURRENT_ANALYSIS_JOBS = 1
ANALYSIS_SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENT_ANALYSIS_JOBS)
TOTALSEG_MAX_CONCURRENT_CASES = 1
TOTALSEG_CASE_EXECUTOR = ThreadPoolExecutor(
    max_workers=TOTALSEG_MAX_CONCURRENT_CASES,
    thread_name_prefix="totalseg-case",
)
PIPELINE_VERSION = "ichseg-rank-3d-fullres-2026-07-14"
ANATOMY_MODEL_CACHE_VERSION = "anatomy-models-v36-intracranial-boundary-warning"
LEGACY_BLOOD_RESTORED_VENTRICLE_VERSIONS = (
    "blood_restored_ventricles_v1",
    "blood_restored_ventricles_v2_no_feather",
    "blood_restored_ventricles_v3_hole_fill",
    "blood_restored_ventricles_v4_narrow_gap_fill",
    "blood_restored_ventricles_v5_overlap_guarded_gap_fill",
    "blood_restored_ventricles_v6_lateral_volume",
)
ANATOMY_ESTIMATE_FIELDS = (
    THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD,
    LATERAL_VENTRICLE_ESTIMATE_FIELD,
    INTRACRANIAL_VOLUME_ESTIMATE_FIELD,
    EVANS_INDEX_ESTIMATE_FIELD,
)
MAX_TOPOLOGY_SAFE_DOWNSAMPLE_ATTEMPTS = 8
THICK_SLICE_MIN_SPACING_MM = 2.5
THICK_SLICE_MAX_SLICES = 64
OPAQUE_2D_ANATOMY_KEYS = frozenset({
    "blood_restored_third_ventricle",
    "blood_restored_fourth_ventricle",
    "blood_restored_left_lateral_ventricle",
    "blood_restored_right_lateral_ventricle",
    "blood_restored_lateral_ventricle_hemorrhage",
    "evans_anterior_horn_measurement",
    "evans_intracranial_width_measurement",
})
SMALL_EXACT_EVIDENCE_ANATOMY_KEYS = frozenset({
    "blood_restored_left_lateral_ventricle",
    "blood_restored_right_lateral_ventricle",
    "blood_restored_lateral_ventricle_hemorrhage",
    "evans_anterior_horn_measurement",
    "evans_intracranial_width_measurement",
})

# Hemorrhage segmentation is provided by ICHSeg through inference_pipeline.process_nifti_file.
model = None


def _is_thick_slice_volume(volume_array, voxel_spacing):
    z_spacing = float(voxel_spacing[2]) if len(voxel_spacing) >= 3 else 1.0
    return (
        z_spacing >= THICK_SLICE_MIN_SPACING_MM
        or np.asarray(volume_array).shape[0] <= THICK_SLICE_MAX_SLICES
    )

def analyze_hemorrhage(prediction_array, original_array, spacing=(1, 1, 1)):
    """
    分析出血情況
    返回疑似出血遮罩的描述性統計，不產生診斷分類或信心分數。
    """
    analysis = {}
    
    # 計算體素計數
    voxel_count = np.sum(prediction_array > 0)
    analysis['voxel_count'] = int(voxel_count)
    
    # 計算體積（mm³）
    volume_mm3 = voxel_count * np.prod(spacing)
    analysis['volume_mm3'] = float(volume_mm3)
    analysis['volume_cm3'] = float(volume_mm3 / 1000)
    
    # 標記連通區域
    labeled_array = label(prediction_array)
    num_components = labeled_array.max()
    analysis['num_lesions'] = int(num_components)
    
    # 計算每個病變的統計
    lesion_stats = []
    for i in range(1, num_components + 1):
        lesion_mask = labeled_array == i
        lesion_size = np.sum(lesion_mask)
        lesion_vol = lesion_size * np.prod(spacing)
        
        # 找到病變的邊界框
        coords = np.where(lesion_mask)
        if len(coords[0]) > 0:
            bbox = {
                'z_min': int(coords[0].min()), 'z_max': int(coords[0].max()),
                'y_min': int(coords[1].min()), 'y_max': int(coords[1].max()),
                'x_min': int(coords[2].min()), 'x_max': int(coords[2].max()),
            }
            centroid = [
                float(np.mean(coords[0])), 
                float(np.mean(coords[1])), 
                float(np.mean(coords[2]))
            ]
            lesion_stats.append({
                'id': i,
                'voxel_count': int(lesion_size),
                'volume_mm3': float(lesion_vol),
                'volume_cm3': float(lesion_vol / 1000),
                'bbox': bbox,
                'centroid': centroid
            })
    
    analysis['lesion_stats'] = lesion_stats
    
    # 僅描述本次遮罩是否含有足量的疑似出血區域，不進行診斷分類。
    has_bleeding = bool(voxel_count > 10)
    analysis['has_suspected_hemorrhage'] = has_bleeding
    analysis['result'] = (
        "偵測到疑似出血區域"
        if has_bleeding
        else "本次未偵測到疑似出血區域"
    )
    
    return analysis

def array_to_base64(array):
    """將 numpy 數組轉換為 base64"""
    if array is None:
        return None
    array_bytes = array.astype(np.float32).tobytes()
    return base64.b64encode(array_bytes).decode('utf-8')

def read_sitk_image_ascii_safe(file_path):
    """Read an image through an ASCII temp path when SimpleITK cannot open a Unicode Windows path."""
    source_path = Path(file_path)
    try:
        return sitk.ReadImage(str(source_path))
    except Exception:
        suffixes = "".join(source_path.suffixes) or source_path.suffix or ".nii"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffixes) as tmp:
            temp_path = Path(tmp.name)
        try:
            shutil.copyfile(source_path, temp_path)
            return sitk.ReadImage(str(temp_path))
        finally:
            try:
                os.unlink(temp_path)
            except Exception:
                pass

def _nifti_suffix(filename):
    return ".nii.gz" if filename and filename.endswith(".nii.gz") else ".nii"

def _strip_nifti_suffix(filename):
    if filename.endswith(".nii.gz"):
        return filename[:-7]
    if filename.endswith(".nii"):
        return filename[:-4]
    return Path(filename).stem

def _load_saved_upload_index():
    if not SAVED_UPLOAD_INDEX.exists():
        return []
    try:
        with open(SAVED_UPLOAD_INDEX, "r", encoding="utf-8") as index_file:
            data = json.load(index_file)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def _write_saved_upload_index(items):
    SAVED_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with open(SAVED_UPLOAD_INDEX, "w", encoding="utf-8") as index_file:
        json.dump(items, index_file, ensure_ascii=False, indent=2)

def _saved_upload_file_response(item):
    file_path = SAVED_UPLOAD_DIR / item["saved_name"]
    stat = file_path.stat() if file_path.exists() else None
    return {
        "saved_name": item["saved_name"],
        "original_name": item.get("original_name", item["saved_name"]),
        "created_at": item.get("created_at"),
        "timestamp": item.get("timestamp", stat.st_mtime if stat else 0),
        "size": stat.st_size if stat else item.get("size", 0),
        "exists": file_path.exists(),
    }

def _cleanup_saved_uploads(keep_uploads=MAX_SAVED_UPLOADS):
    if keep_uploads is None:
        return []
    items = [
        item for item in _load_saved_upload_index()
        if item.get("saved_name") and (SAVED_UPLOAD_DIR / item["saved_name"]).exists()
    ]
    items.sort(key=lambda item: item.get("timestamp", 0), reverse=True)

    kept = items[:keep_uploads]
    removed = []
    for item in items[keep_uploads:]:
        try:
            _delete_upload_and_results(item["saved_name"])
            removed.append(item["saved_name"])
        except Exception as exc:
            print(f"[saved-uploads] cleanup failed for {item.get('saved_name')}: {exc}")

    _write_saved_upload_index(kept)
    return removed

def _save_uploaded_nifti(file_bytes, original_name):
    SAVED_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    suffix = _nifti_suffix(original_name)
    original_base = Path(_strip_nifti_suffix(Path(original_name).name or "upload")).name
    safe_base = "".join(
        char if char.isalnum() or char in ("-", "_") else "_"
        for char in original_base
    ).strip("_") or "upload"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    saved_name = f"{stamp}_{uuid.uuid4().hex[:8]}_{safe_base}{suffix}"
    saved_path = SAVED_UPLOAD_DIR / saved_name

    with open(saved_path, "wb") as output_file:
        output_file.write(file_bytes)

    stat = saved_path.stat()
    item = {
        "saved_name": saved_name,
        "original_name": Path(original_name).name or saved_name,
        "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        "timestamp": stat.st_mtime,
        "size": stat.st_size,
    }
    items = [entry for entry in _load_saved_upload_index() if entry.get("saved_name") != saved_name]
    items.insert(0, item)
    _write_saved_upload_index(items)
    removed = _cleanup_saved_uploads()
    return item, removed

def _get_saved_upload_path(saved_name):
    safe_name = Path(saved_name).name
    saved_path = SAVED_UPLOAD_DIR / safe_name
    if not saved_path.exists() or not saved_path.is_file():
        raise FileNotFoundError(safe_name)
    return saved_path

def _remember_cache_item(cache, key, value, max_items=MAX_SOURCE_CACHE_ITEMS):
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > max_items:
        cache.popitem(last=False)
    return value

def _get_cache_item(cache, key):
    if key not in cache:
        return None
    cache.move_to_end(key)
    return cache[key]

def _invalidate_source_cache(source_id=None):
    if source_id:
        SOURCE_VOLUME_CACHE.pop(source_id, None)
        SOURCE_PREDICTION_CACHE.pop(source_id, None)
        SOURCE_ANATOMY_CACHE.pop(source_id, None)
        for cache_key in list(SOURCE_ANATOMY_MODEL_CACHE.keys()):
            if cache_key and cache_key[0] == source_id:
                SOURCE_ANATOMY_MODEL_CACHE.pop(cache_key, None)
        LATEST_REPORT_CACHE.pop(source_id, None)
        for cache_key in list(SLICE_IMAGE_CACHE.keys()):
            if cache_key[0] == source_id:
                SLICE_IMAGE_CACHE.pop(cache_key, None)
        return
    SOURCE_VOLUME_CACHE.clear()
    SOURCE_PREDICTION_CACHE.clear()
    SOURCE_ANATOMY_CACHE.clear()
    SOURCE_ANATOMY_MODEL_CACHE.clear()
    LATEST_REPORT_CACHE.clear()
    SLICE_IMAGE_CACHE.clear()

def _get_latest_result_report_for_source(source_id):
    if not source_id:
        return None

    cached = _get_cache_item(LATEST_REPORT_CACHE, source_id)
    if cached:
        report_path, report, cached_mtime = cached
        if report_path.exists() and report_path.stat().st_mtime == cached_mtime:
            return report_path, report

    reports = []
    for report_path in INSTANCE_RESULT_DIR.glob("report_*.json"):
        try:
            with open(report_path, "r", encoding="utf-8") as report_file:
                report = json.load(report_file)
            if report.get("source_id") == source_id:
                reports.append((report_path.stat().st_mtime, report_path, report))
        except Exception:
            continue

    if not reports:
        return None
    reports.sort(key=lambda item: item[0], reverse=True)
    _, report_path, report = reports[0]
    return _remember_cache_item(
        LATEST_REPORT_CACHE,
        source_id,
        (report_path, report, report_path.stat().st_mtime),
    )[:2]

def _load_volume_for_source(source_id):
    saved_path = _get_saved_upload_path(source_id)
    cached = _get_cache_item(SOURCE_VOLUME_CACHE, source_id)
    saved_mtime = saved_path.stat().st_mtime
    if cached and cached.get("mtime") == saved_mtime:
        return cached["image"], cached["array"], cached["spacing"]

    image = read_sitk_image_ascii_safe(saved_path)
    cached_value = {
        "mtime": saved_mtime,
        "image": image,
        "array": sitk.GetArrayFromImage(image),
        "spacing": [float(value) for value in image.GetSpacing()],
    }
    cached_value = _remember_cache_item(SOURCE_VOLUME_CACHE, source_id, cached_value)
    return cached_value["image"], cached_value["array"], cached_value["spacing"]

@app.get("/display-geometry/{source_id}")
def get_display_geometry(source_id: str):
    try:
        image, _, _ = _load_volume_for_source(source_id)
        return {"geometry": display_geometry(image)}
    except (FileNotFoundError, ValueError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


def _load_prediction_for_source(source_id):
    latest_report = _get_latest_result_report_for_source(source_id)
    if not latest_report:
        return None

    _, report = latest_report
    mask_file = report.get("mask_file")
    if not mask_file:
        return None
    mask_path = INSTANCE_RESULT_DIR / Path(mask_file).name
    if not mask_path.exists():
        return None
    mask_mtime = mask_path.stat().st_mtime
    cached = _get_cache_item(SOURCE_PREDICTION_CACHE, source_id)
    if cached and cached.get("mask_file") == mask_path.name and cached.get("mtime") == mask_mtime:
        return cached["array"]

    mask_image = read_sitk_image_ascii_safe(mask_path)
    cached_value = {
        "mask_file": mask_path.name,
        "mtime": mask_mtime,
        "array": sitk.GetArrayFromImage(mask_image).astype(np.uint8),
    }
    return _remember_cache_item(SOURCE_PREDICTION_CACHE, source_id, cached_value)["array"]


def _mask_file_signature(mask_path):
    path = Path(mask_path) if mask_path else None
    if path is None or not path.exists():
        return None
    stat = path.stat()
    return (path.name, stat.st_size, stat.st_mtime)


def _prediction_signature_for_source(source_id):
    latest_report = _get_latest_result_report_for_source(source_id)
    if not latest_report:
        return None
    _, report = latest_report
    mask_file = report.get("mask_file")
    return _mask_file_signature(INSTANCE_RESULT_DIR / Path(str(mask_file or "")).name)

def _hex_to_rgb(color, fallback=(96, 165, 250)):
    try:
        value = str(color or "").strip().lstrip("#")
        if len(value) != 6:
            return fallback
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))
    except Exception:
        return fallback

def _load_anatomy_masks_for_source(source_id, expected_shape=None):
    if not source_id:
        return []

    assets = discover_anatomy_assets(PROJECT_ROOT, INSTANCE_RESULT_DIR, source_id=source_id)
    candidate_items = []
    seen_keys = set()
    for item in assets.get("masks", []):
        key = item.get("key")
        path = Path(item.get("path")) if item.get("path") else None
        if not key or key in seen_keys or not path or not path.exists():
            continue
        candidate_items.append(item)
        seen_keys.add(key)

    signature = tuple(
        (
            item["key"],
            Path(item["path"]).name,
            Path(item["path"]).stat().st_mtime,
        )
        for item in candidate_items
    )
    cached = _get_cache_item(SOURCE_ANATOMY_CACHE, source_id)
    if cached and cached.get("signature") == signature and cached.get("shape") == tuple(expected_shape or ()):
        return cached["items"]

    loaded = []
    for item in candidate_items:
        try:
            path = Path(item["path"])
            image = read_sitk_image_ascii_safe(path)
            array = (sitk.GetArrayFromImage(image) > 0).astype(np.uint8)
            if expected_shape and tuple(array.shape) != tuple(expected_shape):
                continue
            loaded.append({
                "key": item.get("key"),
                "name": item.get("name"),
                "english_name": item.get("english_name"),
                "color": item.get("color"),
                "opacity": float(item.get("opacity", 0.42) or 0.42),
                "mtime": path.stat().st_mtime,
                "array": array,
            })
        except Exception:
            continue

    return _remember_cache_item(
        SOURCE_ANATOMY_CACHE,
        source_id,
        {"signature": signature, "shape": tuple(expected_shape or ()), "items": loaded},
    )["items"]

def _anatomy_model_signature(source_id, include_skull=True, hemorrhage_signature=None):
    safe_name = Path(str(source_id or "")).name
    saved_path = SAVED_UPLOAD_DIR / safe_name
    source_mtime = saved_path.stat().st_mtime if saved_path.exists() else 0
    assets = discover_anatomy_assets(PROJECT_ROOT, INSTANCE_RESULT_DIR, source_id=safe_name)
    entries = []
    for item in assets.get("masks", []):
        key = item.get("key")
        if key == "skull" and not include_skull:
            continue
        path = Path(item.get("path")) if item.get("path") else None
        if not key or not path or not path.exists():
            continue
        entries.append((key, path.name, path.stat().st_size, path.stat().st_mtime))
    return (
        ANATOMY_MODEL_CACHE_VERSION,
        source_mtime,
        hemorrhage_signature,
        tuple(sorted(entries)),
    )

def _anatomy_model_cache_path(source_id, include_skull=True):
    safe_stem = "".join(
        char if char.isalnum() or char in ("-", "_") else "_"
        for char in _strip_nifti_suffix(Path(str(source_id or "current")).name)
    ).strip("_") or "current"
    skull_part = "with_skull" if include_skull else "no_skull"
    return INSTANCE_RESULT_DIR / f"anatomy_mesh_cache_{safe_stem}_{skull_part}.json.gz"

def _anatomy_signature_token(signature):
    return json.dumps(signature, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)

def _load_anatomy_model_disk_cache(source_id, include_skull, signature):
    cache_path = _anatomy_model_cache_path(source_id, include_skull=include_skull)
    if not cache_path.exists():
        return None
    try:
        with gzip.open(cache_path, "rt", encoding="utf-8") as cache_file:
            payload = json.load(cache_file)
        if payload.get("version") != ANATOMY_MODEL_CACHE_VERSION:
            return None
        if payload.get("signature") != _anatomy_signature_token(signature):
            return None
        models = payload.get("anatomy_models") or []
        status = payload.get("anatomy_status") or {}
        if not isinstance(models, list) or not models:
            return None
        status = dict(status)
        status["cache_hit"] = True
        status["cache_source"] = "disk"
        status["message"] = "已從快取載入解剖結構 3D 模型"
        return models, status
    except Exception as exc:
        print(f"[anatomy-cache] read failed: {exc}")
        return None

def _save_anatomy_model_disk_cache(source_id, include_skull, signature, models, status):
    cache_path = _anatomy_model_cache_path(source_id, include_skull=include_skull)
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": ANATOMY_MODEL_CACHE_VERSION,
            "signature": _anatomy_signature_token(signature),
            "source_id": Path(str(source_id or "")).name,
            "include_skull": bool(include_skull),
            "created_at": datetime.now().isoformat(),
            "anatomy_models": models,
            "anatomy_status": status,
        }
        with gzip.open(cache_path, "wt", encoding="utf-8") as cache_file:
            json.dump(payload, cache_file, ensure_ascii=False, separators=(",", ":"))
    except Exception as exc:
        print(f"[anatomy-cache] write failed: {exc}")

def _parse_anatomy_keys(anatomy_keys):
    if not anatomy_keys:
        return None
    keys = {
        item.strip()
        for item in str(anatomy_keys).split(",")
        if item and item.strip()
    }
    return keys or None

def _empty_mesh_data(reason="reference_layer_removed"):
    return {
        "vertices": [],
        "faces": [],
        "metadata": {
            "disabled": True,
            "reason": reason,
        },
    }

def _delete_matching_result_files_for_source(source_id):
    safe_name = Path(str(source_id or "")).name
    source_stem = _strip_nifti_suffix(safe_name)
    if not source_stem:
        return []

    anatomy_stem = anatomy_source_stem(safe_name)
    removed = []
    patterns = [
        f"pred_{source_stem}*.nii.gz",
        f"blend_{source_stem}*.nii.gz",
        f"report_{source_stem}*.json",
        f"anatomy_totalseg_v2_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v3_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v4_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v5_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v6_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v7_{anatomy_stem}_*.nii.gz",
        f"anatomy_totalseg_v8_{anatomy_stem}_*.nii.gz",
        f"anatomy_{SKULL_MASK_VERSION}_{anatomy_stem}_*.nii.gz",
        f"anatomy_{CT_SKULL_FALLBACK_MASK_VERSION}_{anatomy_stem}_*.nii.gz",
        f"anatomy_{INTRACRANIAL_VOLUME_VERSION}_{anatomy_stem}_*.nii.gz",
        f"anatomy_falx_plane_v3_{anatomy_stem}_*.nii.gz",
        f"anatomy_{MIDLINE_DERIVED_MASK_VERSION}_{anatomy_stem}_*.nii.gz",
        _anatomy_model_cache_path(safe_name, include_skull=True).name,
        _anatomy_model_cache_path(safe_name, include_skull=False).name,
    ]
    for version in (
        *LEGACY_BLOOD_RESTORED_VENTRICLE_VERSIONS,
        BLOOD_RESTORED_VENTRICLE_VERSION,
    ):
        base = f"anatomy_{version}_{anatomy_stem}_ventricle_parts"
        patterns.extend(
            (
                f"{base}.nii.gz",
                f"{base}_lateral_labels.nii.gz",
                f"{base}.json",
            )
        )
    for pattern in patterns:
        for path in INSTANCE_RESULT_DIR.glob(pattern):
            try:
                if path.is_file():
                    path.unlink()
                    removed.append(path.name)
            except Exception as exc:
                print(f"[delete-upload] could not delete {path.name}: {exc}")
    return removed

def _delete_upload_and_results(saved_name):
    safe_name = Path(saved_name).name
    _invalidate_source_cache(safe_name)
    removed_results = _delete_matching_result_files_for_source(safe_name)
    saved_path = SAVED_UPLOAD_DIR / safe_name
    if saved_path.exists():
        saved_path.unlink()
    items = [item for item in _load_saved_upload_index() if item.get("saved_name") != safe_name]
    _write_saved_upload_index(items)
    input_copy = INSTANCE_TEST_DATA_DIR / safe_name
    if input_copy.is_file():
        input_copy.unlink()
    _invalidate_source_cache(safe_name)
    return removed_results

def _build_mesh_data(
    volume_array,
    level=0.5,
    max_faces=20000,
    vertices_limit=1000,
    faces_limit=500,
    downsample_step=1,
    voxel_spacing=(1.0, 1.0, 1.0),
    smooth=True,
    topology_safe=False,
    preserve_resolution_axes=(),
):
    """從 3D volume 建立簡化後 mesh JSON。"""
    try:
        if isinstance(downsample_step, (tuple, list, np.ndarray)):
            z_step, y_step, x_step = [
                max(1, int(value)) for value in list(downsample_step)[:3]
            ]
        else:
            z_step = y_step = x_step = max(1, int(downsample_step))

        source_volume = np.asarray(volume_array)
        if source_volume.size == 0:
            return {"vertices": [], "faces": []}

        initial_steps = np.array([z_step, y_step, x_step], dtype=int)
        spacing_xyz = np.asarray(voxel_spacing, dtype=float)
        preserved_axes = {
            int(axis)
            for axis in preserve_resolution_axes
            if 0 <= int(axis) < source_volume.ndim
        }

        def build_mesh_for_steps(render_steps):
            sampled_volume = source_volume[
                :: render_steps[0],
                :: render_steps[1],
                :: render_steps[2],
            ]
            padded_volume = np.pad(sampled_volume, 1, mode="constant", constant_values=0)
            vertices, faces, _, _ = marching_cubes(padded_volume, level=level)
            vertices = (vertices - 1) * render_steps.astype(float)
            if spacing_xyz.size >= 3:
                vertices = vertices * np.array(
                    [spacing_xyz[2], spacing_xyz[1], spacing_xyz[0]]
                )
            mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True)
            mesh.remove_unreferenced_vertices()
            if smooth and hasattr(trimesh.smoothing, "filter_laplacian"):
                try:
                    trimesh.smoothing.filter_laplacian(mesh, lamb=0.25, iterations=2)
                except Exception:
                    pass
            return mesh

        render_steps = initial_steps.copy()
        mesh = build_mesh_for_steps(render_steps)
        if topology_safe:
            positive_face_limits = [
                int(limit) for limit in (max_faces, faces_limit) if limit and limit > 0
            ]
            face_budget = min(positive_face_limits) if positive_face_limits else 0
            vertex_budget = int(vertices_limit or 0)
            for _ in range(MAX_TOPOLOGY_SAFE_DOWNSAMPLE_ATTEMPTS):
                face_ratio = len(mesh.faces) / face_budget if face_budget else 1.0
                vertex_ratio = len(mesh.vertices) / vertex_budget if vertex_budget else 1.0
                if face_ratio <= 1.0 and vertex_ratio <= 1.0:
                    break

                scale = max(2, int(np.ceil(np.sqrt(max(face_ratio, vertex_ratio)))))
                sampled_shape = np.ceil(
                    np.asarray(source_volume.shape, dtype=float) / render_steps
                )
                next_steps = render_steps.copy()
                eligible_axes = [
                    int(axis)
                    for axis in np.argsort(sampled_shape)[::-1]
                    if int(axis) not in preserved_axes
                ]
                for axis in eligible_axes[:2]:
                    if sampled_shape[axis] / scale >= 4:
                        next_steps[axis] *= scale
                if np.array_equal(next_steps, render_steps):
                    for axis in eligible_axes:
                        if sampled_shape[axis] / scale >= 4:
                            next_steps[axis] *= scale
                if np.array_equal(next_steps, render_steps):
                    break
                render_steps = next_steps
                mesh = build_mesh_for_steps(render_steps)
        elif len(mesh.faces) > max_faces:
            for simplify_name in ("simplify_quadric_decimation", "simplify_quadratic_decimation"):
                simplify = getattr(mesh, simplify_name, None)
                if simplify is None:
                    continue
                try:
                    mesh = simplify(face_count=max_faces)
                except TypeError:
                    try:
                        mesh = simplify(max_faces)
                    except Exception:
                        continue
                except Exception:
                    continue
                break

        mesh_vertices = np.asarray(mesh.vertices)
        mesh_faces = np.asarray(mesh.faces, dtype=np.int64)
        if len(mesh_faces) == 0:
            return {"vertices": [], "faces": []}

        if not topology_safe and faces_limit and len(mesh_faces) > faces_limit:
            sample_indices = np.linspace(0, len(mesh_faces) - 1, faces_limit).astype(int)
            mesh_faces = mesh_faces[sample_indices]

        used_vertices = np.unique(mesh_faces.reshape(-1))
        if not topology_safe and vertices_limit and len(used_vertices) > vertices_limit:
            best_faces = mesh_faces
            best_vertices = used_vertices
            target_faces = max(
                1000,
                int(len(mesh_faces) * (float(vertices_limit) / max(len(used_vertices), 1)) * 0.9),
            )
            for _ in range(10):
                target_faces = max(1, min(target_faces, len(mesh_faces)))
                sample_indices = np.linspace(0, len(mesh_faces) - 1, target_faces).astype(int)
                candidate_faces = mesh_faces[sample_indices]
                candidate_vertices = np.unique(candidate_faces.reshape(-1))
                if len(candidate_vertices) < len(best_vertices):
                    best_faces = candidate_faces
                    best_vertices = candidate_vertices
                if len(candidate_vertices) <= vertices_limit:
                    best_faces = candidate_faces
                    best_vertices = candidate_vertices
                    break
                target_faces = int(target_faces * 0.82)

            mesh_faces = best_faces
            used_vertices = best_vertices

        if len(mesh_faces) == 0 or len(used_vertices) == 0:
            return {"vertices": [], "faces": []}
        remap = {int(old): new for new, old in enumerate(used_vertices.tolist())}
        remapped_faces = [[remap[int(v)] for v in face] for face in mesh_faces]
        return {
            "vertices": mesh_vertices[used_vertices].tolist(),
            "faces": remapped_faces,
        }
    except Exception:
        return {"vertices": [], "faces": []}


def _build_midline_plane_mesh_data(
    volume_array,
    theoretical_plane,
    *,
    reference_image=None,
    voxel_spacing=(1.0, 1.0, 1.0),
    max_faces=20000,
    vertices_limit=16000,
):
    """Fill the convex outer boundary of one analytic mathematical plane."""
    try:
        plane_mask = np.asarray(volume_array) > 0
        if plane_mask.ndim != 3 or not np.any(plane_mask):
            return {"vertices": [], "faces": []}

        plane_geometry = resolve_plane_index_geometry(
            theoretical_plane["normal_physical_xyz"],
            theoretical_plane["anchor_physical_xyz"],
            reference_image=reference_image,
            voxel_spacing=voxel_spacing,
        )
        if plane_geometry is None:
            return {"vertices": [], "faces": []}

        normal_axis_zyx = 2 - plane_geometry["dominant_axis"]
        tangent_axes_zyx = [axis for axis in range(3) if axis != normal_axis_zyx]
        valid = np.any(plane_mask, axis=normal_axis_zyx)
        if int(label(valid.astype(np.uint8), connectivity=1).max()) != 1:
            return {"vertices": [], "faces": []}

        selected_grid = np.column_stack(np.where(valid))
        if len(selected_grid) < 3:
            return {"vertices": [], "faces": []}
        # A plane intersected with physical/CT bounding boxes is convex. Use its
        # outer sample boundary, so coarse slice steps cannot carve out the sheet.
        hull = ConvexHull(selected_grid)
        boundary = selected_grid[hull.vertices]
        index_xyz = np.zeros((len(boundary), 3), dtype=np.float64)
        for grid_axis, volume_axis_zyx in enumerate(tangent_axes_zyx):
            index_xyz[:, 2 - volume_axis_zyx] = boundary[:, grid_axis]
        index_xyz = solve_plane_index_coordinates(index_xyz, plane_geometry)
        shape_xyz = np.asarray(plane_mask.shape[::-1], dtype=np.float64)
        if not np.all((index_xyz >= 0.0) & (index_xyz <= shape_xyz - 1.0)):
            return {"vertices": [], "faces": []}

        vertices = index_xyz[:, ::-1] * plane_geometry["spacing"][::-1]
        faces = np.column_stack((
            np.zeros(len(boundary) - 2, dtype=np.int64),
            np.arange(1, len(boundary) - 1),
            np.arange(2, len(boundary)),
        ))
        if (
            (vertices_limit and len(vertices) > int(vertices_limit))
            or (max_faces and len(faces) > int(max_faces))
        ):
            return {"vertices": [], "faces": []}
        return {"vertices": vertices.tolist(), "faces": faces.tolist()}
    except (KeyError, TypeError, ValueError, IndexError, QhullError):
        return {"vertices": [], "faces": []}


def _select_head_slice_span(valid_mask, anchor_z, z_spacing, max_gap_mm=12.0):
    valid_indices = np.where(valid_mask)[0]
    if len(valid_indices) == 0:
        return None

    runs = []
    start = int(valid_indices[0])
    previous = start
    for raw_index in valid_indices[1:]:
        current = int(raw_index)
        if current == previous + 1:
            previous = current
            continue
        runs.append((start, previous))
        start = previous = current
    runs.append((start, previous))

    anchor_z = int(anchor_z)
    anchor_run_index = min(
        range(len(runs)),
        key=lambda run_index: (
            0
            if runs[run_index][0] <= anchor_z <= runs[run_index][1]
            else min(abs(anchor_z - runs[run_index][0]), abs(anchor_z - runs[run_index][1]))
        ),
    )

    max_gap_slices = max(
        3,
        min(24, int(round(max_gap_mm / max(float(z_spacing), 1e-6)))),
    )
    selected_min, selected_max = runs[anchor_run_index]
    bridged_gaps = []

    run_index = anchor_run_index - 1
    while run_index >= 0:
        gap_start = runs[run_index][1] + 1
        gap_end = selected_min - 1
        gap_size = gap_end - gap_start + 1
        if gap_size > max_gap_slices:
            break
        if gap_size > 0:
            bridged_gaps.append({"z_min": int(gap_start), "z_max": int(gap_end), "slices": int(gap_size)})
        selected_min = runs[run_index][0]
        run_index -= 1

    run_index = anchor_run_index + 1
    while run_index < len(runs):
        gap_start = selected_max + 1
        gap_end = runs[run_index][0] - 1
        gap_size = gap_end - gap_start + 1
        if gap_size > max_gap_slices:
            break
        if gap_size > 0:
            bridged_gaps.append({"z_min": int(gap_start), "z_max": int(gap_end), "slices": int(gap_size)})
        selected_max = runs[run_index][1]
        run_index += 1

    return int(selected_min), int(selected_max), bridged_gaps


def _build_mask_from_slice_span(candidate_slices, z_min, z_max, volume_shape):
    mask = np.zeros(volume_shape, dtype=bool)
    available_z = np.array(
        [z_index for z_index in range(z_min, z_max + 1) if candidate_slices[z_index] is not None],
        dtype=int,
    )
    if available_z.size == 0:
        return mask

    for z_index in range(z_min, z_max + 1):
        if candidate_slices[z_index] is not None:
            mask[z_index] = candidate_slices[z_index]
            continue

        insertion_index = int(np.searchsorted(available_z, z_index))
        replacement = None
        if insertion_index > 0:
            replacement = candidate_slices[int(available_z[insertion_index - 1])].copy()
        if insertion_index < len(available_z):
            next_slice = candidate_slices[int(available_z[insertion_index])]
            replacement = next_slice.copy() if replacement is None else (replacement | next_slice)
        if replacement is not None:
            mask[z_index] = binary_closing(replacement, structure=np.ones((7, 7)), iterations=1)

    return mask


def _build_reference_brain_shell(original_array, voxel_spacing=(1.0, 1.0, 1.0), lesion_array=None, rings=18, segments=36):
    """Build a patient-derived transparent 3D head shell from the uploaded CT."""
    try:
        _ = rings, segments
        depth, height, width = original_array.shape
        center_y, center_x = height / 2.0, width / 2.0
        border_margin = max(2, int(min(height, width) * 0.012))
        min_area = max(160, int(height * width * 0.004))
        max_area = int(height * width * 0.72)

        lesion_z = depth // 2
        if lesion_array is not None and np.any(lesion_array > 0):
            lesion_z = int(round(float(np.where(lesion_array > 0)[0].mean())))
        lesion_z = int(np.clip(lesion_z, 0, depth - 1))

        candidate_slices = [None] * depth
        areas = np.zeros(depth, dtype=float)
        centers_y = np.zeros(depth, dtype=float)
        centers_x = np.zeros(depth, dtype=float)

        for z_index in range(depth):
            slice_data = original_array[z_index]
            # CT-based external head contour. The threshold keeps skull, brain,
            # scalp, and hemorrhage while dropping air around the head.
            body_mask = slice_data > -220
            body_mask = binary_opening(body_mask, structure=np.ones((3, 3)), iterations=1)
            body_mask = binary_closing(body_mask, structure=np.ones((7, 7)), iterations=2)
            labeled_slice = label(body_mask)

            best_component = None
            best_score = -np.inf
            for component_label in range(1, labeled_slice.max() + 1):
                component = labeled_slice == component_label
                ys, xs = np.where(component)
                area = len(xs)
                if area < min_area or area > max_area:
                    continue

                y_min, y_max = int(ys.min()), int(ys.max())
                x_min, x_max = int(xs.min()), int(xs.max())
                if (
                    y_min <= border_margin
                    or x_min <= border_margin
                    or y_max >= height - 1 - border_margin
                    or x_max >= width - 1 - border_margin
                ):
                    continue

                centroid_y = float(ys.mean())
                centroid_x = float(xs.mean())
                center_distance = np.hypot(
                    (centroid_y - center_y) / max(height, 1),
                    (centroid_x - center_x) / max(width, 1),
                )
                bbox_h = (y_max - y_min + 1) / max(height, 1)
                bbox_w = (x_max - x_min + 1) / max(width, 1)
                roundness = min(bbox_h, bbox_w) / max(max(bbox_h, bbox_w), 1e-6)
                score = (
                    area / (height * width)
                    - center_distance * 1.45
                    + roundness * 0.22
                )
                if score > best_score:
                    best_score = score
                    best_component = component

            if best_component is None:
                continue

            slice_mask = binary_fill_holes(best_component)
            slice_mask = binary_closing(slice_mask, structure=np.ones((7, 7)), iterations=1)
            ys, xs = np.where(slice_mask)
            if len(xs) == 0:
                continue

            candidate_slices[z_index] = slice_mask
            areas[z_index] = float(slice_mask.sum())
            centers_y[z_index] = float(ys.mean())
            centers_x[z_index] = float(xs.mean())

        if areas.max() <= 0:
            return {"vertices": [], "faces": []}

        area_threshold = max(float(areas.max()) * 0.10, min_area)
        valid = areas >= area_threshold
        valid_indices = np.where(valid)[0]
        if len(valid_indices) == 0:
            return {"vertices": [], "faces": []}

        anchor_z = lesion_z
        if not valid[anchor_z]:
            anchor_z = int(valid_indices[np.argmin(np.abs(valid_indices - anchor_z))])

        selected_span = _select_head_slice_span(valid, anchor_z, voxel_spacing[2])
        if selected_span is None:
            return {"vertices": [], "faces": []}
        z_min, z_max, bridged_gaps = selected_span

        min_span_mm = min(80.0, max(height * float(voxel_spacing[1]), width * float(voxel_spacing[0])) * 0.45)
        min_span_slices = max(10, int(round(min_span_mm / max(float(voxel_spacing[2]), 1e-6))))
        if (z_max - z_min + 1) < min_span_slices:
            relaxed = areas >= max(float(areas.max()) * 0.045, min_area * 0.55)
            if relaxed.any():
                relaxed_indices = np.where(relaxed)[0]
                anchor_z = int(relaxed_indices[np.argmin(np.abs(relaxed_indices - lesion_z))])
                selected_span = _select_head_slice_span(relaxed, anchor_z, voxel_spacing[2])
                if selected_span is not None:
                    z_min, z_max, bridged_gaps = selected_span

        mask = _build_mask_from_slice_span(candidate_slices, z_min, z_max, original_array.shape)

        if not mask.any():
            return {"vertices": [], "faces": []}

        mask = binary_closing(mask, structure=np.ones((3, 5, 5)), iterations=2)
        labeled_volume = label(mask)
        if labeled_volume.max() > 1:
            chosen_label = 0
            if lesion_array is not None and np.any(lesion_array > 0):
                lesion_coords = np.where(lesion_array > 0)
                lesion_center = np.array([np.mean(axis_coords) for axis_coords in lesion_coords])
                best_distance = np.inf
                for component_label in range(1, labeled_volume.max() + 1):
                    component_coords = np.where(labeled_volume == component_label)
                    if len(component_coords[0]) == 0:
                        continue
                    component_center = np.array([np.mean(axis_coords) for axis_coords in component_coords])
                    distance = float(np.linalg.norm(component_center - lesion_center))
                    if distance < best_distance:
                        best_distance = distance
                        chosen_label = component_label
            if chosen_label == 0:
                component_sizes = np.bincount(labeled_volume.reshape(-1))
                chosen_label = int(np.argmax(component_sizes[1:]) + 1)
            mask = labeled_volume == chosen_label

        coords = np.where(mask)
        physical_ranges = np.array([
            (coords[0].max() - coords[0].min() + 1) * float(voxel_spacing[2]),
            (coords[1].max() - coords[1].min() + 1) * float(voxel_spacing[1]),
            (coords[2].max() - coords[2].min() + 1) * float(voxel_spacing[0]),
        ])
        in_plane_range = max(physical_ranges[1], physical_ranges[2], 1.0)
        if physical_ranges[0] < max(30.0, in_plane_range * 0.18):
            print(f"[brain-shell] rejected flat shell: ranges_mm={physical_ranges.tolist()}")
            return {"vertices": [], "faces": []}

        mesh_data = _build_mesh_data(
            mask.astype(np.uint8),
            level=0.5,
            max_faces=65000,
            vertices_limit=0,
            faces_limit=0,
            downsample_step=2,
            voxel_spacing=voxel_spacing,
        )
        mesh_data["metadata"] = {
            "source": "ct_head_contour",
            "z_min": int(coords[0].min()),
            "z_max": int(coords[0].max()),
            "ranges_mm": physical_ranges.tolist(),
            "bridged_gaps": bridged_gaps,
        }
        return mesh_data
    except Exception as exc:
        print(f"[brain-shell] build failed: {exc}")
        return {"vertices": [], "faces": []}


def _build_smooth_lesion_mesh(lesion_array, voxel_spacing=(1.0, 1.0, 1.0)):
    """Build a smoother continuous mesh for the hemorrhage mask."""
    try:
        if lesion_array is None or not np.any(lesion_array > 0):
            return {"vertices": [], "faces": []}

        mask = lesion_array > 0
        mask = binary_closing(mask, structure=np.ones((3, 3, 3)), iterations=1)
        mask = binary_fill_holes(mask)
        mask = binary_opening(mask, structure=np.ones((2, 2, 2)), iterations=1)

        mesh_data = _build_mesh_data(
            mask.astype(np.uint8),
            level=0.5,
            max_faces=70000,
            vertices_limit=0,
            faces_limit=0,
            downsample_step=2,
            voxel_spacing=voxel_spacing,
        )
        mesh_data["metadata"] = {
            "source": "smooth_lesion_mask",
            "voxel_count": int(np.sum(lesion_array > 0)),
        }
        return mesh_data
    except Exception as exc:
        print(f"[lesion-mesh] build failed: {exc}")
        return {"vertices": [], "faces": []}


def _extract_head_context_mask(original_array, voxel_spacing=(1.0, 1.0, 1.0), lesion_array=None):
    """Extract the patient head volume so bone and intracranial reference stay in the same CT space."""
    try:
        depth, height, width = original_array.shape
        center_y, center_x = height / 2.0, width / 2.0
        border_margin = max(2, int(min(height, width) * 0.012))
        min_area = max(160, int(height * width * 0.004))
        max_area = int(height * width * 0.72)
        finite = original_array[np.isfinite(original_array)]
        if finite.size == 0:
            return None, {}
        is_uint8_like = float(finite.min()) >= 0 and float(finite.max()) <= 255
        body_threshold = 5.0 if is_uint8_like else -220.0

        lesion_z = depth // 2
        if lesion_array is not None and np.any(lesion_array > 0):
            lesion_z = int(round(float(np.where(lesion_array > 0)[0].mean())))
        lesion_z = int(np.clip(lesion_z, 0, depth - 1))

        candidate_slices = [None] * depth
        areas = np.zeros(depth, dtype=float)

        for z_index in range(depth):
            slice_data = original_array[z_index]
            body_mask = slice_data > body_threshold
            body_mask = binary_opening(body_mask, structure=np.ones((3, 3)), iterations=1)
            body_mask = binary_closing(body_mask, structure=np.ones((7, 7)), iterations=2)
            labeled_slice = label(body_mask)

            best_component = None
            best_score = -np.inf
            for component_label in range(1, labeled_slice.max() + 1):
                component = labeled_slice == component_label
                ys, xs = np.where(component)
                area = len(xs)
                if area < min_area or area > max_area:
                    continue

                y_min, y_max = int(ys.min()), int(ys.max())
                x_min, x_max = int(xs.min()), int(xs.max())
                if (
                    y_min <= border_margin
                    or x_min <= border_margin
                    or y_max >= height - 1 - border_margin
                    or x_max >= width - 1 - border_margin
                ):
                    continue

                centroid_y = float(ys.mean())
                centroid_x = float(xs.mean())
                center_distance = np.hypot(
                    (centroid_y - center_y) / max(height, 1),
                    (centroid_x - center_x) / max(width, 1),
                )
                bbox_h = (y_max - y_min + 1) / max(height, 1)
                bbox_w = (x_max - x_min + 1) / max(width, 1)
                roundness = min(bbox_h, bbox_w) / max(max(bbox_h, bbox_w), 1e-6)
                score = area / (height * width) - center_distance * 1.45 + roundness * 0.22
                if score > best_score:
                    best_score = score
                    best_component = component

            if best_component is None:
                continue

            slice_mask = binary_fill_holes(best_component)
            slice_mask = binary_closing(slice_mask, structure=np.ones((7, 7)), iterations=1)
            candidate_slices[z_index] = slice_mask
            areas[z_index] = float(slice_mask.sum())

        if areas.max() <= 0:
            return None, {}

        area_threshold = max(float(areas.max()) * 0.10, min_area)
        valid = areas >= area_threshold
        valid_indices = np.where(valid)[0]
        if len(valid_indices) == 0:
            return None, {}

        anchor_z = lesion_z if valid[lesion_z] else int(valid_indices[np.argmin(np.abs(valid_indices - lesion_z))])
        selected_span = _select_head_slice_span(valid, anchor_z, voxel_spacing[2])
        if selected_span is None:
            return None, {}
        z_min, z_max, bridged_gaps = selected_span

        min_span_mm = min(80.0, max(height * float(voxel_spacing[1]), width * float(voxel_spacing[0])) * 0.45)
        min_span_slices = max(10, int(round(min_span_mm / max(float(voxel_spacing[2]), 1e-6))))
        if (z_max - z_min + 1) < min_span_slices:
            relaxed = areas >= max(float(areas.max()) * 0.045, min_area * 0.55)
            if relaxed.any():
                relaxed_indices = np.where(relaxed)[0]
                anchor_z = int(relaxed_indices[np.argmin(np.abs(relaxed_indices - lesion_z))])
                selected_span = _select_head_slice_span(relaxed, anchor_z, voxel_spacing[2])
                if selected_span is not None:
                    z_min, z_max, bridged_gaps = selected_span

        head_mask = _build_mask_from_slice_span(candidate_slices, z_min, z_max, original_array.shape)

        if not head_mask.any():
            return None, {}

        head_mask = binary_closing(head_mask, structure=np.ones((3, 5, 5)), iterations=2)
        labeled_volume = label(head_mask)
        if labeled_volume.max() > 1:
            component_sizes = np.bincount(labeled_volume.reshape(-1))
            component_sizes[0] = 0
            chosen_label = int(np.argmax(component_sizes))
            head_mask = labeled_volume == chosen_label

        coords = np.where(head_mask)
        metadata = {
            "z_min": int(coords[0].min()),
            "z_max": int(coords[0].max()),
            "body_threshold": body_threshold,
            "bridged_gaps": bridged_gaps,
        }
        return head_mask, metadata
    except Exception as exc:
        print(f"[head-context] extraction failed: {exc}")
        return None, {}


def _keep_large_components(mask, keep=8, min_voxels=256):
    labeled_mask = label(mask)
    if labeled_mask.max() == 0:
        return np.zeros_like(mask, dtype=bool)
    counts = np.bincount(labeled_mask.reshape(-1))
    counts[0] = 0
    ordered = np.argsort(counts)[::-1]
    kept = np.zeros_like(mask, dtype=bool)
    for component_label in ordered[:keep]:
        if component_label == 0 or counts[component_label] < min_voxels:
            continue
        kept |= labeled_mask == component_label
    return kept

def _build_smooth_skull_render_mask(skull_mask):
    """Convert detailed skull voxels into a continuous display shell."""
    skull = np.asarray(skull_mask) > 0
    if not np.any(skull):
        return np.zeros_like(skull_mask, dtype=np.uint8)

    closed = binary_closing(skull, structure=np.ones((2, 5, 5)), iterations=2)
    closed = binary_dilation(closed, structure=np.ones((1, 5, 5)), iterations=1)

    filled = np.zeros_like(closed, dtype=bool)
    slice_structure = np.ones((9, 9), dtype=bool)
    for z_index in range(closed.shape[0]):
        slice_mask = closed[z_index]
        if not np.any(slice_mask):
            continue
        slice_mask = binary_closing(slice_mask, structure=slice_structure, iterations=2)
        filled[z_index] = binary_fill_holes(slice_mask)

    filled = binary_closing(filled, structure=np.ones((3, 5, 5)), iterations=1)
    filled = _keep_large_components(filled, keep=1, min_voxels=512)
    return filled.astype(np.uint8)


def _complete_thick_slice_skull_cap(skull_mask, head_mask, voxel_spacing=(1.0, 1.0, 1.0)):
    """Fill the likely superior calvarium cap for thick-slice CT volumes."""
    try:
        z_spacing = float(voxel_spacing[2]) if len(voxel_spacing) >= 3 else 1.0
        if not _is_thick_slice_volume(skull_mask, voxel_spacing):
            return skull_mask, {"applied": False, "reason": "thin_slice"}

        head_areas = head_mask.reshape(head_mask.shape[0], -1).sum(axis=1)
        valid_z = np.where(head_areas > 0)[0]
        if len(valid_z) < 3:
            return skull_mask, {"applied": False, "reason": "insufficient_head_slices"}

        z_min = int(valid_z.min())
        z_max = int(valid_z.max())
        edge_window = max(1, min(3, len(valid_z) // 4))
        start_area = float(np.median(head_areas[z_min:z_min + edge_window]))
        end_area = float(np.median(head_areas[z_max - edge_window + 1:z_max + 1]))
        superior_at_end = end_area <= start_area
        cap_count = max(1, min(3, int(round(12.0 / max(z_spacing, 1e-6)))))
        cap_slices = (
            range(z_max, max(z_min - 1, z_max - cap_count), -1)
            if superior_at_end
            else range(z_min, min(z_max + 1, z_min + cap_count))
        )

        completed = skull_mask.copy()
        changed_slices = []
        for z_index in cap_slices:
            current = completed[z_index]
            if not np.any(current):
                continue
            filled = binary_fill_holes(current)
            filled = binary_closing(filled, structure=np.ones((5, 5)), iterations=1)
            filled &= head_mask[z_index]
            if filled.sum() <= current.sum():
                continue

            completed[z_index] = filled
            changed_slices.append(int(z_index))

        if changed_slices:
            completed = binary_closing(completed, structure=np.ones((2, 3, 3)), iterations=1)

        return completed, {
            "applied": bool(changed_slices),
            "slices": changed_slices,
            "superior_end": "z_max" if superior_at_end else "z_min",
        }
    except Exception as exc:
        return skull_mask, {"applied": False, "reason": str(exc)}


def _build_skull_context_models(original_array, voxel_spacing=(1.0, 1.0, 1.0), lesion_array=None):
    """Build a semi-transparent skull and an intracranial boundary from the uploaded CT."""
    try:
        finite = original_array[np.isfinite(original_array)]
        if finite.size == 0:
            return {}, {}, {"enabled": False, "message": "CT 影像沒有可用強度資料"}

        head_mask, head_metadata = _extract_head_context_mask(
            original_array,
            voxel_spacing=voxel_spacing,
            lesion_array=lesion_array,
        )
        if head_mask is None or not head_mask.any():
            return {}, {}, {"enabled": False, "message": "無法從 CT 建立頭部範圍"}

        data_min = float(finite.min())
        data_max = float(finite.max())
        is_uint8_like = data_min >= 0 and data_max <= 255
        bone_threshold = 170.0 if is_uint8_like else 220.0
        if not is_uint8_like and np.percentile(finite, 99.0) < bone_threshold:
            bone_threshold = float(np.percentile(finite, 97.5))

        skull_mask = (original_array >= bone_threshold) & head_mask
        skull_mask = binary_closing(skull_mask, structure=np.ones((2, 2, 2)), iterations=1)
        skull_mask = binary_dilation(skull_mask, structure=np.ones((1, 2, 2)), iterations=1)
        skull_mask = _keep_large_components(
            skull_mask,
            keep=1,
            min_voxels=max(1024, int(original_array.size * 0.00005)),
        )
        skull_mask, skull_cap_status = _complete_thick_slice_skull_cap(
            skull_mask,
            head_mask,
            voxel_spacing=voxel_spacing,
        )

        skull_model = {"vertices": [], "faces": []}
        if np.any(skull_mask):
            skull_downsample = (
                (1, 2, 2)
                if _is_thick_slice_volume(original_array, voxel_spacing)
                else 2
            )
            skull_model = _build_mesh_data(
                skull_mask.astype(np.uint8),
                level=0.5,
                max_faces=90000,
                vertices_limit=0,
                faces_limit=0,
                downsample_step=skull_downsample,
                voxel_spacing=voxel_spacing,
            )
            skull_model["metadata"] = {
                "source": "ct_bone_threshold",
                "bone_threshold": bone_threshold,
                "skull_cap": skull_cap_status,
                "voxel_count": int(np.sum(skull_mask)),
            }

        distance_sampling = (
            max(float(voxel_spacing[2]), 1e-6),
            max(float(voxel_spacing[1]), 1e-6),
            max(float(voxel_spacing[0]), 1e-6),
        )
        inner_distance_mm = 10.0
        distance_inside_head = distance_transform_edt(head_mask, sampling=distance_sampling)
        intracranial_mask = distance_inside_head >= inner_distance_mm
        if np.sum(intracranial_mask) < max(1024, int(original_array.size * 0.0002)):
            inner_distance_mm = 7.0
            intracranial_mask = distance_inside_head >= inner_distance_mm
        intracranial_mask = binary_closing(intracranial_mask, structure=np.ones((3, 5, 5)), iterations=1)
        intracranial_mask = _keep_large_components(
            intracranial_mask,
            keep=1,
            min_voxels=max(512, int(original_array.size * 0.00005)),
        )

        intracranial_model = {"vertices": [], "faces": []}
        if np.any(intracranial_mask):
            intracranial_model = _build_mesh_data(
                intracranial_mask.astype(np.uint8),
                level=0.5,
                max_faces=65000,
                vertices_limit=0,
                faces_limit=0,
                downsample_step=2,
                voxel_spacing=voxel_spacing,
            )
            intracranial_model["metadata"] = {
                "source": "head_distance_transform",
                "inner_distance_mm": inner_distance_mm,
                "voxel_count": int(np.sum(intracranial_mask)),
            }

        status = {
            "enabled": bool(skull_model.get("vertices") or intracranial_model.get("vertices")),
            "message": "已建立半透明頭骨與顱內範圍",
            "bone_threshold": bone_threshold,
            "head_context": head_metadata,
            "skull_cap": skull_cap_status,
            "skull_voxels": int(np.sum(skull_mask)),
            "intracranial_voxels": int(np.sum(intracranial_mask)),
        }
        return skull_model, intracranial_model, status
    except Exception as exc:
        print(f"[skull-context] build failed: {exc}")
        return {}, {}, {"enabled": False, "message": "頭骨參考層建立失敗", "notes": [str(exc)]}


def _build_anatomy_models(
    original_array,
    voxel_spacing=(1.0, 1.0, 1.0),
    source_id=None,
    reference_image=None,
    include_skull=True,
    hemorrhage_mask=None,
    hemorrhage_signature=None,
):
    """Queue one complete TotalSegmentator anatomy case at a time."""
    return TOTALSEG_CASE_EXECUTOR.submit(
        _build_anatomy_models_in_slot,
        original_array,
        voxel_spacing,
        source_id,
        reference_image,
        include_skull,
        hemorrhage_mask,
        hemorrhage_signature,
    ).result()


def _build_anatomy_models_in_slot(
    original_array,
    voxel_spacing=(1.0, 1.0, 1.0),
    source_id=None,
    reference_image=None,
    include_skull=True,
    hemorrhage_mask=None,
    hemorrhage_signature=None,
):
    """Build masks and meshes while holding the single anatomy-case slot."""
    cache_key = (
        Path(str(source_id or "")).name,
        bool(include_skull),
        hemorrhage_signature,
    )
    if source_id:
        signature = _anatomy_model_signature(
            cache_key[0],
            include_skull=include_skull,
            hemorrhage_signature=hemorrhage_signature,
        )
        cached = _get_cache_item(SOURCE_ANATOMY_MODEL_CACHE, cache_key)
        if cached and cached.get("signature") == signature and cached.get("models"):
            return cached["models"], dict(cached["status"])
        disk_cached = _load_anatomy_model_disk_cache(cache_key[0], include_skull, signature)
        if disk_cached:
            models, status = disk_cached
            _remember_cache_item(
                SOURCE_ANATOMY_MODEL_CACHE,
                cache_key,
                {
                    "signature": signature,
                    "models": models,
                    "status": dict(status),
                },
            )
            return models, status

    anatomy_models = []
    midline_plane_render_failed = False
    try:
        anatomy_masks, anatomy_status = build_anatomy_masks(
            original_array,
            source_id=source_id,
            project_root=PROJECT_ROOT,
            result_dir=INSTANCE_RESULT_DIR,
            voxel_spacing=voxel_spacing,
            reference_image=reference_image,
            include_skull=include_skull,
            hemorrhage_mask=hemorrhage_mask,
        )
        for item in anatomy_masks:
            mask = item.get("mask_array")
            if mask is None or not np.any(mask > 0):
                continue

            key = item.get("key")
            mask = (mask > 0).astype(np.uint8)
            if key not in {
                "venous_sinuses",
                "theoretical_midline_plane",
                "midline_shift_measurement",
                "blood_restored_third_ventricle",
                "blood_restored_fourth_ventricle",
                "blood_restored_left_lateral_ventricle",
                "blood_restored_right_lateral_ventricle",
                "blood_restored_lateral_ventricle_hemorrhage",
            }:
                mask = binary_closing(mask, structure=np.ones((2, 3, 3)), iterations=1)
                mask = binary_fill_holes(mask).astype(np.uint8)
            voxel_count = int(np.sum(mask > 0))
            if voxel_count < 8 and key not in SMALL_EXACT_EVIDENCE_ANATOMY_KEYS:
                if key == "theoretical_midline_plane":
                    midline_plane_render_failed = True
                continue

            render_mask = mask
            smooth_mesh = False
            topology_safe = False
            preserve_resolution_axes = ()
            if key == "skull":
                render_mask = _build_smooth_skull_render_mask(mask)
                if not np.any(render_mask > 0):
                    render_mask = mask
                downsample_step = 5
                max_faces = 100000
                vertices_limit = 0
                faces_limit = 0
                smooth_mesh = True
            elif key in {
                "venous_sinuses",
                "theoretical_midline_plane",
                "midline_shift_measurement",
            }:
                downsample_step = 1
                max_faces = 20000
                vertices_limit = 16000
                faces_limit = max_faces
                topology_safe = True
            elif voxel_count < 6000:
                downsample_step = 1
                max_faces = 10000
                vertices_limit = 8000
                faces_limit = 10000
            else:
                downsample_step = 2
                max_faces = 9000
                vertices_limit = 8000
                faces_limit = max_faces
            if key == "theoretical_midline_plane":
                theoretical_plane = (
                    anatomy_status.get("midline_shift", {})
                    .get("theoretical_midline_plane", {})
                )
                mesh_data = _build_midline_plane_mesh_data(
                    render_mask,
                    theoretical_plane,
                    reference_image=reference_image,
                    voxel_spacing=voxel_spacing,
                    max_faces=max_faces,
                    vertices_limit=vertices_limit,
                )
            else:
                mesh_data = _build_mesh_data(
                    render_mask,
                    level=0.5,
                    max_faces=max_faces,
                    vertices_limit=vertices_limit,
                    faces_limit=faces_limit,
                    downsample_step=downsample_step,
                    voxel_spacing=voxel_spacing,
                    smooth=smooth_mesh,
                    topology_safe=topology_safe,
                    preserve_resolution_axes=preserve_resolution_axes,
                )
            if not mesh_data.get("vertices") or not mesh_data.get("faces"):
                if key == "theoretical_midline_plane":
                    midline_plane_render_failed = True
                continue

            anatomy_models.append({
                "key": key,
                "name": item.get("name"),
                "english_name": item.get("english_name"),
                "color": item.get("color"),
                "opacity": item.get("opacity", 0.42),
                "default_enabled": item.get("default_enabled", True),
                "source": item.get("source"),
                "task": item.get("task"),
                "asset_source": item.get("asset_source"),
                "source_file": Path(item.get("path")).name if item.get("path") else None,
                "voxel_count": voxel_count,
                "mesh": mesh_data,
            })

        if midline_plane_render_failed:
            anatomy_models = [
                model
                for model in anatomy_models
                if model.get("key")
                not in {"theoretical_midline_plane", "midline_shift_measurement"}
            ]
            midline_status = anatomy_status.setdefault("midline_shift", {})
            render_warning = (
                "理論中線平面無法建立為完整 3D 平面；已停止顯示偏移量與量測線。"
            )
            midline_status.update({
                "available": False,
                "status": "unavailable",
                "reason": "midline_plane_rendering_failed",
            })
            midline_warnings = list(midline_status.get("warnings") or [])
            if render_warning not in midline_warnings:
                midline_warnings.append(render_warning)
            midline_status["warnings"] = midline_warnings
            anatomy_notes = list(anatomy_status.get("notes") or [])
            if render_warning not in anatomy_notes:
                anatomy_notes.append(render_warning)
            anatomy_status["notes"] = anatomy_notes

        anatomy_status["structures_rendered"] = len(anatomy_models)
        if anatomy_models:
            anatomy_status["enabled"] = True
            anatomy_status["message"] = "已建立解剖結構 3D 模型"
        if source_id:
            signature = _anatomy_model_signature(
                cache_key[0],
                include_skull=include_skull,
                hemorrhage_signature=hemorrhage_signature,
            )
            _remember_cache_item(
                SOURCE_ANATOMY_MODEL_CACHE,
                cache_key,
                {
                    "signature": signature,
                    "models": anatomy_models,
                    "status": dict(anatomy_status),
                },
            )
            if anatomy_models:
                _save_anatomy_model_disk_cache(
                    cache_key[0],
                    include_skull,
                    signature,
                    anatomy_models,
                    dict(anatomy_status),
                )
        return anatomy_models, anatomy_status
    except Exception as exc:
        print(f"[anatomy] build failed: {exc}")
        return [], {
            "enabled": False,
            "structures_found": 0,
            "structures_rendered": 0,
            "message": "解剖結構模型建立失敗",
            "notes": [str(exc)],
        }


def _anatomy_volume_estimate_payload(anatomy_status):
    """Return the shared API/report fragment for anatomy volume estimates."""
    status = anatomy_status if isinstance(anatomy_status, dict) else {}
    return {
        field: status.get(field)
        for field in ANATOMY_ESTIMATE_FIELDS
    }


def _persist_report_analysis_updates(report_path, report, updates, source_id=None):
    """Persist refreshed derived analysis fields and replace the in-memory report cache."""
    report_analysis = report.setdefault("analysis", {})
    report_analysis.update(updates)
    try:
        with open(report_path, "w", encoding="utf-8") as report_file:
            json.dump(report, report_file, ensure_ascii=False, indent=2)
        _remember_cache_item(
            LATEST_REPORT_CACHE,
            source_id or report.get("source_id") or Path(report_path).name,
            (report_path, report, report_path.stat().st_mtime),
        )
        return True
    except Exception as exc:
        print(f"[anatomy] could not update analysis report: {exc}")
        return False

def _deferred_anatomy_models(source_id=None):
    """Return anatomy runtime metadata without running TotalSegmentator."""
    anatomy_status = get_anatomy_runtime_status(
        PROJECT_ROOT,
        INSTANCE_RESULT_DIR,
        source_id=source_id,
    )
    anatomy_status["enabled"] = False
    anatomy_status["deferred"] = True
    anatomy_status["structures_rendered"] = 0
    anatomy_status["message"] = "解剖結構可按需載入"
    return [], anatomy_status


def _analysis_error_response(error):
    payload = {"status": "error", "message": str(error)}
    if isinstance(error, IchsegInferenceError):
        payload["failure_code"] = error.failure_code
    return JSONResponse(payload, status_code=400)


def _get_measurement_log():
    global MEASUREMENT_LOG
    if MEASUREMENT_LOG is None:
        directory = os.environ.get("BRAINING_DATAEXCEL_DIR") or PROJECT_ROOT / "dataexcel"
        MEASUREMENT_LOG = MeasurementLog(directory)
    return MEASUREMENT_LOG


def _hydrocephalus_screening(analysis, anatomy, source_id, ct_filename=None):
    upload = next((item for item in _load_saved_upload_index()
                   if item.get("saved_name") == source_id), {})
    ct_filename = upload.get("original_name") or ct_filename or source_id
    return screen_hydrocephalus(
        analysis, anatomy, ct_filename=ct_filename,
        evans_review=analysis.get("hydrocephalus_evans_review", "auto"),
    )


@app.api_route("/hydrocephalus-screening/{source_id}", methods=["GET", "POST"])
async def hydrocephalus_screening_result(source_id: str, payload: dict = Body(default=None)):
    """Re-evaluate saved measurements only; manual QC belongs to this exact run."""
    latest = _get_latest_result_report_for_source(source_id)
    if latest is None:
        return JSONResponse({"status": "error", "message": "尚無此案例的完整分析結果"}, status_code=404)
    report_path, report = latest
    report = json.loads(json.dumps(report))
    analysis = report.setdefault("analysis", {})
    if payload is not None:
        if payload.get("report_key") != report_path.name:
            return JSONResponse({"status": "error", "message": "分析版本已更新，請重新載入後覆核"}, status_code=409)
        review = payload.get("evans_review")
        if review not in {"auto", "valid", "invalid"}:
            return JSONResponse({"status": "error", "message": "無效的Evans覆核狀態"}, status_code=400)
        analysis["hydrocephalus_evans_review"] = review
    result = _hydrocephalus_screening(analysis, analysis, source_id, report.get("original_upload_name"))
    if payload is not None:
        if not _persist_report_analysis_updates(report_path, report, {
            "hydrocephalus_evans_review": analysis["hydrocephalus_evans_review"],
            "hydrocephalus_screening": result,
        }, source_id=source_id):
            return JSONResponse({"status": "error", "message": "覆核保存失敗，請重試"}, status_code=500)
    return JSONResponse({"status": "success", "report_key": report_path.name, "screening": result})


def _measurement_version_info():
    global MEASUREMENT_VERSION_INFO
    if MEASUREMENT_VERSION_INFO is None:
        MEASUREMENT_VERSION_INFO = measurement_version(PROJECT_ROOT, {
            "pipeline": PIPELINE_VERSION,
            "anatomy_cache": ANATOMY_MODEL_CACHE_VERSION,
            "blood_restored_ventricles": BLOOD_RESTORED_VENTRICLE_VERSION,
            "intracranial_volume": INTRACRANIAL_VOLUME_VERSION,
            "midline": MIDLINE_DERIVED_MASK_VERSION,
        })
    return MEASUREMENT_VERSION_INFO


def _run_instance_analysis(file_bytes, original_filename, source_id=None):
    """
    上傳 NIfTI 後，使用 ICHSeg 模型推理並把結果寫到 ICHSeg 的 result_unet。
    回傳分析數據與 3D mesh，供前端直接顯示。
    """
    order = None
    store = None
    temp_input_path = None
    measurement_saved = False
    try:
        INSTANCE_TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
        INSTANCE_RESULT_DIR.mkdir(parents=True, exist_ok=True)

        suffix = _nifti_suffix(original_filename)
        safe_name = Path(original_filename).name if original_filename else f"upload_{int(torch.randint(0, 10_000_000, (1,)).item())}{suffix}"
        source_id = Path(str(source_id or safe_name)).name
        instance_input_path = INSTANCE_TEST_DATA_DIR / safe_name
        upload = next((item for item in _load_saved_upload_index()
                       if item.get("saved_name") == source_id), {})
        ct_filename = upload.get("original_name") or original_filename or safe_name
        store = _get_measurement_log()
        version, provenance = _measurement_version_info()
        order = store.begin(source_id, ct_filename, version,
                            source_sha256=hashlib.sha256(file_bytes).hexdigest(),
                            provenance=provenance)

        # 寫一份到 ICHSeg test_data 供留存
        print(f"[analyze-instance] Received file: {instance_input_path.name}")
        with open(instance_input_path, "wb") as buffer:
            buffer.write(file_bytes)

        # Windows + 中文路徑時，SimpleITK 可能讀不到；改用 ASCII 臨時路徑推論
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_input:
            tmp_input.write(file_bytes)
            temp_input_path = Path(tmp_input.name)

        print("[analyze-instance] Starting ICHSeg inference...")
        original_stem = source_id[:-7] if source_id and source_id.endswith(".nii.gz") else Path(source_id or safe_name).stem
        # Microseconds keep concurrent jobs for similarly named studies from
        # colliding in the shared result directory.
        run_stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        output_base_name = f"{original_stem}_{run_stamp}"
        pipeline_result = process_nifti_file(
            temp_input_path,
            output_dir=INSTANCE_RESULT_DIR,
            output_base_name=output_base_name,
            source_id=source_id,
            original_upload_name=original_filename,
        )
        _invalidate_source_cache(source_id)
        analysis = pipeline_result["analysis"]
        output_mask_path = Path(pipeline_result["output_mask"])

        original_image = sitk.ReadImage(str(temp_input_path))
        original_array = sitk.GetArrayFromImage(original_image)
        original_spacing = original_image.GetSpacing()
        predicted_array = np.asarray(pipeline_result["binary_array"], dtype=np.uint8)

        global CURRENT_DATA, CURRENT_PREDICTION, CURRENT_DIMS, CURRENT_SPACING
        CURRENT_DATA = original_array
        CURRENT_PREDICTION = predicted_array
        dimensions = list(original_array.shape)
        spacing = [float(value) for value in original_spacing]
        CURRENT_DIMS = dimensions
        CURRENT_SPACING = spacing

        # 輕量模式：腦組織網格先關閉，避免大體積資料造成卡頓
        brain_data = _empty_mesh_data()
        skull_data = _empty_mesh_data()
        intracranial_data = _empty_mesh_data()
        lesion_data = _build_smooth_lesion_mesh(
            predicted_array,
            voxel_spacing=original_spacing,
        )
        skull_status = {
            "enabled": False,
            "message": "Reference skull layer is disabled; use anatomy skull instead.",
            "message": "參考頭骨圖層已停用，請使用解剖結構中的頭骨。",
        }
        skull_status["message"] = "Reference skull layer is disabled; use anatomy skull instead."
        anatomy_models, anatomy_status = _build_anatomy_models(
            original_array,
            voxel_spacing=original_spacing,
            source_id=source_id,
            reference_image=original_image,
            include_skull=True,
            hemorrhage_mask=predicted_array,
            hemorrhage_signature=_mask_file_signature(output_mask_path),
        )
        analysis.update(_anatomy_volume_estimate_payload(anatomy_status))
        # Persist the same run's midline result as well as its volume estimates.
        analysis["midline_shift"] = anatomy_status.get("midline_shift")
        analysis["hydrocephalus_screening"] = _hydrocephalus_screening(
            analysis, anatomy_status, source_id, ct_filename,
        )
        try:
            report_path = Path(pipeline_result.get("output_report") or "")
            if report_path.exists():
                with open(report_path, "r", encoding="utf-8") as report_file:
                    report_data = json.load(report_file)
                report_data.setdefault("analysis", {}).update(analysis)
                report_data["analysis_order"] = order
                report_data["measurement_version"] = version
                with open(report_path, "w", encoding="utf-8") as report_file:
                    json.dump(report_data, report_file, ensure_ascii=False, indent=2)
                _remember_cache_item(
                    LATEST_REPORT_CACHE,
                    source_id,
                    (report_path, report_data, report_path.stat().st_mtime),
                )
        except Exception as exc:
            print(f"[analyze-instance] could not update anatomy-enhanced report: {exc}")

        try:
            measurement_status = store.complete(order, analysis, anatomy_status)
            # A completed snapshot may be awaiting disk recovery; never replace
            # it with a blank failure row just because response rendering fails.
            measurement_saved = True
        except Exception as record_error:
            measurement_status = {
                "analysis_order": order, "csv_synced": False, "persisted": False,
                "csv_path": str(store.csv_path),
                "pending_reason": "數值紀錄保存失敗，請保留分析結果並重試: " + str(record_error),
            }
            print(f"[measurement-log] {record_error}")
        export_status = export_segmentation(
            project_root=PROJECT_ROOT,
            result_dir=INSTANCE_RESULT_DIR,
            source_id=source_id,
            ct_filename=ct_filename,
            reference_image=original_image,
            prediction=predicted_array,
            anatomy_status=anatomy_status,
            analysis_order=order,
            measurement_version=version,
            source_prediction=output_mask_path,
            source_ct_path=temp_input_path,
            source_sha256=hashlib.sha256(file_bytes).hexdigest(),
        )
        if export_status["status"] == "error":
            print(f"[segmentation-export] {export_status['message']}")
        try:
            report_path = Path(pipeline_result.get("output_report") or "")
            if report_path.is_file():
                report_data = json.loads(report_path.read_text(encoding="utf-8"))
                report_data["segmentation_export"] = export_status
                report_path.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")
                _remember_cache_item(LATEST_REPORT_CACHE, source_id,
                                     (report_path, report_data, report_path.stat().st_mtime))
        except Exception as exc:
            print(f"[segmentation-export] could not persist export status: {exc}")
        print("[analyze-instance] Inference complete")
        try:
            os.unlink(temp_input_path)
        except Exception:
            pass
        return JSONResponse({
            "status": "success",
            "pipeline_version": PIPELINE_VERSION,
            "message": "ICHSeg 推理完成",
            "input_file_path": str(instance_input_path),
            "output_mask_path": str(output_mask_path),
            "output_blend_path": pipeline_result["output_blend"],
            "output_report_path": pipeline_result.get("output_report"),
            "created_at": pipeline_result.get("created_at"),
            "removed_old_results": pipeline_result.get("removed_old_results", []),
            "source_id": source_id,
            "measurement_log": measurement_status,
            "hydrocephalus_screening": analysis.get("hydrocephalus_screening"),
            "segmentation_export": export_status,
            "max_results_per_upload": MAX_RESULTS_PER_UPLOAD,
            "result_unet_path": str(INSTANCE_RESULT_DIR),
            "dimensions": dimensions,
            "spacing": spacing,
            "voxel_spacing_mm": {
                "x": spacing[0],
                "y": spacing[1],
                "z": spacing[2],
            },
            "slice_thickness_mm": spacing[2],
            "slice_counts": {
                "z": int(dimensions[0]),
                "y": int(dimensions[1]),
                "x": int(dimensions[2]),
            },
            "brain_model": brain_data,
            "lesion_model": lesion_data,
            "skull_model": skull_data,
            "intracranial_model": intracranial_data,
            "skull_status": skull_status,
            "anatomy_models": anatomy_models,
            "anatomy_status": anatomy_status,
            **_anatomy_volume_estimate_payload(anatomy_status),
            "voxel_count": analysis["voxel_count"],
            "volume_mm3": analysis["volume_mm3"],
            "volume_cm3": analysis["volume_cm3"],
            "result": analysis["result"],
            "has_suspected_hemorrhage": analysis["has_suspected_hemorrhage"],
            "num_lesions": analysis["num_lesions"],
            "lesion_stats": analysis["lesion_stats"],
        })
    except Exception as e:
        print(f"ICHSeg analysis error: {e}")
        import traceback
        traceback.print_exc()
        response = _analysis_error_response(e)
        if store is not None and order is not None and not measurement_saved:
            try:
                status = store.fail(order, str(e))
                payload = json.loads(response.body)
                payload["measurement_log"] = status
                response = JSONResponse(payload, status_code=response.status_code)
            except Exception as record_error:
                print(f"[measurement-log] failure record pending: {record_error}")
        return response
    finally:
        if temp_input_path is not None:
            try:
                temp_input_path.unlink(missing_ok=True)
            except OSError:
                pass


@app.get("/measurement-log-status")
async def measurement_log_status():
    try:
        return JSONResponse({"status": "success", **_get_measurement_log().status()})
    except Exception as error:
        return JSONResponse({"status": "error", "message": str(error)}, status_code=503)


def _build_latest_analysis_payload(source_id):
    latest_report = _get_latest_result_report_for_source(source_id)
    if not latest_report:
        return None

    report_path, report = latest_report
    original_image, original_array, original_spacing = _load_volume_for_source(source_id)
    predicted_array = _load_prediction_for_source(source_id)
    if predicted_array is None:
        return None

    analysis = analyze_hemorrhage(
        predicted_array,
        original_array,
        original_spacing,
    )
    dimensions = list(original_array.shape)
    spacing = [float(value) for value in original_spacing]
    brain_data = _empty_mesh_data()
    skull_data = _empty_mesh_data()
    intracranial_data = _empty_mesh_data()
    lesion_data = _build_smooth_lesion_mesh(
        predicted_array,
        voxel_spacing=original_spacing,
    )
    skull_status = {
        "enabled": False,
        "message": "Reference skull layer is disabled; use anatomy skull instead.",
    }
    anatomy_models, anatomy_status = _build_anatomy_models(
        original_array,
        voxel_spacing=original_spacing,
        source_id=source_id,
        reference_image=original_image,
        include_skull=True,
        hemorrhage_mask=predicted_array,
        hemorrhage_signature=_prediction_signature_for_source(source_id),
    )
    analysis.update(_anatomy_volume_estimate_payload(anatomy_status))
    analysis["hydrocephalus_evans_review"] = (report.get("analysis") or {}).get("hydrocephalus_evans_review", "auto")
    analysis["hydrocephalus_screening"] = _hydrocephalus_screening(
        analysis, anatomy_status, source_id, report.get("original_upload_name"),
    )
    _persist_report_analysis_updates(
        report_path,
        report,
        analysis,
        source_id=source_id,
    )

    mask_file = report.get("mask_file")
    blend_file = report.get("blend_file")
    return {
        "status": "success",
        "pipeline_version": PIPELINE_VERSION,
        "message": "Loaded latest saved analysis",
        "hydrocephalus_screening": analysis.get("hydrocephalus_screening"),
        "segmentation_export": report.get("segmentation_export"),
        "source_id": source_id,
        "original_upload_name": report.get("original_upload_name"),
        "created_at": report.get("created_at"),
        "output_mask_path": str(INSTANCE_RESULT_DIR / mask_file) if mask_file else None,
        "output_blend_path": str(INSTANCE_RESULT_DIR / blend_file) if blend_file else None,
        "output_report_path": str(report_path),
        "max_results_per_upload": MAX_RESULTS_PER_UPLOAD,
        "result_unet_path": str(INSTANCE_RESULT_DIR),
        "dimensions": dimensions,
        "spacing": spacing,
        "voxel_spacing_mm": {
            "x": spacing[0],
            "y": spacing[1],
            "z": spacing[2],
        },
        "slice_thickness_mm": spacing[2],
        "slice_counts": {
            "z": int(dimensions[0]),
            "y": int(dimensions[1]),
            "x": int(dimensions[2]),
        },
        "brain_model": brain_data,
        "lesion_model": lesion_data,
        "skull_model": skull_data,
        "intracranial_model": intracranial_data,
        "skull_status": skull_status,
        "anatomy_models": anatomy_models,
        "anatomy_status": anatomy_status,
        **_anatomy_volume_estimate_payload(anatomy_status),
        "voxel_count": analysis["voxel_count"],
        "volume_mm3": analysis["volume_mm3"],
        "volume_cm3": analysis["volume_cm3"],
        "result": analysis["result"],
        "has_suspected_hemorrhage": analysis["has_suspected_hemorrhage"],
        "num_lesions": analysis["num_lesions"],
        "lesion_stats": analysis["lesion_stats"],
    }


@app.post("/saved-uploads")
async def save_upload(file: UploadFile = File(...)):
    """Save an uploaded NIfTI file for later manual testing."""
    try:
        if not file.filename or not (file.filename.endswith(".nii") or file.filename.endswith(".nii.gz")):
            return JSONResponse({"status": "error", "message": "Only .nii or .nii.gz files are allowed."}, status_code=400)

        file.file.seek(0)
        item, removed = _save_uploaded_nifti(file.file.read(), file.filename)
        return JSONResponse({
            "status": "success",
            "file": _saved_upload_file_response(item),
            "removed_old_uploads": removed,
            "retention": {
                "keep_uploads": MAX_SAVED_UPLOADS,
                "strategy": "manual"
            }
        })
    except Exception as e:
        print(f"Save upload error: {e}")
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)

@app.get("/saved-uploads")
async def list_saved_uploads():
    """List saved original NIfTI uploads without changing retention state."""
    try:
        files = [
            _saved_upload_file_response(item)
            for item in _load_saved_upload_index()
            if item.get("saved_name") and (SAVED_UPLOAD_DIR / item["saved_name"]).exists()
        ]
        files.sort(key=lambda item: item.get("timestamp", 0), reverse=True)
        return JSONResponse({
            "status": "success",
            "files": files,
            "removed_old_uploads": [],
            "upload_dir": str(SAVED_UPLOAD_DIR),
            "retention": {
                "keep_uploads": MAX_SAVED_UPLOADS,
                "strategy": "manual"
            }
        })
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)

@app.delete("/saved-uploads/{saved_name}")
async def delete_saved_upload(saved_name: str):
    """Delete one saved upload from disk."""
    try:
        safe_name = Path(saved_name).name
        removed_results = _delete_upload_and_results(safe_name)
        return JSONResponse({
            "status": "success",
            "deleted": safe_name,
            "removed_results": removed_results
        })
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)

@app.post("/analyze-saved-upload")
async def analyze_saved_upload(payload: dict = Body(...)):
    """Analyze a previously saved NIfTI upload without asking the user to select it again."""
    try:
        saved_name = payload.get("saved_name")
        if not saved_name:
            return JSONResponse({"status": "error", "message": "saved_name is required"}, status_code=400)
        saved_path = _get_saved_upload_path(saved_name)
        with open(saved_path, "rb") as input_file:
            file_bytes = input_file.read()
        async with ANALYSIS_SEMAPHORE:
            return await asyncio.to_thread(
                _run_instance_analysis,
                file_bytes,
                saved_path.name,
                source_id=saved_path.name,
            )
    except FileNotFoundError as exc:
        return JSONResponse({"status": "error", "message": f"Saved upload not found: {exc}"}, status_code=404)
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.get("/latest-analysis/{saved_name}")
async def latest_analysis(saved_name: str):
    """Load the newest completed analysis for a saved upload and rebuild display meshes."""
    try:
        safe_name = Path(saved_name).name
        _get_saved_upload_path(safe_name)
        payload = _build_latest_analysis_payload(safe_name)
        if not payload:
            return JSONResponse({"status": "error", "message": "No saved analysis found"}, status_code=404)
        return JSONResponse(payload)
    except FileNotFoundError as exc:
        return JSONResponse({"status": "error", "message": f"Saved upload not found: {exc}"}, status_code=404)
    except Exception as e:
        print(f"Latest analysis error: {e}")
        import traceback
        traceback.print_exc()
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.post("/anatomy-models")
async def anatomy_models(payload: dict = Body(None), source_id: str = None, include_skull: bool = True):
    """Build TotalSegmentator anatomy overlays only when the user requests them."""
    try:
        requested_source = source_id or (payload or {}).get("source_id")
        include_skull = bool(include_skull or (payload or {}).get("include_skull"))
        safe_name = Path(str(requested_source or "")).name
        if not safe_name:
            return JSONResponse(
                {"status": "error", "message": "source_id is required"},
                status_code=400,
            )

        _get_saved_upload_path(safe_name)
        original_image, original_array, original_spacing = _load_volume_for_source(safe_name)
        prediction_array = _load_prediction_for_source(safe_name)
        models, status = _build_anatomy_models(
            original_array,
            voxel_spacing=original_spacing,
            source_id=safe_name,
            reference_image=original_image,
            include_skull=include_skull,
            hemorrhage_mask=prediction_array,
            hemorrhage_signature=_prediction_signature_for_source(safe_name),
        )
        SOURCE_ANATOMY_CACHE.pop(safe_name, None)
        latest_report = _get_latest_result_report_for_source(safe_name)
        if latest_report:
            report_path, report = latest_report
            _persist_report_analysis_updates(
                report_path,
                report,
                _anatomy_volume_estimate_payload(status),
                source_id=safe_name,
            )
        for cache_key in list(SLICE_IMAGE_CACHE.keys()):
            if cache_key[0] == safe_name:
                SLICE_IMAGE_CACHE.pop(cache_key, None)
        status["deferred"] = False
        return JSONResponse({
            "status": "success",
            "source_id": safe_name,
            "anatomy_models": models,
            "anatomy_status": status,
            **_anatomy_volume_estimate_payload(status),
        })
    except FileNotFoundError as exc:
        return JSONResponse({"status": "error", "message": f"Saved upload not found: {exc}"}, status_code=404)
    except Exception as e:
        print(f"Anatomy model error: {e}")
        import traceback
        traceback.print_exc()
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.post("/analyze-instance")
async def analyze_instance(file: UploadFile = File(...), saved_name: str = Form(None)):
    file_bytes = await file.read()
    async with ANALYSIS_SEMAPHORE:
        return await asyncio.to_thread(
            _run_instance_analysis,
            file_bytes,
            file.filename,
            source_id=saved_name,
        )

def _extract_slice(volume_array, axis: str, index: int):
    axis_key = (axis or "z").lower()
    if axis_key in ("z", "axial", "axial_view"):
        if index < 0 or index >= volume_array.shape[0]:
            raise IndexError("slice index out of range")
        return volume_array[index]
    if axis_key in ("y", "coronal", "coronal_view"):
        if index < 0 or index >= volume_array.shape[1]:
            raise IndexError("slice index out of range")
        return np.flipud(volume_array[:, index, :])
    if axis_key in ("x", "sagittal", "sagittal_view"):
        if index < 0 or index >= volume_array.shape[2]:
            raise IndexError("slice index out of range")
        return np.flipud(volume_array[:, :, index])
    raise ValueError("axis must be z, y, or x")


def _slice_pixel_spacing(axis: str, spacing=None):
    spacing_xyz = spacing if spacing and len(spacing) >= 3 else CURRENT_SPACING if len(CURRENT_SPACING) >= 3 else [1.0, 1.0, 1.0]
    axis_key = (axis or "z").lower()
    if axis_key in ("z", "axial", "axial_view"):
        return float(spacing_xyz[1]), float(spacing_xyz[0])
    if axis_key in ("y", "coronal", "coronal_view"):
        return float(spacing_xyz[2]), float(spacing_xyz[0])
    if axis_key in ("x", "sagittal", "sagittal_view"):
        return float(spacing_xyz[2]), float(spacing_xyz[1])
    return 1.0, 1.0


def _resize_to_physical_aspect(image, axis: str, max_size: int = 900, spacing=None):
    row_spacing, col_spacing = _slice_pixel_spacing(axis, spacing=spacing)
    width, height = image.size
    min_spacing = max(min(row_spacing, col_spacing), 1e-6)
    target_width = max(1, int(round(width * col_spacing / min_spacing)))
    target_height = max(1, int(round(height * row_spacing / min_spacing)))
    scale = min(max_size / max(target_width, target_height), 1.0)
    target_width = max(1, int(round(target_width * scale)))
    target_height = max(1, int(round(target_height * scale)))
    if (target_width, target_height) == image.size:
        return image
    resampling = getattr(Image, "Resampling", Image).BILINEAR
    return image.resize((target_width, target_height), resampling)


def _resolve_slice_source(source_id: str = None):
    if source_id:
        _, volume_data, volume_spacing = _load_volume_for_source(source_id)
        prediction_data = _load_prediction_for_source(source_id)
        return volume_data, prediction_data, volume_spacing
    return CURRENT_DATA, CURRENT_PREDICTION, CURRENT_SPACING


def _render_slice_png(
    volume_data,
    prediction_data,
    volume_spacing,
    axis: str,
    index: int,
    overlay: bool = True,
    source_id: str = None,
    anatomy_overlay: bool = False,
    anatomy_keys: str = None,
    anatomy_masks=None,
):
    normalized_axis = (axis or "z").lower()
    source_key = source_id or "__current__"
    prediction_key = "mask" if prediction_data is not None and overlay else "raw"
    selected_anatomy_keys = _parse_anatomy_keys(anatomy_keys)
    anatomy_signature = "none"
    if anatomy_overlay and anatomy_masks:
        available_keys = [
            f"{item.get('key')}:{item.get('mtime', 0)}"
            for item in anatomy_masks
            if item.get("key") and (not selected_anatomy_keys or item.get("key") in selected_anatomy_keys)
        ]
        anatomy_signature = ",".join(sorted(available_keys)) if available_keys else "empty"
    slice_cache_key = (
        source_key,
        normalized_axis,
        int(index),
        bool(overlay),
        prediction_key,
        bool(anatomy_overlay),
        anatomy_signature,
    )
    cached_slice = _get_cache_item(SLICE_IMAGE_CACHE, slice_cache_key)
    if cached_slice is not None:
        return cached_slice

    slice_data = _extract_slice(volume_data, normalized_axis, index).astype(np.float32)
    window_level = 50.0
    window_width = 80.0
    lower = window_level - window_width / 2
    upper = window_level + window_width / 2
    slice_windowed = np.clip(slice_data, lower, upper)
    slice_normalized = ((slice_windowed - lower) / (upper - lower) * 255).astype(np.uint8)

    rgb = np.stack([slice_normalized, slice_normalized, slice_normalized], axis=-1)
    if anatomy_overlay and anatomy_masks:
        for item in anatomy_masks:
            key = item.get("key")
            if selected_anatomy_keys and key not in selected_anatomy_keys:
                continue
            mask_array = item.get("array")
            if mask_array is None:
                continue
            mask = _extract_slice(mask_array, normalized_axis, index) > 0
            if not np.any(mask):
                continue
            color = np.asarray(_hex_to_rgb(item.get("color")), dtype=np.float32)
            alpha = (
                1.0
                if key in OPAQUE_2D_ANATOMY_KEYS
                else float(np.clip(item.get("opacity", 0.42), 0.16, 0.62))
            )
            rgb[mask] = (
                rgb[mask].astype(np.float32) * (1.0 - alpha) + color * alpha
            ).astype(np.uint8)

    if overlay and prediction_data is not None:
        mask = _extract_slice(prediction_data, normalized_axis, index) > 0
        rgb[mask, 0] = 255
        rgb[mask, 1] = (rgb[mask, 1] * 0.25).astype(np.uint8)
        rgb[mask, 2] = (rgb[mask, 2] * 0.25).astype(np.uint8)

    img = _resize_to_physical_aspect(Image.fromarray(rgb), normalized_axis, spacing=volume_spacing)
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="PNG", optimize=False)
    png_bytes = img_byte_arr.getvalue()
    _remember_cache_item(SLICE_IMAGE_CACHE, slice_cache_key, png_bytes, max_items=MAX_SLICE_CACHE_ITEMS)
    return png_bytes


@app.get("/slice/{index}")
async def get_slice(
    index: int,
    overlay: bool = True,
    axis: str = "z",
    source_id: str = None,
    anatomy_overlay: bool = False,
    anatomy_keys: str = None,
):
    """獲取特定切片的 PNG 圖像"""
    global CURRENT_DATA, CURRENT_PREDICTION
    
    try:
        volume_data, prediction_data, volume_spacing = _resolve_slice_source(source_id)

        if volume_data is None:
            return JSONResponse({"status": "error", "message": "沒有上傳的數據"}, status_code=400)
        
        if False:
            return JSONResponse({"status": "error", "message": "切片索引超出範圍"}, status_code=400)

        anatomy_masks = (
            _load_anatomy_masks_for_source(source_id, expected_shape=volume_data.shape)
            if anatomy_overlay and source_id
            else []
        )
        
        png_bytes = _render_slice_png(
            volume_data,
            prediction_data,
            volume_spacing,
            axis,
            index,
            overlay=overlay,
            source_id=source_id,
            anatomy_overlay=anatomy_overlay,
            anatomy_keys=anatomy_keys,
            anatomy_masks=anatomy_masks,
        )
        
        return Response(content=png_bytes, media_type="image/png")
    
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)

@app.get("/get_slice")
async def get_slice_compat(
    axis: str = "z",
    index: int = 0,
    overlay: bool = True,
    source_id: str = None,
    anatomy_overlay: bool = False,
    anatomy_keys: str = None,
):
    """相容舊前端請求格式：/get_slice?axis=z&index=16"""
    return await get_slice(
        index=index,
        overlay=overlay,
        axis=axis,
        source_id=source_id,
        anatomy_overlay=anatomy_overlay,
        anatomy_keys=anatomy_keys,
    )


@app.get("/get_slices_batch")
async def get_slices_batch(
    axis: str = "z",
    center: int = 0,
    radius: int = 5,
    start: int = None,
    end: int = None,
    overlay: bool = True,
    source_id: str = None,
    anatomy_overlay: bool = False,
    anatomy_keys: str = None,
):
    """Return a small window of nearby CT slices so the frontend slider can stay responsive."""
    try:
        volume_data, prediction_data, volume_spacing = _resolve_slice_source(source_id)
        if volume_data is None:
            return JSONResponse({"status": "error", "message": "沒有上傳的數據"}, status_code=400)

        axis_key = (axis or "z").lower()
        if axis_key in ("z", "axial", "axial_view"):
            axis_size = int(volume_data.shape[0])
        elif axis_key in ("y", "coronal", "coronal_view"):
            axis_size = int(volume_data.shape[1])
        elif axis_key in ("x", "sagittal", "sagittal_view"):
            axis_size = int(volume_data.shape[2])
        else:
            return JSONResponse({"status": "error", "message": "axis must be z, y, or x"}, status_code=400)

        if axis_size <= 0:
            return JSONResponse({"status": "success", "slices": []})

        if start is not None or end is not None:
            safe_center = int(np.clip(int(center), 0, axis_size - 1))
            start_index = safe_center if start is None else int(start)
            end_index = safe_center if end is None else int(end)
            if start_index > end_index:
                start_index, end_index = end_index, start_index
            start = max(0, start_index)
            end = min(axis_size - 1, end_index)
            if end - start > 28:
                end = min(axis_size - 1, start + 28)
        else:
            safe_radius = max(0, min(int(radius), 14))
            safe_center = int(np.clip(int(center), 0, axis_size - 1))
            start = max(0, safe_center - safe_radius)
            end = min(axis_size - 1, safe_center + safe_radius)

        anatomy_masks = (
            _load_anatomy_masks_for_source(source_id, expected_shape=volume_data.shape)
            if anatomy_overlay and source_id
            else []
        )

        slices = []
        for slice_index in range(start, end + 1):
            png_bytes = _render_slice_png(
                volume_data,
                prediction_data,
                volume_spacing,
                axis_key,
                slice_index,
                overlay=overlay,
                source_id=source_id,
                anatomy_overlay=anatomy_overlay,
                anatomy_keys=anatomy_keys,
                anatomy_masks=anatomy_masks,
            )
            slices.append({
                "index": int(slice_index),
                "image": base64.b64encode(png_bytes).decode("ascii"),
            })

        return JSONResponse({"status": "success", "slices": slices})
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.get("/slices-count")
async def get_slices_count():
    """獲取切片總數"""
    global CURRENT_DATA
    try:
        if CURRENT_DATA is None:
            return JSONResponse({"count": 0, "counts": {"z": 0, "y": 0, "x": 0}, "spacing": CURRENT_SPACING})
        return JSONResponse({
            "count": int(CURRENT_DATA.shape[0]),
            "counts": {
                "z": int(CURRENT_DATA.shape[0]),
                "y": int(CURRENT_DATA.shape[1]),
                "x": int(CURRENT_DATA.shape[2]),
            },
            "spacing": CURRENT_SPACING,
        })
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)

@app.get("/health")
async def health_check():
    """健康檢查端點"""
    anatomy_runtime = get_anatomy_runtime_status(PROJECT_ROOT, INSTANCE_RESULT_DIR)
    anatomy_overlay_status = "missing_weights"
    if anatomy_runtime["mask_files_found"]:
        anatomy_overlay_status = "ready"
    elif anatomy_runtime["weight_files_found"]:
        anatomy_overlay_status = (
            "ready"
            if anatomy_runtime["tensorflow_available"] or anatomy_runtime["external_tensorflow_available"]
            else "weights_found_runtime_missing"
        )
    return JSONResponse({
        "status": "healthy",
        "pipeline_version": PIPELINE_VERSION,
        "device": str(device),
        "model_loaded": model is not None,
        "analysis_parallelism": MAX_CONCURRENT_ANALYSIS_JOBS,
        "totalsegmentator_parallelism": TOTALSEG_MAX_CONCURRENT_CASES,
        "totalsegmentator_queue_enabled": True,
        "anatomy_overlay": anatomy_overlay_status,
        "anatomy_runtime": anatomy_runtime,
    })

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
