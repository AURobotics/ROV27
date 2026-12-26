#!/usr/bin/env python3
"""ROV27 Float — Unified Shore Station Entrypoint.

Manages the local Mosquitto broker (starting it automatically if needed),
subscribes to the float's MQTT topics, persists all packets to CSV on disk,
and provides a simple command prompt to send commands to the float.
"""

from __future__ import annotations

import argparse
import sys
import time

try:
    from .broker import MosquittoBroker
    from .protocol import DEFAULT_COMPANY_ID, TelemetryPacket
    from .recorder import PacketRecorder
    from .subscriber import FloatSubscriber
except ImportError:
    from broker import MosquittoBroker
    from protocol import DEFAULT_COMPANY_ID, TelemetryPacket
    from recorder import PacketRecorder
    from subscriber import FloatSubscriber


def main() -> int:
    parser = argparse.ArgumentParser(description="ROV27 Float Shore Station")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port (default: 1883)")
    parser.add_argument("--company-id", default=DEFAULT_COMPANY_ID, help="MATE company ID")
    args = parser.parse_args()

    with MosquittoBroker(host=args.host, port=args.port), PacketRecorder() as recorder:
        print(f"[Shore] Session logs -> {recorder.session_dir}")

        def handle_status(state: str, retained: bool) -> None:
            suffix = " (retained)" if retained else ""
            print(f"[STATUS] {state}{suffix}")

        def handle_packet(pkt: TelemetryPacket) -> None:
            recorder.record(pkt)
            tag = "Mic'd Up" if pkt.profile_id == 0 else f"Profile #{pkt.profile_id}"
            print(f"{pkt.format_display()}   [{tag} | seq={pkt.seq}]")

        with FloatSubscriber(
            host=args.host,
            port=args.port,
            company_id=args.company_id,
            on_packet=handle_packet,
            on_status=handle_status,
        ) as sub:
            print(f"[Shore] Listening for float '{args.company_id}'. Commands: dive | sample | status | quit")
            try:
                if not sys.stdin.isatty():
                    while True:
                        time.sleep(0.5)
                else:
                    for line in sys.stdin:
                        cmd = line.strip().lower()
                        if not cmd:
                            continue
                        if cmd in ("q", "quit", "exit"):
                            break
                        if sub.float_state != "ONLINE":
                            print(
                                f"[Shore] WARN: Float state is {sub.float_state or 'UNKNOWN'} "
                                "(command will be missed if float is offline)"
                            )
                        if sub.send_command(cmd):
                            print(f"[Shore -> Float] Sent '{cmd}'")
                        else:
                            print(f"[Shore] Failed to send '{cmd}'")
            except KeyboardInterrupt:
                print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
