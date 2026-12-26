"""Unit tests for the ROV27 float shore `comms` package."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import tempfile
import threading
import unittest

import paho.mqtt.client as mqtt

from software.comms import DEFAULT_COMPANY_ID, FloatTopics, ShoreComms, TelemetryPacket
from software.comms.mqtt.broker import MosquittoBroker, is_broker_reachable, is_local_host
from software.comms.mqtt.protocol import encode_command, parse_status
from software.comms.mqtt.subscriber import FloatSubscriber
from software.comms.storage.recorder import DEFAULT_LOGS_ROOT, PacketRecorder


class ShoreCommsTests(unittest.TestCase):
    def test_packet_codec_and_company_filter(self) -> None:
        raw = json.dumps(
            {
                "company_id": "EX00",
                "seq": 3,
                "profile_id": 1,
                "time_ms": 62270,
                "pressure_kpa": 20.05,
                "depth_m": 2.05,
                "temp_c": 23.78,
                "light": 0.421,
            }
        )
        pkt = TelemetryPacket.from_json(raw, expected_company_id=DEFAULT_COMPANY_ID)
        self.assertEqual(pkt.seq, 3)
        self.assertEqual(pkt.profile_id, 1)
        self.assertIn("20.05 kPa", pkt.format_display())
        self.assertIn("2.05 meters", pkt.format_display())

        with self.assertRaises(ValueError):
            TelemetryPacket.from_json(raw, expected_company_id="EX01")

    def test_packet_validation_rejects_malformed_fields(self) -> None:
        base = {
            "company_id": "EX00",
            "seq": 1,
            "profile_id": 1,
            "time_ms": 1000,
            "pressure_kpa": 9.8,
            "depth_m": 1.0,
            "temp_c": 23.6,
            "light": 0.5,
        }
        bad_cases = [
            {**base, "company_id": 123},
            {**base, "company_id": "   "},
            {**base, "pressure_kpa": None},
            {**base, "depth_m": float("nan")},
            {**base, "temp_c": float("inf")},
            {**base, "seq": -1},
            {**base, "time_ms": True},
            {k: v for k, v in base.items() if k != "seq"},
        ]
        for case in bad_cases:
            with self.assertRaises(ValueError):
                TelemetryPacket.from_json(json.dumps(case), expected_company_id="EX00")

    def test_topics_status_and_command_format(self) -> None:
        topics = FloatTopics("EX00")
        self.assertEqual(topics.status, "aurobotics/float/EX00/status")
        self.assertEqual(topics.telemetry, "aurobotics/float/EX00/telemetry")
        self.assertEqual(topics.cmd, "aurobotics/float/EX00/cmd")
        self.assertEqual(parse_status(b'{"state":"DIVING"}'), "DIVING")
        self.assertEqual(encode_command("dive"), '{"cmd":"dive"}')

    def test_recorder_defaults_to_software_logs_and_writes_csvs(self) -> None:
        software_root = Path(__file__).resolve().parents[1]
        self.assertEqual(DEFAULT_LOGS_ROOT, software_root / "logs")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with PacketRecorder(logs_root=root, session_name="run_1") as rec:
                rec.record(TelemetryPacket("EX00", 5000, 0.0, 0.0, 24.3, 0.90, seq=0, profile_id=0))
                rec.record(TelemetryPacket("EX00", 10000, 19.5, 2.0, 23.8, 0.42, seq=1, profile_id=1))
                rec.record(TelemetryPacket("EX00", 20000, 19.6, 2.0, 23.7, 0.41, seq=2, profile_id=2))

            latest = root / "latest"
            self.assertTrue(latest.is_symlink())
            self.assertTrue((latest / "all_packets.csv").exists())
            self.assertFalse((latest / "profile_0.csv").exists())

            with (latest / "profile_1.csv").open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["seq"], "1")
            self.assertEqual(rows[0]["depth_m"], "2.000")

    def test_subscriber_deduplicates_seq0_qos1_retry_and_detects_reboots(self) -> None:
        received: list[tuple[int, int]] = []
        sub = FloatSubscriber(
            company_id="EX00",
            on_packet=lambda p: received.append((p.seq, p.time_ms)),
        )

        def feed(seq: int, time_ms: int) -> None:
            payload = json.dumps(
                {
                    "company_id": "EX00",
                    "seq": seq,
                    "profile_id": 1 if seq > 0 else 0,
                    "time_ms": time_ms,
                    "pressure_kpa": 0.0,
                    "depth_m": 0.0,
                    "temp_c": 24.0,
                    "light": 0.8,
                }
            ).encode("utf-8")
            sub._handle_telemetry(payload)

        feed(0, 5000)
        feed(0, 5000)
        feed(0, 6200)
        feed(1, 10000)
        feed(1, 10000)
        feed(2, 15000)
        feed(1, 8500)
        feed(0, 6200)
        feed(1, 12000)

        self.assertEqual(
            received,
            [
                (0, 5000),
                (0, 6200),
                (1, 10000),
                (2, 15000),
                (1, 8500),
                (0, 6200),
                (1, 12000),
            ],
        )

    def test_subscriber_tracks_float_state_and_unique_client_id(self) -> None:
        sub_default = FloatSubscriber(company_id="EX00")
        self.assertTrue(sub_default.client_id.startswith("rov27-float-shore-ex00-"))
        self.assertIsNone(sub_default.float_state)

        sub_default._handle_status(b'{"state":"ONLINE"}', retained=True)
        self.assertEqual(sub_default.float_state, "ONLINE")
        sub_default._handle_status(b'{"state":"DIVING"}', retained=False)
        self.assertEqual(sub_default.float_state, "DIVING")

        sub_custom = FloatSubscriber(company_id="EX00", client_id="gui-viewer")
        self.assertEqual(sub_custom.client_id, "gui-viewer")

    def test_managed_broker_supports_custom_port_automatically(self) -> None:
        self.assertTrue(is_local_host("127.0.0.1"))
        self.assertFalse(is_local_host("198.51.100.1"))

        self.assertFalse(is_broker_reachable("127.0.0.1", 18894))
        with MosquittoBroker(host="127.0.0.1", port=18894):
            self.assertTrue(is_broker_reachable("127.0.0.1", 18894))
        self.assertFalse(is_broker_reachable("127.0.0.1", 18894))

    def test_shore_comms_facade_end_to_end(self) -> None:
        port = 18895
        packet_event = threading.Event()
        cmd_event = threading.Event()
        received_packets: list[TelemetryPacket] = []
        received_cmds: list[str] = []

        with tempfile.TemporaryDirectory() as tmp:
            logs_root = Path(tmp)
            with ShoreComms(
                host="127.0.0.1",
                port=port,
                company_id="EX00",
                on_packet=lambda p: (received_packets.append(p), packet_event.set()),
                logs_root=logs_root,
                session_name="facade_test",
            ) as comms:
                self.assertEqual(comms.session_dir, logs_root / "facade_test")

                sim_float = mqtt.Client(
                    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                    client_id="sim-float-test",
                )
                ready = threading.Event()

                def on_connect(client, _ud, _fl, _rc, _pr) -> None:
                    client.subscribe(comms.topics.cmd, qos=1)
                    ready.set()

                def on_message(_client, _ud, msg) -> None:
                    received_cmds.append(msg.payload.decode("utf-8"))
                    cmd_event.set()

                sim_float.on_connect = on_connect
                sim_float.on_message = on_message
                sim_float.connect("127.0.0.1", port, keepalive=30)
                sim_float.loop_start()
                try:
                    self.assertTrue(ready.wait(2.0))
                    sim_float.publish(comms.topics.status, '{"state":"ONLINE"}', qos=1, retain=True).wait_for_publish()
                    sim_float.publish(
                        comms.topics.telemetry,
                        json.dumps(
                            {
                                "company_id": "EX00",
                                "seq": 1,
                                "profile_id": 1,
                                "time_ms": 57270,
                                "pressure_kpa": 19.3,
                                "depth_m": 1.97,
                                "temp_c": 23.85,
                                "light": 0.42,
                            }
                        ),
                        qos=1,
                    ).wait_for_publish()

                    self.assertTrue(packet_event.wait(2.0))
                    self.assertEqual(len(received_packets), 1)
                    self.assertTrue(comms.is_float_online)

                    self.assertTrue(comms.send_command("dive"))
                    self.assertTrue(cmd_event.wait(2.0))
                    self.assertEqual(received_cmds, ['{"cmd":"dive"}'])
                finally:
                    sim_float.disconnect()
                    sim_float.loop_stop()

            self.assertTrue((logs_root / "latest" / "profile_1.csv").exists())
            self.assertFalse(is_broker_reachable("127.0.0.1", port))


if __name__ == "__main__":
    unittest.main()
