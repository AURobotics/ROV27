#!/usr/bin/env python3
"""Fake ROV: publishes every topic in topics.txt. Never run next to the real vehicle."""
import math

import rclpy
from geometry_msgs.msg import Twist, Vector3
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import Imu
from std_msgs.msg import Bool, Float32, Float32MultiArray, String, UInt32


class Dummy(Node):
    def __init__(self):
        super().__init__("dummy_rov")
        types = {"/sensors/imu": Imu, "/sensors/attitude": Vector3, "/sensors/depth": Float32,
                 "/setpoint/depth": Float32, "/setpoint/attitude": Vector3, "/cmd_vel": Twist,
                 "/actuator_cmd": Float32MultiArray, "/comms/mcu_heartbeat": UInt32,
                 "/comms/station_heartbeat": UInt32, "/mission/state": String,
                 "/mission/mode_cmd": String, "/safety/estop_cmd": Bool,
                 "/safety/status": String}
        self.p = {n: self.create_publisher(t, n, 10) for n, t in types.items()}
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.leak = self.create_publisher(Bool, "/leak", latched)
        self.leak.publish(Bool(data=False))
        self.n, self.depth, self.att = 0, 0.0, [0.0, 0.0, 0.0]
        self.create_timer(0.02, self.tick)  # 50 Hz

    def tick(self):
        t = self.n * 0.02
        dsp = 1.5 if 3 <= t < 14 else 0.5
        asp = [0.0, 10.0 if 6 <= t < 12 else 0.0, 45.0 if t >= 8 else 0.0]  # r, p, y
        self.depth += (dsp - self.depth) * 0.02
        self.att = [a + (s - a) * 0.04 for a, s in zip(self.att, asp)]
        imu = Imu()
        imu.header.stamp = self.get_clock().now().to_msg()
        imu.header.frame_id = "imu_link"
        imu.linear_acceleration.z = 9.81
        self.p["/sensors/imu"].publish(imu)
        self.p["/sensors/depth"].publish(Float32(data=self.depth))
        self.p["/setpoint/depth"].publish(Float32(data=dsp))
        for name, v in (("/sensors/attitude", self.att), ("/setpoint/attitude", asp)):
            self.p[name].publish(Vector3(x=v[0], y=v[1], z=v[2]))
        cmd = Twist()
        cmd.linear.x = 0.3 * math.sin(t)
        self.p["/cmd_vel"].publish(cmd)
        self.p["/actuator_cmd"].publish(Float32MultiArray(data=[cmd.linear.x] * 8))
        self.p["/mission/state"].publish(String(data="manual"))
        self.p["/mission/mode_cmd"].publish(String(data="manual"))
        self.p["/safety/estop_cmd"].publish(Bool(data=False))
        self.p["/safety/status"].publish(String(data="ok"))
        if self.n % 10 == 0:  # 5 Hz
            for hb in ("/comms/mcu_heartbeat", "/comms/station_heartbeat"):
                self.p[hb].publish(UInt32(data=self.n // 10))
        self.n += 1


if __name__ == "__main__":
    rclpy.init()
    try:
        rclpy.spin(Dummy())
    except KeyboardInterrupt:
        pass
