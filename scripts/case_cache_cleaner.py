"""Standalone Windows cleanup tool for saved cases and their generated caches."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Iterable


SAVED_UPLOAD_DIRECTORY = "saved_uploads"
SAVED_UPLOAD_INDEX = "uploads_index.json"
RESULT_DIRECTORY = Path("ICHSeg-main") / "result_unet"
TEST_DATA_DIRECTORY = Path("ICHSeg-main") / "test_data"
FALX_DIAGNOSTIC_VERSION = "falx_v2_local_sinus"
FALX_DIAGNOSTICS_DIRECTORY = (
    RESULT_DIRECTORY / "falx_diagnostics" / FALX_DIAGNOSTIC_VERSION
)
ANATOMY_MASK_PREFIXES = (
    "anatomy_totalseg_v2",
    "anatomy_totalseg_v3",
    "anatomy_totalseg_v4",
    "anatomy_totalseg_v5",
    "anatomy_totalseg_v7",
    "anatomy_totalseg_v8",
    "anatomy_totalseg_v6_falx_virtual_plane",
    "anatomy_falx_plane_v3",
    "anatomy_falx_plane_v3_full",
    "anatomy_blood_restored_ventricles_v1",
    "anatomy_blood_restored_ventricles_v2_no_feather",
    "anatomy_blood_restored_ventricles_v3_hole_fill",
    "anatomy_blood_restored_ventricles_v4_narrow_gap_fill",
    "anatomy_blood_restored_ventricles_v5_overlap_guarded_gap_fill",
    "anatomy_intracranial_volume_v1",
    "anatomy_ct_skull_fallback_v1",
    "anatomy_totalseg_skull_v1",
)
ANATOMY_STRUCTURE_KEYS = (
    "skull",
    "ventricle_l",
    "ventricle_r",
    "third_ventricle",
    "fourth_ventricle",
    "blood_restored_third_fourth_ventricles",
    "blood_restored_third_ventricle",
    "blood_restored_fourth_ventricle",
    "venous_sinuses",
    "septum_pellucidum",
    "theoretical_midline_plane",
    "midline_shift_measurement",
    "evans_anterior_horn_measurement",
    "evans_intracranial_width_measurement",
    "falx",
    "ventricle_parts",
    "brain_source",
    "skull_source",
)
FALX_MASK_PREFIXES = ("anatomy_falx_v2_local_sinus",)


@dataclass(frozen=True)
class Artifact:
    path: Path
    category: str


@dataclass(frozen=True)
class CleanupSummary:
    deleted_case_count: int
    deleted_artifact_count: int
    deleted_bytes: int
    failures: tuple[str, ...]


class IndexReadError(RuntimeError):
    """Raised when deleting would overwrite a malformed saved-case index."""


def _strip_nifti_suffix(filename: str) -> str:
    if filename.endswith(".nii.gz"):
        return filename[:-7]
    if filename.endswith(".nii"):
        return filename[:-4]
    return Path(filename).stem


def _anatomy_mask_stem(filename: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _strip_nifti_suffix(filename).lower()).strip("_")


def _mesh_cache_stem(filename: str) -> str:
    return "".join(
        character if character.isalnum() or character in ("-", "_") else "_"
        for character in _strip_nifti_suffix(filename)
    ).strip("_") or "current"


def _safe_saved_name(saved_name: str) -> str:
    candidate = Path(str(saved_name or ""))
    if not candidate.name or candidate.name != str(saved_name):
        raise ValueError("病例名稱不可以包含資料夾路徑。")
    if not (candidate.name.endswith(".nii") or candidate.name.endswith(".nii.gz")):
        raise ValueError("病例必須是 .nii 或 .nii.gz 檔案。")
    if _strip_nifti_suffix(candidate.name) in {"", ".", ".."}:
        raise ValueError("病例檔名缺少可用的 NIfTI 名稱。")
    return candidate.name


def _is_within(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve(strict=False).relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _is_reparse_point(path: Path) -> bool:
    try:
        file_attributes = path.lstat().st_file_attributes
    except (AttributeError, OSError):
        file_attributes = 0
    is_junction = getattr(os.path, "isjunction", None)
    return (
        path.is_symlink()
        or (is_junction(path) if is_junction else False)
        or bool(file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    )


def _validate_artifact_path(root: Path, candidate: Path, allow_directory: bool = False) -> Path:
    if not _is_within(root, candidate):
        raise ValueError(f"拒絕刪除專案外的路徑：{candidate}")
    if _is_reparse_point(candidate):
        raise ValueError(f"拒絕刪除連結或 junction：{candidate}")
    if candidate.is_dir():
        if not allow_directory:
            raise ValueError(f"拒絕遞迴刪除非預期資料夾：{candidate}")
        directories = [candidate]
        while directories:
            current = directories.pop()
            for child in current.iterdir():
                if _is_reparse_point(child):
                    raise ValueError(f"拒絕刪除包含連結或 junction 的資料夾：{candidate}")
                if child.is_dir():
                    directories.append(child)
                elif not child.is_file():
                    raise ValueError(f"拒絕刪除包含非一般檔案的資料夾：{candidate}")
    elif candidate.exists() and not candidate.is_file():
        raise ValueError(f"拒絕刪除非一般檔案：{candidate}")
    return candidate


def _read_index(project_root: Path, strict: bool = False) -> list[dict]:
    index_path = project_root / SAVED_UPLOAD_DIRECTORY / SAVED_UPLOAD_INDEX
    if not index_path.exists():
        return []
    if _is_reparse_point(index_path):
        if strict:
            raise IndexReadError("uploads_index.json 是連結或 junction；已停止清理。")
        return []
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        if strict:
            raise IndexReadError("uploads_index.json 無法讀取；已停止清理以保護其他病例。") from error
        return []
    if not isinstance(data, list):
        if strict:
            raise IndexReadError("uploads_index.json 格式不正確；已停止清理以保護其他病例。")
        return []
    validated_items = []
    for item in data:
        if not isinstance(item, dict):
            if strict:
                raise IndexReadError("uploads_index.json 包含不合法項目；已停止清理以保護其他病例。")
            continue
        try:
            item = {**item, "saved_name": _safe_saved_name(item.get("saved_name"))}
        except ValueError as error:
            if strict:
                raise IndexReadError("uploads_index.json 包含不合法病例名稱；已停止清理以保護其他病例。") from error
            continue
        validated_items.append(item)
    return validated_items


def _validate_upload_inventory(project_root: Path) -> None:
    upload_directory = project_root / SAVED_UPLOAD_DIRECTORY
    if not upload_directory.exists():
        return
    _validate_artifact_path(project_root, upload_directory, allow_directory=True)
    for path in upload_directory.glob("*.nii*"):
        if _is_reparse_point(path):
            raise ValueError(f"拒絕掃描連結或 junction 病例檔：{path}")
        if not path.is_file():
            raise ValueError(f"拒絕掃描非一般病例檔：{path}")


def _unselected_case_names(project_root: Path, selected_names: set[str]) -> set[str]:
    _validate_upload_inventory(project_root)
    return {
        item["saved_name"]
        for item in list_saved_cases(project_root)
        if item["saved_name"] not in selected_names
    }


def _has_unselected_stem_collision(
    project_root: Path, selected_names: set[str], stem: str, transform
) -> bool:
    return any(
        transform(name) == stem
        for name in _unselected_case_names(project_root, selected_names)
    )


def list_saved_cases(project_root: Path) -> list[dict]:
    project_root = Path(project_root)
    upload_directory = project_root / SAVED_UPLOAD_DIRECTORY
    if upload_directory.exists():
        try:
            _validate_artifact_path(project_root, upload_directory, allow_directory=True)
        except ValueError:
            return []
    indexed = {
        item.get("saved_name"): dict(item)
        for item in _read_index(project_root)
        if isinstance(item, dict) and item.get("saved_name")
    }
    for path in upload_directory.glob("*.nii*") if upload_directory.exists() else []:
        if _is_reparse_point(path) or not path.is_file():
            continue
        if path.name not in indexed:
            indexed[path.name] = {
                "saved_name": path.name,
                "original_name": path.name,
                "size": path.stat().st_size,
                "timestamp": path.stat().st_mtime,
                "orphaned": True,
            }
    cases = []
    for saved_name, item in indexed.items():
        try:
            safe_name = _safe_saved_name(saved_name)
        except ValueError:
            continue
        path = upload_directory / safe_name
        if _is_reparse_point(path):
            continue
        if path.is_file():
            item["saved_name"] = safe_name
            item["size"] = path.stat().st_size
            item["timestamp"] = item.get("timestamp", path.stat().st_mtime)
            cases.append(item)
    return sorted(cases, key=lambda item: float(item.get("timestamp", 0) or 0), reverse=True)


def _artifact_size(path: Path) -> int:
    if _is_reparse_point(path):
        raise ValueError(f"拒絕計算連結或 junction 的大小：{path}")
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    total_size = 0
    directories = [path]
    while directories:
        current = directories.pop()
        for child in current.iterdir():
            if _is_reparse_point(child):
                raise ValueError(f"拒絕計算包含連結或 junction 的資料夾：{path}")
            if child.is_dir():
                directories.append(child)
            elif child.is_file():
                total_size += child.stat().st_size
            else:
                raise ValueError(f"拒絕計算包含非一般檔案的資料夾：{path}")
    return total_size


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _add_expected_file(artifacts: list[Artifact], project_root: Path, path: Path, category: str) -> None:
    if not path.exists():
        return
    _validate_artifact_path(project_root, path)
    if not path.is_file():
        raise ValueError(f"預期的病例檔案不是一般檔案：{path}")
    artifacts.append(Artifact(path, category))


def _input_copy_names(case: dict) -> set[str]:
    names = {case["saved_name"]}
    try:
        names.add(_safe_saved_name(str(case.get("original_name") or "")))
    except ValueError:
        pass
    return names


def _selected_input_copy_candidates(
    project_root: Path, selected_names: set[str]
) -> list[tuple[str, set[str]]]:
    all_cases = {case["saved_name"]: case for case in list_saved_cases(project_root)}
    candidate_names = {}
    candidate_owners = {}
    for saved_name, case in all_cases.items():
        for input_name in _input_copy_names(case):
            key = input_name.casefold()
            candidate_names.setdefault(key, input_name)
            candidate_owners.setdefault(key, set()).add(saved_name)
    return [
        (candidate_names[key], owners)
        for key, owners in candidate_owners.items()
        if owners and owners.issubset(selected_names)
    ]


def _collect_matching_input_copies(
    project_root: Path, selected_names: set[str]
) -> list[Artifact]:
    upload_directory = project_root / SAVED_UPLOAD_DIRECTORY
    _validate_upload_inventory(project_root)
    input_directory = project_root / TEST_DATA_DIRECTORY
    artifacts = []
    if not input_directory.exists():
        return artifacts
    _validate_artifact_path(project_root, input_directory, allow_directory=True)
    candidates = _selected_input_copy_candidates(project_root, selected_names)
    source_names = {name for _, owners in candidates for name in owners}
    source_digests = {
        saved_name: _file_digest(upload_directory / saved_name)
        for saved_name in source_names
        if (upload_directory / saved_name).is_file()
    }
    for candidate_name, source_names in candidates:
        candidate = input_directory / candidate_name
        if not candidate.exists():
            continue
        _validate_artifact_path(project_root, candidate)
        if not candidate.is_file():
            raise ValueError(f"推理輸入副本不是一般檔案：{candidate}")
        if _file_digest(candidate) in {
            source_digests[saved_name]
            for saved_name in source_names
            if saved_name in source_digests
        }:
            artifacts.append(Artifact(candidate, "推理輸入副本"))
    return artifacts


def _is_owned_anatomy_mask(filename: str, anatomy_stem: str) -> bool:
    return any(
        filename == f"{prefix}_{anatomy_stem}_{structure_key}{suffix}"
        for prefix in ANATOMY_MASK_PREFIXES
        for structure_key in ANATOMY_STRUCTURE_KEYS
        for suffix in (".nii.gz", ".json")
    )


def _is_owned_falx_mask(filename: str, falx_stems: set[str]) -> bool:
    return any(
        filename == f"{prefix}_{stem}_falx.nii.gz"
        for prefix in FALX_MASK_PREFIXES
        for stem in falx_stems
    )


def _analysis_output_name(value: object, prefix: str) -> str | None:
    """Return a known result-file name, never a report or arbitrary cache path."""
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError("分析報告的輸出檔名不是字串。")
    filename = Path(value).name
    if filename != value:
        raise ValueError("分析報告的輸出檔名不是單一檔名。")
    if not (filename.startswith(prefix) and filename.endswith(".nii.gz")):
        raise ValueError("分析報告的輸出檔名不符合預期格式。")
    return filename


def _collect_report_linked_analysis_files(
    project_root: Path, result_root: Path, saved_name: str, selected_names: set[str]
) -> list[Artifact]:
    reports = []
    unreadable_report_found = False
    for report_path in result_root.glob("report_*.json"):
        _validate_artifact_path(project_root, report_path)
        if not report_path.is_file():
            raise ValueError(f"分析報告不是一般檔案：{report_path}")
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            unreadable_report_found = True
            continue
        if not isinstance(payload, dict):
            unreadable_report_found = True
            continue
        try:
            source_name = _safe_saved_name(str(payload.get("source_id") or ""))
        except ValueError:
            unreadable_report_found = True
            continue
        try:
            output_names = {
                output_name
                for field_name, prefix in (("mask_file", "pred_"), ("blend_file", "blend_"))
                if (output_name := _analysis_output_name(payload.get(field_name), prefix))
            }
        except ValueError:
            unreadable_report_found = True
            reports.append((report_path, source_name, set()))
            continue
        reports.append((report_path, source_name, output_names))

    output_owners = {}
    for _, source_name, output_names in reports:
        for output_name in output_names:
            output_owners.setdefault(output_name.casefold(), set()).add(source_name)

    artifacts = []
    for report_path, source_name, output_names in reports:
        if source_name != saved_name:
            continue
        artifacts.append(Artifact(report_path, "分析結果或解剖快取"))
        if unreadable_report_found:
            continue
        for output_name in output_names:
            if output_owners.get(output_name.casefold(), set()).issubset(selected_names):
                _add_expected_file(
                    artifacts,
                    project_root,
                    result_root / output_name,
                    "分析結果或解剖快取",
                )
    return artifacts


def _collect_owned_falx_diagnostic_directory(
    project_root: Path, selected_names: set[str], source_stem: str
) -> list[Artifact]:
    """Collect only the documented v2 diagnostics layout with a valid metadata file."""
    diagnostics_root = project_root / FALX_DIAGNOSTICS_DIRECTORY
    if not diagnostics_root.exists():
        return []
    _validate_artifact_path(project_root, diagnostics_root, allow_directory=True)
    if _has_unselected_stem_collision(
        project_root,
        selected_names,
        source_stem.casefold(),
        lambda name: _strip_nifti_suffix(name).casefold(),
    ):
        return []
    diagnostic_directory = diagnostics_root / source_stem
    manifest_path = diagnostic_directory / "diagnostics.json"
    if not diagnostic_directory.is_dir() or not manifest_path.is_file():
        return []
    _validate_artifact_path(project_root, diagnostic_directory, allow_directory=True)
    _validate_artifact_path(project_root, manifest_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if (
        not isinstance(manifest, dict)
        or manifest.get("algorithm_version") != FALX_DIAGNOSTIC_VERSION
    ):
        return []
    return [Artifact(diagnostic_directory, "大腦鐮診斷快取")]


def collect_case_artifacts(
    project_root: Path,
    saved_name: str,
    selected_names: Iterable[str] | None = None,
    input_artifacts: Iterable[Artifact] | None = None,
) -> list[Artifact]:
    """Return only the source-specific files that can be safely removed."""
    project_root = Path(project_root)
    safe_name = _safe_saved_name(saved_name)
    selected_names = {
        _safe_saved_name(name) for name in (selected_names or [safe_name])
    }
    if safe_name not in selected_names:
        raise ValueError("選取病例集合必須包含正在預覽的病例。")
    source_stem = _strip_nifti_suffix(safe_name)
    anatomy_stem = _anatomy_mask_stem(safe_name)
    mesh_stem = _mesh_cache_stem(safe_name)
    upload_path = project_root / SAVED_UPLOAD_DIRECTORY / safe_name
    result_root = project_root / RESULT_DIRECTORY
    artifacts = []

    _add_expected_file(artifacts, project_root, upload_path, "原始病例")
    artifacts.extend(
        input_artifacts
        if input_artifacts is not None
        else _collect_matching_input_copies(project_root, selected_names)
    )

    if result_root.exists():
        _validate_artifact_path(project_root, result_root, allow_directory=True)
        artifacts.extend(
            _collect_report_linked_analysis_files(
                project_root, result_root, safe_name, selected_names
            )
        )
        anatomy_cache_is_shared = _has_unselected_stem_collision(
            project_root, selected_names, anatomy_stem, _anatomy_mask_stem
        )
        mesh_cache_is_shared = _has_unselected_stem_collision(
            project_root,
            selected_names,
            mesh_stem.casefold(),
            lambda name: _mesh_cache_stem(name).casefold(),
        )
        for path in result_root.iterdir():
            if _is_owned_anatomy_mask(path.name, anatomy_stem) and not anatomy_cache_is_shared:
                _add_expected_file(artifacts, project_root, path, "分析結果或解剖快取")
            elif _is_owned_falx_mask(path.name, {source_stem, anatomy_stem}) and not anatomy_cache_is_shared:
                _add_expected_file(artifacts, project_root, path, "分析結果或解剖快取")
            elif path.name in {
                f"anatomy_mesh_cache_{mesh_stem}_with_skull.json.gz",
                f"anatomy_mesh_cache_{mesh_stem}_no_skull.json.gz",
            } and not mesh_cache_is_shared:
                _add_expected_file(artifacts, project_root, path, "分析結果或解剖快取")

    artifacts.extend(
        _collect_owned_falx_diagnostic_directory(
            project_root, selected_names, source_stem
        )
    )

    unique = {}
    for artifact in artifacts:
        validated_path = _validate_artifact_path(
            project_root,
            artifact.path,
            allow_directory=artifact.category == "大腦鐮診斷快取",
        )
        unique[validated_path] = Artifact(validated_path, artifact.category)
    return sorted(unique.values(), key=lambda artifact: (not artifact.path.is_dir(), str(artifact.path)))


def _write_index(project_root: Path, items: list[dict]) -> None:
    index_path = project_root / SAVED_UPLOAD_DIRECTORY / SAVED_UPLOAD_INDEX
    temporary_path = index_path.with_suffix(".tmp")
    _validate_artifact_path(project_root, index_path)
    _validate_artifact_path(project_root, temporary_path)
    temporary_path.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _validate_artifact_path(project_root, temporary_path)
    _validate_artifact_path(project_root, index_path)
    temporary_path.replace(index_path)


def delete_cases(project_root: Path, saved_names: Iterable[str]) -> CleanupSummary:
    """Permanently delete selected saved cases and their known generated artifacts."""
    project_root = Path(project_root)
    selected_names = sorted({_safe_saved_name(name) for name in saved_names})
    _validate_artifact_path(
        project_root, project_root / SAVED_UPLOAD_DIRECTORY, allow_directory=True
    )
    index_items = _read_index(project_root, strict=True)
    _validate_artifact_path(
        project_root,
        project_root / SAVED_UPLOAD_DIRECTORY / SAVED_UPLOAD_INDEX,
    )
    _validate_artifact_path(
        project_root,
        (project_root / SAVED_UPLOAD_DIRECTORY / SAVED_UPLOAD_INDEX).with_suffix(".tmp"),
    )
    input_artifacts = _collect_matching_input_copies(project_root, set(selected_names))
    artifacts_by_path = {}
    for saved_name in selected_names:
        for artifact in collect_case_artifacts(
            project_root,
            saved_name,
            selected_names,
            input_artifacts,
        ):
            artifacts_by_path[artifact.path] = artifact

    deleted_artifact_count = 0
    deleted_bytes = 0
    failures = []
    for artifact in sorted(
        artifacts_by_path.values(), key=lambda item: item.path.is_file()
    ):
        try:
            path = _validate_artifact_path(
                project_root,
                artifact.path,
                allow_directory=artifact.category == "大腦鐮診斷快取",
            )
            size = _artifact_size(path)
            if path.is_dir():
                shutil.rmtree(path)
            elif path.is_file():
                path.unlink()
            else:
                continue
            deleted_artifact_count += 1
            deleted_bytes += size
        except OSError as error:
            failures.append(f"{artifact.path.name}: {error}")

    successfully_deleted = {
        name
        for name in selected_names
        if not (project_root / SAVED_UPLOAD_DIRECTORY / name).exists()
    }
    index_items = [
        item
        for item in index_items
        if item.get("saved_name") not in successfully_deleted
    ]
    try:
        _write_index(project_root, index_items)
    except OSError as error:
        failures.append(f"uploads_index.json: {error}")

    return CleanupSummary(
        deleted_case_count=len(successfully_deleted),
        deleted_artifact_count=deleted_artifact_count,
        deleted_bytes=deleted_bytes,
        failures=tuple(failures),
    )


def _format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1024
        if size < 1024:
            return f"{size:.1f} {unit}"
    return f"{size:.1f} PB"


def _project_root_from_runtime() -> Path:
    start = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()
    for candidate in (start.parent, *start.parents):
        if (candidate / SAVED_UPLOAD_DIRECTORY).exists() and (candidate / "ICHSeg-main").exists():
            return candidate
    return start.parent


class CaseCacheCleanerApp:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.window = tk.Tk()
        self.window.title("病例與快取清理器")
        self.window.minsize(780, 540)
        self._build_ui()
        self.refresh_cases()

    def _build_ui(self):
        frame = ttk.Frame(self.window, padding=16)
        frame.grid(sticky="nsew")
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)

        ttk.Label(frame, text="病例與快取清理器", font=("Microsoft JhengHei UI", 16, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            frame,
            text=(
                "此工具不會啟動前端或後端。請先關閉正在使用病例檔案的程式；"
                "刪除後無法復原。"
            ),
            wraplength=720,
        ).grid(row=1, column=0, sticky="w", pady=(6, 12))

        columns = ("original", "saved", "size", "created")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="extended")
        headings = {
            "original": "病例名稱",
            "saved": "保存檔名",
            "size": "大小",
            "created": "時間",
        }
        widths = {"original": 220, "saved": 280, "size": 90, "created": 150}
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="w")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=2, column=0, sticky="nsew")
        scrollbar.grid(row=2, column=1, sticky="ns")

        actions = ttk.Frame(frame)
        actions.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(actions, text="重新整理", command=self.refresh_cases).pack(side="left")
        ttk.Button(actions, text="全選", command=self.select_all).pack(side="left", padx=8)
        ttk.Button(actions, text="預覽要刪除的檔案", command=self.preview_selection).pack(side="left")
        ttk.Button(actions, text="永久刪除已選病例", command=self.delete_selection).pack(side="right")

        self.status = tk.StringVar(value="正在讀取病例…")
        ttk.Label(frame, textvariable=self.status).grid(row=4, column=0, sticky="w", pady=(10, 0))

    def refresh_cases(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        cases = list_saved_cases(self.project_root)
        for case in cases:
            timestamp = float(case.get("timestamp", 0) or 0)
            created = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M") if timestamp else "未知"
            self.tree.insert(
                "",
                "end",
                iid=case["saved_name"],
                values=(
                    case.get("original_name", case["saved_name"]),
                    case["saved_name"],
                    _format_size(int(case.get("size", 0) or 0)),
                    created,
                ),
            )
        self.status.set(f"找到 {len(cases)} 個保存病例。")

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    def _selected_names(self) -> list[str]:
        return list(self.tree.selection())

    def _selected_artifacts(self) -> list[Artifact]:
        artifacts = {}
        selected_names = self._selected_names()
        input_artifacts = _collect_matching_input_copies(
            self.project_root, set(selected_names)
        )
        for saved_name in selected_names:
            for artifact in collect_case_artifacts(
                self.project_root,
                saved_name,
                selected_names,
                input_artifacts,
            ):
                artifacts[artifact.path] = artifact
        return sorted(artifacts.values(), key=lambda artifact: str(artifact.path))

    def preview_selection(self):
        try:
            artifacts = self._selected_artifacts()
        except (OSError, ValueError) as error:
            messagebox.showerror("無法預覽", str(error), parent=self.window)
            return
        if not artifacts:
            messagebox.showinfo("尚未選取", "請先選取至少一個病例。", parent=self.window)
            return
        total_size = sum(_artifact_size(artifact.path) for artifact in artifacts)
        details = "\n".join(
            f"• [{artifact.category}] {artifact.path.relative_to(self.project_root)}"
            for artifact in artifacts
        )
        messagebox.showinfo(
            "刪除預覽",
            f"將永久刪除 {len(artifacts)} 個檔案或資料夾，約 {_format_size(total_size)}：\n\n{details}",
            parent=self.window,
        )

    def delete_selection(self):
        selected_names = self._selected_names()
        if not selected_names:
            messagebox.showinfo("尚未選取", "請先選取至少一個病例。", parent=self.window)
            return
        try:
            artifacts = self._selected_artifacts()
        except (OSError, ValueError) as error:
            messagebox.showerror("無法準備清理", str(error), parent=self.window)
            return
        total_size = sum(_artifact_size(artifact.path) for artifact in artifacts)
        if not messagebox.askyesno(
            "確認永久刪除",
            f"確定永久刪除 {len(selected_names)} 個病例與 {len(artifacts)} 個相關檔案/資料夾"
            f"（約 {_format_size(total_size)}）？\n\n此操作無法復原。",
            icon="warning",
            parent=self.window,
        ):
            return
        if not messagebox.askyesno(
            "最後確認",
            "再次確認：將永久刪除選取病例與相關快取。",
            icon="warning",
            parent=self.window,
        ):
            return
        try:
            summary = delete_cases(self.project_root, selected_names)
        except (IndexReadError, OSError, ValueError) as error:
            messagebox.showerror("已停止清理", str(error), parent=self.window)
            return
        self.refresh_cases()
        message = (
            f"已刪除 {summary.deleted_case_count} 個病例、{summary.deleted_artifact_count} 個檔案或資料夾，"
            f"釋放約 {_format_size(summary.deleted_bytes)}。"
        )
        if summary.failures:
            message += "\n\n未能刪除：\n" + "\n".join(summary.failures)
            messagebox.showwarning("清理部分完成", message, parent=self.window)
        else:
            messagebox.showinfo("清理完成", message, parent=self.window)

    def run(self):
        self.window.mainloop()


def main():
    project_root = _project_root_from_runtime()
    if "--smoke-test" in sys.argv:
        return int(
            not (
                (project_root / SAVED_UPLOAD_DIRECTORY).exists()
                and (project_root / "ICHSeg-main").exists()
            )
        )
    if not (project_root / SAVED_UPLOAD_DIRECTORY).exists() or not (project_root / "ICHSeg-main").exists():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "找不到專案資料夾",
            "請將病例快取清理器放在本專案的 tools 資料夾內再執行。",
            parent=root,
        )
        root.destroy()
        return 1
    CaseCacheCleanerApp(project_root).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
