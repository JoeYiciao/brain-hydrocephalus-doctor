"""Verify and clean the portable Windows project package."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPOSITORY_ROOT / "config" / "portable-assets.json"
WINDOWS_ABSOLUTE_PATH = re.compile(
    r"(?:"
    r"(?<![A-Za-z0-9_:/.\-])[A-Za-z]:[\\/]"
    r"|(?<![A-Za-z0-9_.%/\\-])\\{2,4}[A-Za-z0-9_$.-]+\\{1,2}[A-Za-z0-9_$.-]+"
    r")"
)
TEXT_EXTENSIONS = {
    ".bat",
    ".cfg",
    ".css",
    ".html",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".ps1",
    ".py",
    ".sh",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _text_files(path: Path, excluded_paths: tuple[Path, ...]):
    candidates = [path] if path.is_file() else path.rglob("*") if path.is_dir() else []
    for candidate in candidates:
        resolved_candidate = candidate.resolve()
        if any(
            excluded == resolved_candidate or excluded in resolved_candidate.parents
            for excluded in excluded_paths
        ):
            continue
        if candidate.is_file() and candidate.suffix.lower() in TEXT_EXTENSIONS:
            yield candidate


def _remove_readonly(function, path, _error_info):
    os.chmod(path, stat.S_IWRITE)
    function(path)


def _verify_assets(
    project_root: Path, assets: list[dict], quick: bool, asset_kind: str
) -> list[dict]:
    errors = []
    for asset in assets:
        relative_path = asset["path"]
        path = project_root / relative_path
        if not path.is_file():
            errors.append(
                {"code": f"missing_{asset_kind}_asset", "path": relative_path}
            )
            continue
        if path.stat().st_size != asset["bytes"]:
            errors.append({"code": "unexpected_asset_size", "path": relative_path})
            continue
        if not quick and _sha256(path).lower() != asset["sha256"].lower():
            errors.append({"code": "unexpected_asset_hash", "path": relative_path})
    return errors


def verify(project_root: Path, manifest_path: Path, quick: bool = False) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = []

    for relative_path in manifest.get("required", []):
        path = project_root / relative_path
        if not path.is_file():
            errors.append({"code": "missing_required_file", "path": relative_path})

    bundled_assets = manifest.get("bundled_assets", [])
    lfs_assets = manifest.get("lfs_assets", [])
    errors.extend(_verify_assets(project_root, bundled_assets, quick, "bundled"))
    errors.extend(_verify_assets(project_root, lfs_assets, quick, "lfs"))

    excluded_paths = tuple(
        (project_root / relative_path).resolve()
        for relative_path in manifest.get("scan_exclude", [])
    )
    for scan_root in manifest.get("scan_for_absolute_paths", []):
        for path in _text_files(project_root / scan_root, excluded_paths):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            for line_number, line in enumerate(lines, start=1):
                if WINDOWS_ABSOLUTE_PATH.search(line):
                    errors.append(
                        {
                            "code": "absolute_windows_path",
                            "path": path.relative_to(project_root).as_posix(),
                            "line": line_number,
                        }
                    )

    return {
        "status": "ready" if not errors else "invalid",
        "checked_required_files": len(manifest.get("required", [])),
        "checked_bundled_assets": len(bundled_assets),
        "checked_lfs_assets": len(lfs_assets),
        "verification_level": "quick" if quick else "full",
        "errors": errors,
    }


def clean(
    project_root: Path,
    manifest_path: Path,
    apply: bool,
    include_dependencies: bool,
    include_local_data: bool,
    include_legacy: bool,
) -> dict:
    project_root = project_root.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    targets = []
    categories = {"generated"}
    if include_dependencies:
        categories.add("dependency")
    if include_local_data:
        categories.add("local-data")
    if include_legacy:
        categories.add("legacy")
    for item in manifest.get("cleanable", []):
        if item.get("category") not in categories:
            continue
        relative_path = item["path"]
        target = (project_root / relative_path).resolve()
        if target == project_root or project_root not in target.parents:
            raise ValueError(f"Unsafe clean target: {relative_path}")
        if not target.exists():
            continue
        targets.append(relative_path)
        if apply:
            if target.is_dir():
                shutil.rmtree(target, onerror=_remove_readonly)
            else:
                target.chmod(stat.S_IWRITE)
                target.unlink()
    return {"mode": "apply" if apply else "dry-run", "targets": targets}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    verify_parser = subparsers.add_parser("verify", help="Verify portable assets.")
    verify_parser.add_argument("--project-root", type=Path, default=REPOSITORY_ROOT)
    verify_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    verify_parser.add_argument("--json", action="store_true")
    verify_parser.add_argument(
        "--quick",
        action="store_true",
        help="Check exact asset sizes without recalculating SHA-256 hashes.",
    )
    clean_parser = subparsers.add_parser("clean", help="Clean classified artifacts.")
    clean_parser.add_argument("--project-root", type=Path, default=REPOSITORY_ROOT)
    clean_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    clean_parser.add_argument("--apply", action="store_true")
    clean_parser.add_argument("--include-dependencies", action="store_true")
    clean_parser.add_argument("--include-local-data", action="store_true")
    clean_parser.add_argument("--include-legacy", action="store_true")
    clean_parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        result = verify(args.project_root.resolve(), args.manifest.resolve(), args.quick)
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        elif result["status"] == "ready":
            print("Portable project verification passed.")
        else:
            for error in result["errors"]:
                location = error["path"]
                if "line" in error:
                    location += f":{error['line']}"
                print(f"[{error['code']}] {location}", file=sys.stderr)
        return 0 if result["status"] == "ready" else 1

    result = clean(
        args.project_root.resolve(),
        args.manifest.resolve(),
        args.apply,
        args.include_dependencies,
        args.include_local_data,
        args.include_legacy,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        verb = "Removed" if args.apply else "Would remove"
        for target in result["targets"]:
            print(f"{verb}: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
