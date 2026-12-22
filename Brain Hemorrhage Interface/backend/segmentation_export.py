"""Persist one current set of research masks independently of the web case library."""

from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time

import numpy as np
import SimpleITK as sitk

import anatomy_pipeline as anatomy

EXPORT_VERSION = "segmentation-export-v5-standalone"
PARTS = ("left_lateral_ventricle", "right_lateral_ventricle", "third_ventricle", "fourth_ventricle")
ORIGINAL = {
    "original_left_lateral_ventricle": "ventricle_l",
    "original_right_lateral_ventricle": "ventricle_r",
    "original_third_ventricle": "third_ventricle",
    "original_fourth_ventricle": "fourth_ventricle",
    "septum_pellucidum": "septum_pellucidum",
    "venous_sinuses": "venous_sinuses",
    "skull": "skull",
}
MARKERS = {
    "theoretical_midline_plane": "theoretical_midline_plane",
    "max_septum_shift_measurement": "midline_shift_measurement",
    "evans_frontal_horn_width_measurement": "evans_anterior_horn_measurement",
    "evans_intracranial_width_measurement": "evans_intracranial_width_measurement",
}
EXPECTED_FILES = [f"original/{key}.nii.gz" for key in ORIGINAL]
EXPECTED_FILES += [f"reconstructed/reconstructed_{part}.nii.gz" for part in PARTS]
EXPECTED_FILES += [f"hemorrhage/{part}_hemorrhage.nii.gz" for part in PARTS]
EXPECTED_FILES += [f"hemorrhage/{key}.nii.gz" for key in (
    "total_hemorrhage", "lateral_ventricles_hemorrhage", "all_ventricles_hemorrhage", "extraventricular_hemorrhage")]
EXPECTED_FILES += [f"intracranial/{key}.nii.gz" for key in (
    "intracranial_mask", "intracranial_brain_source", "intracranial_skull_source")]
EXPECTED_FILES += [f"measurements/{key}.nii.gz" for key in MARKERS]
_LOCK = threading.RLock()


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_original_ct(directory, source_path, reference_image, source_sha256):
    """Keep the uploaded CT bytes, compressing an uncompressed NIfTI if needed."""
    source_path = Path(source_path)
    if file_digest(source_path) != source_sha256:
        raise ValueError("原始CT檔案與本次分析的雜湊不一致。")
    target = Path(directory) / "original_ct.nii.gz"
    if source_path.name.lower().endswith(".nii.gz"):
        shutil.copy2(source_path, target)
    elif source_path.name.lower().endswith(".nii"):
        with source_path.open("rb") as source, gzip.open(target, "wb") as output:
            shutil.copyfileobj(source, output)
    else:
        raise ValueError("原始CT須為 .nii 或 .nii.gz。")
    check = sitk.ReadImage(str(target))
    if (not check.IsSameImageGeometryAs(reference_image, 0.0001, 0.0001)
            or not np.array_equal(sitk.GetArrayViewFromImage(check),
                                  sitk.GetArrayViewFromImage(reference_image), equal_nan=True)):
        raise ValueError("匯出的原始CT與分析影像內容或幾何不一致。")
    return {"path": target.name, "source": str(source_path),
            "source_sha256": source_sha256, "sha256": file_digest(target)}


def atomic_json(path, value):
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    try:
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def resolve_uploaded_case(filename, source_sha256):
    """Use full content identity, without guessing a dataset or clinical label."""
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(source_sha256)):
        raise ValueError("原始CT的SHA-256格式無效。")
    return {"case_id": "", "dataset": "UploadedCases",
            "case_name": "case_" + source_sha256.lower(),
            "source_number": "", "label": "", "include": "",
            "identity_method": "original_ct_sha256"}


@contextmanager
def export_lock(root):
    """Serialize staging and publication across threads and backend processes."""
    root.mkdir(parents=True, exist_ok=True)
    with _LOCK, (root / ".export.lock").open("a+b") as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        deadline = time.monotonic() + 60
        while True:
            try:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("另一個遮罩匯出仍在執行，請稍後重試。")
                time.sleep(0.1)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def _safe_remove(path, parent):
    path, parent = Path(path), Path(parent).resolve()
    if path.is_symlink() or path.is_junction() or path.resolve().parent != parent:
        raise ValueError("匯出暫存路徑不在預期的資料夾內。")
    shutil.rmtree(path)


