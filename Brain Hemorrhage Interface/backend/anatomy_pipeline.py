from dataclasses import dataclass
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import SimpleITK as sitk
from scipy.ndimage import binary_closing, binary_dilation, binary_fill_holes, distance_transform_edt, gaussian_filter, label as ndi_label, zoom
import skimage
from skimage.measure import marching_cubes, mesh_surface_area


TOTALSEG_RELATIVE_DIR = Path("TotalSegmentator-master")
EXTERNAL_PYTHON_ENV = "BRAINING_TOTALSEG_PYTHON"
TOTALSEG_DEVICE_ENV = "BRAINING_TOTALSEG_DEVICE"
TOTALSEG_TIMEOUT_ENV = "BRAINING_TOTALSEG_TIMEOUT"
ANATOMY_MASK_VERSION = "totalseg_v8"
SKULL_MASK_VERSION = "totalseg_skull_v1"
CT_SKULL_FALLBACK_MASK_VERSION = "ct_skull_fallback_v1"
SUPPORTED_ANATOMY_MASK_VERSIONS = (
    ANATOMY_MASK_VERSION,
    "totalseg_v7",
    "totalseg_v5",
    "totalseg_v4",
    "totalseg_v3",
)
TOTALSEG_TASK_ORDER = ("brain_skull", "ventricle_parts", "brain_structures")

BLOOD_RESTORED_VENTRICLE_VERSION = "blood_restored_ventricles_v7_lateral_gap_fill"
THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD = "third_fourth_ventricle_volume_estimate"
LATERAL_VENTRICLE_ESTIMATE_FIELD = "lateral_ventricle_volume_estimate"
INTRACRANIAL_VOLUME_ESTIMATE_FIELD = "intracranial_volume_estimate"
INTRACRANIAL_VOLUME_VERSION = "intracranial_volume_v1"
INTRACRANIAL_VOLUME_METHOD = "brain_mask_2mm_physical_dilation_excluding_skull"
INTRACRANIAL_EXPANSION_MM = 2.0
EVANS_INDEX_ESTIMATE_FIELD = "evans_index_estimate"
EVANS_INDEX_VERSION = "evans_index_v1"
EVANS_INDEX_METHOD = "same_axial_slice_plane_distance_ratio"
EVANS_ANTERIOR_FRACTION = 0.30
EVANS_INFERIOR_EXCLUSION_FRACTION = 0.15
VENTRICLE_SURFACE_AREA_FIELD = "surface_area_estimate"
VENTRICLE_SURFACE_AREA_METHOD = "marching_cubes_mesh_surface_area"
VENTRICLE_GAP_CLOSING_SCALES_MM = (2.0, 3.0, 4.0, 6.0, 8.0)
VENTRICLE_GAP_MAX_CLOSING_MM = max(VENTRICLE_GAP_CLOSING_SCALES_MM)
VENTRICLE_GAP_MIN_HEMORRHAGE_OVERLAP_RATIO = 0.25
VENTRICLE_SMALL_GAP_MAX_AREA_MM2 = 4.0
BLOOD_RESTORATION_PARAMETERS = {
    "csf_mean_hu": 8.0,
    "csf_std_hu": 3.0,
    "feather_mm": 0.0,
    "texture_smoothing_mm": 1.0,
    "random_seed": 42,
}


FALX_CENTRAL_CORRIDOR_MIN_HALF_WIDTH_MM = 10.0
FALX_CENTRAL_CORRIDOR_WIDTH_FRACTION = 0.06
FALX_BALANCED_GRID_MM = 2.5
FALX_ENDPOINT_CAP_MM = 6.0
FALX_MIN_SUPPORT_POINTS = 24
FALX_MIN_BALANCED_POINTS = 18
FALX_MIN_AP_SPAN_MM = 30.0
FALX_MIN_SI_SPAN_MM = 12.0
FALX_MIN_INLIER_FRACTION = 0.35
FALX_MIN_SURFACE_RANK_RATIO = 0.08
FALX_MIN_ENDPOINT_CAP_POINTS = 3
FALX_RAW_SUPPORT_DISTANCE_MM = 4.0
FALX_MIN_RAW_INLIER_FRACTION = 0.80
FALX_MAX_RAW_RESIDUAL_MEDIAN_MM = 2.0
FALX_PLANE_VERSION = "falx-plane-v3"
MIDLINE_DERIVED_MASK_VERSION = "falx_plane_v3_full"
MIDLINE_DERIVED_MASK_KEYS = frozenset({
    "theoretical_midline_plane",
    "midline_shift_measurement",
})
FALX_PLANE_MAX_DISCONNECTED_FRAGMENT_FRACTION = 0.02
FALX_LATERAL_CLUSTER_GAP_MM = 5.0
FALX_LATERAL_CLUSTER_AMBIGUITY_MM = 2.0

ANATOMY_STRUCTURES = [
    {
        "key": "ventricle_l",
        "name": "\u5de6\u5074\u8166\u5ba4",
        "english_name": "Left lateral ventricle",
        "aliases": [
            "ventricle_l",
            "left_lateral_ventricle",
            "ventricle_frontal_horn_left",
            "ventricle_occipital_horn_left",
            "ventricle_body_left",
            "ventricle_temporal_horn_left",
            "ventricle_trigone_left",
        ],
        "color": "#a78bfa",
        "opacity": 0.46,
        "task": "ventricle_parts",
    },
    {
        "key": "ventricle_r",
        "name": "\u53f3\u5074\u8166\u5ba4",
        "english_name": "Right lateral ventricle",
        "aliases": [
            "ventricle_r",
            "right_lateral_ventricle",
            "ventricle_frontal_horn_right",
            "ventricle_occipital_horn_right",
            "ventricle_body_right",
            "ventricle_temporal_horn_right",
            "ventricle_trigone_right",
        ],
        "color": "#fb7185",
        "opacity": 0.46,
        "task": "ventricle_parts",
    },
    {
        "key": "theoretical_midline_plane",
        "name": "理論中線平面",
        "english_name": "Theoretical midline plane",
        "aliases": [
            "theoretical_midline_plane",
            "theoretical-midline-plane",
            "theoretical_midline_surface",
            "theoretical-midline-surface",
            "falx_proxy_midline_plane",
            "falx_proxy_midline_surface",
        ],
        "color": "#facc15",
        "opacity": 0.42,
        "task": "derived",
        "derived": True,
        "default_enabled": True,
    },
    {
        "key": "midline_shift_measurement",
        "name": "最大偏移量測線",
        "english_name": "Maximum midline shift measurement",
        "aliases": [
            "midline_shift_measurement",
            "maximum-midline-shift-measurement",
        ],
        "color": "#ef4444",
        "opacity": 0.92,
        "task": "derived",
        "derived": True,
        "default_enabled": True,
    },
    {
        "key": "evans_anterior_horn_measurement",
        "name": "Evans index 前角量測線",
        "english_name": "Evans index anterior horn measurement",
        "aliases": [
            "evans_anterior_horn_measurement",
            "evans-anterior-horn-measurement",
        ],
        "color": "#f59e0b",
        "opacity": 0.96,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "evans_intracranial_width_measurement",
        "name": "Evans index 顱內寬度量測線",
        "english_name": "Evans index intracranial width measurement",
        "aliases": [
            "evans_intracranial_width_measurement",
            "evans-intracranial-width-measurement",
        ],
        "color": "#22c55e",
        "opacity": 0.96,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "third_ventricle",
        "name": "\u7b2c\u4e09\u8166\u5ba4",
        "english_name": "Third ventricle",
        "aliases": ["third_ventricle", "third-ventricle"],
        "color": "#facc15",
        "opacity": 0.48,
        "task": "ventricle_parts",
    },
    {
        "key": "fourth_ventricle",
        "name": "\u7b2c\u56db\u8166\u5ba4",
        "english_name": "Fourth ventricle",
        "aliases": ["fourth_ventricle", "fourth-ventricle"],
        "color": "#f97316",
        "opacity": 0.48,
        "task": "ventricle_parts",
    },
    {
        "key": "blood_restored_third_fourth_ventricles",
        "name": "血轉水後三／四腦室",
        "english_name": "Blood-restored third/fourth ventricles",
        "aliases": [
            "blood_restored_third_fourth_ventricles",
            "blood-restored-third-fourth-ventricles",
        ],
        "color": "#2dd4bf",
        "opacity": 0.52,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
        "retired": True,
    },
    {
        "key": "blood_restored_third_ventricle",
        "name": "血轉水後第三腦室",
        "english_name": "Blood-restored third ventricle",
        "aliases": [
            "blood_restored_third_ventricle",
            "blood-restored-third-ventricle",
        ],
        "color": "#2dd4bf",
        "opacity": 0.52,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "blood_restored_fourth_ventricle",
        "name": "血轉水後第四腦室",
        "english_name": "Blood-restored fourth ventricle",
        "aliases": [
            "blood_restored_fourth_ventricle",
            "blood-restored-fourth-ventricle",
        ],
        "color": "#14b8a6",
        "opacity": 0.52,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "blood_restored_left_lateral_ventricle",
        "name": "血轉水後左側腦室",
        "english_name": "Blood-restored left lateral ventricle",
        "aliases": [
            "blood_restored_left_lateral_ventricle",
            "blood-restored-left-lateral-ventricle",
        ],
        "color": "#a78bfa",
        "opacity": 0.52,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "blood_restored_right_lateral_ventricle",
        "name": "血轉水後右側腦室",
        "english_name": "Blood-restored right lateral ventricle",
        "aliases": [
            "blood_restored_right_lateral_ventricle",
            "blood-restored-right-lateral-ventricle",
        ],
        "color": "#fb7185",
        "opacity": 0.52,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "blood_restored_lateral_ventricle_hemorrhage",
        "name": "左右側腦室內血塊",
        "english_name": "Lateral intraventricular hemorrhage estimate",
        "aliases": [
            "blood_restored_lateral_ventricle_hemorrhage",
            "lateral_intraventricular_hemorrhage",
        ],
        "color": "#ef4444",
        "opacity": 0.72,
        "task": "derived",
        "derived": True,
        "default_enabled": False,
    },
    {
        "key": "venous_sinuses",
        "name": "\u975c\u8108\u7ac7\uff08\u542b\u786c\u8166\u819c\u8936\u76ba\uff09",
        "english_name": "Venous sinuses (includes dural folds)",
        "aliases": ["venous_sinuses", "venous-sinuses"],
        "color": "#22d3ee",
        "opacity": 0.42,
        "task": "brain_structures",
        "default_enabled": True,
    },
    {
        "key": "septum_pellucidum",
        "name": "\u900f\u660e\u9694",
        "english_name": "Septum pellucidum",
        "aliases": ["septum_pellucidum", "septum-pellucidum"],
        "color": "#a3e635",
        "opacity": 0.42,
        "task": "brain_structures",
        "default_enabled": True,
    },
    {
        "key": "skull",
        "name": "\u982d\u9aa8",
        "english_name": "Skull",
        "aliases": ["skull"],
        "color": "#e7ddc8",
        "opacity": 0.32,
        "task": "total",
    },
]

VENTRICLE_PART_LABELS = {
    "ventricle_l": [1, 2, 3, 4, 5],
    "ventricle_r": [6, 7, 8, 9, 10],
    "third_ventricle": [11],
    "fourth_ventricle": [12],
}

TOTAL_LABELS = {"brain": [90], "skull": [91]}
BRAIN_STRUCTURE_LABELS = {
    "venous_sinuses": [3],
    "septum_pellucidum": [4],
}
VENTRICLE_KEYS = tuple(VENTRICLE_PART_LABELS.keys())
def nifti_stem(filename):
    name = Path(filename).name
    if name.endswith(".nii.gz"):
        return name[:-7]
    if name.endswith(".nii"):
        return name[:-4]
    return Path(name).stem


def _safe_name(value):
    return re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")


def anatomy_source_stem(source_id):
    """Canonical source name shared by anatomy persistence and cache cleanup."""
    return _safe_name(nifti_stem(source_id)) or "current"


def _nifti_suffixes(file_path):
    name = Path(file_path).name.lower()
    if name.endswith(".nii.gz"):
        return ".nii.gz"
    if name.endswith(".nii"):
        return ".nii"
    return ".nii.gz"


def _structure_by_key(key):
    for structure in ANATOMY_STRUCTURES:
        if structure["key"] == key:
            return structure
    return None


def _mask_versions_for_structure(structure):
    if structure["key"] in MIDLINE_DERIVED_MASK_KEYS:
        return (MIDLINE_DERIVED_MASK_VERSION,)
    if structure["key"] == "skull":
        return (SKULL_MASK_VERSION,)
    return SUPPORTED_ANATOMY_MASK_VERSIONS


def _brain_structure_label_note(key, has_output):
    structure = _structure_by_key(key)
    labels = ", ".join(str(label) for label in BRAIN_STRUCTURE_LABELS[key])
    availability = (
        "\u8f38\u51fa\u672a\u5305\u542b\u6709\u6548\u7684"
        if has_output
        else "\u672a\u7522\u751f\u8f38\u51fa\u6a94\uff0c\u7121\u6cd5\u53d6\u5f97"
    )
    return (
        f"brain_structures {availability} label {labels}"
        f"\uff08{key} / {structure['name']}\uff09\u3002"
    )


def _structure_payload(structure, path=None, source="unknown"):
    return {
        "key": structure["key"],
        "name": structure["name"],
        "english_name": structure["english_name"],
        "path": Path(path) if path else None,
        "color": structure["color"],
        "opacity": structure["opacity"],
        "task": structure.get("task"),
        "default_enabled": structure.get("default_enabled", True),
        "asset_source": source,
    }


def _match_structure(path):
    normalized = _safe_name(Path(path).name)
    structures_by_specificity = sorted(
        ANATOMY_STRUCTURES,
        key=lambda item: len(_safe_name(item["key"])),
        reverse=True,
    )
    for structure in structures_by_specificity:
        key_pattern = f"_{_safe_name(structure['key'])}_"
        if key_pattern in f"_{normalized}_":
            return structure
    for structure in structures_by_specificity:
        for alias in sorted(structure["aliases"], key=len, reverse=True):
            alias_name = _safe_name(alias)
            if alias_name and alias_name in normalized:
                return structure
    return None


def _iter_clean_files(root, extensions):
    root = Path(root)
    if not root.exists():
        return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        parts = {part.lower() for part in path.parts}
        if "__macosx" in parts or path.name.startswith("._"):
            continue
        lower_name = path.name.lower()
        if any(lower_name.endswith(extension) for extension in extensions):
            yield path


def _read_sitk_image_ascii_safe(file_path):
    file_path = Path(file_path)
    try:
        return sitk.ReadImage(str(file_path))
    except Exception:
        temp_path = None
        try:
            suffix = _nifti_suffixes(file_path)
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
                temp_path = Path(temp_file.name)
            shutil.copyfile(file_path, temp_path)
            return sitk.ReadImage(str(temp_path))
        finally:
            if temp_path is not None:
                try:
                    os.unlink(temp_path)
                except Exception:
                    pass


def _write_sitk_image_ascii_safe(image, output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=_nifti_suffixes(output_path)) as temp_file:
            temp_path = Path(temp_file.name)
        sitk.WriteImage(image, str(temp_path))
        shutil.copyfile(temp_path, output_path)
    finally:
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except Exception:
                pass


def _make_image_from_array(original_array, voxel_spacing=None, reference_image=None):
    image = sitk.GetImageFromArray(np.asarray(original_array, dtype=np.float32))
    if reference_image is not None:
        try:
            if tuple(image.GetSize()) == tuple(reference_image.GetSize()):
                image.CopyInformation(reference_image)
                if reference_image.HasMetaDataKey("xyzt_units"):
                    image.SetMetaData(
                        "xyzt_units",
                        reference_image.GetMetaData("xyzt_units"),
                    )
                return image
        except Exception:
            pass
    if voxel_spacing and len(voxel_spacing) >= 3:
        image.SetSpacing(tuple(float(value) for value in voxel_spacing[:3]))
    return image


def _save_mask(mask_array, output_path, voxel_spacing=None, reference_image=None):
    image = sitk.GetImageFromArray((mask_array > 0).astype(np.uint8))
    if reference_image is not None:
        try:
            if tuple(image.GetSize()) == tuple(reference_image.GetSize()):
                image.CopyInformation(reference_image)
            elif voxel_spacing and len(voxel_spacing) >= 3:
                image.SetSpacing(tuple(float(value) for value in voxel_spacing[:3]))
        except Exception:
            if voxel_spacing and len(voxel_spacing) >= 3:
                image.SetSpacing(tuple(float(value) for value in voxel_spacing[:3]))
    elif voxel_spacing and len(voxel_spacing) >= 3:
        image.SetSpacing(tuple(float(value) for value in voxel_spacing[:3]))
    _write_sitk_image_ascii_safe(image, output_path)
    return output_path


def _resize_label_map_to_shape(label_map, expected_shape):
    expected_shape = tuple(expected_shape)
    label_map = np.asarray(label_map)
    if tuple(label_map.shape) == expected_shape:
        return label_map.copy()
    factors = [target / max(current, 1) for target, current in zip(expected_shape, label_map.shape)]
    resized = zoom(label_map, factors, order=0)
    padded = np.zeros(expected_shape, dtype=label_map.dtype)
    common = tuple(slice(0, min(resized.shape[index], expected_shape[index])) for index in range(3))
    padded[common] = resized[common]
    return padded


def _resize_mask_to_shape(mask, expected_shape):
    return (_resize_label_map_to_shape(mask, expected_shape) > 0).astype(np.uint8)


def _same_image_geometry(image, reference_image):
    return (
        tuple(image.GetSize()) == tuple(reference_image.GetSize())
        and np.allclose(image.GetSpacing(), reference_image.GetSpacing())
        and np.allclose(image.GetOrigin(), reference_image.GetOrigin())
        and np.allclose(image.GetDirection(), reference_image.GetDirection())
    )


def _resample_label_image_to_reference(image, reference_image):
    if _same_image_geometry(image, reference_image):
        return image
    identity = sitk.Transform(reference_image.GetDimension(), sitk.sitkIdentity)
    return sitk.Resample(
        image,
        reference_image,
        identity,
        sitk.sitkNearestNeighbor,
        0,
        image.GetPixelID(),
    )


def _read_label_array(mask_path, reference_image=None, expected_shape=None):
    image = _read_sitk_image_ascii_safe(mask_path)
    if reference_image is not None:
        image = _resample_label_image_to_reference(image, reference_image)
    mask = sitk.GetArrayFromImage(image)
    if reference_image is None and expected_shape and tuple(mask.shape) != tuple(expected_shape):
        mask = _resize_label_map_to_shape(mask, tuple(expected_shape))
    return mask


def _read_mask(mask_path, reference_image=None, expected_shape=None):
    mask = _read_label_array(mask_path, reference_image=reference_image, expected_shape=expected_shape)
    return (mask > 0).astype(np.uint8)


def _mask_output_path(result_dir, source_id, structure):
    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    source_stem = anatomy_source_stem(source_id)
    mask_version = _mask_versions_for_structure(structure)[0]
    return result_dir / f"anatomy_{mask_version}_{source_stem}_{structure['key']}.nii.gz"


def _ct_skull_fallback_output_path(result_dir, source_id):
    source_stem = anatomy_source_stem(source_id)
    return Path(result_dir) / (
        f"anatomy_{CT_SKULL_FALLBACK_MASK_VERSION}_{source_stem}_skull.nii.gz"
    )


def _intracranial_source_mask_path(result_dir, source_id, key):
    source_stem = anatomy_source_stem(source_id)
    return Path(result_dir) / (
        f"anatomy_{INTRACRANIAL_VOLUME_VERSION}_{source_stem}_{key}.nii.gz"
    )


def _find_totalseg_root(project_root):
    project_root = Path(project_root)
    return project_root / TOTALSEG_RELATIVE_DIR


def _python_executable(project_root):
    configured = os.environ.get(EXTERNAL_PYTHON_ENV)
    if configured:
        return Path(configured)
    current_python = Path(sys.executable)
    if current_python.exists():
        return current_python
    return Path(project_root) / "venv" / "Scripts" / "python.exe"


def _module_available(module_name):
    try:
        return find_spec(module_name) is not None
    except Exception:
        return False


def _totalseg_runtime_status(project_root):
    totalseg_root = _find_totalseg_root(project_root)
    python_path = _python_executable(project_root)
    required_modules = {
        "torch": _module_available("torch"),
        "nibabel": _module_available("nibabel"),
        "nnunetv2": _module_available("nnunetv2"),
        "SimpleITK": _module_available("SimpleITK"),
        "scipy": _module_available("scipy"),
        "tqdm": _module_available("tqdm"),
        "dicom2nifti": _module_available("dicom2nifti"),
        "pyarrow": _module_available("pyarrow"),
        "blosc": _module_available("blosc"),
        "batchgenerators": _module_available("batchgenerators"),
        "batchgeneratorsv2": _module_available("batchgeneratorsv2"),
        "acvl_utils": _module_available("acvl_utils"),
        "sklearn": _module_available("sklearn"),
        "pandas": _module_available("pandas"),
        "matplotlib": _module_available("matplotlib"),
        "imagecodecs": _module_available("imagecodecs"),
        "yaml": _module_available("yaml"),
    }
    local_source_available = (totalseg_root / "totalsegmentator").exists()
    runtime_available = bool(local_source_available and python_path.exists() and all(required_modules.values()))
    return {
        "local_source_available": local_source_available,
        "runtime_available": runtime_available,
        "python": str(python_path),
        "totalseg_root": str(totalseg_root),
        "required_modules": required_modules,
        "missing_modules": [name for name, available in required_modules.items() if not available],
    }


