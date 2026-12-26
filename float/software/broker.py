"""Managed local Mosquitto broker lifecycle."""

from __future__ import annotations

from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from typing import IO

DEFAULT_PORT = 1883
LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", ""}


def is_broker_reachable(host: str, port: int, timeout_s: float = 0.25) -> bool:
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    try:
        with socket.create_connection((probe_host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def is_local_host(host: str) -> bool:
    if host in LOCAL_HOSTS:
        return True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((host, 0))
            return True
    except OSError:
        return False


def _detect_lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            return None if ip.startswith("127.") else ip
    except OSError:
        return None


class MosquittoBroker:
    """Ensures a local Mosquitto broker is running, spawning one only if needed."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        config_path: Path | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._explicit_config = config_path
        self._temp_config: Path | None = None
        self._stderr_file: IO[str] | None = None
        self._proc: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        if not is_local_host(self.host):
            return

        if is_broker_reachable(self.host, self.port):
            lan_ip = _detect_lan_ip()
            if lan_ip and not is_broker_reachable(lan_ip, self.port):
                print(
                    f"[Broker] WARN: Existing broker on port {self.port} only listens on "
                    f"localhost; ESP32 on LAN ({lan_ip}) will not be able to connect!"
                )
            else:
                print(f"[Broker] Using existing MQTT broker on {self.host}:{self.port}")
            return

        binary = shutil.which("mosquitto")
        if binary is None:
            raise RuntimeError("'mosquitto' binary not found in PATH")

        config_path = self._resolve_config()
        # Use an unlinked temp file instead of subprocess.PIPE so long-running mosquitto
        # logs can never fill a 64 KB pipe buffer and block the broker.
        self._stderr_file = tempfile.TemporaryFile(mode="w+", encoding="utf-8")
        self._proc = subprocess.Popen(
            [binary, "-c", str(config_path)],
            stdout=subprocess.DEVNULL,
            stderr=self._stderr_file,
        )

        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                self._stderr_file.flush()
                self._stderr_file.seek(0)
                err = self._stderr_file.read().strip()
                self.stop()
                raise RuntimeError(f"mosquitto exited immediately: {err}")
            if is_broker_reachable("127.0.0.1", self.port):
                print(f"[Broker] Started managed mosquitto (0.0.0.0:{self.port})")
                return
            time.sleep(0.05)

        self.stop()
        raise RuntimeError(f"mosquitto failed to listen on port {self.port} within 2.5s")

    def stop(self) -> None:
        if self._proc is not None:
            if self._proc.poll() is None:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=1.0)
            self._proc = None
            print("[Broker] Stopped managed mosquitto")

        if self._stderr_file is not None:
            self._stderr_file.close()
            self._stderr_file = None

        if self._temp_config is not None:
            self._temp_config.unlink(missing_ok=True)
            self._temp_config = None

    def __enter__(self) -> MosquittoBroker:
        self.start()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.stop()

    def _resolve_config(self) -> Path:
        if self._explicit_config is not None:
            return self._explicit_config
        if self.port == DEFAULT_PORT:
            return Path(__file__).resolve().parent / "mosquitto.conf"

        with tempfile.NamedTemporaryFile(
            mode="w",
            prefix="rov27_mosquitto_",
            suffix=".conf",
            encoding="utf-8",
            delete=False,
        ) as f:
            f.write(
                f"listener {self.port} 0.0.0.0\n"
                "allow_anonymous true\n"
                "persistence false\n"
            )
            self._temp_config = Path(f.name)
        return self._temp_config
