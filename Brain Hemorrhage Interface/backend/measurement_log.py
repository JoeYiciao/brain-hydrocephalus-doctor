"""Append-only measurement records; CSV is a recoverable view, never a training label source."""
import csv
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import numbers
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading


MEASUREMENTS = [
    "left_ventricle_ml", "right_ventricle_ml", "third_ventricle_ml", "fourth_ventricle_ml",
    "left_ivh_ml", "right_ivh_ml", "third_ivh_ml", "fourth_ivh_ml",
    "left_csf_ml", "right_csf_ml", "third_csf_ml", "fourth_csf_ml",
    "total_hemorrhage_ml", "max_septum_shift_mm", "intracranial_volume_ml",
    "frontal_horn_width_mm", "intracranial_width_mm", "evans_index",
]
METADATA = ["case_id", "patient_id", "dataset", "hydrocephalus", "measurement_status",
            "measurement_version", "data_kind", "source_case_reference", "notes"]
COLUMNS = MEASUREMENTS + METADATA + ["ct_filename", "analysis_order"]
ESTIMATE_PARTS = (
    ("left", "lateral_ventricle_volume_estimate", "left_lateral_ventricle"),
    ("right", "lateral_ventricle_volume_estimate", "right_lateral_ventricle"),
    ("third", "third_fourth_ventricle_volume_estimate", "third_ventricle"),
    ("fourth", "third_fourth_ventricle_volume_estimate", "fourth_ventricle"),
)


def now():
    return datetime.now(timezone.utc).isoformat()


def available(node):
    return isinstance(node, dict) and node.get("available") is True and node.get("status") not in {
        "unavailable", "error", "failed",
    }


def numeric(value):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    result = float(value)
    return result if math.isfinite(result) and result >= 0 else None


def extract_measurements(analysis, anatomy):
    """Read one in-memory analysis only, without recomputing or rounding measurements."""
    values = dict.fromkeys(MEASUREMENTS)
    notes = []
    for part, group, key in ESTIMATE_PARTS:
        node = anatomy.get(group) or {}
        child = node.get(key) or {}
        if available(node) and child.get("available") is not False:
            for suffix, field in (
                ("ventricle_ml", "ventricle_volume_ml"),
                ("ivh_ml", "intraventricular_hemorrhage_volume_ml"),
                ("csf_ml", "csf_volume_ml"),
            ):
                values[f"{part}_{suffix}"] = numeric(child.get(field))
        notes.extend(str(w) for w in (node.get("warnings") or []) if w)
        if node.get("reason"):
            notes.append(f"{group}: {node['reason']}")
    values["total_hemorrhage_ml"] = numeric(analysis.get("volume_cm3"))
    midline = anatomy.get("midline_shift") or {}
    if available(midline):
        values["max_septum_shift_mm"] = numeric(midline.get("max_distance_mm"))
    notes.extend(str(w) for w in (midline.get("warnings") or []) if w)
    if midline.get("reason"):
        notes.append(f"midline_shift: {midline['reason']}")
    intracranial = anatomy.get("intracranial_volume_estimate") or {}
    if available(intracranial):
        values["intracranial_volume_ml"] = numeric(intracranial.get("volume_ml"))
    evans = anatomy.get("evans_index_estimate") or {}
    if available(evans):
        for output, key in (("frontal_horn_width_mm", "anterior_horn_width"),
                            ("intracranial_width_mm", "intracranial_width")):
            child = evans.get(key) or {}
            if child.get("available") is not False:
                values[output] = numeric(child.get("width_mm"))
        values["evans_index"] = numeric(evans.get("ratio"))
    for name, node in (("intracranial_volume_estimate", intracranial), ("evans_index_estimate", evans)):
        notes.extend(str(w) for w in (node.get("warnings") or []) if w)
        if node.get("reason"):
            notes.append(f"{name}: {node['reason']}")
    missing = [key for key, value in values.items() if value is None]
    if missing:
        notes.append("缺少量測: " + ", ".join(missing))
    return values, list(dict.fromkeys(notes))