def update_export_index(root):
    """Build the overview only from case folders currently on disk."""
    root = Path(root)
    cases = []
    for dataset in ("UploadedCases",):
        for manifest in sorted((root / dataset).glob("*/export_manifest.json")):
            if manifest.parent.name.startswith("."):
                continue
            record = json.loads(manifest.read_text(encoding="utf-8"))
            record["dataset"] = dataset
            record.setdefault("case_name", manifest.parent.name)
            cases.append(record)
    total = sum(len(case["files"]) for case in cases)
    ct_total = sum(bool(case.get("original_ct")) for case in cases)
    atomic_json(root / "export_manifest.json", {
        "export_version": EXPORT_VERSION, "expected_masks_per_case": EXPECTED_FILES,
        "exported_files": total, "original_ct_files": ct_total, "cases": cases})
    lines = ["# 遮罩匯出核對", "", f"目前保留 {len(cases)} 例，共 {total} 份遮罩及量測標記，另有 {ct_total} 份原始CT。",
             "原始CT放在每個案例資料夾根目錄，檔名為 original_ct.nii.gz。",
             "每例最多26份遮罩及量測標記。不依賴研究Excel；分類提示與遮罩不代表醫師確診。",
             "案例重跑後更新整批結果，缺少部位記錄在該例清單。網頁刪除案例不會刪除本資料夾。", "",
             "| 資料集 | 案例 | 案例編號（未指定） | 使用註記（未指定） | 分析順序 | 匯出/26 |",
             "|---|---|---:|---|---:|---:|"]
    for case in cases:
        lines.append(f"| {case['dataset']} | {case['case_name']} | {case['case_id']} | {case['include']} | "
                     f"{case.get('latest_analysis_order', '—')} | {len(case['files'])} |")
    for case in cases:
        if case.get("missing"):
            lines += ["", f"## {case['dataset']}/{case['case_name']} 缺檔", ""]
            lines += [f"- {item['path']} — {item['reason']}" for item in case["missing"]]
    (root / "匯出核對與缺檔清單.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_case(stage, *, project_root, result_dir, source_id, reference_image, prediction,
                anatomy_status, record):
    arrays = {}
    stem = anatomy.anatomy_source_stem(source_id)
    structures = {item["key"]: item for item in anatomy.ANATOMY_STRUCTURES}

    def save(relative, array, method, sources):
        path = stage / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        image = sitk.GetImageFromArray(np.asarray(array > 0, dtype=np.uint8))
        image.CopyInformation(reference_image)
        sitk.WriteImage(image, str(path), True)
        check = sitk.ReadImage(str(path))
        if not check.IsSameImageGeometryAs(reference_image, 0.0001, 0.0001) or not np.array_equal(sitk.GetArrayFromImage(check), array > 0):
            raise ValueError(f"匯出遮罩驗證失敗：{relative}")
        count = int(np.count_nonzero(array))
        record["files"].append({"path": relative, "method": method, "sources": sources,
                                "voxel_count": count, "sha256": file_digest(path)})
        arrays[relative] = array > 0

    def copy(relative, path):
        if not path.is_file():
            return
        image = sitk.ReadImage(str(path))
        if not image.IsSameImageGeometryAs(reference_image, 0.0001, 0.0001):
            raise ValueError(f"來源遮罩與CT幾何不一致：{path.name}")
        array = sitk.GetArrayFromImage(image)
        if not np.any(array):
            return
        save(relative, array, "source_mask", [str(path)])

    def mask_path(key):
        return anatomy._mask_output_path(result_dir, source_id, structures[key])

    for target, key in ORIGINAL.items():
        copy(f"original/{target}.nii.gz", mask_path(key))
    save("hemorrhage/total_hemorrhage.nii.gz", prediction, "ichseg_prediction", [record["source_prediction"]])
    # Validate the reconstruction cache against this run's CT and hemorrhage.
    _, metadata_path = anatomy._blood_restored_cache_paths(result_dir, source_id)
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        current = anatomy._restoration_input_signature(sitk.GetArrayFromImage(reference_image), prediction, reference_image)
        if metadata.get("input_signature") != current:
            raise ValueError("重建腦室快取與本次CT／出血分割不一致，原匯出結果已保留。")
        for part in PARTS:
            copy(f"reconstructed/reconstructed_{part}.nii.gz", mask_path(f"blood_restored_{part}"))
    for part in PARTS:
        key = f"reconstructed/reconstructed_{part}.nii.gz"
        if key in arrays:
            save(f"hemorrhage/{part}_hemorrhage.nii.gz", arrays[key] & prediction,
                 "intersection", [key, "hemorrhage/total_hemorrhage.nii.gz"])
    for parts, label in ((PARTS[:2], "lateral_ventricles"), (PARTS, "all_ventricles")):
        keys = [f"reconstructed/reconstructed_{part}.nii.gz" for part in parts]
        if all(key in arrays for key in keys):
            union = np.logical_or.reduce([arrays[key] for key in keys])
            save(f"hemorrhage/{label}_hemorrhage.nii.gz", union & prediction,
                 "intersection", keys + ["hemorrhage/total_hemorrhage.nii.gz"])
            if len(parts) == 4:
                save("hemorrhage/extraventricular_hemorrhage.nii.gz", prediction & ~union,
                     "difference", ["hemorrhage/total_hemorrhage.nii.gz"] + keys)
    for name in ("brain", "skull"):
        copy(f"intracranial/intracranial_{name}_source.nii.gz",
             anatomy._intracranial_source_mask_path(result_dir, source_id, f"{name}_source"))
    keys = [f"intracranial/intracranial_{name}_source.nii.gz" for name in ("brain", "skull")]
    if all(key in arrays for key in keys):
        derived = anatomy._derive_intracranial_mask(arrays[keys[0]], arrays[keys[1]], reference_image)
        if derived["available"]:
            save("intracranial/intracranial_mask.nii.gz", derived["mask"], "brain_2mm_expansion_excluding_skull", keys)
            record["warnings"].extend(derived.get("warnings") or [])
    for target, key in MARKERS.items():
        node = anatomy_status.get("evans_index_estimate" if target.startswith("evans_") else "midline_shift") or {}
        available = node.get("available") is True
        if key == "theoretical_midline_plane":
            available = (node.get("theoretical_midline_plane") or {}).get("available") is True
        if available:
            copy(f"measurements/{target}.nii.gz", mask_path(key))
    present = {item["path"] for item in record["files"]}
    for relative in EXPECTED_FILES:
        if relative not in present:
            reason = "本次分析缺少必要來源遮罩或部位未分割成功"
            if relative.startswith("measurements/"):
                node = anatomy_status.get("evans_index_estimate" if "evans_" in relative else "midline_shift") or {}
                reason += "；" + str(node.get("reason") or "量測標記未產生")
            record["missing"].append({"path": relative, "reason": reason})
    record["status"] = "26份齊全" if not record["missing"] else "部分遮罩可匯出"
    atomic_json(stage / "export_manifest.json", record)


