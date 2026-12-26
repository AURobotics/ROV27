#!/usr/bin/env python3
"""ROV27 Float — CLI Shore Station Entrypoint.

Drives `ShoreComms` (the same public interface a future GUI will use) from the
terminal to receive packets, record CSVs, and send commands to the float.
"""

from __future__ import annotations

import argparse
import signal
import sys
import time

try:
    from .comms import DEFAULT_COMPANY_ID, ShoreComms, TelemetryPacket
except ImportError:
    from comms import DEFAULT_COMPANY_ID, ShoreComms, TelemetryPacket


def main() -> int:
    parser = argparse.ArgumentParser(description="ROV27 Float Shore Station")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port (default: 1883)")
    parser.add_argument("--company-id", default=DEFAULT_COMPANY_ID, help="MATE company ID")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    def handle_status(state: str, retained: bool) -> None:
        suffix = " (retained)" if retained else ""
        print(f"[STATUS] {state}{suffix}")

    def handle_packet(pkt: TelemetryPacket) -> None:
        tag = "Mic'd Up" if pkt.profile_id == 0 else f"Profile #{pkt.profile_id}"
        print(f"{pkt.format_display()}   [{tag} | seq={pkt.seq}]")

    with ShoreComms(
        host=args.host,
        port=args.port,
        company_id=args.company_id,
        on_packet=handle_packet,
        on_status=handle_status,
    ) as comms:
        print(f"[Shore] Session logs -> {comms.session_dir}")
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
                    if not comms.is_float_online:
                        print(
                            f"[Shore] WARN: Float state is {comms.float_state or 'UNKNOWN'} "
                            "(command will be missed if float is offline)"
                        )
                    if comms.send_command(cmd):
                        print(f"[Shore -> Float] Sent '{cmd}'")
                    else:
                        print(f"[Shore] Failed to send '{cmd}'")
        except KeyboardInterrupt:
            print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