def _default_totalseg_device():
    configured = os.environ.get(TOTALSEG_DEVICE_ENV)
    if configured:
        return configured
    try:
        import torch

        return "gpu" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _totalseg_timeout_seconds():
    try:
        return max(60, int(os.environ.get(TOTALSEG_TIMEOUT_ENV, "1800")))
    except Exception:
        return 1800


def _run_totalseg_worker(input_path, output_dir, project_root, tasks):
    runtime = _totalseg_runtime_status(project_root)
    if not runtime["local_source_available"]:
        raise RuntimeError("\u627e\u4e0d\u5230 TotalSegmentator-master\uff0c\u8acb\u91cd\u65b0\u53d6\u5f97\u5b8c\u6574\u5c08\u6848\u5f8c\u57f7\u884c setup.ps1\u3002")
    if not Path(runtime["python"]).exists():
        raise RuntimeError(f"\u627e\u4e0d\u5230\u53ef\u57f7\u884c\u7684 Python\uff1a{runtime['python']}")
    if not runtime["runtime_available"]:
        missing = ", ".join(runtime["missing_modules"]) or "unknown"
        raise RuntimeError(
            "TotalSegmentator \u4f9d\u8cf4\u5c1a\u672a\u5b89\u88dd\u5b8c\u6574\uff0c\u7f3a\u5c11\uff1a"
            f"{missing}\u3002\u8acb\u5148\u5728\u5c08\u984c\u74b0\u5883\u5b89\u88dd TotalSegmentator \u76f8\u95dc\u5957\u4ef6\u3002"
        )

    config_path = Path(output_dir) / "totalseg_worker_config.json"
    manifest_path = Path(output_dir) / "totalseg_manifest.json"
    config = {
        "input_path": str(input_path),
        "output_dir": str(output_dir),
        "totalseg_root": runtime["totalseg_root"],
        "device": _default_totalseg_device(),
        "tasks": list(tasks),
        "manifest_path": str(manifest_path),
    }
    config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    worker_path = Path(__file__).with_name("totalseg_worker.py")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(runtime["totalseg_root"]) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [runtime["python"], str(worker_path), str(config_path)],
        cwd=str(Path(project_root)),
        env=env,
        capture_output=True,
        text=True,
        timeout=_totalseg_timeout_seconds(),
    )
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(message or "TotalSegmentator \u57f7\u884c\u5931\u6557\u3002")
    if not manifest_path.exists():
        raise RuntimeError("TotalSegmentator \u5df2\u7d50\u675f\uff0c\u4f46\u6c92\u6709\u7522\u751f\u8f38\u51fa\u7d00\u9304\u3002")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("errors"):
        details = "\n".join(value for value in (result.stdout, result.stderr) if value)
        if details:
            print("TotalSegmentator task diagnostics:\n" + re.sub(r'aca_[A-Za-z0-9_-]+', '[REDACTED]', details))
    return manifest


def _keep_largest_components(mask, max_components=4, min_voxels=8):
    mask = np.asarray(mask > 0, dtype=bool)
    if not np.any(mask):
        return np.zeros_like(mask, dtype=np.uint8)
    labeled, count = ndi_label(mask)
    if count <= 0:
        return np.zeros_like(mask, dtype=np.uint8)
    sizes = np.bincount(labeled.ravel())
    if sizes.size <= 1:
        return np.zeros_like(mask, dtype=np.uint8)
    sizes[0] = 0
    keep = []
    for index in np.argsort(sizes)[::-1]:
        if index == 0 or sizes[index] < min_voxels:
            continue
        keep.append(index)
        if len(keep) >= max_components:
            break
    if not keep:
        return np.zeros_like(mask, dtype=np.uint8)
    return np.isin(labeled, keep).astype(np.uint8)


def _clean_totalseg_mask(mask, key):
    mask = np.asarray(mask > 0, dtype=bool)
    if not np.any(mask):
        return mask.astype(np.uint8)
    if key == "skull":
        mask = binary_closing(mask, structure=np.ones((1, 2, 2)), iterations=1)
        return _keep_largest_components(mask, max_components=8, min_voxels=128)
    mask = binary_closing(mask, structure=np.ones((1, 2, 2)), iterations=1)
    mask = binary_fill_holes(mask)
    return _keep_largest_components(mask, max_components=8, min_voxels=6)


def _bbox_from_mask(mask):
    coords = np.where(mask)
    if len(coords[0]) == 0:
        return None
    return tuple((int(axis.min()), int(axis.max())) for axis in coords)


def _head_mask_from_ct(original_array):
    volume = np.asarray(original_array, dtype=np.float32)
    finite = np.isfinite(volume)
    if volume.ndim != 3 or not np.any(finite):
        return volume, finite, np.zeros_like(volume, dtype=bool), None

    head = finite & (volume > -300)
    head = _keep_largest_components(head, max_components=1, min_voxels=256).astype(bool)
    if np.any(head):
        head = binary_closing(head, structure=np.ones((2, 4, 4)), iterations=1)
        head = binary_fill_holes(head)
    else:
        head = np.ones(volume.shape, dtype=bool)
    return volume, finite, head, _bbox_from_mask(head)


def _build_ct_skull_fallback(original_array):
    """Recover a display/measurement skull mask when TotalSegmentator omits it."""
    volume, finite, head, _ = _head_mask_from_ct(original_array)
    if volume.ndim != 3 or not np.any(finite) or not np.any(head):
        return np.zeros_like(volume, dtype=np.uint8)

    finite_values = volume[finite]
    data_min = float(np.min(finite_values))
    data_max = float(np.max(finite_values))
    is_uint8_like = data_min >= 0.0 and data_max <= 255.0
    bone_threshold = 170.0 if is_uint8_like else 220.0
    if float(np.percentile(finite_values, 99.0)) < bone_threshold:
        return np.zeros_like(volume, dtype=np.uint8)

    skull = finite & head & (volume >= bone_threshold)
    skull = binary_closing(skull, structure=np.ones((1, 3, 3)), iterations=1)
    skull = binary_dilation(skull, structure=np.ones((1, 2, 2)), iterations=1)
    min_voxels = max(32, int(volume.size * 0.00001))
    return _keep_largest_components(
        skull,
        max_components=8,
        min_voxels=min_voxels,
    ).astype(np.uint8)


def _mask_array_for_key(masks_by_key, key, expected_shape):
    item = masks_by_key.get(key)
    mask = item.get("mask_array") if item else None
    if mask is None or tuple(mask.shape) != tuple(expected_shape):
        return np.zeros(tuple(expected_shape), dtype=bool)
    return np.asarray(mask) > 0


def _mirror_mask_across_x(mask, x_center, target_shape):
    mirrored = np.zeros(tuple(target_shape), dtype=bool)
    coords = np.where(mask)
    if len(coords[0]) == 0:
        return mirrored

    mirrored_x = np.rint((2.0 * float(x_center)) - coords[2]).astype(int)
    valid = (mirrored_x >= 0) & (mirrored_x < target_shape[2])
    if np.any(valid):
        mirrored[coords[0][valid], coords[1][valid], mirrored_x[valid]] = True
    return mirrored


def _patient_ventricle_prior(original_array, side=None, side_center_x=None):
    """Build a lightweight patient-space ventricle prior from the CT head bounds.

    This is not atlas registration. It is a conservative central-position prior
    used only to stabilize broken ventricle masks and make IVH evidence visible.
    """
    volume, finite, head, bbox = _head_mask_from_ct(original_array)
    if volume.ndim != 3 or bbox is None:
        return np.zeros_like(volume, dtype=np.uint8)

    (z_min, z_max), (y_min, y_max), (x_min, x_max) = bbox
    z_half = max((z_max - z_min) / 2.0, 1.0)
    y_half = max((y_max - y_min) / 2.0, 1.0)
    x_half = max((x_max - x_min) / 2.0, 1.0)
    z_center = (z_min + z_max) / 2.0
    y_center = (y_min + y_max) / 2.0
    x_center = (x_min + x_max) / 2.0

    z_grid, y_grid, x_grid = np.ogrid[:volume.shape[0], :volume.shape[1], :volume.shape[2]]
    lateral_bodies = (
        ((x_grid - x_center) / max(x_half * 0.28, 1.0)) ** 2
        + ((y_grid - y_center) / max(y_half * 0.34, 1.0)) ** 2
        + ((z_grid - z_center) / max(z_half * 0.42, 1.0)) ** 2
    ) <= 1.0
    midline_column = (
        ((x_grid - x_center) / max(x_half * 0.09, 1.0)) ** 2
        + ((y_grid - y_center) / max(y_half * 0.42, 1.0)) ** 2
        + ((z_grid - z_center) / max(z_half * 0.52, 1.0)) ** 2
    ) <= 1.0
    prior = (lateral_bodies | midline_column) & head
    if side in {"left", "right"}:
        margin = max(x_half * 0.06, 2.0)
        if side_center_x is not None:
            keep_left_half = float(side_center_x) <= x_center
        else:
            keep_left_half = side == "left"
        if keep_left_half:
            prior &= x_grid <= (x_center + margin)
        else:
            prior &= x_grid >= (x_center - margin)

    # Avoid including obvious skull and air while keeping hemorrhage-filled CSF
    # spaces available for IVH review.
    intensity_gate = finite & (volume < 180)
    prior &= intensity_gate
    prior = binary_closing(prior, structure=np.ones((3, 5, 5)), iterations=1)
    prior = binary_fill_holes(prior)
    return _keep_largest_components(prior, max_components=4, min_voxels=24)


def _voxel_spacing_xyz(voxel_spacing):
    values = tuple(float(value) for value in (voxel_spacing or (1.0, 1.0, 1.0)))
    if len(values) < 3:
        values = values + (1.0,) * (3 - len(values))
    return tuple(max(value, 1e-3) for value in values[:3])


def _build_csf_restored_ct(
    original_array,
    hemorrhage_mask,
    voxel_spacing,
    *,
    csf_mean_hu=BLOOD_RESTORATION_PARAMETERS["csf_mean_hu"],
    csf_std_hu=BLOOD_RESTORATION_PARAMETERS["csf_std_hu"],
    texture_smoothing_mm=BLOOD_RESTORATION_PARAMETERS["texture_smoothing_mm"],
    random_seed=BLOOD_RESTORATION_PARAMETERS["random_seed"],
):
    source = np.asarray(original_array, dtype=np.float32)
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if source.shape != hemorrhage.shape:
        raise ValueError("hemorrhage mask shape does not match source CT")
    numeric_parameters = (csf_mean_hu, csf_std_hu, texture_smoothing_mm)
    if not all(np.isfinite(float(value)) for value in numeric_parameters):
        raise ValueError("blood-restoration parameters must be finite")
    if float(csf_std_hu) < 0 or float(texture_smoothing_mm) < 0:
        raise ValueError("blood-restoration widths must be non-negative")
    if not np.any(hemorrhage):
        return source.copy()

    rng = np.random.default_rng(int(random_seed))
    csf_fill = rng.normal(
        loc=float(csf_mean_hu),
        scale=float(csf_std_hu),
        size=source.shape,
    ).astype(np.float32)
    if float(texture_smoothing_mm) > 0:
        spacing_x, spacing_y, spacing_z = _voxel_spacing_xyz(voxel_spacing)
        sigma_zyx = tuple(
            float(texture_smoothing_mm) / max(spacing, 1e-6)
            for spacing in (spacing_z, spacing_y, spacing_x)
        )
        csf_fill = gaussian_filter(csf_fill, sigma=sigma_zyx).astype(np.float32)

    restored = source.copy()
    restored[hemorrhage] = csf_fill[hemorrhage]
    return restored.astype(np.float32, copy=False)


def _ventricle_volume_fields(ventricle_mask, hemorrhage_mask, voxel_volume_mm3):
    ventricle = np.asarray(ventricle_mask) > 0
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    intraventricular_hemorrhage = ventricle & hemorrhage
    csf = ventricle & ~hemorrhage
    ventricle_count = int(np.count_nonzero(ventricle))
    hemorrhage_count = int(np.count_nonzero(intraventricular_hemorrhage))
    csf_count = int(np.count_nonzero(csf))

    def volumes(prefix, count):
        volume_mm3 = max(0.0, float(count) * float(voxel_volume_mm3))
        return {
            f"{prefix}_voxel_count": count,
            f"{prefix}_volume_mm3": volume_mm3,
            f"{prefix}_volume_ml": volume_mm3 / 1000.0,
        }

    return {
        **volumes("ventricle", ventricle_count),
        **volumes("intraventricular_hemorrhage", hemorrhage_count),
        **volumes("csf", csf_count),
    }


def _surface_area_method_fields():
    return {
        "method": VENTRICLE_SURFACE_AREA_METHOD,
        "level": 0.5,
        "step_size": 1,
        "marching_cubes_method": "lewiner",
        "allow_degenerate": False,
        "coordinate_space": "image_physical_mm",
        "spatial_unit": "mm",
        "scikit_image_version": skimage.__version__,
    }


def _surface_area_unavailable(reason, **extra):
    return {
        "available": False,
        "status": "unavailable",
        "reason": reason,
        "surface_area_mm2": None,
        "vertex_count": 0,
        "face_count": 0,
        **_surface_area_method_fields(),
        **extra,
    }


def _spatial_unit_scale_to_mm(reference_image):
    if reference_image is None or not reference_image.HasMetaDataKey("xyzt_units"):
        return None, None
    raw_value = str(reference_image.GetMetaData("xyzt_units")).strip().lower()
    named_units = {
        "meter": ("meter", 1000.0),
        "metre": ("meter", 1000.0),
        "m": ("meter", 1000.0),
        "mm": ("mm", 1.0),
        "millimeter": ("mm", 1.0),
        "millimetre": ("mm", 1.0),
        "micron": ("micron", 0.001),
        "um": ("micron", 0.001),
        "µm": ("micron", 0.001),
    }
    if raw_value in named_units:
        return named_units[raw_value]
    try:
        spatial_code = int(float(raw_value)) & 0x07
    except (TypeError, ValueError):
        return None, None
    return {
        1: ("meter", 1000.0),
        2: ("mm", 1.0),
        3: ("micron", 0.001),
    }.get(spatial_code, (None, None))


def _physical_geometry_mm(reference_image, expected_shape):
    if reference_image is None or reference_image.GetDimension() != 3:
        return None
    if tuple(reversed(reference_image.GetSize())) != tuple(expected_shape):
        return None
    source_unit, scale_to_mm = _spatial_unit_scale_to_mm(reference_image)
    if source_unit is None or scale_to_mm is None:
        return None
    spacing = np.asarray(reference_image.GetSpacing(), dtype=np.float64)
    origin = np.asarray(reference_image.GetOrigin(), dtype=np.float64)
    direction = np.asarray(reference_image.GetDirection(), dtype=np.float64)
    if spacing.shape != (3,) or origin.shape != (3,) or direction.size != 9:
        return None
    direction = direction.reshape(3, 3)
    if (
        not np.all(np.isfinite(spacing))
        or not np.all(np.isfinite(origin))
        or not np.all(np.isfinite(direction))
        or np.any(spacing <= 0)
    ):
        return None
    linear = direction @ np.diag(spacing)
    determinant = float(np.linalg.det(linear))
    if not np.isfinite(determinant) or abs(determinant) <= 1e-12:
        return None
    affine_mm = np.eye(4, dtype=np.float64)
    affine_mm[:3, :3] = linear * float(scale_to_mm)
    affine_mm[:3, 3] = origin * float(scale_to_mm)
    return {
        "affine_mm": affine_mm,
        "source_spatial_unit": source_unit,
        "source_to_mm_scale": float(scale_to_mm),
        "voxel_spacing": [float(value) for value in spacing],
        "origin": [float(value) for value in origin],
        "direction": [float(value) for value in direction.reshape(-1)],
    }


def _intracranial_ratio_unavailable(reason):
    return {
        "available": False,
        "status": "unavailable",
        "reason": reason,
        "aggregation": "blood_restored_label_union",
        "ventricle_voxel_count": None,
        "ventricle_volume_mm3": None,
        "ventricle_volume_ml": None,
        "ratio": None,
        "percentage": None,
    }


def _intracranial_source_metadata(reference_image, geometry=None):
    source_unit, scale_to_mm = _spatial_unit_scale_to_mm(reference_image)
    source = {
        "totalsegmentator_task": "total",
        "labels": {
            "brain": list(TOTAL_LABELS["brain"]),
            "skull": list(TOTAL_LABELS["skull"]),
        },
        "source_spatial_unit": source_unit,
        "source_to_mm_scale": scale_to_mm,
        "size_xyz": None,
        "spacing": None,
        "origin": None,
        "direction": None,
    }
    if reference_image is not None and reference_image.GetDimension() == 3:
        source.update(
            {
                "size_xyz": [int(value) for value in reference_image.GetSize()],
                "spacing": [float(value) for value in reference_image.GetSpacing()],
                "origin": [float(value) for value in reference_image.GetOrigin()],
                "direction": [float(value) for value in reference_image.GetDirection()],
            }
        )
    if geometry is not None:
        source.update(
            {
                "source_spatial_unit": geometry["source_spatial_unit"],
                "source_to_mm_scale": geometry["source_to_mm_scale"],
                "spacing": geometry["voxel_spacing"],
                "origin": geometry["origin"],
                "direction": geometry["direction"],
            }
        )
    return source


def _intracranial_volume_unavailable(reason, warnings=None, source=None):
    return {
        "available": False,
        "status": "unavailable",
        "reason": reason,
        "method": INTRACRANIAL_VOLUME_METHOD,
        "version": INTRACRANIAL_VOLUME_VERSION,
        "evidence_level": "research_estimate",
        "expansion_mm": INTRACRANIAL_EXPANSION_MM,
        "voxel_count": None,
        "volume_mm3": None,
        "volume_ml": None,
        "source": source or _intracranial_source_metadata(None),
        "warnings": list(warnings or []),
        "reconstructed_ventricle_ratio": _intracranial_ratio_unavailable(
            "intracranial_volume_unavailable"
        ),
    }


def _evans_index_unavailable(reason, *, warnings=None):
    return {
        "available": False,
        "status": "unavailable",
        "reason": reason,
        "method": EVANS_INDEX_METHOD,
        "version": EVANS_INDEX_VERSION,
        "evidence_level": "research_estimate",
        "anterior_horn_width": None,
        "intracranial_width": None,
        "ratio": None,
        "diagnostic_classification": None,
        "warnings": list(warnings or []),
    }


def _evans_mask_points(mask, affine_mm):
    coordinates_zyx = np.column_stack(np.where(np.asarray(mask) > 0))
    if not len(coordinates_zyx):
        return (
            np.empty((0, 3), dtype=np.float64),
            np.empty((0, 3), dtype=np.float64),
        )
    indices_xyz = coordinates_zyx[:, ::-1].astype(np.float64)
    homogeneous = np.column_stack((indices_xyz, np.ones(len(indices_xyz))))
    points_mm = (homogeneous @ np.asarray(affine_mm, dtype=np.float64).T)[:, :3]
    return indices_xyz, points_mm


