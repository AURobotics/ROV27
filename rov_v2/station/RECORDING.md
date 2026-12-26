# Recording a pool run

**Format: MCAP.** Self-describing, a crash loses little data, opens directly in Foxglove and PlotJuggler.

**One-time setup (station, where bag_recorder runs):** `sudo apt install ros-$ROS_DISTRO-rosbag2-storage-mcap`

## Standard topics (`topics.txt`)
| Topic | Content |
|---|---|
| /sensors/imu, /sensors/attitude, /sensors/depth | IMU, roll/pitch/yaw (deg), depth (m) |
| /setpoint/depth, /setpoint/attitude | controller setpoints (not in the architecture graph, needed for plots) |
| /cmd_vel, /actuator_cmd | thruster and actuator commands |
| /comms/mcu_heartbeat, /comms/station_heartbeat | heartbeats |
| /mission/state, /mission/mode_cmd, /safety/status, /safety/estop_cmd, /leak | state and safety |

## Each run
1. Source ROS, start the vehicle nodes, check `ros2 topic list`.
2. `bash record.sh depth_tune_1` and confirm it subscribes to all topics.
3. Do the run. Note the PID gains and anything odd.
4. Ctrl+C **once** and wait for it to exit. Don't cut power before that.
5. `python3 check_bag.py ~/rov_bags/<folder>`: every topic present, rates sensible.
6. Back up the bag folder.

## Review
Foxglove: open the `.mcap`, then Layouts > Import from file > `foxglove_layout.json`.

## Dry run without the ROV
Terminal 1: `bash record.sh dry`. Terminal 2: `python3 dummy_rov.py` for ~20 s. Stop both, run step 5.
