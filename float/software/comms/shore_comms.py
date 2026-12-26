"""High-level shore communication facade for CLI and future GUI."""

from __future__ import annotations

from pathlib import Path

from .mqtt.broker import DEFAULT_PORT, MosquittoBroker
from .mqtt.protocol import DEFAULT_COMPANY_ID, FloatTopics, TelemetryPacket
from .mqtt.subscriber import FloatSubscriber, PacketCallback, StatusCallback
from .storage.recorder import PacketRecorder


class ShoreComms:
    """Single entry-point managing MQTT broker, float subscriber, and CSV recording."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        company_id: str = DEFAULT_COMPANY_ID,
        on_packet: PacketCallback | None = None,
        on_status: StatusCallback | None = None,
        record_csv: bool = True,
        logs_root: Path | None = None,
        session_name: str | None = None,
        client_id: str | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.company_id = company_id
        self.on_packet = on_packet
        self.on_status = on_status

        self._broker = MosquittoBroker(host=host, port=port)
        self._recorder = (
            PacketRecorder(logs_root=logs_root, session_name=session_name)
            if record_csv
            else None
        )
        self._subscriber = FloatSubscriber(
            host=host,
            port=port,
            company_id=company_id,
            on_packet=self._dispatch_packet,
            on_status=self._dispatch_status,
            client_id=client_id,
        )
        self._started = False

    @property
    def topics(self) -> FloatTopics:
        return self._subscriber.topics

    @property
    def float_state(self) -> str | None:
        return self._subscriber.float_state

    @property
    def is_float_online(self) -> bool:
        return self._subscriber.float_state == "ONLINE"

    @property
    def session_dir(self) -> Path | None:
        return self._recorder.session_dir if self._recorder is not None else None

    def start(self) -> None:
        if self._started:
            return
        try:
            self._broker.start()
            if self._recorder is not None:
                self._recorder.open()
            self._subscriber.start()
            self._started = True
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        self._subscriber.stop()
        if self._recorder is not None:
            self._recorder.close()
        self._broker.stop()
        self._started = False

    def send_command(self, cmd: str) -> bool:
        return self._subscriber.send_command(cmd)

    def __enter__(self) -> ShoreComms:
        self.start()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.stop()

    def _dispatch_packet(self, pkt: TelemetryPacket) -> None:
        if self._recorder is not None:
            self._recorder.record(pkt)
        if self.on_packet is not None:
            self.on_packet(pkt)

    def _dispatch_status(self, state: str, retained: bool) -> None:
        if self.on_status is not None:
            self.on_status(state, retained)