def _evans_same_slice_width(
    left_indices,
    left_points,
    right_indices,
    right_points,
    normal,
    anchor,
    *,
    source,
    selection=None,
):
    left_signed = (left_points - anchor) @ normal
    right_signed = (right_points - anchor) @ normal
    left_valid = left_signed > 1e-6
    right_valid = right_signed < -1e-6
    left_indices = left_indices[left_valid]
    left_points = left_points[left_valid]
    left_signed = left_signed[left_valid]
    right_indices = right_indices[right_valid]
    right_points = right_points[right_valid]
    right_signed = right_signed[right_valid]
    if not len(left_indices) or not len(right_indices):
        return None

    common_slices = sorted(
        set(left_indices[:, 2].astype(int)).intersection(
            right_indices[:, 2].astype(int)
        )
    )
    candidates = []
    for slice_index in common_slices:
        left_slice = np.flatnonzero(left_indices[:, 2].astype(int) == slice_index)
        right_slice = np.flatnonzero(right_indices[:, 2].astype(int) == slice_index)
        if not len(left_slice) or not len(right_slice):
            continue
        left_choice = int(left_slice[np.argmax(left_signed[left_slice])])
        right_choice = int(right_slice[np.argmax(-right_signed[right_slice])])
        left_distance = float(left_signed[left_choice])
        right_distance = float(-right_signed[right_choice])
        candidates.append(
            {
                "source_slice_index": int(slice_index),
                "left_distance_mm": left_distance,
                "right_distance_mm": right_distance,
                "width_mm": left_distance + right_distance,
                "left_index": left_indices[left_choice],
                "right_index": right_indices[right_choice],
                "left_point": left_points[left_choice],
                "right_point": right_points[right_choice],
            }
        )
    if not candidates:
        return None

    maximum = max(candidates, key=lambda item: item["width_mm"])
    left_projection = maximum["left_point"] - maximum["left_distance_mm"] * normal
    right_projection = maximum["right_point"] + maximum["right_distance_mm"] * normal
    payload = {
        "available": True,
        "status": "available",
        "reason": None,
        "source": source,
        "same_axial_slice": True,
        "source_slice_index": maximum["source_slice_index"],
        "left_distance_mm": maximum["left_distance_mm"],
        "right_distance_mm": maximum["right_distance_mm"],
        "width_mm": maximum["width_mm"],
        "left_endpoint_index_xyz": maximum["left_index"].tolist(),
        "right_endpoint_index_xyz": maximum["right_index"].tolist(),
        "left_endpoint_physical_xyz": maximum["left_point"].tolist(),
        "right_endpoint_physical_xyz": maximum["right_point"].tolist(),
        "left_projection_physical_xyz": left_projection.tolist(),
        "right_projection_physical_xyz": right_projection.tolist(),
        "valid_bilateral_slice_count": len(candidates),
    }
    if selection:
        payload.update(selection)
    return payload


def calculate_evans_index_estimate(
    left_lateral_ventricle_mask,
    right_lateral_ventricle_mask,
    intracranial_mask,
    theoretical_midline_plane,
    *,
    reference_image,
):
    """Estimate an auditable same-slice 3D Evans index in patient space."""
    if left_lateral_ventricle_mask is None:
        return {
            "estimate": _evans_index_unavailable(
                "missing_reconstructed_left_lateral_ventricle"
            ),
            "anterior_horn_measurement_mask": np.zeros((), dtype=np.uint8),
            "intracranial_width_measurement_mask": np.zeros((), dtype=np.uint8),
        }
    if right_lateral_ventricle_mask is None:
        return {
            "estimate": _evans_index_unavailable(
                "missing_reconstructed_right_lateral_ventricle"
            ),
            "anterior_horn_measurement_mask": np.zeros((), dtype=np.uint8),
            "intracranial_width_measurement_mask": np.zeros((), dtype=np.uint8),
        }
    if intracranial_mask is None:
        return {
            "estimate": _evans_index_unavailable("missing_intracranial_mask"),
            "anterior_horn_measurement_mask": np.zeros((), dtype=np.uint8),
            "intracranial_width_measurement_mask": np.zeros((), dtype=np.uint8),
        }
    arrays = [
        np.asarray(left_lateral_ventricle_mask) > 0,
        np.asarray(right_lateral_ventricle_mask) > 0,
        np.asarray(intracranial_mask) > 0,
    ]
    shape = arrays[0].shape
    empty_mask = (
        np.zeros(shape, dtype=np.uint8)
        if arrays[0].ndim == 3
        else np.zeros((), dtype=np.uint8)
    )

    def unavailable(reason, warnings=None):
        return {
            "estimate": _evans_index_unavailable(reason, warnings=warnings),
            "anterior_horn_measurement_mask": empty_mask.copy(),
            "intracranial_width_measurement_mask": empty_mask.copy(),
        }

    if any(array.ndim != 3 for array in arrays):
        return unavailable("invalid_mask_shape")
    if any(array.shape != shape for array in arrays[1:]):
        return unavailable("input_geometry_mismatch")
    if not np.any(arrays[0]):
        return unavailable("missing_reconstructed_left_lateral_ventricle")
    if not np.any(arrays[1]):
        return unavailable("missing_reconstructed_right_lateral_ventricle")
    if not np.any(arrays[2]):
        return unavailable("missing_intracranial_mask")

    geometry = _physical_geometry_mm(reference_image, shape)
    if geometry is None:
        return unavailable("invalid_or_unknown_spatial_geometry")
    try:
        normal = np.asarray(
            theoretical_midline_plane["normal_physical_xyz"], dtype=np.float64
        )
        anchor = np.asarray(
            theoretical_midline_plane["anchor_physical_xyz"], dtype=np.float64
        ) * float(geometry["source_to_mm_scale"])
    except (KeyError, TypeError, ValueError):
        return unavailable("invalid_theoretical_midline_plane")
    if (
        normal.shape != (3,)
        or anchor.shape != (3,)
        or not np.all(np.isfinite(normal))
        or not np.all(np.isfinite(anchor))
    ):
        return unavailable("invalid_theoretical_midline_plane")
    normal_norm = float(np.linalg.norm(normal))
    if normal_norm <= 1e-9:
        return unavailable("invalid_theoretical_midline_plane")
    normal /= normal_norm
    if normal[0] < 0:
        normal = -normal
    if normal[0] <= 0.5:
        return unavailable("invalid_theoretical_midline_orientation")

    affine_mm = np.asarray(geometry["affine_mm"], dtype=np.float64)
    inverse_affine_mm = np.linalg.inv(affine_mm)
    left_indices, left_points = _evans_mask_points(arrays[0], affine_mm)
    right_indices, right_points = _evans_mask_points(arrays[1], affine_mm)
    ventricle_points = np.vstack((left_points, right_points))
    anterior_min = float(np.min(ventricle_points[:, 1]))
    posterior_max = float(np.max(ventricle_points[:, 1]))
    inferior_min = float(np.min(ventricle_points[:, 2]))
    superior_max = float(np.max(ventricle_points[:, 2]))
    anterior_max = anterior_min + EVANS_ANTERIOR_FRACTION * (
        posterior_max - anterior_min
    )
    inferior_min_retained = inferior_min + EVANS_INFERIOR_EXCLUSION_FRACTION * (
        superior_max - inferior_min
    )

    def filtered(indices, points):
        keep = (
            (points[:, 1] <= anterior_max + 1e-9)
            & (points[:, 2] >= inferior_min_retained - 1e-9)
        )
        return indices[keep], points[keep]

    anterior_left_indices, anterior_left_points = filtered(left_indices, left_points)
    anterior_right_indices, anterior_right_points = filtered(right_indices, right_points)
    numerator = _evans_same_slice_width(
        anterior_left_indices,
        anterior_left_points,
        anterior_right_indices,
        anterior_right_points,
        normal,
        anchor,
        source="blood_restored_lateral_ventricles",
        selection={
            "anterior_fraction": EVANS_ANTERIOR_FRACTION,
            "inferior_exclusion_fraction": EVANS_INFERIOR_EXCLUSION_FRACTION,
            "anterior_range_physical_y_mm": [anterior_min, anterior_max],
            "retained_superior_range_physical_z_mm": [
                inferior_min_retained,
                superior_max,
            ],
        },
    )
    if numerator is None:
        return unavailable("no_bilateral_anterior_horn_slice")

    intracranial_indices, intracranial_points = _evans_mask_points(arrays[2], affine_mm)
    signed = (intracranial_points - anchor) @ normal
    left_mask = signed > 1e-6
    right_mask = signed < -1e-6
    denominator = _evans_same_slice_width(
        intracranial_indices[left_mask],
        intracranial_points[left_mask],
        intracranial_indices[right_mask],
        intracranial_points[right_mask],
        normal,
        anchor,
        source="intracranial_volume_v1_mask",
        selection={
            "range_description": "complete_intracranial_space",
            "intracranial_voxel_count": int(np.count_nonzero(arrays[2])),
        },
    )
    if denominator is None or denominator["width_mm"] <= 0:
        return unavailable("no_bilateral_intracranial_width_slice")

    ratio = float(numerator["width_mm"] / denominator["width_mm"])
    if not np.isfinite(ratio) or ratio <= 0 or ratio > 1:
        return unavailable("invalid_evans_ratio")

    def measurement_mask(measurement):
        mask = np.zeros(shape, dtype=bool)
        for side in ("left", "right"):
            point = np.asarray(measurement[f"{side}_endpoint_physical_xyz"])
            projection = np.asarray(measurement[f"{side}_projection_physical_xyz"])
            point_index = (inverse_affine_mm @ np.append(point, 1.0))[:3]
            projection_index = (inverse_affine_mm @ np.append(projection, 1.0))[:3]
            mask |= _line_mask_between_points(shape, projection_index, point_index)
        return mask.astype(np.uint8)

    warnings = []
    slice_thickness_mm = float(np.linalg.norm(affine_mm[:3, 2]))
    if slice_thickness_mm >= 3.0:
        warnings.append(
            f"切片厚度為 {slice_thickness_mm:.3f} mm；Evans index 僅作厚切敏感度與實際合理性參考。"
        )
    estimate = {
        "available": True,
        "status": "available",
        "reason": None,
        "method": EVANS_INDEX_METHOD,
        "version": EVANS_INDEX_VERSION,
        "evidence_level": "research_estimate",
        "anterior_horn_width": numerator,
        "intracranial_width": denominator,
        "ratio": ratio,
        "diagnostic_classification": None,
        "plane": {
            "version": theoretical_midline_plane.get("version", FALX_PLANE_VERSION),
            "normal_physical_xyz": normal.tolist(),
            "anchor_physical_xyz": anchor.tolist(),
        },
        "source": {
            "size_xyz": [int(value) for value in reference_image.GetSize()],
            "spacing": [float(value) for value in reference_image.GetSpacing()],
            "origin": [float(value) for value in reference_image.GetOrigin()],
            "direction": [float(value) for value in reference_image.GetDirection()],
            "source_spatial_unit": geometry["source_spatial_unit"],
            "source_to_mm_scale": geometry["source_to_mm_scale"],
        },
        "warnings": warnings,
    }
    return {
        "estimate": estimate,
        "anterior_horn_measurement_mask": measurement_mask(numerator),
        "intracranial_width_measurement_mask": measurement_mask(denominator),
    }


def _derive_intracranial_mask(
    brain_mask,
    skull_mask,
    reference_image,
    *,
    geometry_mismatch=False,
):
    source = _intracranial_source_metadata(reference_image)
    if geometry_mismatch:
        return {
            "available": False,
            "reason": "input_geometry_mismatch",
            "source": source,
        }
    if brain_mask is None or not np.any(np.asarray(brain_mask) > 0):
        return {"available": False, "reason": "missing_brain_mask", "source": source}
    if skull_mask is None or not np.any(np.asarray(skull_mask) > 0):
        return {"available": False, "reason": "missing_skull_mask", "source": source}

    brain = np.asarray(brain_mask) > 0
    skull = np.asarray(skull_mask) > 0
    if brain.ndim != 3 or skull.shape != brain.shape:
        return {
            "available": False,
            "reason": "input_geometry_mismatch",
            "source": source,
        }
    geometry = _physical_geometry_mm(reference_image, brain.shape)
    if geometry is None:
        return {
            "available": False,
            "reason": "invalid_or_unknown_spatial_geometry",
            "source": source,
        }
    source = _intracranial_source_metadata(reference_image, geometry)
    affine_mm = np.asarray(geometry["affine_mm"], dtype=np.float64)
    spacing_mm_xyz = np.linalg.norm(affine_mm[:3, :3], axis=0)
    if np.any(~np.isfinite(spacing_mm_xyz)) or np.any(spacing_mm_xyz <= 0):
        return {
            "available": False,
            "reason": "invalid_or_unknown_spatial_geometry",
            "source": source,
        }

    expanded = distance_transform_edt(
        ~brain,
        sampling=tuple(float(value) for value in spacing_mm_xyz[::-1]),
    ) <= INTRACRANIAL_EXPANSION_MM
    intracranial = _keep_largest_components(
        expanded & ~skull,
        max_components=1,
        min_voxels=1,
    ).astype(bool)
    if not np.any(intracranial):
        return {"available": False, "reason": "empty_intracranial_mask", "source": source}
    warnings = []
    if _mask_touches_volume_boundary(intracranial):
        warnings.append("intracranial_mask_touches_ct_boundary")
    return {
        "available": True,
        "reason": None,
        "mask": intracranial,
        "geometry": geometry,
        "source": source,
        "warnings": warnings,
    }


def _calculate_intracranial_volume_estimate(
    brain_mask,
    skull_mask,
    reconstructed_ventricle_union_mask,
    reference_image,
    third_fourth_estimate,
    lateral_estimate,
    *,
    geometry_mismatch=False,
    derived_intracranial=None,
):
    derived = derived_intracranial or _derive_intracranial_mask(
        brain_mask,
        skull_mask,
        reference_image,
        geometry_mismatch=geometry_mismatch,
    )
    if not derived.get("available"):
        return _intracranial_volume_unavailable(
            derived.get("reason") or "empty_intracranial_mask",
            source=derived.get("source"),
        )
    brain = np.asarray(brain_mask) > 0
    intracranial = np.asarray(derived["mask"]) > 0
    geometry = derived["geometry"]
    source = derived["source"]
    affine_mm = np.asarray(geometry["affine_mm"], dtype=np.float64)
    voxel_count = int(np.count_nonzero(intracranial))
    voxel_volume_mm3 = abs(float(np.linalg.det(affine_mm[:3, :3])))
    volume_mm3 = float(voxel_count * voxel_volume_mm3)
    if not np.isfinite(volume_mm3) or volume_mm3 <= 0:
        return _intracranial_volume_unavailable(
            "invalid_or_unknown_spatial_geometry",
            source=source,
        )

    ratio = _intracranial_ratio_unavailable(
        "missing_reconstructed_ventricle"
    )
    ventricle_union = (
        None
        if reconstructed_ventricle_union_mask is None
        else np.asarray(reconstructed_ventricle_union_mask) > 0
    )
    lateral_structures_available = all(
        int((lateral_estimate.get(key) or {}).get("ventricle_voxel_count") or 0) > 0
        for key in ("left_lateral_ventricle", "right_lateral_ventricle")
    )
    third_fourth_structures_available = all(
        int((third_fourth_estimate.get(key) or {}).get("ventricle_voxel_count") or 0) > 0
        for key in ("third_ventricle", "fourth_ventricle")
    )
    if not lateral_estimate.get("available") or not lateral_structures_available:
        ratio["reason"] = lateral_estimate.get("reason") or (
            "missing_reconstructed_lateral_ventricle"
        )
    elif (
        not third_fourth_estimate.get("available")
        or not third_fourth_structures_available
    ):
        ratio["reason"] = third_fourth_estimate.get("reason") or (
            "missing_reconstructed_third_fourth_ventricle"
        )
    elif ventricle_union is None or ventricle_union.shape != brain.shape:
        ratio["reason"] = "reconstructed_ventricle_geometry_mismatch"
    elif np.any(ventricle_union & ~intracranial):
        ratio["reason"] = "reconstructed_ventricle_outside_intracranial_mask"
    else:
        ventricle_voxel_count = int(np.count_nonzero(ventricle_union))
        if ventricle_voxel_count > 0:
            ventricle_volume_mm3 = float(ventricle_voxel_count * voxel_volume_mm3)
            raw_ratio = ventricle_volume_mm3 / volume_mm3
            if (
                np.isfinite(ventricle_volume_mm3)
                and ventricle_volume_mm3 > 0
                and np.isfinite(raw_ratio)
                and raw_ratio > 0
                and raw_ratio <= 1
            ):
                ratio = {
                    "available": True,
                    "status": "available",
                    "reason": None,
                    "aggregation": "blood_restored_label_union",
                    "ventricle_voxel_count": ventricle_voxel_count,
                    "ventricle_volume_mm3": ventricle_volume_mm3,
                    "ventricle_volume_ml": ventricle_volume_mm3 / 1000.0,
                    "ratio": float(raw_ratio),
                    "percentage": float(raw_ratio * 100.0),
                }

    return {
        "available": True,
        "status": "available",
        "reason": None,
        "method": INTRACRANIAL_VOLUME_METHOD,
        "version": INTRACRANIAL_VOLUME_VERSION,
        "evidence_level": "research_estimate",
        "expansion_mm": INTRACRANIAL_EXPANSION_MM,
        "voxel_count": voxel_count,
        "volume_mm3": volume_mm3,
        "volume_ml": volume_mm3 / 1000.0,
        "source": source,
        "warnings": list(derived.get("warnings") or []),
        "reconstructed_ventricle_ratio": ratio,
    }


def _mask_touches_volume_boundary(mask):
    return bool(
        np.any(mask[0, :, :])
        or np.any(mask[-1, :, :])
        or np.any(mask[:, 0, :])
        or np.any(mask[:, -1, :])
        or np.any(mask[:, :, 0])
        or np.any(mask[:, :, -1])
    )


def _measure_binary_mask_surface_area(mask, reference_image):
    binary_mask = np.asarray(mask) > 0
    mask_signature = _array_signature(binary_mask.astype(np.uint8, copy=False))
    common = {"mask_sha256": mask_signature}
    if binary_mask.ndim != 3 or any(size < 2 for size in binary_mask.shape):
        return _surface_area_unavailable("invalid_mask_shape", **common)
    if not np.any(binary_mask):
        return _surface_area_unavailable("empty_mask", **common)
    if np.all(binary_mask):
        return _surface_area_unavailable("missing_exterior_background", **common)
    if _mask_touches_volume_boundary(binary_mask):
        return _surface_area_unavailable("mask_touches_volume_boundary", **common)
    geometry = _physical_geometry_mm(reference_image, binary_mask.shape)
    if geometry is None:
        return _surface_area_unavailable(
            "invalid_or_unknown_spatial_geometry",
            **common,
        )

    padded = np.pad(binary_mask.astype(np.uint8, copy=False), 1, mode="constant")
    try:
        vertices_zyx, faces, _, _ = marching_cubes(
            padded,
            level=0.5,
            spacing=(1.0, 1.0, 1.0),
            step_size=1,
            allow_degenerate=False,
            method="lewiner",
        )
    except (RuntimeError, TypeError, ValueError):
        return _surface_area_unavailable("mesh_generation_failed", **common)
    if (
        vertices_zyx.ndim != 2
        or vertices_zyx.shape[1:] != (3,)
        or faces.ndim != 2
        or faces.shape[1:] != (3,)
        or len(vertices_zyx) == 0
        or len(faces) == 0
        or not np.all(np.isfinite(vertices_zyx))
    ):
        return _surface_area_unavailable("mesh_generation_failed", **common)

    vertices_xyz = (vertices_zyx - 1.0)[:, ::-1]
    affine_mm = geometry["affine_mm"]
    vertices_mm = vertices_xyz @ affine_mm[:3, :3].T + affine_mm[:3, 3]
    if not np.all(np.isfinite(vertices_mm)):
        return _surface_area_unavailable("mesh_generation_failed", **common)
    area_mm2 = float(mesh_surface_area(vertices_mm, faces))
    if not np.isfinite(area_mm2) or area_mm2 <= 0:
        return _surface_area_unavailable("invalid_surface_area", **common)

    return {
        "available": True,
        "status": "available",
        "reason": None,
        "surface_area_mm2": area_mm2,
        "vertex_count": int(len(vertices_mm)),
        "face_count": int(len(faces)),
        **_surface_area_method_fields(),
        **common,
        "source_spatial_unit": geometry["source_spatial_unit"],
        "source_to_mm_scale": geometry["source_to_mm_scale"],
        "voxel_spacing": geometry["voxel_spacing"],
        "origin": geometry["origin"],
        "direction": geometry["direction"],
        "affine_mm": geometry["affine_mm"].tolist(),
    }


def _calculate_ventricle_surface_area_estimate(structure_masks, reference_image):
    masks = {
        key: np.asarray(mask) > 0
        for key, mask in structure_masks.items()
    }
    results = {
        key: _measure_binary_mask_surface_area(mask, reference_image)
        for key, mask in masks.items()
    }
    warnings = [
        f"{key}:{result['reason']}"
        for key, result in results.items()
        if not result["available"]
    ]
    if warnings:
        first_reason = next(
            result["reason"] for result in results.values() if not result["available"]
        )
        return {
            "available": False,
            "status": "unavailable",
            "reason": first_reason,
            "warnings": warnings,
            **_surface_area_method_fields(),
            **results,
        }

    union_mask = np.logical_or.reduce(tuple(masks.values()))
    total = _measure_binary_mask_surface_area(union_mask, reference_image)
    total["aggregation"] = "union_exterior"
    if not total["available"]:
        warnings.append(f"total:{total['reason']}")
    return {
        "available": total["available"],
        "status": "available" if total["available"] else "unavailable",
        "reason": None if total["available"] else total["reason"],
        "warnings": warnings,
        **_surface_area_method_fields(),
        **results,
        "total": total,
    }


def _unavailable_ventricle_surface_area_estimate(reason, warnings=None):
    return {
        "available": False,
        "status": "unavailable",
        "reason": reason,
        "warnings": list(warnings or []),
        **_surface_area_method_fields(),
    }