def export_segmentation(*, project_root, result_dir, source_id, ct_filename, reference_image,
                        prediction, anatomy_status, analysis_order, measurement_version,
                        source_prediction, source_sha256, source_ct_path, export_root=None, workbook=None):
    """Return an explicit save status without converting an export error into analysis failure."""
    stage = None
    try:
        project_root, result_dir = Path(project_root).resolve(), Path(result_dir).resolve()
        root = Path(export_root or project_root / "segmentation_exports").resolve()
        # The legacy workbook argument is accepted but deliberately never opened.
        case = resolve_uploaded_case(ct_filename, source_sha256)
        prediction = np.asarray(prediction) > 0
        if prediction.shape != sitk.GetArrayViewFromImage(reference_image).shape:
            raise ValueError("出血遮罩與CT尺寸不一致。")
        with export_lock(root):
            parent = root / case["dataset"]
            parent.mkdir(exist_ok=True)
            target = parent / case["case_name"]
            previous = parent / ("." + case["case_name"] + ".previous")
            if previous.exists():
                if target.exists():
                    _safe_remove(previous, parent)
                else:
                    previous.rename(target)
            if target.is_symlink() or target.is_junction():
                raise ValueError("案例匯出位置不可為連結資料夾。")
            current_manifest = target / "export_manifest.json"
            if current_manifest.exists():
                old = json.loads(current_manifest.read_text(encoding="utf-8"))
                if int(old.get("latest_analysis_order") or 0) > analysis_order:
                    return {"status": "newer_exists", "path": str(target), "message": "已有較新分析的遮罩，本次保留較新結果。"}
            stage = Path(tempfile.mkdtemp(prefix="." + case["case_name"] + ".pending-", dir=parent))
            for group in ("original", "reconstructed", "hemorrhage", "intracranial", "measurements"):
                (stage / group).mkdir()
            record = {**case, "export_version": EXPORT_VERSION, "source_workbook": None,
                      "source_workbook_sha256": None,
                      "latest_analysis_order": analysis_order, "measurement_version": measurement_version,
                      "exported_at_utc": datetime.now(timezone.utc).isoformat(), "ct_filename": ct_filename,
                      "ct_sha256": source_sha256, "source_prediction": str(source_prediction),
                      "source_id": source_id, "files": [], "missing": [], "warnings": []}
            record["original_ct"] = save_original_ct(stage, source_ct_path, reference_image, source_sha256)
            _write_case(stage, project_root=project_root, result_dir=result_dir, source_id=source_id,
                        reference_image=reference_image, prediction=prediction, anatomy_status=anatomy_status, record=record)
            if target.exists():
                target.rename(previous)
            try:
                stage.rename(target)
                stage = None
            except OSError:
                if previous.exists():
                    previous.rename(target)
                raise
            publication_warnings = []
            try:
                if previous.exists():
                    _safe_remove(previous, parent)
                update_export_index(root)
            except OSError as exc:
                # The new case is already complete. A locked previous folder or
                # overview must not misreport that case as an unsuccessful save.
                publication_warnings.append(f"案例已保存，匯出總表或舊暫存清理待重試：{exc}")
            return {"status": "saved", "path": str(target), "n_files": len(record["files"]),
                    "n_missing": len(record["missing"]), "warnings": publication_warnings,
                    "message": f"原始CT已保存，遮罩已保存 {len(record['files'])}/26 份。" + " ".join(publication_warnings)}
    except Exception as exc:
        return {"status": "error", "message": f"遮罩自動匯出失敗：{exc}", "analysis_order": analysis_order}
    finally:
        if stage is not None and stage.exists():
            _safe_remove(stage, stage.parent)