def measurement_version(project_root, identifiers=None):
    backend = Path(project_root) / "Brain Hemorrhage Interface" / "backend"
    sources = {}
    for name in ("main.py", "anatomy_pipeline.py", "inference_pipeline.py", "ichseg_worker.py",
                 "totalseg_worker.py", "measurement_log.py", "segmentation_export.py"):
        path = backend / name
        sources[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
    provenance = {"schema": "ct-measurements-18-v1", "source_sha256": sources,
                  "identifiers": identifiers or {}, "units": "volumes=mL; distances=mm; Evans=ratio"}
    digest = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()[:20]
    return "ct18-v1-" + digest, provenance


def atomic_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def file_digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


class MeasurementLog:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.csv_path = self.directory / "data.csv"
        self.db_path = self.directory / "analysis_records.sqlite3"
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._last_error = None
        self._pending = True
        self._pending_payloads = {}
        self._recovery_error = None
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.csv_path.exists() and not self.db_path.exists():
            with self.csv_path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream)
                next(reader, None)
                if any(any(cell for cell in row) for row in reader):
                    raise ValueError("data.csv 已有資料且沒有對應紀錄庫；請先另存保留，不會自動覆寫。")
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    analysis_order INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL, ct_filename TEXT NOT NULL,
                    measurement_version TEXT NOT NULL, started_at TEXT NOT NULL,
                    completed_at TEXT, state TEXT NOT NULL, row_json TEXT,
                    source_sha256 TEXT, details_json TEXT
                );
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT);
            """)
        self.replay_checkpoints()
        self.flush()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def begin(self, source_id, filename, version, source_sha256=None, provenance=None):
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO runs(source_id,ct_filename,measurement_version,started_at,state,source_sha256,details_json)
                   VALUES(?,?,?,?,?,?,?)""",
                (str(source_id), str(filename), version, now(), "running", source_sha256,
                 json.dumps(provenance or {}, ensure_ascii=False)),
            )
            return int(cursor.lastrowid)

    def _base_row(self, order):
        with self._connect() as connection:
            item = connection.execute(
                "SELECT ct_filename,measurement_version,started_at FROM runs WHERE analysis_order=?", (order,)
            ).fetchone()
        if item is None:
            raise ValueError("Unknown analysis order")
        row = dict.fromkeys(COLUMNS, "")
        row.update(ct_filename=item[0], analysis_order=order, measurement_version=item[1],
                   data_kind="real", source_case_reference=item[0])
        return row

    def complete(self, order, analysis, anatomy):
        values, notes = extract_measurements(analysis, anatomy)
        row = self._base_row(order)
        row.update(values)
        row["measurement_status"] = "review" if all(v is not None for v in values.values()) else "unavailable"
        row["notes"] = "；".join(notes)
        return self._save(order, row, "completed")

    def fail(self, order, reason):
        row = self._base_row(order)
        row.update(measurement_status="unavailable", notes="分析失敗或中斷: " + str(reason))
        return self._save(order, row, "failed")

    def _save(self, order, row, state):
        payload = {"analysis_order": order, "row": row, "state": state, "completed_at": now()}
        with self._lock:
            self._pending = True
            self._pending_payloads[order] = payload
            try:
                atomic_json(self.directory / "records" / f"{order:09d}.json", payload)
                self._commit_completed(payload)
            except (OSError, sqlite3.Error) as error:
                self._last_error = str(error)
                journal_saved = (self.directory / "records" / f"{order:09d}.json").is_file()
                return self.status(order, persisted=journal_saved)
            self._pending_payloads.pop(order, None)
            self.flush()
            return self.status(order, persisted=True)

    def _commit_completed(self, payload):
        with self._connect() as connection:
            connection.execute(
                "UPDATE runs SET row_json=?,state=?,completed_at=? WHERE analysis_order=?",
                (json.dumps(payload["row"], ensure_ascii=False, allow_nan=False),
                 payload["state"], payload["completed_at"], payload["analysis_order"]),
            )

    def replay_checkpoints(self):
        with self._lock:
            self._recovery_error = None
            for order, payload in list(self._pending_payloads.items()):
                try:
                    atomic_json(self.directory / "records" / f"{order:09d}.json", payload)
                    self._commit_completed(payload)
                    self._pending_payloads.pop(order, None)
                except (OSError, sqlite3.Error) as error:
                    self._recovery_error = str(error)
            for path in (self.directory / "records").glob("*.json"):
                try:
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    with self._connect() as connection:
                        item = connection.execute("SELECT state FROM runs WHERE analysis_order=?",
                                                  (payload["analysis_order"],)).fetchone()
                    if item and item[0] == "running":
                        self._commit_completed(payload)
                except (OSError, ValueError, KeyError, sqlite3.Error) as error:
                    self._recovery_error = f"完成紀錄待恢復: {error}"
            if self._recovery_error:
                self._last_error = self._recovery_error
                self._pending = True

    def recover_interrupted(self):
        self.replay_checkpoints()
        with self._connect() as connection:
            orders = [r[0] for r in connection.execute("SELECT analysis_order FROM runs WHERE state='running'")]
        for order in orders:
            self.fail(order, "上次程式結束前分析中斷，請重新分析。")

    def flush(self):
        with self._lock:
            if self._pending_payloads or self._recovery_error:
                self._pending = True
                return False
            temporary = None
            try:
                with self._connect() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    old_digest = connection.execute("SELECT value FROM metadata WHERE key='csv_sha256'").fetchone()
                    existing_digest = file_digest(self.csv_path) if self.csv_path.exists() else None
                    if existing_digest is not None and old_digest and existing_digest != old_digest[0]:
                        backups = self.directory / "backups"
                        backups.mkdir(exist_ok=True)
                        backup = backups / ("external_" + existing_digest[:24] + ".csv")
                        if not backup.exists():
                            shutil.copy2(self.csv_path, backup)
                    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="",
                                                     dir=self.directory, suffix=".csv.tmp", delete=False) as stream:
                        temporary = Path(stream.name)
                        writer = csv.DictWriter(stream, fieldnames=COLUMNS, extrasaction="raise")
                        writer.writeheader()
                        for item in connection.execute(
                                "SELECT row_json FROM runs WHERE row_json IS NOT NULL ORDER BY analysis_order"):
                            writer.writerow(json.loads(item[0]))
                        stream.flush()
                        os.fsync(stream.fileno())
                    digest = file_digest(temporary)
                    if existing_digest != digest:
                        os.replace(temporary, self.csv_path)
                    connection.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('csv_sha256',?)", (digest,))
                self._pending = False
                self._last_error = None
                return True
            except (OSError, sqlite3.Error) as error:
                self._pending = True
                self._last_error = str(error)
                return False
            finally:
                if temporary and temporary.exists():
                    try:
                        temporary.unlink()
                    except OSError:
                        pass

    def status(self, order=None, persisted=None):
        with self._lock, self._connect() as connection:
            count = connection.execute("SELECT COUNT(*) FROM runs WHERE row_json IS NOT NULL").fetchone()[0]
        result = {"analysis_order": order, "csv_synced": not self._pending, "row_count": count,
                  "csv_path": str(self.csv_path), "pending_reason": self._last_error}
        if persisted is not None:
            result["persisted"] = persisted
        return result

    def start_retry(self, interval=10):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        def retry():
            while not self._stop.wait(interval):
                try:
                    if self._pending:
                        self.replay_checkpoints()
                        self.flush()
                except Exception as error:
                    self._last_error = str(error)
        self._thread = threading.Thread(target=retry, name="measurement-csv-sync", daemon=True)
        self._thread.start()

    def stop_retry(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