def _find_enclosed_ventricle_holes(ventricle_mask, hemorrhage_mask):
    """Find all axial holes and holes belonging to hemorrhage-associated components."""
    ventricle = np.asarray(ventricle_mask) > 0
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if ventricle.shape != hemorrhage.shape:
        raise ValueError("ventricle and hemorrhage masks must share a shape")
    if ventricle.ndim != 3:
        raise ValueError("ventricle and hemorrhage masks must be 3D arrays")

    all_holes = np.zeros(ventricle.shape, dtype=bool)
    hemorrhage_associated_holes = np.zeros(ventricle.shape, dtype=bool)
    for z_index in range(ventricle.shape[0]):
        slice_mask = ventricle[z_index]
        if not np.any(slice_mask):
            continue
        ventricle_components, component_count = ndi_label(slice_mask)
        for component_id in range(1, component_count + 1):
            component = ventricle_components == component_id
            holes = binary_fill_holes(component) & ~component
            all_holes[z_index] |= holes
            if np.any(holes & hemorrhage[z_index]):
                hemorrhage_associated_holes[z_index] |= holes
    return all_holes, hemorrhage_associated_holes


def _find_hemorrhage_supported_ventricle_gaps(
    ventricle_mask,
    hemorrhage_mask,
    voxel_spacing,
):
    """Find axial pockets connected to the exterior only through a narrow channel."""
    ventricle = np.asarray(ventricle_mask) > 0
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if ventricle.shape != hemorrhage.shape:
        raise ValueError("ventricle and hemorrhage masks must share a shape")

    spacing_x, spacing_y, _ = _voxel_spacing_xyz(voxel_spacing)
    pixel_area_mm2 = spacing_x * spacing_y
    associated_gaps = np.zeros(ventricle.shape, dtype=bool)
    for closing_mm in VENTRICLE_GAP_CLOSING_SCALES_MM:
        radius_x = max(1, int(np.ceil(float(closing_mm) / spacing_x)))
        radius_y = max(1, int(np.ceil(float(closing_mm) / spacing_y)))
        yy, xx = np.ogrid[-radius_y:radius_y + 1, -radius_x:radius_x + 1]
        structure = (
            ((yy * spacing_y) / max(float(closing_mm), 1e-6)) ** 2
            + ((xx * spacing_x) / max(float(closing_mm), 1e-6)) ** 2
        ) <= 1.0

        for z_index in range(ventricle.shape[0]):
            slice_mask = ventricle[z_index]
            if not np.any(slice_mask):
                continue
            closed = binary_closing(slice_mask, structure=structure, iterations=1)
            gap_candidates = binary_fill_holes(closed) & ~slice_mask
            gap_components, component_count = ndi_label(gap_candidates)
            for component_id in range(1, component_count + 1):
                component = gap_components == component_id
                component_voxels = int(np.count_nonzero(component))
                hemorrhage_voxels = int(np.count_nonzero(component & hemorrhage[z_index]))
                if hemorrhage_voxels == 0:
                    continue
                overlap_ratio = hemorrhage_voxels / max(component_voxels, 1)
                component_area_mm2 = component_voxels * pixel_area_mm2
                if (
                    component_area_mm2 <= VENTRICLE_SMALL_GAP_MAX_AREA_MM2
                    or overlap_ratio >= VENTRICLE_GAP_MIN_HEMORRHAGE_OVERLAP_RATIO
                ):
                    associated_gaps[z_index] |= component
    return associated_gaps


def _restore_hemorrhage_supported_label_groups(
    ventricle_label_map,
    hemorrhage_mask,
    label_groups,
    voxel_spacing=(1.0, 1.0, 1.0),
):
    """Assign hemorrhage-supported axial holes and narrow pockets to label groups.

    TotalSegmentator can outline CSF around an intraventricular clot while excluding
    the clot itself. Filling every geometric pocket would be too aggressive, so this
    restores only components with meaningful source-hemorrhage support. A multi-scale
    axial search up to 8 mm preserves small structures and catches wider pockets,
    while a 25% overlap guard prevents a large non-ventricular notch from being
    filled after incidental hemorrhage contact.
    Ambiguous voxels associated with both labels are left unchanged.
    """
    labels = np.asarray(ventricle_label_map)
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if labels.shape != hemorrhage.shape:
        raise ValueError("reconstructed ventricle labels and hemorrhage mask must share a shape")
    if labels.ndim != 3:
        raise ValueError("reconstructed ventricle labels must be a 3D array")

    restored = np.asarray(labels, dtype=np.uint8).copy()
    candidates = {}
    fill_labels = {}
    for group_name, (label_ids, fill_label) in label_groups.items():
        group_mask = np.isin(labels, tuple(label_ids))
        _, associated_holes = _find_enclosed_ventricle_holes(
            group_mask,
            hemorrhage,
        )
        associated_gaps = _find_hemorrhage_supported_ventricle_gaps(
            group_mask,
            hemorrhage,
            voxel_spacing,
        )
        candidates[group_name] = (associated_holes | associated_gaps) & (labels == 0)
        fill_labels[group_name] = int(fill_label)

    candidate_count = np.zeros(labels.shape, dtype=np.uint8)
    for candidate in candidates.values():
        candidate_count += candidate.astype(np.uint8)
    ambiguous = candidate_count > 1
    added_voxel_count = {}
    for group_name, candidate in candidates.items():
        accepted = candidate & ~ambiguous
        restored[accepted] = fill_labels[group_name]
        added_voxel_count[group_name] = int(np.count_nonzero(accepted))
    return restored, added_voxel_count


def _restore_enclosed_ventricular_hemorrhage(
    ventricle_label_map,
    hemorrhage_mask,
    voxel_spacing=(1.0, 1.0, 1.0),
):
    return _restore_hemorrhage_supported_label_groups(
        ventricle_label_map,
        hemorrhage_mask,
        {
            "third_ventricle": ((11,), 11),
            "fourth_ventricle": ((12,), 12),
        },
        voxel_spacing=voxel_spacing,
    )


def _restore_lateral_ventricular_hemorrhage(
    ventricle_label_map,
    hemorrhage_mask,
    voxel_spacing=(1.0, 1.0, 1.0),
):
    return _restore_hemorrhage_supported_label_groups(
        ventricle_label_map,
        hemorrhage_mask,
        {
            "left_lateral_ventricle": (
                tuple(VENTRICLE_PART_LABELS["ventricle_l"]),
                VENTRICLE_PART_LABELS["ventricle_l"][0],
            ),
            "right_lateral_ventricle": (
                tuple(VENTRICLE_PART_LABELS["ventricle_r"]),
                VENTRICLE_PART_LABELS["ventricle_r"][0],
            ),
        },
        voxel_spacing=voxel_spacing,
    )


def _calculate_reconstructed_ventricle_metrics(
    ventricle_label_map,
    hemorrhage_mask,
    voxel_spacing,
):
    labels = np.asarray(ventricle_label_map)
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if labels.shape != hemorrhage.shape:
        raise ValueError("reconstructed ventricle labels and hemorrhage mask must share a shape")
    voxel_volume_mm3 = float(np.prod(_voxel_spacing_xyz(voxel_spacing)))
    third = labels == 11
    fourth = labels == 12
    return {
        "third_ventricle": _ventricle_volume_fields(third, hemorrhage, voxel_volume_mm3),
        "fourth_ventricle": _ventricle_volume_fields(fourth, hemorrhage, voxel_volume_mm3),
        "total": _ventricle_volume_fields(third | fourth, hemorrhage, voxel_volume_mm3),
    }


def _calculate_reconstructed_lateral_ventricle_metrics(
    ventricle_label_map,
    hemorrhage_mask,
    voxel_spacing,
):
    labels = np.asarray(ventricle_label_map)
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if labels.shape != hemorrhage.shape:
        raise ValueError("reconstructed ventricle labels and hemorrhage mask must share a shape")
    voxel_volume_mm3 = float(np.prod(_voxel_spacing_xyz(voxel_spacing)))
    left = np.isin(labels, VENTRICLE_PART_LABELS["ventricle_l"])
    right = np.isin(labels, VENTRICLE_PART_LABELS["ventricle_r"])
    return {
        "left_lateral_ventricle": _ventricle_volume_fields(
            left,
            hemorrhage,
            voxel_volume_mm3,
        ),
        "right_lateral_ventricle": _ventricle_volume_fields(
            right,
            hemorrhage,
            voxel_volume_mm3,
        ),
        "total": _ventricle_volume_fields(
            left | right,
            hemorrhage,
            voxel_volume_mm3,
        ),
    }


def _ventricle_gap_postprocessing_metadata(added_voxel_count):
    return {
        "method": "axial_hemorrhage_supported_multiscale_gap_fill",
        "max_closing_mm": VENTRICLE_GAP_MAX_CLOSING_MM,
        "closing_scales_mm": list(VENTRICLE_GAP_CLOSING_SCALES_MM),
        "minimum_hemorrhage_overlap_ratio": VENTRICLE_GAP_MIN_HEMORRHAGE_OVERLAP_RATIO,
        "small_gap_max_area_mm2": VENTRICLE_SMALL_GAP_MAX_AREA_MM2,
        "added_voxel_count": dict(added_voxel_count),
    }


def _blood_restored_cache_paths(result_dir, source_id):
    stem = anatomy_source_stem(source_id)
    base = f"anatomy_{BLOOD_RESTORED_VENTRICLE_VERSION}_{stem}_ventricle_parts"
    result_dir = Path(result_dir)
    return result_dir / f"{base}.nii.gz", result_dir / f"{base}.json"


def _blood_restored_lateral_label_path(result_dir, source_id):
    stem = anatomy_source_stem(source_id)
    base = f"anatomy_{BLOOD_RESTORED_VENTRICLE_VERSION}_{stem}_ventricle_parts"
    return Path(result_dir) / f"{base}_lateral_labels.nii.gz"


def _load_blood_restored_ventricle_mask(
    result_dir,
    source_id,
    target_image,
    expected_shape,
    label_ids,
):
    label_path, _ = _blood_restored_cache_paths(result_dir, source_id)
    requested_labels = {int(label_id) for label_id in label_ids}
    if requested_labels and requested_labels.issubset(set(range(1, 11))):
        label_path = _blood_restored_lateral_label_path(result_dir, source_id)
    if not label_path.exists():
        return None
    label_image = _read_sitk_image_ascii_safe(label_path)
    if not _same_image_geometry(label_image, target_image):
        return None
    labels = sitk.GetArrayFromImage(label_image)
    if tuple(labels.shape) != tuple(expected_shape):
        return None
    mask = np.isin(labels, tuple(label_ids)).astype(np.uint8)
    return mask if np.any(mask) else None


def _array_signature(array):
    value = np.ascontiguousarray(array)
    digest = hashlib.sha256()
    digest.update(str(value.dtype).encode("ascii"))
    digest.update(json.dumps(list(value.shape)).encode("ascii"))
    digest.update(value.view(np.uint8))
    return digest.hexdigest()


