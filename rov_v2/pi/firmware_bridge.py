#!/usr/bin/env python3
import math
import time

import rclpy
import serial
from geometry_msgs.msg import Twist, Vector3
from rclpy.node import Node
from sensor_msgs.msg import Imu
from std_msgs.msg import Bool, Float32MultiArray, UInt32

import protocol as p


def milli(v):
    return int(max(-1.0, min(1.0, v)) * 1000) if math.isfinite(v) else 0


def quaternion(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy, cr * cp * cy + sr * sp * sy)


class FirmwareBridge(Node):
    def __init__(self):
        super().__init__("firmware_bridge")
        self.port = self.declare_parameter("port", "/dev/serial0").value
        self.ser, self.rx, self.seq = None, bytearray(), 0
        self.cmd, self.cmd_time, self.station_ok = p.CmdVel(), 0.0, True
        self.imu_pub = self.create_publisher(Imu, "/sensors/imu", 10)
        self.att_pub = self.create_publisher(Vector3, "/sensors/attitude", 10)  # deg, for plots
        self.hb_pub = self.create_publisher(UInt32, "/comms/mcu_heartbeat", 10)
        self.create_subscription(Twist, "/cmd_vel", self.on_cmd, 1)
        self.create_subscription(Bool, "/comms/station_status", self.on_station, 10)
        self.create_subscription(Float32MultiArray, "/actuator_cmd", self.on_actuator, 10)
        self.create_timer(0.01, self.read)
        self.create_timer(0.05, self.write)
        self.create_timer(1.0, self.connect)
        self.connect()

    def connect(self):
        if self.ser:
            return
        try:
            self.ser = serial.Serial(self.port, 115200, timeout=0, write_timeout=0.05)
            self.rx.clear()
            self.cmd_time = 0.0
        except serial.SerialException as e:
            self.get_logger().warning(str(e), throttle_duration_sec=5.0)

    def drop(self, e):
        self.get_logger().error(f"serial lost: {e}")
        self.ser.close()
        self.ser = None

    def on_cmd(self, m):
        l, a = m.linear, m.angular
        self.cmd = p.CmdVel(*map(milli, (l.x, l.y, l.z, a.x, a.y, a.z)))
        self.cmd_time = time.monotonic()

    def on_station(self, m):  # assumption: Bool, True = station link OK
        self.station_ok = m.data

    def on_actuator(self, m):  # assumption: [id, value -1..1]
        d = m.data
        if len(d) != 2 or d[0] not in range(256) or not math.isfinite(d[1]):
            self.get_logger().warning("actuator_cmd expects [id, value]")
            return
        if not self.ser or not self.station_ok:
            return
        try:
            self.ser.write(p.encode(p.Actuator(int(d[0]), milli(d[1])), self.seq))
            self.seq += 1
        except (serial.SerialException, OSError) as e:
            self.drop(e)

    def write(self):
        if not self.ser:
            return
        fresh = time.monotonic() - self.cmd_time < 0.5
        try:
            self.ser.write(p.encode(self.cmd if fresh and self.station_ok else p.CmdVel(), self.seq))
            self.seq += 1
        except (serial.SerialException, OSError) as e:
            self.drop(e)

    def read(self):
        if not self.ser:
            return
        try:
            self.rx += self.ser.read(512)
        except (serial.SerialException, OSError) as e:
            self.drop(e)
            return
        *frames, rest = self.rx.split(b"\x00")
        self.rx = bytearray(rest[-64:])
        for f in frames:
            if not f:
                continue
            try:
                msg = p.decode(bytes(f))
            except ValueError as e:
                self.get_logger().warning(str(e), throttle_duration_sec=2.0)
                continue
            if isinstance(msg, p.Heartbeat):
                self.hb_pub.publish(UInt32(data=msg.uptime_ms))
            elif isinstance(msg, p.Imu):
                self.publish_imu(msg)

    def publish_imu(self, m):
        roll, pitch, heading = m.roll / 16, m.pitch / 16, m.heading / 16
        yaw = (-heading + 180) % 360 - 180  # BNO055 heading is clockwise, ROS is CCW
        out = Imu()
        out.header.stamp = self.get_clock().now().to_msg()
        out.header.frame_id = "imu_link"
        o = out.orientation
        o.x, o.y, o.z, o.w = quaternion(*map(math.radians, (roll, pitch, yaw)))
        g = out.angular_velocity
        g.x, g.y, g.z = (math.radians(v / 16) for v in (m.gx, m.gy, m.gz))
        out.linear_acceleration_covariance[0] = -1.0  # not sent
        self.imu_pub.publish(out)
        self.att_pub.publish(Vector3(x=roll, y=pitch, z=yaw))


def main():
    rclpy.init()
    try:
        rclpy.spin(FirmwareBridge())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
