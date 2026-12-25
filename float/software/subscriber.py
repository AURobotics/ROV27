"""Shore-side MQTT subscriber for the ROV27 float."""

from __future__ import annotations

from collections.abc import Callable
import threading

import paho.mqtt.client as mqtt

try:
    from .protocol import (
        DEFAULT_COMPANY_ID,
        FloatTopics,
        TelemetryPacket,
        encode_command,
        parse_status,
    )
except ImportError:
    from protocol import (
        DEFAULT_COMPANY_ID,
        FloatTopics,
        TelemetryPacket,
        encode_command,
        parse_status,
    )

PacketCallback = Callable[[TelemetryPacket], None]
StatusCallback = Callable[[str, bool], None]


class FloatSubscriber:
    """Subscribes to float MQTT topics, deduplicates QoS 1 retries, and dispatches callbacks."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 1883,
        company_id: str = DEFAULT_COMPANY_ID,
        on_packet: PacketCallback | None = None,
        on_status: StatusCallback | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.topics = FloatTopics(company_id=company_id)
        self.on_packet = on_packet
        self.on_status = on_status

        self._lock = threading.Lock()
        self._seen: dict[int, int] = {}

        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"rov27-float-shore-{company_id.lower()}",
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def start(self) -> None:
        self._client.connect(self.host, self.port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.loop_stop()
        try:
            self._client.disconnect()
        except Exception:
            pass

    def send_command(self, cmd: str) -> bool:
        payload = encode_command(cmd)
        info = self._client.publish(self.topics.cmd, payload=payload, qos=1, retain=False)
        return info.rc == mqtt.MQTT_ERR_SUCCESS

    def __enter__(self) -> FloatSubscriber:
        self.start()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.stop()

    def _on_connect(self, client: mqtt.Client, _userdata, _flags, reason_code, _props) -> None:
        if reason_code.is_failure:
            print(f"[Subscriber] Broker refused connection: {reason_code}")
            return
        client.subscribe([(self.topics.status, 1), (self.topics.telemetry, 1)])

    def _on_message(self, _client: mqtt.Client, _userdata, msg: mqtt.MQTTMessage) -> None:
        if msg.topic == self.topics.status:
            self._handle_status(msg.payload, msg.retain)
        elif msg.topic == self.topics.telemetry:
            self._handle_telemetry(msg.payload)

    def _handle_status(self, payload: bytes, retained: bool) -> None:
        try:
            state = parse_status(payload)
        except ValueError:
            state = payload.decode("utf-8", errors="replace")
        if self.on_status is not None:
            self.on_status(state, retained)

    def _handle_telemetry(self, payload: bytes) -> None:
        try:
            pkt = TelemetryPacket.from_json(payload, expected_company_id=self.topics.company_id)
        except ValueError as exc:
            print(f"[Subscriber] Dropped invalid packet: {exc}")
            return

        with self._lock:
            if pkt.seq == 0 and len(self._seen) > 1:
                # Sequence restarted at 0 after advancing past 0 -> ESP32 rebooted
                self._seen.clear()
            elif pkt.seq == 0 and 0 in self._seen and self._seen[0] != pkt.time_ms:
                # Rebooted right after Mic'd Up with a new float boot timestamp
                self._seen.clear()

            if pkt.seq in self._seen:
                return
            self._seen[pkt.seq] = pkt.time_ms

        if self.on_packet is not None:
            self.on_packet(pkt)