def _restoration_input_signature(original_array, hemorrhage_mask, target_image):
    payload = {
        "version": BLOOD_RESTORED_VENTRICLE_VERSION,
        "parameters": BLOOD_RESTORATION_PARAMETERS,
        "source_array": _array_signature(original_array),
        "hemorrhage_mask": _array_signature((np.asarray(hemorrhage_mask) > 0).astype(np.uint8)),
        "size": list(target_image.GetSize()),
        "spacing": list(target_image.GetSpacing()),
        "origin": list(target_image.GetOrigin()),
        "direction": list(target_image.GetDirection()),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _save_label_map(label_map, output_path, reference_image):
    image = sitk.GetImageFromArray(np.asarray(label_map, dtype=np.uint8))
    image.CopyInformation(reference_image)
    _write_sitk_image_ascii_safe(image, output_path)
    return Path(output_path)


def _write_json_atomic(output_path, payload):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            delete=False,
            dir=output_path.parent,
            suffix=".json",
        ) as temp_file:
            temp_path = Path(temp_file.name)
            json.dump(payload, temp_file, ensure_ascii=False, indent=2)
        os.replace(temp_path, output_path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _build_blood_restored_ventricle_estimates(
    original_array,
    hemorrhage_mask,
    voxel_spacing,
    target_image,
    source_id,
    project_root,
    result_dir,
    runner,
    runtime_available,
):
    status = {
        "available": False,
        "status": "unavailable",
        "reason": "hemorrhage_mask_unavailable",
        "method": "hemorrhage_to_csf_then_totalseg",
        "evidence_level": "research_estimate",
        "version": BLOOD_RESTORED_VENTRICLE_VERSION,
        "parameters": dict(BLOOD_RESTORATION_PARAMETERS),
        "warnings": [],
    }

    def unavailable(reason, warnings=None):
        warnings = list(warnings or [])
        item = {
            **status,
            "reason": reason,
            "warnings": warnings,
            VENTRICLE_SURFACE_AREA_FIELD: _unavailable_ventricle_surface_area_estimate(
                reason,
                warnings,
            ),
        }
        return {
            THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD: dict(item),
            LATERAL_VENTRICLE_ESTIMATE_FIELD: dict(item),
        }

    if hemorrhage_mask is None:
        return unavailable("hemorrhage_mask_unavailable")
    hemorrhage = np.asarray(hemorrhage_mask) > 0
    if hemorrhage.shape != np.asarray(original_array).shape:
        return unavailable("hemorrhage_mask_shape_mismatch")
    if runner is _run_totalseg_worker and not runtime_available:
        return unavailable("totalsegmentator_unavailable")

    input_signature = _restoration_input_signature(
        original_array,
        hemorrhage,
        target_image,
    )
    label_path, metadata_path = _blood_restored_cache_paths(result_dir, source_id)
    lateral_label_path = _blood_restored_lateral_label_path(result_dir, source_id)
    label_map = None
    lateral_label_map = None
    cache_hit = False
    postprocessing = _ventricle_gap_postprocessing_metadata(
        {"third_ventricle": 0, "fourth_ventricle": 0}
    )
    lateral_postprocessing = _ventricle_gap_postprocessing_metadata(
        {"left_lateral_ventricle": 0, "right_lateral_ventricle": 0}
    )
    if label_path.exists() and lateral_label_path.exists() and metadata_path.exists():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            cached_image = _read_sitk_image_ascii_safe(label_path)
            cached_lateral_image = _read_sitk_image_ascii_safe(lateral_label_path)
            if (
                metadata.get("version") == BLOOD_RESTORED_VENTRICLE_VERSION
                and metadata.get("input_signature") == input_signature
                and _same_image_geometry(cached_image, target_image)
                and _same_image_geometry(cached_lateral_image, target_image)
            ):
                cached_labels = sitk.GetArrayFromImage(cached_image)
                cached_lateral_labels = sitk.GetArrayFromImage(cached_lateral_image)
                if (
                    tuple(cached_labels.shape) == tuple(hemorrhage.shape)
                    and tuple(cached_lateral_labels.shape) == tuple(hemorrhage.shape)
                ):
                    label_map = np.asarray(cached_labels, dtype=np.uint8)
                    lateral_label_map = np.asarray(cached_lateral_labels, dtype=np.uint8)
                    cache_hit = True
                    cached_postprocessing = metadata.get("postprocessing")
                    if isinstance(cached_postprocessing, dict):
                        postprocessing = cached_postprocessing
                    cached_lateral_postprocessing = metadata.get("lateral_postprocessing")
                    if isinstance(cached_lateral_postprocessing, dict):
                        lateral_postprocessing = cached_lateral_postprocessing
        except Exception:
            label_map = None
            lateral_label_map = None

    if label_map is None:
        restored = _build_csf_restored_ct(
            original_array,
            hemorrhage,
            voxel_spacing,
        )
        with tempfile.TemporaryDirectory(prefix="braining_blood_restored_") as temp_dir_name:
            temp_dir = Path(temp_dir_name)
            restored_path = temp_dir / "blood_restored_ct.nii.gz"
            _write_sitk_image_ascii_safe(
                _make_image_from_array(restored, reference_image=target_image),
                restored_path,
            )
            try:
                manifest = runner(
                    restored_path,
                    temp_dir,
                    project_root,
                    ["ventricle_parts"],
                )
            except Exception as exc:
                manifest = {
                    "status": "error",
                    "outputs": {},
                    "errors": {"ventricle_parts": str(exc)},
                    "notes": [],
                }
            output_path = manifest.get("outputs", {}).get("ventricle_parts")
            if not output_path:
                errors = manifest.get("errors", {})
                warnings = [str(value) for value in errors.values() if value]
                warnings.extend(str(value) for value in manifest.get("notes", []) if value)
                return unavailable(
                    "totalsegmentator_ventricle_parts_failed",
                    warnings,
                )
            try:
                output_image = _read_sitk_image_ascii_safe(output_path)
            except Exception as exc:
                return unavailable(
                    "totalsegmentator_output_unreadable",
                    [str(exc)],
                )
            if not _same_image_geometry(output_image, target_image):
                return unavailable("totalsegmentator_output_geometry_mismatch")
            raw_labels = sitk.GetArrayFromImage(output_image)
            if tuple(raw_labels.shape) != tuple(hemorrhage.shape):
                return unavailable("totalsegmentator_output_shape_mismatch")
            raw_label_map = np.where(
                np.isin(raw_labels, tuple(range(1, 13))),
                raw_labels,
                0,
            ).astype(np.uint8)

        lateral_label_map = np.where(
            np.isin(raw_label_map, tuple(range(1, 11))),
            raw_label_map,
            0,
        ).astype(np.uint8)
        lateral_label_map, restored_lateral_voxels = (
            _restore_lateral_ventricular_hemorrhage(
                lateral_label_map,
                hemorrhage,
                voxel_spacing=voxel_spacing,
            )
        )
        lateral_postprocessing = _ventricle_gap_postprocessing_metadata(
            restored_lateral_voxels
        )
        label_map = np.where(
            np.isin(raw_label_map, (11, 12)),
            raw_label_map,
            0,
        ).astype(np.uint8)
        label_map, restored_hole_voxels = _restore_enclosed_ventricular_hemorrhage(
            label_map,
            hemorrhage,
            voxel_spacing=voxel_spacing,
        )
        postprocessing = _ventricle_gap_postprocessing_metadata(restored_hole_voxels)

        if not np.any(label_map) and not np.any(lateral_label_map):
            return unavailable("empty_reconstructed_ventricle_mask")
        _save_label_map(label_map, label_path, target_image)
        _save_label_map(lateral_label_map, lateral_label_path, target_image)
        _write_json_atomic(
            metadata_path,
            {
                "version": BLOOD_RESTORED_VENTRICLE_VERSION,
                "input_signature": input_signature,
                "parameters": BLOOD_RESTORATION_PARAMETERS,
                "labels": {
                    "left_lateral_ventricle": list(VENTRICLE_PART_LABELS["ventricle_l"]),
                    "right_lateral_ventricle": list(VENTRICLE_PART_LABELS["ventricle_r"]),
                    "third_ventricle": 11,
                    "fourth_ventricle": 12,
                },
                "postprocessing": postprocessing,
                "lateral_postprocessing": lateral_postprocessing,
            },
        )

    if not np.any(label_map) and not np.any(lateral_label_map):
        return unavailable("empty_reconstructed_ventricle_mask")

    common_source = {
        "ct": "blood_restored_ct",
        "hemorrhage_mask": "ichseg_prediction",
        "totalsegmentator_task": "ventricle_parts",
    }
    third_fourth_metrics = _calculate_reconstructed_ventricle_metrics(
        label_map,
        hemorrhage,
        voxel_spacing,
    )
    third_fourth_surface_area = _calculate_ventricle_surface_area_estimate(
        {
            "third_ventricle": label_map == 11,
            "fourth_ventricle": label_map == 12,
        },
        target_image,
    )
    third_fourth_warnings = []
    if third_fourth_metrics["third_ventricle"]["ventricle_voxel_count"] == 0:
        third_fourth_warnings.append("third_ventricle_not_segmented")
    if third_fourth_metrics["fourth_ventricle"]["ventricle_voxel_count"] == 0:
        third_fourth_warnings.append("fourth_ventricle_not_segmented")
    third_fourth_available = bool(
        third_fourth_metrics["total"]["ventricle_voxel_count"]
    )
    third_fourth_estimate = {
        **status,
        "available": third_fourth_available,
        "status": "available" if third_fourth_available else "unavailable",
        "reason": None if third_fourth_available else "empty_reconstructed_ventricle_mask",
        "cache_hit": cache_hit,
        "source": {
            **common_source,
            "labels": {"third_ventricle": 11, "fourth_ventricle": 12},
        },
        "postprocessing": postprocessing,
        "warnings": third_fourth_warnings,
        VENTRICLE_SURFACE_AREA_FIELD: third_fourth_surface_area,
        **third_fourth_metrics,
    }

    lateral_metrics = _calculate_reconstructed_lateral_ventricle_metrics(
        lateral_label_map,
        hemorrhage,
        voxel_spacing,
    )
    lateral_surface_area = _calculate_ventricle_surface_area_estimate(
        {
            "left_lateral_ventricle": np.isin(
                lateral_label_map,
                VENTRICLE_PART_LABELS["ventricle_l"],
            ),
            "right_lateral_ventricle": np.isin(
                lateral_label_map,
                VENTRICLE_PART_LABELS["ventricle_r"],
            ),
        },
        target_image,
    )
    lateral_warnings = []
    for metric_key in ("left_lateral_ventricle", "right_lateral_ventricle"):
        if lateral_metrics[metric_key]["ventricle_voxel_count"] == 0:
            lateral_warnings.append(f"{metric_key}_not_segmented")
    lateral_available = not lateral_warnings
    lateral_estimate = {
        **status,
        "available": lateral_available,
        "status": "available" if lateral_available else "unavailable",
        "reason": None if lateral_available else "missing_reconstructed_lateral_ventricle",
        "cache_hit": cache_hit,
        "source": {
            **common_source,
            "labels": {
                "left_lateral_ventricle": list(VENTRICLE_PART_LABELS["ventricle_l"]),
                "right_lateral_ventricle": list(VENTRICLE_PART_LABELS["ventricle_r"]),
            },
        },
        "warnings": lateral_warnings,
        "postprocessing": lateral_postprocessing,
        VENTRICLE_SURFACE_AREA_FIELD: lateral_surface_area,
        **lateral_metrics,
    }
    return {
        THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD: third_fourth_estimate,
        LATERAL_VENTRICLE_ESTIMATE_FIELD: lateral_estimate,
        "_reconstructed_left_lateral_ventricle_mask": np.isin(
            lateral_label_map,
            VENTRICLE_PART_LABELS["ventricle_l"],
        ),
        "_reconstructed_right_lateral_ventricle_mask": np.isin(
            lateral_label_map,
            VENTRICLE_PART_LABELS["ventricle_r"],
        ),
        "_reconstructed_ventricle_union_mask": np.logical_or(
            label_map > 0,
            lateral_label_map > 0,
        ),
    }


def _build_blood_restored_ventricle_estimate(*args, **kwargs):
    """Backward-compatible third/fourth estimate used by existing callers."""
    return _build_blood_restored_ventricle_estimates(*args, **kwargs)[
        THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD
    ]


def _continuous_index_to_physical(index_xyz, image):
    index = np.asarray(index_xyz, dtype=np.float64)
    spacing = np.asarray(image.GetSpacing(), dtype=np.float64)
    origin = np.asarray(image.GetOrigin(), dtype=np.float64)
    direction = np.asarray(image.GetDirection(), dtype=np.float64).reshape(3, 3)
    return origin + direction @ (index * spacing)


def _physical_to_continuous_index(point_xyz, image):
    point = np.asarray(point_xyz, dtype=np.float64)
    spacing = np.asarray(image.GetSpacing(), dtype=np.float64)
    origin = np.asarray(image.GetOrigin(), dtype=np.float64)
    direction = np.asarray(image.GetDirection(), dtype=np.float64).reshape(3, 3)
    return (np.linalg.solve(direction, point - origin) / spacing).astype(np.float64)


def resolve_plane_index_geometry(
    normal_physical_xyz,
    anchor_physical_xyz,
    *,
    reference_image=None,
    voxel_spacing=(1.0, 1.0, 1.0),
):
    """Resolve one physical-space plane equation into image-index coordinates."""
    normal = np.asarray(normal_physical_xyz, dtype=np.float64)
    anchor = np.asarray(anchor_physical_xyz, dtype=np.float64)
    if normal.shape != (3,) or anchor.shape != (3,):
        return None
    if not (np.all(np.isfinite(normal)) and np.all(np.isfinite(anchor))):
        return None
    normal_norm = float(np.linalg.norm(normal))
    if normal_norm <= 1e-9:
        return None
    normal = normal / normal_norm

    if reference_image is not None:
        spacing = np.asarray(reference_image.GetSpacing(), dtype=np.float64)
        origin = np.asarray(reference_image.GetOrigin(), dtype=np.float64)
        direction = np.asarray(
            reference_image.GetDirection(),
            dtype=np.float64,
        ).reshape(3, 3)
    else:
        spacing = np.asarray(voxel_spacing, dtype=np.float64)
        origin = np.zeros(3, dtype=np.float64)
        direction = np.eye(3, dtype=np.float64)
    if spacing.shape != (3,) or np.any(~np.isfinite(spacing)) or np.any(spacing <= 0):
        return None

    coefficients = normal @ direction @ np.diag(spacing)
    dominant_axis = int(np.argmax(np.abs(coefficients)))
    if abs(float(coefficients[dominant_axis])) <= 1e-9:
        return None
    return {
        "normal": normal,
        "anchor": anchor,
        "spacing": spacing,
        "origin": origin,
        "direction": direction,
        "coefficients": coefficients,
        "intercept": float(np.dot(normal, origin - anchor)),
        "dominant_axis": dominant_axis,
        "other_axes": tuple(axis for axis in range(3) if axis != dominant_axis),
    }


def solve_plane_index_coordinates(index_xyz, plane_geometry):
    """Fill the dominant image-index coordinate so every point lies on the plane."""
    indices = np.asarray(index_xyz, dtype=np.float64).copy()
    if indices.shape[-1:] != (3,):
        raise ValueError("index_xyz must end with three XYZ coordinates")
    dominant_axis = plane_geometry["dominant_axis"]
    other_axes = plane_geometry["other_axes"]
    coefficients = plane_geometry["coefficients"]
    indices[..., dominant_axis] = -(
        plane_geometry["intercept"]
        + coefficients[other_axes[0]] * indices[..., other_axes[0]]
        + coefficients[other_axes[1]] * indices[..., other_axes[1]]
    ) / coefficients[dominant_axis]
    return indices


def _line_mask_between_points(shape, start_index_xyz, end_index_xyz):
    start = np.asarray(start_index_xyz, dtype=np.float64)
    end = np.asarray(end_index_xyz, dtype=np.float64)
    sample_count = max(2, int(np.ceil(np.linalg.norm(end - start) * 2.0)) + 1)
    samples = np.linspace(start, end, sample_count)
    rounded = np.rint(samples).astype(np.int64)
    valid = (
        (rounded[:, 0] >= 0)
        & (rounded[:, 0] < shape[2])
        & (rounded[:, 1] >= 0)
        & (rounded[:, 1] < shape[1])
        & (rounded[:, 2] >= 0)
        & (rounded[:, 2] < shape[0])
    )
    mask = np.zeros(shape, dtype=bool)
    rounded = rounded[valid]
    if rounded.size:
        mask[rounded[:, 2], rounded[:, 1], rounded[:, 0]] = True
    return mask


@dataclass(frozen=True)
class BonyMidlineLine:
    slice_index: int
    anterior_index_xyz: tuple
    posterior_index_xyz: tuple
    anterior_physical_xyz: tuple
    posterior_physical_xyz: tuple
    anterior_support_median_hu: float = None
    posterior_support_median_hu: float = None

    def audit_payload(self):
        return {
            "slice_index": int(self.slice_index),
            "anterior_index_xyz": list(self.anterior_index_xyz),
            "posterior_index_xyz": list(self.posterior_index_xyz),
            "anterior_physical_xyz": list(self.anterior_physical_xyz),
            "posterior_physical_xyz": list(self.posterior_physical_xyz),
            "anterior_support_median_hu": self.anterior_support_median_hu,
            "posterior_support_median_hu": self.posterior_support_median_hu,
        }


def _validate_reference_size(shape_zyx, reference_image, label):
    if reference_image is None:
        return
    expected_size = (int(shape_zyx[2]), int(shape_zyx[1]), int(shape_zyx[0]))
    if tuple(reference_image.GetSize()) != expected_size:
        raise ValueError(f"{label} geometry does not match the reference image")


def _slice_indices_to_physical(x_values, y_values, slice_index, image):
    indices = np.column_stack(
        (
            np.asarray(x_values, dtype=np.float64),
            np.asarray(y_values, dtype=np.float64),
            np.full(len(x_values), float(slice_index), dtype=np.float64),
        )
    )
    spacing = np.asarray(image.GetSpacing(), dtype=np.float64)
    origin = np.asarray(image.GetOrigin(), dtype=np.float64)
    direction = np.asarray(image.GetDirection(), dtype=np.float64).reshape(3, 3)
    return indices, origin + (indices * spacing) @ direction.T


def _hu_supported_landmark_candidates(candidate_indices, source_ct_slice):
    if source_ct_slice is None or len(candidate_indices) < 2:
        return candidate_indices, None
    rounded = np.rint(candidate_indices[:, :2]).astype(np.int64)
    hu_values = np.asarray(
        source_ct_slice[rounded[:, 1], rounded[:, 0]],
        dtype=np.float64,
    )
    finite = np.isfinite(hu_values)
    if not np.any(finite):
        return candidate_indices, None
    finite_values = hu_values[finite]
    support_median_hu = float(np.median(finite_values))
    if len(finite_values) < 2 or float(np.ptp(finite_values)) <= 1e-6:
        return candidate_indices[finite], support_median_hu
    threshold = float(np.percentile(finite_values, 50))
    supported = finite & (hu_values >= threshold)
    if np.count_nonzero(supported) < 2:
        supported = finite
    return candidate_indices[supported], support_median_hu


def detect_bony_midline_lines(
    skull_mask,
    *,
    source_ct=None,
    reference_image=None,
    voxel_spacing=None,
):
    """Detect anterior/posterior inner-skull landmarks in patient physical axes."""
    skull = np.asarray(skull_mask) > 0
    if skull.ndim != 3:
        raise ValueError("skull_mask must be a three-dimensional array")
    _validate_reference_size(skull.shape, reference_image, "skull mask")
    ct_volume = None
    if source_ct is not None:
        ct_volume = np.asarray(source_ct, dtype=np.float32)
        if ct_volume.shape != skull.shape:
            raise ValueError("source CT geometry does not match the skull mask")
    image = _make_image_from_array(
        np.zeros(skull.shape, dtype=np.uint8),
        voxel_spacing=voxel_spacing,
        reference_image=reference_image,
    )
    in_plane_resolution_mm = max(min(float(value) for value in image.GetSpacing()[:2]), 1e-3)
    reference_mask = np.zeros(skull.shape, dtype=bool)
    lines = []
    skipped_reasons = {
        "empty_skull_slice": 0,
        "insufficient_skull_geometry": 0,
        "missing_anterior_landmark": 0,
        "missing_posterior_landmark": 0,
        "landmarks_too_close": 0,
    }

    for slice_index, skull_slice in enumerate(skull):
        y_values, x_values = np.where(skull_slice)
        if not x_values.size:
            skipped_reasons["empty_skull_slice"] += 1
            continue
        index_points, physical_points = _slice_indices_to_physical(
            x_values,
            y_values,
            slice_index,
            image,
        )
        patient_x = physical_points[:, 0]
        patient_y = physical_points[:, 1]
        physical_width = float(np.ptp(patient_x))
        physical_height = float(np.ptp(patient_y))
        if physical_width < 8.0 or physical_height < 8.0 or x_values.size < 20:
            skipped_reasons["insufficient_skull_geometry"] += 1
            continue

        centre_patient_x = (float(patient_x.min()) + float(patient_x.max())) / 2.0
        centre_patient_y = (float(patient_y.min()) + float(patient_y.max())) / 2.0
        band_half_width_mm = max(1.5 * in_plane_resolution_mm, physical_width * 0.06)
        central_band = np.abs(patient_x - centre_patient_x) <= band_half_width_mm
        anterior_half = central_band & (patient_y < centre_patient_y)
        posterior_half = central_band & (patient_y > centre_patient_y)
        if not np.any(anterior_half):
            skipped_reasons["missing_anterior_landmark"] += 1
            continue
        if not np.any(posterior_half):
            skipped_reasons["missing_posterior_landmark"] += 1
            continue

        deepest_anterior = float(np.max(patient_y[anterior_half]))
        deepest_posterior = float(np.min(patient_y[posterior_half]))
        anterior_candidates = index_points[
            anterior_half & (patient_y >= deepest_anterior - 2.0)
        ]
        posterior_candidates = index_points[
            posterior_half & (patient_y <= deepest_posterior + 2.0)
        ]
        anterior_candidates, anterior_hu = _hu_supported_landmark_candidates(
            anterior_candidates,
            ct_volume[slice_index] if ct_volume is not None else None,
        )
        posterior_candidates, posterior_hu = _hu_supported_landmark_candidates(
            posterior_candidates,
            ct_volume[slice_index] if ct_volume is not None else None,
        )
        if not len(anterior_candidates):
            skipped_reasons["missing_anterior_landmark"] += 1
            continue
        if not len(posterior_candidates):
            skipped_reasons["missing_posterior_landmark"] += 1
            continue
        anterior_index = np.median(anterior_candidates, axis=0)
        posterior_index = np.median(posterior_candidates, axis=0)
        anterior_index[2] = float(slice_index)
        posterior_index[2] = float(slice_index)
        anterior_physical = _continuous_index_to_physical(anterior_index, image)
        posterior_physical = _continuous_index_to_physical(posterior_index, image)
        if np.linalg.norm(posterior_physical - anterior_physical) < 10.0:
            skipped_reasons["landmarks_too_close"] += 1
            continue
        reference_mask |= _line_mask_between_points(
            skull.shape,
            anterior_index,
            posterior_index,
        )
        lines.append(
            BonyMidlineLine(
                slice_index=int(slice_index),
                anterior_index_xyz=tuple(float(value) for value in anterior_index),
                posterior_index_xyz=tuple(float(value) for value in posterior_index),
                anterior_physical_xyz=tuple(float(value) for value in anterior_physical),
                posterior_physical_xyz=tuple(float(value) for value in posterior_physical),
                anterior_support_median_hu=anterior_hu,
                posterior_support_median_hu=posterior_hu,
            )
        )

    skipped_slice_count = int(sum(skipped_reasons.values()))
    return {
        "lines": lines,
        "reference_mask": reference_mask.astype(np.uint8),
        "status": {
            "available": bool(lines),
            "valid_slice_count": len(lines),
            "skipped_slice_count": skipped_slice_count,
            "skipped_reasons": skipped_reasons,
            "central_band_fraction": 0.06,
            "depth_tolerance_mm": 2.0,
            "patient_axis_detection": True,
            "source_ct_used": ct_volume is not None,
        },
    }


def _mask_points_in_physical_space(mask, image):
    coordinates_zyx = np.column_stack(np.where(np.asarray(mask) > 0))
    if not len(coordinates_zyx):
        return (
            np.empty((0, 3), dtype=np.float64),
            np.empty((0, 3), dtype=np.float64),
        )
    indices_xyz = coordinates_zyx[:, ::-1].astype(np.float64)
    spacing = np.asarray(image.GetSpacing(), dtype=np.float64)
    origin = np.asarray(image.GetOrigin(), dtype=np.float64)
    direction = np.asarray(image.GetDirection(), dtype=np.float64).reshape(3, 3)
    physical_xyz = origin + (indices_xyz * spacing) @ direction.T
    return indices_xyz, physical_xyz


def _continuous_falx_support(
    points_physical,
    grid_mm=FALX_BALANCED_GRID_MM,
    *,
    reference_x=None,
):
    """Keep the dominant continuous A/P-by-S/I falx-like support component."""
    points = np.asarray(points_physical, dtype=np.float64)
    empty = np.empty((0, 3), dtype=np.float64)
    if not len(points):
        return empty, empty, {
            "component_count": 0,
            "selected_support_point_count": 0,
            "selected_balanced_point_count": 0,
            "selected_support_fraction": 0.0,
        }

    grid_mm = max(float(grid_mm), 1e-3)
    bins = np.floor(points[:, 1:3] / grid_mm).astype(np.int64)
    unique_bins, inverse = np.unique(bins, axis=0, return_inverse=True)
    reference_x = (
        float(np.median(points[:, 0]))
        if reference_x is None
        else float(reference_x)
    )
    retained_point_mask = np.zeros(len(points), dtype=bool)
    representatives = []
    retained_bin_mask = np.ones(len(unique_bins), dtype=bool)
    lateral_branch_rejected_point_count = 0
    lateral_branch_affected_bin_count = 0
    ambiguous_lateral_bin_count = 0
    ambiguous_lateral_rejected_point_count = 0
    for bin_index in range(len(unique_bins)):
        point_indices = np.flatnonzero(inverse == bin_index)
        bin_points = points[point_indices]
        x_order = np.argsort(bin_points[:, 0])
        split_after = np.flatnonzero(
            np.diff(bin_points[x_order, 0]) > FALX_LATERAL_CLUSTER_GAP_MM
        ) + 1
        lateral_clusters = np.split(x_order, split_after)
        ranked_clusters = sorted(
            lateral_clusters,
            key=lambda cluster: (
                abs(float(np.median(bin_points[cluster, 0])) - reference_x),
                -len(cluster),
            ),
        )
        selected_cluster = ranked_clusters[0]
        if len(ranked_clusters) > 1:
            closest_distance = abs(
                float(np.median(bin_points[ranked_clusters[0], 0])) - reference_x
            )
            second_distance = abs(
                float(np.median(bin_points[ranked_clusters[1], 0])) - reference_x
            )
            if (
                second_distance - closest_distance
                <= FALX_LATERAL_CLUSTER_AMBIGUITY_MM
            ):
                ambiguous_lateral_bin_count += 1
                ambiguous_lateral_rejected_point_count += int(len(point_indices))
                retained_bin_mask[bin_index] = False
                representatives.append(np.full(3, np.nan, dtype=np.float64))
                continue
        selected_indices = point_indices[selected_cluster]
        retained_point_mask[selected_indices] = True
        representatives.append(np.median(points[selected_indices], axis=0))
        rejected_count = int(len(point_indices) - len(selected_indices))
        if rejected_count:
            lateral_branch_affected_bin_count += 1
            lateral_branch_rejected_point_count += rejected_count
    representatives = np.asarray(representatives, dtype=np.float64)
    retained_original_bin_indices = np.flatnonzero(retained_bin_mask)
    unique_bins = unique_bins[retained_bin_mask]
    representatives = representatives[retained_bin_mask]
    if not len(unique_bins):
        return empty, empty, {
            "component_count": 0,
            "selected_support_point_count": 0,
            "selected_balanced_point_count": 0,
            "selected_support_fraction": 0.0,
            "lateral_branch_rejected_point_count": (
                lateral_branch_rejected_point_count
            ),
            "lateral_branch_affected_bin_count": lateral_branch_affected_bin_count,
            "ambiguous_lateral_bin_count": ambiguous_lateral_bin_count,
            "ambiguous_lateral_rejected_point_count": (
                ambiguous_lateral_rejected_point_count
            ),
        }

    lower = np.min(unique_bins, axis=0)
    shifted_bins = unique_bins - lower
    occupied = np.zeros(tuple(np.max(shifted_bins, axis=0) + 1), dtype=bool)
    occupied[shifted_bins[:, 0], shifted_bins[:, 1]] = True
    # Bridge ordinary sampling gaps (including 5 mm slices) without joining
    # remote endpoint fragments to the main falx-like sheet.
    bridged = binary_dilation(
        occupied,
        structure=np.ones((3, 3), dtype=bool),
        iterations=1,
    )
    component_map, _component_count = ndi_label(
        bridged,
        structure=np.ones((3, 3), dtype=np.uint8),
    )
    bin_component_labels = component_map[shifted_bins[:, 0], shifted_bins[:, 1]]
    component_labels = np.unique(bin_component_labels[bin_component_labels > 0])
    if not len(component_labels):
        return empty, empty, {
            "component_count": 0,
            "selected_support_point_count": 0,
            "selected_balanced_point_count": 0,
            "selected_support_fraction": 0.0,
        }

    component_stats = []
    for component_label in component_labels:
        component_bins = bin_component_labels == component_label
        component_points = representatives[component_bins]
        ap_span_mm = float(np.ptp(component_points[:, 1]))
        si_span_mm = float(np.ptp(component_points[:, 2]))
        component_stats.append({
            "label": int(component_label),
            "balanced_point_count": int(np.count_nonzero(component_bins)),
            "anterior_posterior_span_mm": ap_span_mm,
            "superior_inferior_span_mm": si_span_mm,
            "has_two_dimensional_extent": (
                ap_span_mm >= FALX_MIN_AP_SPAN_MM / 2.0
                and si_span_mm >= FALX_MIN_SI_SPAN_MM / 2.0
            ),
        })
    selected = max(
        component_stats,
        key=lambda item: (
            item["has_two_dimensional_extent"],
            item["balanced_point_count"],
            item["anterior_posterior_span_mm"] * item["superior_inferior_span_mm"],
        ),
    )
    selected_bin_mask = bin_component_labels == selected["label"]
    selected_original_bin_indices = retained_original_bin_indices[selected_bin_mask]
    selected_point_mask = (
        np.isin(inverse, selected_original_bin_indices)
        & retained_point_mask
    )
    selected_points = points[selected_point_mask]
    selected_representatives = representatives[selected_bin_mask]
    return selected_points, selected_representatives, {
        "component_count": int(len(component_labels)),
        "selected_support_point_count": int(len(selected_points)),
        "selected_balanced_point_count": int(len(selected_representatives)),
        "selected_support_fraction": float(len(selected_points) / max(len(points), 1)),
        "lateral_branch_rejected_point_count": (
            lateral_branch_rejected_point_count
        ),
        "lateral_branch_affected_bin_count": lateral_branch_affected_bin_count,
        "ambiguous_lateral_bin_count": ambiguous_lateral_bin_count,
        "ambiguous_lateral_rejected_point_count": (
            ambiguous_lateral_rejected_point_count
        ),
        "components": component_stats,
    }


def _robust_sagittal_plane_fit(points_physical):
    """Return a near-sagittal orthogonal plane and its robust inliers."""
    points = np.asarray(points_physical, dtype=np.float64)
    if len(points) < FALX_MIN_BALANCED_POINTS:
        return None

    inliers = np.ones(len(points), dtype=bool)
    threshold_mm = 1.5
    for _iteration in range(5):
        current = points[inliers]
        if len(current) < FALX_MIN_BALANCED_POINTS:
            return None
        design = np.column_stack((current[:, 1], current[:, 2], np.ones(len(current))))
        coefficients, *_unused = np.linalg.lstsq(design, current[:, 0], rcond=None)
        denominator = float(np.sqrt(1.0 + coefficients[0] ** 2 + coefficients[1] ** 2))
        residuals = (
            points[:, 0]
            - (
                coefficients[0] * points[:, 1]
                + coefficients[1] * points[:, 2]
                + coefficients[2]
            )
        ) / denominator
        centre = float(np.median(residuals[inliers]))
        mad = float(np.median(np.abs(residuals[inliers] - centre)))
        robust_sigma = 1.4826 * mad
        threshold_mm = max(1.5, min(4.0, 3.0 * robust_sigma))
        next_inliers = np.abs(residuals - centre) <= threshold_mm
        if np.array_equal(next_inliers, inliers):
            break
        inliers = next_inliers

    current = points[inliers]
    if len(current) < FALX_MIN_BALANCED_POINTS:
        return None
    anchor = np.mean(current, axis=0)
    _u, singular_values, vh = np.linalg.svd(current - anchor, full_matrices=False)
    normal = np.asarray(vh[-1], dtype=np.float64)
    normal_norm = float(np.linalg.norm(normal))
    if normal_norm <= 1e-9:
        return None
    normal /= normal_norm
    if normal[0] < 0:
        normal = -normal
    residuals = np.abs((points - anchor) @ normal)
    final_inliers = residuals <= threshold_mm
    if np.count_nonzero(final_inliers) >= FALX_MIN_BALANCED_POINTS:
        current = points[final_inliers]
        anchor = np.mean(current, axis=0)
        _u, singular_values, vh = np.linalg.svd(current - anchor, full_matrices=False)
        normal = np.asarray(vh[-1], dtype=np.float64)
        normal /= max(float(np.linalg.norm(normal)), 1e-9)
        if normal[0] < 0:
            normal = -normal
        residuals = np.abs((points - anchor) @ normal)
        final_inliers = residuals <= threshold_mm
    return {
        "normal": normal,
        "anchor": anchor,
        "inliers": final_inliers,
        "residuals": residuals,
        "threshold_mm": float(threshold_mm),
        "singular_values": np.asarray(singular_values, dtype=np.float64),
    }


def _representative_endpoint(points_physical, *, anterior):
    points = np.asarray(points_physical, dtype=np.float64)
    if points.ndim != 2 or points.shape[1:] != (3,) or not len(points):
        return None, 0
    patient_ap = points[:, 1]
    edge_percentile = 2.0 if anterior else 98.0
    edge = float(np.percentile(patient_ap, edge_percentile))
    if anterior:
        cap = points[patient_ap <= edge + FALX_ENDPOINT_CAP_MM]
    else:
        cap = points[patient_ap >= edge - FALX_ENDPOINT_CAP_MM]
    if not len(cap):
        return None, 0
    centre = np.median(cap, axis=0)
    representative = cap[int(np.argmin(np.linalg.norm(cap - centre, axis=1)))]
    return representative, int(len(cap))


def _falx_plane_thresholds():
    """Expose the frozen, case-independent v3 plane thresholds for audit."""
    return {
        "support_grid_mm": FALX_BALANCED_GRID_MM,
        "lateral_cluster_gap_mm": FALX_LATERAL_CLUSTER_GAP_MM,
        "lateral_cluster_ambiguity_mm": FALX_LATERAL_CLUSTER_AMBIGUITY_MM,
        "minimum_support_points": FALX_MIN_SUPPORT_POINTS,
        "minimum_balanced_points": FALX_MIN_BALANCED_POINTS,
        "minimum_anterior_posterior_span_mm": FALX_MIN_AP_SPAN_MM,
        "minimum_superior_inferior_span_mm": FALX_MIN_SI_SPAN_MM,
        "maximum_disconnected_fragment_fraction": (
            FALX_PLANE_MAX_DISCONNECTED_FRAGMENT_FRACTION
        ),
    }


def _write_index_line(mask, start_index_xyz, end_index_xyz):
    """Write one short 6-connected bridge without allocating another volume."""
    current = np.rint(start_index_xyz).astype(np.int64)
    target = np.rint(end_index_xyz).astype(np.int64)
    while True:
        if (
            0 <= current[0] < mask.shape[2]
            and 0 <= current[1] < mask.shape[1]
            and 0 <= current[2] < mask.shape[0]
        ):
            mask[current[2], current[1], current[0]] = 1
        remaining = target - current
        if not np.any(remaining):
            break
        axis = int(np.argmax(np.abs(remaining)))
        current = current.copy()
        current[axis] += int(np.sign(remaining[axis]))


def _build_flat_midline_plane(
    shape_zyx,
    image,
    normal,
    anchor,
    skull_points,
):
    """Rasterize one connected display mask from an analytic flat plane."""
    shape_xyz = np.asarray(shape_zyx[::-1], dtype=np.int64)
    plane_geometry = resolve_plane_index_geometry(
        normal,
        anchor,
        reference_image=image,
    )
    if plane_geometry is None:
        return None, np.zeros(shape_zyx, dtype=np.uint8), {
            "reason": "invalid_midline_plane_orientation",
        }

    spacing = plane_geometry["spacing"]
    origin = plane_geometry["origin"]
    direction = plane_geometry["direction"]
    dominant_axis = plane_geometry["dominant_axis"]
    other_axes = plane_geometry["other_axes"]
    first_grid, second_grid = np.meshgrid(
        np.arange(shape_xyz[other_axes[0]], dtype=np.float64),
        np.arange(shape_xyz[other_axes[1]], dtype=np.float64),
        indexing="ij",
    )
    plane_indices_grid = np.zeros(first_grid.shape + (3,), dtype=np.float64)
    plane_indices_grid[..., other_axes[0]] = first_grid
    plane_indices_grid[..., other_axes[1]] = second_grid
    plane_indices_grid = solve_plane_index_coordinates(
        plane_indices_grid,
        plane_geometry,
    )
    dominant_values = plane_indices_grid[..., dominant_axis]
    flat_plane_indices = plane_indices_grid.reshape(-1, 3)
    flat_plane_physical = origin + (flat_plane_indices * spacing) @ direction.T

    # Bound only the overall display extent. A mathematical plane has no holes
    # where a skull slice has an open contour or a missing segmentation voxel.
    skull_points = np.asarray(skull_points, dtype=np.float64)
    lower = np.percentile(skull_points, 1.0, axis=0) - 2.0
    upper = np.percentile(skull_points, 99.0, axis=0) + 2.0
    valid_flat = (
        (dominant_values.reshape(-1) >= 0.0)
        & (dominant_values.reshape(-1) <= shape_xyz[dominant_axis] - 1.0)
        & np.all(
            (flat_plane_physical >= lower) & (flat_plane_physical <= upper),
            axis=1,
        )
    )
    if not np.any(valid_flat):
        return None, np.zeros(shape_zyx, dtype=np.uint8), {
            "reason": "empty_theoretical_midline_plane_mask",
        }

    grid_valid = valid_flat.reshape(first_grid.shape)
    grid_labels, input_component_count = ndi_label(
        grid_valid,
        structure=np.asarray(
            ((0, 1, 0), (1, 1, 1), (0, 1, 0)),
            dtype=np.uint8,
        ),
    )
    input_component_count = int(input_component_count)
    warnings = []
    discarded_cell_count = 0
    discarded_fraction = 0.0
    if input_component_count > 1:
        component_sizes = np.bincount(grid_labels.reshape(-1))[1:]
        retained_label = int(np.argmax(component_sizes)) + 1
        retained_count = int(component_sizes[retained_label - 1])
        total_count = int(np.sum(component_sizes))
        discarded_cell_count = total_count - retained_count
        discarded_fraction = (
            float(discarded_cell_count / total_count) if total_count else 1.0
        )
        if discarded_fraction > FALX_PLANE_MAX_DISCONNECTED_FRAGMENT_FRACTION:
            return None, np.zeros(shape_zyx, dtype=np.uint8), {
                "reason": "disconnected_midline_plane",
                "input_plane_component_count": input_component_count,
                "plane_component_cell_counts": sorted(
                    (int(size) for size in component_sizes),
                    reverse=True,
                ),
                "discarded_disconnected_fragment_fraction": discarded_fraction,
            }
        grid_valid = grid_labels == retained_label
        warnings.append(
            "理論中線平面已排除少量顱腔邊緣碎片；保留的主區域仍為單一平面。"
        )

    retained_flat = np.flatnonzero(grid_valid.reshape(-1))
    plane_indices = flat_plane_indices[retained_flat]
    plane_mask = np.zeros(shape_zyx, dtype=np.uint8)
    rounded_retained = np.rint(plane_indices).astype(np.int64)
    plane_mask[
        rounded_retained[:, 2],
        rounded_retained[:, 1],
        rounded_retained[:, 0],
    ] = 1

    retained_grid_indices = np.full(
        first_grid.shape + (3,),
        np.nan,
        dtype=np.float64,
    )
    retained_grid_indices.reshape(-1, 3)[retained_flat] = plane_indices
    for grid_axis in range(2):
        first_slices = [slice(None), slice(None)]
        second_slices = [slice(None), slice(None)]
        first_slices[grid_axis] = slice(0, -1)
        second_slices[grid_axis] = slice(1, None)
        pair_valid = (
            grid_valid[tuple(first_slices)]
            & grid_valid[tuple(second_slices)]
        )
        starts = retained_grid_indices[tuple(first_slices)][pair_valid]
        ends = retained_grid_indices[tuple(second_slices)][pair_valid]
        for start, end in zip(starts, ends):
            if np.sum(np.abs(np.rint(end) - np.rint(start))) > 1:
                _write_index_line(plane_mask, start, end)

    component_count = int(ndi_label(plane_mask > 0)[1])
    if component_count != 1:
        return None, np.zeros(shape_zyx, dtype=np.uint8), {
            "reason": "disconnected_midline_plane",
            "plane_component_count": component_count,
            "input_plane_component_count": input_component_count,
        }

    plane = {
        "normal_physical_xyz": plane_geometry["normal"].tolist(),
        "anchor_physical_xyz": plane_geometry["anchor"].tolist(),
        "dominant_index_axis": dominant_axis,
        "display_extent": "skull_physical_bounds_intersected_with_ct",
    }
    return plane, plane_mask, {
        "reason": None,
        "plane_component_count": component_count,
        "input_plane_component_count": input_component_count,
        "discarded_disconnected_fragment_cell_count": discarded_cell_count,
        "discarded_disconnected_fragment_fraction": discarded_fraction,
        "plane_sample_point_count": int(len(plane_indices)),
        "dominant_index_axis": dominant_axis,
        "plane_thresholds": _falx_plane_thresholds(),
        "warnings": warnings,
    }


def fit_theoretical_midline_plane(
    venous_sinuses_mask,
    skull_mask,
    *,
    reference_image=None,
    voxel_spacing=None,
):
    """Fit a fail-closed, completely flat 3D plane from falx-like support."""
    venous = np.asarray(venous_sinuses_mask) > 0
    skull = np.asarray(skull_mask) > 0
    if venous.ndim != 3 or skull.ndim != 3:
        raise ValueError("venous_sinuses_mask and skull_mask must be three-dimensional")
    if venous.shape != skull.shape:
        raise ValueError("venous sinuses and skull masks must have matching geometry")
    _validate_reference_size(venous.shape, reference_image, "venous sinuses mask")
    image = _make_image_from_array(
        np.zeros(venous.shape, dtype=np.uint8),
        voxel_spacing=voxel_spacing,
        reference_image=reference_image,
    )
    empty_mask = np.zeros(venous.shape, dtype=np.uint8)
    base_status = {
        "available": False,
        "status": "unavailable",
        "version": FALX_PLANE_VERSION,
        "source": "totalsegmentator_venous_sinuses_dural_folds_falx_proxy",
        "reason": None,
        "warnings": [],
        "plane_thresholds": _falx_plane_thresholds(),
    }
    if not np.any(skull):
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {**base_status, "reason": "missing_skull_mask"},
        }
    if not np.any(venous):
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {**base_status, "reason": "missing_venous_sinuses_mask"},
        }

    _venous_indices, venous_points = _mask_points_in_physical_space(venous, image)
    _skull_indices, skull_points = _mask_points_in_physical_space(skull, image)
    skull_left = float(np.percentile(skull_points[:, 0], 2.0))
    skull_right = float(np.percentile(skull_points[:, 0], 98.0))
    skull_centre_x = (skull_left + skull_right) / 2.0
    skull_width_mm = skull_right - skull_left
    corridor_half_width_mm = max(
        FALX_CENTRAL_CORRIDOR_MIN_HALF_WIDTH_MM,
        FALX_CENTRAL_CORRIDOR_WIDTH_FRACTION * skull_width_mm,
    )
    central_points = venous_points[
        np.abs(venous_points[:, 0] - skull_centre_x) <= corridor_half_width_mm
    ]
    if len(central_points) < FALX_MIN_SUPPORT_POINTS:
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": "insufficient_central_falx_support",
                "support_point_count": int(len(central_points)),
                "corridor_half_width_mm": float(corridor_half_width_mm),
            },
        }

    continuous_points, balanced_points, continuity = _continuous_falx_support(
        central_points,
        reference_x=skull_centre_x,
    )
    if (
        len(continuous_points) < FALX_MIN_SUPPORT_POINTS
        or len(balanced_points) < FALX_MIN_BALANCED_POINTS
    ):
        insufficient_reason = (
            "ambiguous_lateral_falx_support"
            if continuity.get("ambiguous_lateral_bin_count", 0)
            else "insufficient_continuous_falx_support"
        )
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": insufficient_reason,
                "support_point_count": int(len(central_points)),
                **continuity,
            },
        }
    robust_fit = _robust_sagittal_plane_fit(balanced_points)
    if robust_fit is None:
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": "insufficient_balanced_falx_support",
                "support_point_count": int(len(central_points)),
                "balanced_point_count": int(len(balanced_points)),
            },
        }

    normal = robust_fit["normal"]
    anchor = robust_fit["anchor"]
    inliers = robust_fit["inliers"]
    residuals = robust_fit["residuals"]
    inlier_points = balanced_points[inliers]
    inlier_count = int(len(inlier_points))
    inlier_fraction = float(inlier_count / max(len(balanced_points), 1))
    ap_span_mm = float(np.ptp(np.percentile(inlier_points[:, 1], [2.0, 98.0])))
    si_span_mm = float(np.ptp(np.percentile(inlier_points[:, 2], [2.0, 98.0])))
    residual_inliers = residuals[inliers]
    residual_median_mm = float(np.median(residual_inliers))
    residual_p95_mm = float(np.percentile(residual_inliers, 95.0))
    raw_residuals = np.abs((continuous_points - anchor) @ normal)
    raw_residual_median_mm = float(np.median(raw_residuals))
    raw_residual_p95_mm = float(np.percentile(raw_residuals, 95.0))
    raw_inlier_fraction = float(
        np.mean(raw_residuals <= FALX_RAW_SUPPORT_DISTANCE_MM)
    )
    singular_values = robust_fit["singular_values"]
    surface_rank_ratio = float(
        singular_values[1] / max(float(singular_values[0]), 1e-9)
    )

    quality = {
        "support_point_count": int(len(central_points)),
        "balanced_point_count": int(len(balanced_points)),
        "continuous_component_count": continuity["component_count"],
        "continuous_support_fraction": continuity["selected_support_fraction"],
        "lateral_branch_rejected_point_count": continuity.get(
            "lateral_branch_rejected_point_count",
            0,
        ),
        "lateral_branch_affected_bin_count": continuity.get(
            "lateral_branch_affected_bin_count",
            0,
        ),
        "ambiguous_lateral_bin_count": continuity.get(
            "ambiguous_lateral_bin_count",
            0,
        ),
        "ambiguous_lateral_rejected_point_count": continuity.get(
            "ambiguous_lateral_rejected_point_count",
            0,
        ),
        "inlier_count": inlier_count,
        "inlier_fraction": inlier_fraction,
        "anterior_posterior_span_mm": ap_span_mm,
        "superior_inferior_span_mm": si_span_mm,
        "residual_median_mm": residual_median_mm,
        "residual_p95_mm": residual_p95_mm,
        "raw_residual_median_mm": raw_residual_median_mm,
        "raw_residual_p95_mm": raw_residual_p95_mm,
        "raw_inlier_fraction": raw_inlier_fraction,
        "raw_inlier_threshold_mm": FALX_RAW_SUPPORT_DISTANCE_MM,
        "surface_rank_ratio": surface_rank_ratio,
        "inlier_threshold_mm": robust_fit["threshold_mm"],
        "corridor_centre_physical_x": skull_centre_x,
        "corridor_half_width_mm": float(corridor_half_width_mm),
        "skull_width_mm": float(skull_width_mm),
    }
    if si_span_mm < FALX_MIN_SI_SPAN_MM:
        reason = "insufficient_superior_inferior_span"
    elif ap_span_mm < FALX_MIN_AP_SPAN_MM:
        reason = "insufficient_anterior_posterior_span"
    elif surface_rank_ratio < FALX_MIN_SURFACE_RANK_RATIO:
        reason = "insufficient_falx_surface_rank"
    elif inlier_fraction < FALX_MIN_INLIER_FRACTION:
        reason = "unstable_falx_plane_inliers"
    elif (
        raw_inlier_fraction < FALX_MIN_RAW_INLIER_FRACTION
        or raw_residual_median_mm > FALX_MAX_RAW_RESIDUAL_MEDIAN_MM
    ):
        reason = "excessive_falx_support_thickness"
    elif normal[0] < 0.70:
        reason = "non_sagittal_falx_plane"
    else:
        reason = None
    if reason:
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {**base_status, "reason": reason, **quality},
        }

    all_point_residuals = np.abs((continuous_points - anchor) @ normal)
    endpoint_support = continuous_points[
        all_point_residuals <= max(robust_fit["threshold_mm"], 1.5)
    ]
    if not len(endpoint_support):
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": "missing_robust_falx_endpoints",
                **quality,
                "endpoint_support_point_count": 0,
            },
        }
    anterior_endpoint, anterior_cap_count = _representative_endpoint(
        endpoint_support,
        anterior=True,
    )
    posterior_endpoint, posterior_cap_count = _representative_endpoint(
        endpoint_support,
        anterior=False,
    )
    if (
        anterior_endpoint is None
        or posterior_endpoint is None
        or anterior_cap_count < FALX_MIN_ENDPOINT_CAP_POINTS
        or posterior_cap_count < FALX_MIN_ENDPOINT_CAP_POINTS
    ):
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": "missing_robust_falx_endpoints",
                **quality,
            },
        }
    endpoint_direction = posterior_endpoint - anterior_endpoint
    endpoint_span_mm = float(np.linalg.norm(endpoint_direction))
    direction_disagreement = float(
        abs(np.dot(normal, endpoint_direction / max(endpoint_span_mm, 1e-9)))
    )
    if endpoint_span_mm < FALX_MIN_AP_SPAN_MM or direction_disagreement > 0.20:
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": "falx_endpoint_plane_direction_conflict",
                **quality,
                "endpoint_span_mm": endpoint_span_mm,
                "endpoint_plane_direction_disagreement": direction_disagreement,
            },
        }

    raw_anterior = venous_points[int(np.argmin(venous_points[:, 1]))]
    raw_posterior = venous_points[int(np.argmax(venous_points[:, 1]))]
    plane, plane_mask, plane_quality = _build_flat_midline_plane(
        venous.shape,
        image,
        normal,
        anchor,
        skull_points,
    )
    if plane is None or not np.any(plane_mask):
        return {
            "plane": None,
            "plane_mask": empty_mask,
            "status": {
                **base_status,
                "reason": plane_quality.get(
                    "reason",
                    "empty_theoretical_midline_plane_mask",
                ),
                **quality,
                **plane_quality,
                "endpoint_span_mm": endpoint_span_mm,
            },
        }

    plane.update({
        "anterior_endpoint_physical_xyz": anterior_endpoint.tolist(),
        "posterior_endpoint_physical_xyz": posterior_endpoint.tolist(),
        "anterior_endpoint_index_xyz": _physical_to_continuous_index(
            anterior_endpoint,
            image,
        ).tolist(),
        "posterior_endpoint_index_xyz": _physical_to_continuous_index(
            posterior_endpoint,
            image,
        ).tolist(),
        "raw_anterior_extreme_physical_xyz": raw_anterior.tolist(),
        "raw_posterior_extreme_physical_xyz": raw_posterior.tolist(),
    })
    return {
        "plane": plane,
        "plane_mask": plane_mask,
        "status": {
            **base_status,
            "available": True,
            "status": "available",
            "reason": None,
            **quality,
            **plane_quality,
            "anterior_cap_point_count": anterior_cap_count,
            "posterior_cap_point_count": posterior_cap_count,
            "endpoint_span_mm": endpoint_span_mm,
            "endpoint_plane_direction_disagreement": direction_disagreement,
            **plane,
        },
    }
