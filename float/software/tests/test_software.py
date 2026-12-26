"""Unit tests for the ROV27 float shore MQTT modules."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import tempfile
import unittest

from software.broker import MosquittoBroker, is_broker_reachable, is_local_host
from software.protocol import FloatTopics, TelemetryPacket, encode_command, parse_status
from software.recorder import PacketRecorder
from software.subscriber import FloatSubscriber


class ShoreSoftwareTests(unittest.TestCase):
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
        pkt = TelemetryPacket.from_json(raw, expected_company_id="EX00")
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
            {**base, "company_id": 123},          # non-string company_id
            {**base, "company_id": "   "},        # blank company_id
            {**base, "pressure_kpa": None},       # NaN/Inf serialized as null
            {**base, "depth_m": float("nan")},    # non-finite float
            {**base, "temp_c": float("inf")},     # infinite float
            {**base, "seq": -1},                  # negative seq
            {**base, "time_ms": True},            # bool masquerading as int
            {k: v for k, v in base.items() if k != "seq"},  # missing required seq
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

    def test_recorder_writes_all_and_per_profile_csvs_with_latest_symlink(self) -> None:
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

        feed(0, 5000)   # initial Mic'd Up
        feed(0, 5000)   # QoS 1 duplicate of seq=0 -> ignored
        feed(0, 6200)   # immediate reboot with new boot time_ms -> accepted
        feed(1, 10000)
        feed(1, 10000)  # QoS 1 duplicate of seq=1 -> ignored
        feed(2, 15000)
        feed(1, 8500)   # reboot skipping seq=0 (new time_ms for seq=1) -> accepted
        feed(0, 6200)   # reboot after seq > 0 (even with same time_ms) -> accepted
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


if __name__ == "__main__":
    unittest.main()
