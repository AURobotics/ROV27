#!/usr/bin/env python3
"""Leak sensor: edge interrupt -> debounce -> latch -> ROS 2."""
import pathlib
import threading

import rclpy
from gpiozero import DigitalInputDevice
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger


class LeakNode(Node):
    def __init__(self):
        super().__init__("leak_sensor")
        pin = self.declare_parameter("pin", 17).value  # BCM numbering
        # True: water pulls the pin to GND (internal pull-up). False: drives it to 3V3.
        active_low = self.declare_parameter("active_low", True).value
        self.debounce = self.declare_parameter("debounce_s", 0.02).value
        state = self.declare_parameter("state_file", "~/.ros/rov_leak_latched").value
        self.state = pathlib.Path(state).expanduser()

        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                         reliability=ReliabilityPolicy.RELIABLE)
        self.leak_pub = self.create_publisher(Bool, "/leak", qos)
        self.status_pub = self.create_publisher(String, "/leak/status", 10)

        self.lock = threading.RLock()
        self.pending = False
        self.latched = self.state.exists()  # survives restart and reboot
        self.sensor = DigitalInputDevice(pin, pull_up=active_low)
        self.sensor.when_activated = self.on_edge
        self.leak_pub.publish(Bool(data=self.latched))
        self.create_service(Trigger, "/leak/clear", self.on_clear)
        self.create_timer(1.0, self.on_status)
        if self.sensor.is_active:  # already wet at startup: no edge will come
            self.on_edge()

    def on_edge(self):
        with self.lock:
            if self.pending or self.latched:
                return
            self.pending = True
        threading.Timer(self.debounce, self.confirm).start()

    def confirm(self):
        with self.lock:
            self.pending = False
            if self.latched or not self.sensor.is_active:
                return
            self.latched = True
            self.leak_pub.publish(Bool(data=True))
        self.get_logger().error("LEAK DETECTED")
        try:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            self.state.touch()
        except OSError as e:
            self.get_logger().error(f"could not save latch: {e}")

    def on_clear(self, _, response):
        with self.lock:
            if self.sensor.is_active:
                response.message = "probes still wet, not cleared"
                return response
            self.latched = False
            self.state.unlink(missing_ok=True)
            self.leak_pub.publish(Bool(data=False))
        response.success, response.message = True, "cleared"
        return response

    def on_status(self):
        wet = self.sensor.is_active
        self.status_pub.publish(String(data=f"latched={int(self.latched)} wet={int(wet)}"))
        if wet:
            self.on_edge()  # backstop if edges were missed


def main():
    rclpy.init()
    try:
        rclpy.spin(LeakNode())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