def _septum_slice_centres(septum_slice, slice_index, image):
    """Return component centres sampled along patient anterior/posterior rows."""
    centres = []
    labels, component_count = ndi_label(np.asarray(septum_slice) > 0)
    row_resolution_mm = max(min(float(value) for value in image.GetSpacing()[:2]), 1e-3)
    for component_label in range(1, int(component_count) + 1):
        component_yx = np.column_stack(np.where(labels == component_label))
        if not len(component_yx):
            continue
        _indices, physical_points = _slice_indices_to_physical(
            component_yx[:, 1],
            component_yx[:, 0],
            slice_index,
            image,
        )
        patient_y = physical_points[:, 1]
        row_bins = np.rint(
            (patient_y - float(np.min(patient_y))) / row_resolution_mm
        ).astype(np.int64)
        for row_bin in np.unique(row_bins):
            row_points = physical_points[row_bins == row_bin]
            patient_x = row_points[:, 0]
            low_points = row_points[
                np.isclose(patient_x, float(np.min(patient_x)), atol=1e-6)
            ]
            high_points = row_points[
                np.isclose(patient_x, float(np.max(patient_x)), atol=1e-6)
            ]
            centre_physical = (
                np.median(low_points, axis=0) + np.median(high_points, axis=0)
            ) / 2.0
            centre_index = _physical_to_continuous_index(centre_physical, image)
            centre_index[2] = float(slice_index)
            centres.append(centre_index)
    return centres


