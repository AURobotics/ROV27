"""Disk persistence for float telemetry packets."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
import threading
from typing import TextIO

try:
    from .protocol import TelemetryPacket
except ImportError:
    from protocol import TelemetryPacket

CSV_COLUMNS = (
    "received_utc",
    "company_id",
    "profile_id",
    "seq",
    "time_ms",
    "pressure_kpa",
    "depth_m",
    "temp_c",
    "light",
)


class PacketRecorder:
    """Writes telemetry to `logs/<session>/all_packets.csv` and `profile_<N>.csv`.

    Maintains a `logs/latest` symlink pointing to the active session folder so
    plotting or analysis scripts can always read `logs/latest/profile_1.csv`.
    """

    def __init__(self, logs_root: Path | None = None, session_name: str | None = None) -> None:
        root = logs_root or (Path(__file__).resolve().parent / "logs")
        name = session_name or datetime.now().strftime("%Y%m%d_%H%M%S")
        self.logs_root = root
        self.session_dir = root / name
        self._lock = threading.Lock()
        self._files: dict[str, tuple[TextIO, csv.writer]] = {}
        self._opened = False

    def open(self) -> None:
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self._open_csv("all_packets.csv")
        self._update_latest_symlink()
        self._opened = True

    def record(self, pkt: TelemetryPacket) -> None:
        now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        row = (
            now_utc,
            pkt.company_id,
            pkt.profile_id,
            pkt.seq,
            pkt.time_ms,
            f"{pkt.pressure_kpa:.3f}",
            f"{pkt.depth_m:.3f}",
            f"{pkt.temp_c:.3f}",
            f"{pkt.light:.4f}",
        )
        with self._lock:
            if not self._opened:
                self.open()
            self._write_row("all_packets.csv", row)
            if pkt.profile_id > 0:
                self._write_row(f"profile_{pkt.profile_id}.csv", row)

    def close(self) -> None:
        with self._lock:
            for handle, _ in self._files.values():
                handle.close()
            self._files.clear()
            self._opened = False

    def __enter__(self) -> PacketRecorder:
        self.open()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.close()

    def _open_csv(self, filename: str) -> tuple[TextIO, csv.writer]:
        if filename not in self._files:
            path = self.session_dir / filename
            is_new = not path.exists() or path.stat().st_size == 0
            handle = path.open("a", newline="", encoding="utf-8")
            writer = csv.writer(handle)
            if is_new:
                writer.writerow(CSV_COLUMNS)
                handle.flush()
            self._files[filename] = (handle, writer)
        return self._files[filename]

    def _write_row(self, filename: str, row: tuple) -> None:
        handle, writer = self._open_csv(filename)
        writer.writerow(row)
        handle.flush()

    def _update_latest_symlink(self) -> None:
        latest = self.logs_root / "latest"
        tmp_link = self.logs_root / ".latest_tmp"
        try:
            if tmp_link.is_symlink() or tmp_link.exists():
                tmp_link.unlink()
            tmp_link.symlink_to(self.session_dir.name)
            tmp_link.replace(latest)
        except OSError:
            pass
