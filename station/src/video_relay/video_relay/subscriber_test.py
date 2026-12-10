#!/usr/bin/env python3
"""
ROS 2 sensor_msgs/Image subscriber that displays the feed with OpenCV.

Optimisations:
  * reliable, depth-1 QoS (matches the publisher, always the newest frame)
  * ROS spins in a background thread and only stores the latest message; the
    main thread draws, so a slow display never blocks reception
  * no cv_bridge dependency: numpy view straight onto the message data (no copy
    for the common bgr8/rgb8/mono8 cases)
  * optional FPS overlay and window scaling

Press 'q' or ESC in the window to quit.
"""
import threading
import time

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
from sensor_msgs.msg import Image


class ImageViewerNode(Node):
    def __init__(self):
        super().__init__("image_viewer")

        self.declare_parameter("topic", "camera/image_raw")
        self.declare_parameter("window_name", "RTSP Camera")
        self.declare_parameter("scale", 1.0)
        self.declare_parameter("show_fps", True)

        p = self.get_parameter
        self.window = p("window_name").value
        self.scale = float(p("scale").value)
        self.show_fps = bool(p("show_fps").value)

        qos = QoSProfile(
            reliability=ReliabilityPolicy.RELIABLE,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            durability=DurabilityPolicy.VOLATILE,
        )
        self.create_subscription(Image, p("topic").value, self.on_image, qos)

        self.latest = None       # most recent Image message
        self.shown_stamp = None  # avoid redrawing the same frame
        self.recv_count = 0
        self.fps = 0.0
        self.fps_t0 = time.monotonic()

        cv2.namedWindow(self.window, cv2.WINDOW_NORMAL)
        self.get_logger().info(f"Viewing '{p('topic').value}'. Press q/ESC to quit.")

    # ------------------------------------------------------------------ ROS
    def on_image(self, msg: Image):
        self.latest = msg
        self.recv_count += 1

    # ------------------------------------------------------------------ GUI
    def to_bgr(self, msg: Image):
        enc = msg.encoding
        buf = np.frombuffer(msg.data, dtype=np.uint8)

        if enc in ("bgr8", "rgb8"):
            ch = 3
        elif enc in ("mono8", "8UC1"):
            ch = 1
        elif enc in ("bgra8", "rgba8"):
            ch = 4
        else:
            self.get_logger().warn(f"Unsupported encoding: {enc}", throttle_duration_sec=5.0)
            return None

        row = msg.width * ch
        if msg.step != row:  # strip row padding
            img = buf.reshape(msg.height, msg.step)[:, :row]
        else:
            img = buf
        img = img.reshape(msg.height, msg.width, ch) if ch > 1 else img.reshape(msg.height, msg.width)

        if enc == "rgb8":
            return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        if enc == "rgba8":
            return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
        if enc == "bgra8":
            return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        if ch == 1:
            return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        return img  # bgr8: zero-copy view

    def draw(self):
        """Show the newest frame. Returns False when the user quits."""
        msg = self.latest
        if msg is not None:
            stamp = (msg.header.stamp.sec, msg.header.stamp.nanosec)
            if stamp != self.shown_stamp:
                self.shown_stamp = stamp
                frame = self.to_bgr(msg)
                if frame is not None:
                    if self.scale != 1.0:
                        frame = cv2.resize(frame, None, fx=self.scale, fy=self.scale,
                                           interpolation=cv2.INTER_LINEAR)
                    if self.show_fps:
                        now = time.monotonic()
                        if now - self.fps_t0 >= 1.0:
                            self.fps = self.recv_count / (now - self.fps_t0)
                            self.recv_count = 0
                            self.fps_t0 = now
                        if not frame.flags.writeable:
                            frame = frame.copy()
                        cv2.putText(frame, f"{self.fps:.1f} FPS", (10, 30),
                                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2, cv2.LINE_AA)
                    cv2.imshow(self.window, frame)

        key = cv2.waitKey(5) & 0xFF
        return key not in (ord("q"), 27)


def main():
    rclpy.init()
    node = ImageViewerNode()
    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()
    try:
        while rclpy.ok() and node.draw():
            pass
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        rclpy.try_shutdown()
        spin_thread.join(timeout=2.0)
        node.destroy_node()


if __name__ == "__main__":
    main()