def measure_midline_shift_to_plane(
    theoretical_plane,
    septum_mask,
    *,
    reference_image=None,
    voxel_spacing=None,
):
    """Measure the maximum 3D normal distance from septum centres to a plane."""
    septum = np.asarray(septum_mask) > 0
    if septum.ndim != 3:
        raise ValueError("septum_mask must be a three-dimensional array")
    _validate_reference_size(septum.shape, reference_image, "septum mask")
    image = _make_image_from_array(
        np.zeros(septum.shape, dtype=np.uint8),
        voxel_spacing=voxel_spacing,
        reference_image=reference_image,
    )
    measurement_mask = np.zeros(septum.shape, dtype=np.uint8)
    components = int(ndi_label(septum)[1]) if np.any(septum) else 0
    slices_with_septum = np.flatnonzero(np.any(septum, axis=(1, 2)))
    fragmented_slice_count = int(
        sum(int(ndi_label(septum[slice_index])[1]) > 1 for slice_index in slices_with_septum)
    )
    slice_thickness_mm = float(image.GetSpacing()[2])
    thick_slice = slice_thickness_mm >= 3.0
    limited_slice_support = thick_slice and len(slices_with_septum) < 5
    warnings = []
    if components > 1:
        warnings.append("透明隔遮罩包含多個不連續區塊；量測仍納入全部區塊。")
    if fragmented_slice_count:
        warnings.append(
            f"{fragmented_slice_count} 張切片的透明隔包含多個分離區塊；量測仍全部納入。"
        )
    if limited_slice_support:
        warnings.append(
            f"厚切影像僅有 {len(slices_with_septum)} 張透明隔切片支撐；最大值僅作實際合理性參考。"
        )
    quality = {
        "septum_component_count": components,
        "fragmented_septum": components > 1,
        "fragmented_septum_in_slice": fragmented_slice_count > 0,
        "fragmented_slice_count": fragmented_slice_count,
        "septum_slice_count": int(len(slices_with_septum)),
        "slice_thickness_mm": slice_thickness_mm,
        "thick_slice": thick_slice,
        "limited_slice_support": limited_slice_support,
        "warnings": warnings,
    }

    try:
        normal = np.asarray(theoretical_plane["normal_physical_xyz"], dtype=np.float64)
        anchor = np.asarray(theoretical_plane["anchor_physical_xyz"], dtype=np.float64)
        if normal.shape != (3,) or anchor.shape != (3,):
            raise ValueError
        if not (np.all(np.isfinite(normal)) and np.all(np.isfinite(anchor))):
            raise ValueError
        normal_norm = float(np.linalg.norm(normal))
        if normal_norm <= 1e-9:
            raise ValueError
        normal = normal / normal_norm
        if normal[0] < 0:
            normal = -normal
    except (KeyError, TypeError, ValueError):
        return {
            "measurement_mask": measurement_mask,
            "status": {
                "available": False,
                "status": "unavailable",
                "reason": "invalid_theoretical_midline_plane",
                "valid_point_count": 0,
                **quality,
            },
        }

    observations = []
    for slice_index in slices_with_septum:
        for centre_index in _septum_slice_centres(
            septum[slice_index],
            int(slice_index),
            image,
        ):
            point_physical = _continuous_index_to_physical(centre_index, image)
            signed_distance_mm = float(np.dot(normal, point_physical - anchor))
            projection_physical = point_physical - signed_distance_mm * normal
            if signed_distance_mm > 1e-9:
                direction = "left"
            elif signed_distance_mm < -1e-9:
                direction = "right"
            else:
                direction = "midline"
            observations.append({
                "distance_mm": abs(signed_distance_mm),
                "signed_distance_mm": signed_distance_mm,
                "direction": direction,
                "slice_index": int(slice_index),
                "point_index": centre_index,
                "point_physical": point_physical,
                "projection_physical": projection_physical,
                "projection_index": _physical_to_continuous_index(projection_physical, image),
            })

    if not observations:
        return {
            "measurement_mask": measurement_mask,
            "status": {
                "available": False,
                "status": "unavailable",
                "reason": "no_valid_septum_midline_observations",
                "valid_point_count": 0,
                **quality,
            },
        }

    maximum = max(observations, key=lambda item: item["distance_mm"])
    measurement_mask |= _line_mask_between_points(
        septum.shape,
        maximum["projection_index"],
        maximum["point_index"],
    ).astype(np.uint8)
    distances = np.asarray(
        [observation["distance_mm"] for observation in observations],
        dtype=np.float64,
    )
    return {
        "measurement_mask": measurement_mask,
        "status": {
            "available": True,
            "status": "available",
            "reason": None,
            "max_distance_mm": maximum["distance_mm"],
            "maximum_distance_mm": maximum["distance_mm"],
            "signed_distance_mm": maximum["signed_distance_mm"],
            "direction": maximum["direction"],
            "source_slice_index": maximum["slice_index"],
            "max_point_index_xyz": maximum["point_index"].tolist(),
            "projection_point_index_xyz": maximum["projection_index"].tolist(),
            "max_point_physical_xyz": maximum["point_physical"].tolist(),
            "projection_point_physical_xyz": maximum["projection_physical"].tolist(),
            "median_distance_mm": float(np.median(distances)),
            "p95_distance_mm": float(np.percentile(distances, 95.0)),
            "valid_point_count": int(len(observations)),
            "valid_slice_count": int(len({item["slice_index"] for item in observations})),
            "plane_normal_physical_xyz": normal.tolist(),
            "plane_anchor_physical_xyz": anchor.tolist(),
            **quality,
        },
    }


def measure_midline_shift(
    theoretical_lines,
    septum_mask,
    *,
    reference_image=None,
    voxel_spacing=None,
):
    """Measure the largest physical-space normal distance to the septum centreline.

    ``theoretical_lines`` contains axial-slice bony landmark endpoints in continuous
    image index coordinates. Positive signed distance is patient-left in LPS space.
    """
    septum = np.asarray(septum_mask) > 0
    if septum.ndim != 3:
        raise ValueError("septum_mask must be a three-dimensional array")
    _validate_reference_size(septum.shape, reference_image, "septum mask")
    image = _make_image_from_array(
        np.zeros(septum.shape, dtype=np.uint8),
        voxel_spacing=voxel_spacing,
        reference_image=reference_image,
    )
    components = int(ndi_label(septum)[1]) if np.any(septum) else 0
    slices_with_septum = np.flatnonzero(np.any(septum, axis=(1, 2)))
    fragmented_slice_count = int(
        sum(int(ndi_label(septum[slice_index])[1]) > 1 for slice_index in slices_with_septum)
    )
    slice_thickness_mm = float(image.GetSpacing()[2])
    thick_slice = slice_thickness_mm >= 3.0
    limited_slice_support = thick_slice and len(slices_with_septum) < 5
    warnings = []
    if components > 1:
        warnings.append("透明隔遮罩包含多個不連續區塊；量測仍納入全部區塊。")
    if fragmented_slice_count:
        warnings.append(
            f"{fragmented_slice_count} 張切片的透明隔包含多個分離區塊；量測仍全部納入。"
        )
    if limited_slice_support:
        warnings.append(
            f"厚切影像僅有 {len(slices_with_septum)} 張透明隔切片支撐；最大值僅作實際合理性參考。"
        )

    lines_by_slice = {}
    invalid_line_count = 0
    for line in theoretical_lines or []:
        try:
            if isinstance(line, BonyMidlineLine):
                slice_index = int(line.slice_index)
                anterior = np.asarray(line.anterior_index_xyz, dtype=np.float64)
                posterior = np.asarray(line.posterior_index_xyz, dtype=np.float64)
            else:
                slice_index = int(line["slice_index"])
                anterior = np.asarray(line["anterior_index_xyz"], dtype=np.float64)
                posterior = np.asarray(line["posterior_index_xyz"], dtype=np.float64)
            if anterior.shape != (3,) or posterior.shape != (3,):
                raise ValueError("landmark endpoints must contain x, y and z")
            if not (0 <= slice_index < septum.shape[0]):
                raise ValueError("slice index is outside the septum volume")
            lines_by_slice[slice_index] = (anterior, posterior)
        except (KeyError, TypeError, ValueError):
            invalid_line_count += 1

    measurement_mask = np.zeros(septum.shape, dtype=bool)
    observations = []
    skipped_missing_line = 0
    for slice_index in slices_with_septum:
        endpoints = lines_by_slice.get(int(slice_index))
        if endpoints is None:
            skipped_missing_line += 1
            continue
        anterior_index, posterior_index = endpoints
        anterior_physical = _continuous_index_to_physical(anterior_index, image)
        posterior_physical = _continuous_index_to_physical(posterior_index, image)
        line_vector = posterior_physical - anterior_physical
        denominator = float(np.dot(line_vector, line_vector))
        if denominator <= 1e-9:
            invalid_line_count += 1
            continue
        for centre_index in _septum_slice_centres(
            septum[slice_index],
            int(slice_index),
            image,
        ):
            centre_physical = _continuous_index_to_physical(centre_index, image)
            fraction = float(
                np.dot(centre_physical - anterior_physical, line_vector) / denominator
            )
            projection_physical = anterior_physical + fraction * line_vector
            displacement = centre_physical - projection_physical
            distance_mm = float(np.linalg.norm(displacement))
            patient_left_component = float(displacement[0])
            if patient_left_component > 1e-9:
                direction = "left"
                signed_distance_mm = distance_mm
            elif patient_left_component < -1e-9:
                direction = "right"
                signed_distance_mm = -distance_mm
            else:
                direction = "midline"
                signed_distance_mm = 0.0
            observations.append(
                {
                    "distance_mm": distance_mm,
                    "signed_distance_mm": signed_distance_mm,
                    "direction": direction,
                    "slice_index": int(slice_index),
                    "point_index": centre_index,
                    "point_physical": centre_physical,
                    "projection_physical": projection_physical,
                    "projection_index": _physical_to_continuous_index(
                        projection_physical,
                        image,
                    ),
                }
            )

    if skipped_missing_line:
        warnings.append(
            f"{skipped_missing_line} 張透明隔切片缺少通過品質檢查的逐切片理論中線，已略過。"
        )
    if invalid_line_count:
        warnings.append(f"{invalid_line_count} 條逐切片理論中線幾何無效，已略過。")

    measurement_quality = {
        "septum_component_count": components,
        "fragmented_septum": components > 1,
        "fragmented_septum_in_slice": fragmented_slice_count > 0,
        "fragmented_slice_count": fragmented_slice_count,
        "septum_slice_count": len(slices_with_septum),
        "slice_thickness_mm": slice_thickness_mm,
        "thick_slice": thick_slice,
        "limited_slice_support": limited_slice_support,
        "skipped_slice_count": int(skipped_missing_line),
        "invalid_line_count": int(invalid_line_count),
        "warnings": warnings,
    }
    unavailable_status = {
        "available": False,
        "status": "unavailable",
        "reason": "no_valid_septum_midline_observations",
        **measurement_quality,
        "valid_slice_count": 0,
    }
    if not observations:
        return {
            "measurement_mask": measurement_mask.astype(np.uint8),
            "status": unavailable_status,
        }

    maximum = max(observations, key=lambda item: item["distance_mm"])
    measurement_mask |= _line_mask_between_points(
        septum.shape,
        maximum["projection_index"],
        maximum["point_index"],
    )
    distances = np.asarray(
        [observation["distance_mm"] for observation in observations],
        dtype=np.float64,
    )
    valid_slices = {observation["slice_index"] for observation in observations}
    status = {
        "available": True,
        "status": "available",
        "reason": None,
        "max_distance_mm": maximum["distance_mm"],
        "maximum_distance_mm": maximum["distance_mm"],
        "signed_distance_mm": maximum["signed_distance_mm"],
        "direction": maximum["direction"],
        "source_slice_index": maximum["slice_index"],
        "max_point_index_xyz": maximum["point_index"].tolist(),
        "projection_point_index_xyz": maximum["projection_index"].tolist(),
        "max_point_physical_xyz": maximum["point_physical"].tolist(),
        "projection_point_physical_xyz": maximum["projection_physical"].tolist(),
        "median_distance_mm": float(np.median(distances)),
        "p95_distance_mm": float(np.percentile(distances, 95)),
        **measurement_quality,
        "valid_slice_count": len(valid_slices),
    }
    return {
        "measurement_mask": measurement_mask.astype(np.uint8),
        "status": status,
    }


def _extract_masks_from_outputs(manifest, reference_image, original_shape):
    extracted = {}
    if "brain_skull" in manifest.get("outputs", {}):
        brain_skull = _read_label_array(
            manifest["outputs"]["brain_skull"],
            reference_image=reference_image,
            expected_shape=original_shape,
        )
        brain = np.isin(brain_skull, TOTAL_LABELS["brain"])
        model_skull = np.isin(brain_skull, TOTAL_LABELS["skull"])
        skull = model_skull
        if not np.any(model_skull):
            labels = sorted(int(value) for value in np.unique(brain_skull) if int(value) > 0)
            if labels:
                skull = brain_skull == labels[-1]
        extracted["_intracranial_brain"] = brain.astype(np.uint8)
        extracted["_intracranial_skull"] = model_skull.astype(np.uint8)
        extracted["skull"] = skull.astype(np.uint8)

    if "ventricle_parts" in manifest.get("outputs", {}):
        ventricles = _read_label_array(
            manifest["outputs"]["ventricle_parts"],
            reference_image=reference_image,
            expected_shape=original_shape,
        )
        for key, labels in VENTRICLE_PART_LABELS.items():
            extracted[key] = np.isin(ventricles, labels).astype(np.uint8)

    if "brain_structures" in manifest.get("outputs", {}):
        brain_structures = _read_label_array(
            manifest["outputs"]["brain_structures"],
            reference_image=reference_image,
            expected_shape=original_shape,
        )
        for key, labels in BRAIN_STRUCTURE_LABELS.items():
            extracted[key] = np.isin(brain_structures, labels).astype(np.uint8)
    return extracted


def discover_anatomy_assets(project_root, result_dir, source_id=None):
    result_dir = Path(result_dir)
    source_stem = anatomy_source_stem(source_id) if source_id else ""
    runtime = _totalseg_runtime_status(project_root)

    masks = []
    for path in _iter_clean_files(result_dir, (".nii", ".nii.gz")) or []:
        normalized_name = _safe_name(path.name)
        if source_stem and source_stem not in normalized_name:
            continue
        structure = _match_structure(path)
        if not structure:
            continue
        fallback_prefix = f"anatomy_{_safe_name(CT_SKULL_FALLBACK_MASK_VERSION)}_"
        if structure["key"] == "skull" and normalized_name.startswith(fallback_prefix):
            masks.append(_structure_payload(structure, path, "ct_intensity_fallback"))
            continue
        supported_prefixes = tuple(
            f"anatomy_{_safe_name(version)}_"
            for version in _mask_versions_for_structure(structure)
        )
        if not normalized_name.startswith(supported_prefixes):
            continue
        masks.append(_structure_payload(structure, path, "saved_totalseg_mask"))
    masks.sort(key=lambda item: item["path"].stat().st_mtime if item.get("path") else 0, reverse=True)

    pseudo_weights = []
    if runtime["local_source_available"]:
        for task in ("total", "ventricle_parts", "brain_structures"):
            pseudo_weights.append({
                "key": task,
                "name": f"TotalSegmentator {task}",
                "english_name": f"TotalSegmentator {task}",
                "path": Path(runtime["totalseg_root"]),
                "task": task,
                "asset_source": "totalsegmentator_source",
            })

    return {
        "weights": pseudo_weights,
        "masks": masks,
        "total_segmentator_dir": Path(runtime["totalseg_root"]),
        "expected": [
            {
                "key": structure["key"],
                "name": structure["name"],
                "english_name": structure["english_name"],
                "aliases": structure["aliases"],
                "task": structure["task"],
            }
            for structure in ANATOMY_STRUCTURES
            if not structure.get("retired")
        ],
        "runtime": runtime,
    }


def get_anatomy_runtime_status(project_root, result_dir, source_id=None):
    assets = discover_anatomy_assets(project_root, result_dir, source_id=source_id)
    runtime = assets["runtime"]
    return {
        "enabled": bool(runtime["local_source_available"]),
        "engine": "TotalSegmentator",
        "mask_version": ANATOMY_MASK_VERSION,
        "skull_mask_version": SKULL_MASK_VERSION,
        "midline_derived_mask_version": MIDLINE_DERIVED_MASK_VERSION,
        "mask_files_found": len(assets["masks"]),
        "weight_files_found": len(assets["weights"]),
        "model_weights_found": len(assets["weights"]),
        "expected_weight_files": 3,
        "missing_weight_files": [] if runtime["local_source_available"] else ["TotalSegmentator-master"],
        "tensorflow_available": False,
        "external_tensorflow_available": runtime["runtime_available"],
        "external_tensorflow": runtime,
        "total_segmentator_available": runtime["runtime_available"],
        "total_segmentator_dir": str(assets["total_segmentator_dir"]),
        "expected_structures": assets["expected"],
        "message": (
            "TotalSegmentator \u53ef\u7528"
            if runtime["runtime_available"]
            else "TotalSegmentator \u5c1a\u672a\u5b89\u88dd\u5b8c\u6574\u6216\u7f3a\u5c11\u4f9d\u8cf4"
        ),
        "notes": [
            f"\u7f3a\u5c11 Python \u5957\u4ef6\uff1a{', '.join(runtime['missing_modules'])}"
            if runtime["missing_modules"]
            else ""
        ],
    }


