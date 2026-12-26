"""2027 MATE Float MQTT topic contract and packet codec."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from typing import Any

TOPIC_PREFIX = "aurobotics/float"
DEFAULT_COMPANY_ID = "EX00"


@dataclass(frozen=True)
class FloatTopics:
    """Unidirectional MQTT topics namespaced by MATE company ID."""

    company_id: str = DEFAULT_COMPANY_ID
    prefix: str = TOPIC_PREFIX

    @property
    def status(self) -> str:
        return f"{self.prefix}/{self.company_id}/status"

    @property
    def telemetry(self) -> str:
        return f"{self.prefix}/{self.company_id}/telemetry"

    @property
    def cmd(self) -> str:
        return f"{self.prefix}/{self.company_id}/cmd"


@dataclass(frozen=True)
class TelemetryPacket:
    """2027 MATE Float Defined Data Packet."""

    company_id: str
    time_ms: int
    pressure_kpa: float
    depth_m: float
    temp_c: float
    light: float
    seq: int = 0
    profile_id: int = 0

    @classmethod
    def from_json(
        cls,
        raw: str | bytes,
        expected_company_id: str | None = None,
    ) -> TelemetryPacket:
        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError("JSON root must be an object")

        for key in (
            "company_id",
            "seq",
            "profile_id",
            "time_ms",
            "pressure_kpa",
            "depth_m",
            "temp_c",
            "light",
        ):
            if key not in data:
                raise ValueError(f"Missing required field '{key}'")

        raw_cid = data["company_id"]
        if not isinstance(raw_cid, str) or not raw_cid.strip():
            raise ValueError("company_id must be a non-empty string")
        company_id = raw_cid.strip()
        if expected_company_id and company_id != expected_company_id:
            raise ValueError(
                f"Rejected foreign company_id '{company_id}' (expected '{expected_company_id}')"
            )

        return cls(
            company_id=company_id,
            time_ms=_as_uint(data["time_ms"], "time_ms"),
            pressure_kpa=_as_float(data["pressure_kpa"], "pressure_kpa"),
            depth_m=_as_float(data["depth_m"], "depth_m"),
            temp_c=_as_float(data["temp_c"], "temp_c"),
            light=_as_float(data["light"], "light"),
            seq=_as_uint(data["seq"], "seq"),
            profile_id=_as_uint(data["profile_id"], "profile_id"),
        )

    def format_elapsed_time(self) -> str:
        total_s, ms = divmod(self.time_ms, 1000)
        minutes, seconds = divmod(total_s, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}"

    def format_display(self, light_unit: str = "V") -> str:
        unit = f" {light_unit}" if light_unit else ""
        return (
            f"{self.company_id}  {self.format_elapsed_time()}  "
            f"{self.pressure_kpa:6.2f} kPa  {self.depth_m:5.2f} meters  "
            f"{self.temp_c:5.2f}°C  {self.light:6.3f}{unit}"
        )


def parse_status(raw: str | bytes) -> str:
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    text = text.strip()
    if text.startswith("{"):
        data = json.loads(text)
        if isinstance(data, dict) and "state" in data:
            return str(data["state"])
    return text


def encode_command(cmd: str) -> str:
    return json.dumps({"cmd": cmd}, separators=(",", ":"))


def _as_uint(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise ValueError(f"'{name}' must be a non-negative integer")
    return val


def _as_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"'{name}' must be a number")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"'{name}' must be finite")
    return out
