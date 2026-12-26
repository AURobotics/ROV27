#!/usr/bin/env python3
"""usage: check_bag.py <bag_dir>  -> topic table + setpoint_vs_actual.png, exit 1 if a topic is missing."""
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

reader = rosbag2_py.SequentialReader()
reader.open(rosbag2_py.StorageOptions(uri=sys.argv[1], storage_id="mcap"),
            rosbag2_py.ConverterOptions("", ""))
types = {t.name: get_message(t.type) for t in reader.get_all_topics_and_types()}
data = {}
while reader.has_next():
    name, raw, ns = reader.read_next()
    data.setdefault(name, []).append((ns / 1e9, deserialize_message(raw, types[name])))

missing = []
for name in (pathlib.Path(__file__).parent / "topics.txt").read_text().split():
    s = data.get(name, [])
    dt = s[-1][0] - s[0][0] if len(s) > 1 else 0
    print(f"{name:24} {len(s):6} msgs {(len(s) - 1) / dt if dt else 0:6.1f} Hz")
    if not s:
        missing.append(name)

t0 = min(s[0][0] for s in data.values())
fig, axes = plt.subplots(4, 1, figsize=(9, 10), sharex=True)
panels = [("depth (m)", "depth", "data"), ("roll (deg)", "attitude", "x"),
          ("pitch (deg)", "attitude", "y"), ("yaw (deg)", "attitude", "z")]
for ax, (title, base, field) in zip(axes, panels):
    for topic, label in ((f"/setpoint/{base}", "setpoint"), (f"/sensors/{base}", "actual")):
        s = data.get(topic, [])
        ax.plot([t - t0 for t, _ in s], [getattr(m, field) for _, m in s], label=label)
    ax.set_ylabel(title)
    ax.legend()
axes[-1].set_xlabel("time (s)")
fig.tight_layout()
fig.savefig("setpoint_vs_actual.png", dpi=90)
if missing:
    sys.exit(f"MISSING: {missing}")
print("all topics present")