def build_anatomy_masks(
    original_array,
    source_id,
    project_root,
    result_dir,
    voxel_spacing=None,
    reference_image=None,
    include_skull=True,
    hemorrhage_mask=None,
    totalseg_runner=None,
):
    original_shape = tuple(np.asarray(original_array).shape)
    target_image = _make_image_from_array(
        original_array,
        voxel_spacing=voxel_spacing,
        reference_image=reference_image,
    )
    intracranial_brain_mask = None
    intracranial_skull_mask = None
    intracranial_geometry_mismatch = False
    intracranial_source_paths = {
        "brain": _intracranial_source_mask_path(
            result_dir,
            source_id,
            "brain_source",
        ),
        "skull": _intracranial_source_mask_path(
            result_dir,
            source_id,
            "skull_source",
        ),
    }
    for key, path in intracranial_source_paths.items():
        if not path.exists():
            continue
        try:
            source_image = _read_sitk_image_ascii_safe(path)
            if not _same_image_geometry(source_image, target_image):
                intracranial_geometry_mismatch = True
                continue
            mask = _read_mask(
                path,
                reference_image=target_image,
                expected_shape=original_shape,
            )
            if not np.any(mask):
                continue
            if key == "brain":
                intracranial_brain_mask = mask
            else:
                intracranial_skull_mask = mask
        except Exception:
            intracranial_geometry_mismatch = True
    assets = discover_anatomy_assets(project_root, result_dir, source_id=source_id)
    runtime = assets["runtime"]
    runner = totalseg_runner or _run_totalseg_worker
    masks_by_key = {}
    midline_geometry_mismatch_keys = set()
    notes = []
    requested_structures = [
        structure
        for structure in ANATOMY_STRUCTURES
        if not structure.get("retired")
        and (include_skull or structure["key"] != "skull")
    ]
    requested_keys = {structure["key"] for structure in requested_structures}
    dependency_keys = set()
    if requested_keys & {"theoretical_midline_plane", "midline_shift_measurement"}:
        dependency_keys.add("skull")
    load_keys = requested_keys | dependency_keys

    for item in assets["masks"]:
        key = item["key"]
        if key not in load_keys:
            continue
        if key in masks_by_key:
            continue
        try:
            if key in {"skull", "venous_sinuses", "septum_pellucidum"}:
                source_mask_image = _read_sitk_image_ascii_safe(item["path"])
                if not _same_image_geometry(source_mask_image, target_image):
                    midline_geometry_mismatch_keys.add(key)
            mask = _read_mask(
                item["path"],
                reference_image=target_image,
                expected_shape=original_shape,
            )
            if not np.any(mask):
                notes.append(f"{item['path'].name} \u662f\u7a7a\u906e\u7f69\uff0c\u5df2\u7565\u904e\u3002")
                continue
            masks_by_key[key] = {
                **item,
                "source": item.get("asset_source", "saved_totalseg_mask"),
                "mask_array": mask,
            }
        except Exception as exc:
            notes.append(f"\u8b80\u53d6 {item['path'].name} \u5931\u6557\uff1a{exc}")

    missing_keys = load_keys - set(masks_by_key)
    tasks_to_run = set()
    if missing_keys & {"ventricle_l", "ventricle_r", "third_ventricle", "fourth_ventricle"}:
        tasks_to_run.add("ventricle_parts")
    if "skull" in missing_keys:
        tasks_to_run.add("brain_skull")
    if missing_keys & set(BRAIN_STRUCTURE_LABELS):
        tasks_to_run.add("brain_structures")
    if intracranial_brain_mask is None or intracranial_skull_mask is None:
        tasks_to_run.add("brain_skull")

    if tasks_to_run:
        ordered_tasks = [task for task in TOTALSEG_TASK_ORDER if task in tasks_to_run]
        if totalseg_runner is None and not runtime["runtime_available"]:
            missing = ", ".join(runtime["missing_modules"]) or "unknown"
            notes.append(f"TotalSegmentator \u5c1a\u4e0d\u53ef\u57f7\u884c\uff0c\u7f3a\u5c11\uff1a{missing}")
        else:
            with tempfile.TemporaryDirectory(prefix="braining_totalseg_") as temp_dir_name:
                temp_dir = Path(temp_dir_name)
                input_path = temp_dir / "input.nii.gz"
                _write_sitk_image_ascii_safe(target_image, input_path)
                try:
                    manifest = runner(input_path, temp_dir, project_root, ordered_tasks)
                except Exception as exc:
                    manifest = {
                        "status": "error",
                        "outputs": {},
                        "errors": {task: str(exc) for task in ordered_tasks},
                        "notes": [],
                    }
                output_geometry_dependencies = {
                    "brain_skull": {"skull"},
                    "brain_structures": {"venous_sinuses", "septum_pellucidum"},
                }
                for output_key, dependency_mask_keys in output_geometry_dependencies.items():
                    output_path = manifest.get("outputs", {}).get(output_key)
                    if not output_path:
                        continue
                    try:
                        output_image = _read_sitk_image_ascii_safe(output_path)
                        if not _same_image_geometry(output_image, target_image):
                            midline_geometry_mismatch_keys.update(dependency_mask_keys)
                            if output_key == "brain_skull":
                                intracranial_geometry_mismatch = True
                        elif output_key == "brain_skull":
                            midline_geometry_mismatch_keys.discard("skull")
                            intracranial_geometry_mismatch = False
                    except Exception:
                        midline_geometry_mismatch_keys.update(dependency_mask_keys)
                        if output_key == "brain_skull":
                            intracranial_geometry_mismatch = True
                extracted = _extract_masks_from_outputs(manifest, target_image, original_shape)
                for key, mask in extracted.items():
                    if key in {"_intracranial_brain", "_intracranial_skull"}:
                        if "skull" in midline_geometry_mismatch_keys:
                            continue
                        internal_key = "brain" if key.endswith("brain") else "skull"
                        internal_mask = np.asarray(mask > 0, dtype=np.uint8)
                        if not np.any(internal_mask):
                            continue
                        saved_path = _save_mask(
                            internal_mask,
                            intracranial_source_paths[internal_key],
                            voxel_spacing=voxel_spacing,
                            reference_image=target_image,
                        )
                        if saved_path:
                            intracranial_geometry_mismatch = False
                            if internal_key == "brain":
                                intracranial_brain_mask = internal_mask
                            else:
                                intracranial_skull_mask = internal_mask
                        continue
                    if key not in missing_keys:
                        continue
                    geometry_mismatched = key in midline_geometry_mismatch_keys
                    if geometry_mismatched and key != "venous_sinuses":
                        notes.append(
                            f"{key} 的 TotalSegmentator 輸出與來源 CT 幾何不一致，未保存或納入量測。"
                        )
                        continue
                    structure = _structure_by_key(key)
                    if not structure:
                        continue
                    if key in BRAIN_STRUCTURE_LABELS:
                        mask = np.asarray(mask > 0, dtype=np.uint8)
                    else:
                        mask = _clean_totalseg_mask(mask, key)
                    if not np.any(mask):
                        if key in BRAIN_STRUCTURE_LABELS:
                            notes.append(_brain_structure_label_note(key, has_output=True))
                        else:
                            notes.append(f"{structure['name']} \u6c92\u6709\u7522\u751f\u6709\u6548\u906e\u7f69\u3002")
                        continue
                    saved_path = None
                    asset_source = "totalseg_model"
                    if geometry_mismatched:
                        asset_source = "totalseg_model_resampled_for_display"
                        notes.append(
                            f"{key} 的 TotalSegmentator 輸出與來源 CT 幾何不一致；"
                            "本次只重採樣顯示，不保存或納入理論中線量測。"
                        )
                    else:
                        saved_path = _save_mask(
                            mask,
                            _mask_output_path(result_dir, source_id, structure),
                            voxel_spacing=voxel_spacing,
                            reference_image=target_image,
                        )
                    masks_by_key[key] = {
                        **_structure_payload(structure, saved_path, asset_source),
                        "source": asset_source,
                        "mask_array": mask,
                    }
                for task, error in manifest.get("errors", {}).items():
                    if error:
                        notes.append(f"{task}\uff1a{error}")
                notes.extend(manifest.get("notes", []))
                if (
                    "brain_structures" in ordered_tasks
                    and "brain_structures" not in manifest.get("outputs", {})
                    and "brain_structures" not in manifest.get("errors", {})
                ):
                    for key in sorted(missing_keys & BRAIN_STRUCTURE_LABELS.keys()):
                        notes.append(_brain_structure_label_note(key, has_output=False))

    if "skull" in load_keys and "skull" not in masks_by_key:
        fallback_skull = _build_ct_skull_fallback(original_array)
        if np.any(fallback_skull):
            structure = _structure_by_key("skull")
            saved_path = _save_mask(
                fallback_skull,
                _ct_skull_fallback_output_path(result_dir, source_id),
                voxel_spacing=voxel_spacing,
                reference_image=target_image,
            )
            masks_by_key["skull"] = {
                **_structure_payload(structure, saved_path, "ct_intensity_fallback"),
                "source": "ct_intensity_fallback",
                "mask_array": fallback_skull,
            }
            midline_geometry_mismatch_keys.discard("skull")
            notes.append(
                "TotalSegmentator 未提供有效頭骨遮罩，已改由原始 CT 的高 HU 骨質建立備援頭骨遮罩。"
            )
        else:
            notes.append(
                "TotalSegmentator 未提供有效頭骨遮罩，原始 CT 也無法建立可靠的高 HU 頭骨備援遮罩。"
            )

    restored_ventricle_estimates = _build_blood_restored_ventricle_estimates(
        original_array,
        hemorrhage_mask,
        voxel_spacing,
        target_image,
        source_id,
        project_root,
        result_dir,
        runner,
        runtime_available=bool(runtime["runtime_available"]),
    )
    restored_ventricle_estimate = restored_ventricle_estimates[
        THIRD_FOURTH_VENTRICLE_ESTIMATE_FIELD
    ]
    restored_lateral_ventricle_estimate = restored_ventricle_estimates[
        LATERAL_VENTRICLE_ESTIMATE_FIELD
    ]
    reconstructed_ventricle_union_mask = restored_ventricle_estimates.get(
        "_reconstructed_ventricle_union_mask"
    )
    derived_intracranial = _derive_intracranial_mask(
        intracranial_brain_mask,
        intracranial_skull_mask,
        target_image,
        geometry_mismatch=intracranial_geometry_mismatch,
    )
    intracranial_volume_estimate = _calculate_intracranial_volume_estimate(
        intracranial_brain_mask,
        intracranial_skull_mask,
        reconstructed_ventricle_union_mask,
        target_image,
        restored_ventricle_estimate,
        restored_lateral_ventricle_estimate,
        geometry_mismatch=intracranial_geometry_mismatch,
        derived_intracranial=derived_intracranial,
    )

    def persist_derived_mask(structure_key, mask, source):
        structure = _structure_by_key(structure_key)
        if structure is None or not np.any(mask):
            return None
        existing_item = masks_by_key.get(structure_key)
        existing_path = Path(existing_item.get("path")) if existing_item and existing_item.get("path") else None
        if (
            existing_item
            and existing_path
            and existing_path.exists()
            and np.array_equal(np.asarray(existing_item.get("mask_array")) > 0, np.asarray(mask) > 0)
        ):
            saved_path = existing_path
        else:
            saved_path = _save_mask(
                mask,
                _mask_output_path(result_dir, source_id, structure),
                voxel_spacing=voxel_spacing,
                reference_image=target_image,
            )
        masks_by_key[structure_key] = {
            **_structure_payload(structure, saved_path, source),
            "source": source,
            "mask_array": np.asarray(mask, dtype=np.uint8),
        }
        return masks_by_key[structure_key]

    def discard_derived_mask(structure_key):
        """Remove only this source's current-version generated evidence asset."""
        masks_by_key.pop(structure_key, None)
        structure = _structure_by_key(structure_key)
        if structure is None:
            return
        derived_path = _mask_output_path(result_dir, source_id, structure)
        if derived_path.exists():
            derived_path.unlink()

    restored_mask_specs = {
        "blood_restored_third_ventricle": (11,),
        "blood_restored_fourth_ventricle": (12,),
    }
    lateral_restored_mask_specs = {
        "blood_restored_left_lateral_ventricle": tuple(
            VENTRICLE_PART_LABELS["ventricle_l"]
        ),
        "blood_restored_right_lateral_ventricle": tuple(
            VENTRICLE_PART_LABELS["ventricle_r"]
        ),
    }
    # Remove the retired combined display layer so an older cached file cannot
    # make the two anatomically distinct ventricles look like one split mask.
    discard_derived_mask("blood_restored_third_fourth_ventricles")
    if restored_ventricle_estimate.get("available"):
        created_restored_masks = []
        for restored_mask_key, label_ids in restored_mask_specs.items():
            try:
                restored_ventricle_mask = _load_blood_restored_ventricle_mask(
                    result_dir,
                    source_id,
                    target_image,
                    original_shape,
                    label_ids,
                )
                if persist_derived_mask(
                    restored_mask_key,
                    restored_ventricle_mask,
                    "blood_restored_ct_totalsegmentator",
                ):
                    created_restored_masks.append(
                        _structure_by_key(restored_mask_key)["name"]
                    )
                else:
                    discard_derived_mask(restored_mask_key)
            except Exception as exc:
                discard_derived_mask(restored_mask_key)
                notes.append(
                    f"讀取{_structure_by_key(restored_mask_key)['name']}遮罩失敗：{exc}"
                )
        if created_restored_masks:
            notes.append(
                "已建立血轉水 CT 重新分割的"
                + "、".join(created_restored_masks)
                + "獨立遮罩。"
            )
    else:
        for restored_mask_key in restored_mask_specs:
            discard_derived_mask(restored_mask_key)

    lateral_mask_keys = {
        *lateral_restored_mask_specs,
        "blood_restored_lateral_ventricle_hemorrhage",
    }
    if restored_lateral_ventricle_estimate.get("available"):
        created_lateral_masks = []
        lateral_union = np.zeros(original_shape, dtype=bool)
        for restored_mask_key, label_ids in lateral_restored_mask_specs.items():
            try:
                restored_lateral_mask = _load_blood_restored_ventricle_mask(
                    result_dir,
                    source_id,
                    target_image,
                    original_shape,
                    label_ids,
                )
                if persist_derived_mask(
                    restored_mask_key,
                    restored_lateral_mask,
                    "blood_restored_ct_totalsegmentator",
                ):
                    lateral_union |= np.asarray(restored_lateral_mask) > 0
                    created_lateral_masks.append(
                        _structure_by_key(restored_mask_key)["name"]
                    )
                else:
                    discard_derived_mask(restored_mask_key)
            except Exception as exc:
                discard_derived_mask(restored_mask_key)
                notes.append(
                    f"讀取{_structure_by_key(restored_mask_key)['name']}遮罩失敗：{exc}"
                )
        lateral_hemorrhage = lateral_union & (np.asarray(hemorrhage_mask) > 0)
        if persist_derived_mask(
            "blood_restored_lateral_ventricle_hemorrhage",
            lateral_hemorrhage,
            "hemorrhage_blood_restored_lateral_ventricle_intersection",
        ):
            created_lateral_masks.append(
                _structure_by_key(
                    "blood_restored_lateral_ventricle_hemorrhage"
                )["name"]
            )
        else:
            discard_derived_mask("blood_restored_lateral_ventricle_hemorrhage")
        if created_lateral_masks:
            notes.append(
                "已建立血轉水 CT 重新分割的"
                + "、".join(created_lateral_masks)
                + "獨立遮罩。"
            )
    else:
        for restored_mask_key in lateral_mask_keys:
            discard_derived_mask(restored_mask_key)

    fitted_midline = None
    midline_status = {
        "available": False,
        "status": "unavailable",
        "reason": "missing_skull_mask",
        "version": FALX_PLANE_VERSION,
        "warnings": [],
    }
    skull_mask = masks_by_key.get("skull", {}).get("mask_array")
    venous_mask = masks_by_key.get("venous_sinuses", {}).get("mask_array")
    septum_mask = masks_by_key.get("septum_pellucidum", {}).get("mask_array")
    if midline_geometry_mismatch_keys:
        discard_derived_mask("theoretical_midline_plane")
        discard_derived_mask("midline_shift_measurement")
        midline_status = {
            **midline_status,
            "reason": "input_geometry_mismatch",
            "geometry_mismatch_keys": sorted(midline_geometry_mismatch_keys),
        }
    elif skull_mask is None:
        discard_derived_mask("theoretical_midline_plane")
        discard_derived_mask("midline_shift_measurement")
    elif venous_mask is None:
        discard_derived_mask("theoretical_midline_plane")
        discard_derived_mask("midline_shift_measurement")
        midline_status = {
            **midline_status,
            "reason": "missing_venous_sinuses_mask",
        }
    else:
        fitted_midline = fit_theoretical_midline_plane(
            venous_mask,
            skull_mask,
            reference_image=target_image,
            voxel_spacing=voxel_spacing,
        )
        plane_status = fitted_midline["status"]
        plane_mask = fitted_midline["plane_mask"] > 0
        if plane_status.get("available") and np.any(plane_mask):
            persist_derived_mask(
                "theoretical_midline_plane",
                plane_mask,
                "automatic_falx_proxy_plane",
            )
        else:
            discard_derived_mask("theoretical_midline_plane")

        if not plane_status.get("available"):
            discard_derived_mask("midline_shift_measurement")
            midline_status = {
                **midline_status,
                **plane_status,
                "theoretical_midline_plane": plane_status,
            }
        elif septum_mask is None:
            discard_derived_mask("midline_shift_measurement")
            midline_status = {
                **midline_status,
                "reason": "missing_septum_pellucidum_mask",
                "warnings": list(plane_status.get("warnings") or []),
                "theoretical_midline_plane": plane_status,
            }
        else:
            measured_shift = measure_midline_shift_to_plane(
                fitted_midline["plane"],
                septum_mask,
                reference_image=target_image,
                voxel_spacing=voxel_spacing,
            )
            measurement_mask = measured_shift["measurement_mask"] > 0
            if np.any(measurement_mask):
                measurement_mask = binary_dilation(
                    measurement_mask,
                    structure=np.ones((1, 3, 3), dtype=bool),
                    iterations=1,
                )
                persist_derived_mask(
                    "midline_shift_measurement",
                    measurement_mask,
                    "maximum_septum_plane_normal_distance",
                )
            else:
                discard_derived_mask("midline_shift_measurement")
            midline_status = {
                **measured_shift["status"],
                "version": FALX_PLANE_VERSION,
                "warnings": [
                    *list(plane_status.get("warnings") or []),
                    *list(measured_shift["status"].get("warnings") or []),
                ],
                "theoretical_midline_plane": plane_status,
            }

    evans_result = {
        "estimate": _evans_index_unavailable("missing_theoretical_midline_plane"),
        "anterior_horn_measurement_mask": np.zeros(original_shape, dtype=np.uint8),
        "intracranial_width_measurement_mask": np.zeros(original_shape, dtype=np.uint8),
    }
    if not restored_lateral_ventricle_estimate.get("available"):
        evans_result["estimate"] = _evans_index_unavailable(
            restored_lateral_ventricle_estimate.get("reason")
            or "missing_reconstructed_lateral_ventricle"
        )
    elif not derived_intracranial.get("available"):
        evans_result["estimate"] = _evans_index_unavailable(
            derived_intracranial.get("reason") or "missing_intracranial_mask"
        )
    elif not fitted_midline or not fitted_midline.get("status", {}).get("available"):
        evans_result["estimate"] = _evans_index_unavailable(
            (fitted_midline or {}).get("status", {}).get("reason")
            or "missing_theoretical_midline_plane"
        )
    else:
        evans_result = calculate_evans_index_estimate(
            restored_ventricle_estimates.get(
                "_reconstructed_left_lateral_ventricle_mask"
            ),
            restored_ventricle_estimates.get(
                "_reconstructed_right_lateral_ventricle_mask"
            ),
            derived_intracranial["mask"],
            {
                **fitted_midline["plane"],
                "version": FALX_PLANE_VERSION,
            },
            reference_image=target_image,
        )

    evans_index_estimate = evans_result["estimate"]
    evans_measurement_specs = {
        "evans_anterior_horn_measurement": (
            evans_result["anterior_horn_measurement_mask"],
            "same_slice_reconstructed_anterior_horn_width",
        ),
        "evans_intracranial_width_measurement": (
            evans_result["intracranial_width_measurement_mask"],
            "same_slice_intracranial_maximum_width",
        ),
    }
    if evans_index_estimate.get("available"):
        for structure_key, (measurement_mask, source) in evans_measurement_specs.items():
            if persist_derived_mask(structure_key, measurement_mask, source):
                continue
            discard_derived_mask(structure_key)
    else:
        for structure_key in evans_measurement_specs:
            discard_derived_mask(structure_key)

    missing_after_run = [
        structure["name"]
        for structure in requested_structures
        if structure["key"] not in masks_by_key and not structure.get("derived")
    ]
    output_masks_by_key = {
        key: item
        for key, item in masks_by_key.items()
        if include_skull or key != "skull"
    }
    status = get_anatomy_runtime_status(project_root, result_dir, source_id=source_id)
    status.update({
        "enabled": bool(output_masks_by_key),
        "deferred": False,
        "structures_found": len(output_masks_by_key),
        "structures_rendered": 0,
        "missing_structures": missing_after_run,
        "third_fourth_ventricle_volume_estimate": restored_ventricle_estimate,
        "lateral_ventricle_volume_estimate": restored_lateral_ventricle_estimate,
        INTRACRANIAL_VOLUME_ESTIMATE_FIELD: intracranial_volume_estimate,
        EVANS_INDEX_ESTIMATE_FIELD: evans_index_estimate,
        "midline_shift": midline_status,
        "notes": [note for note in notes if note],
        "message": (
            "\u5df2\u5efa\u7acb TotalSegmentator \u89e3\u5256\u906e\u7f69"
            if output_masks_by_key
            else "\u6c92\u6709\u7522\u751f\u53ef\u986f\u793a\u7684\u89e3\u5256\u906e\u7f69"
        ),
    })
    return list(output_masks_by_key.values()), status
