#!/usr/bin/env python3
import os
import signal
import socket
import subprocess
import rclpy
from rclpy.node import Node

class MediaMTXPiNode(Node):
    def __init__(self):
        super().__init__('mediamtx_pi_node')

        self.declare_parameter('mediamtx_bin', '/home/ubuntu/mediamtx')
        self.declare_parameter('config_file', '/home/ubuntu/mediamtx.yml')
        self.declare_parameter('stream_paths', ['cam1', 'cam2'])

        bin_path = self.get_parameter('mediamtx_bin').value
        cfg_path = self.get_parameter('config_file').value
        stream_paths = self.get_parameter('stream_paths').value

        if not os.path.isfile(bin_path) or not os.path.isfile(cfg_path):
            self.get_logger().error("MediaMTX binary or config file missing!")
            raise FileNotFoundError("Check mediamtx_bin and config_file paths")

        pi_ip = self._get_local_ip()

        self.get_logger().info(f"Starting MediaMTX server for streams: {stream_paths}...")
        self.process = subprocess.Popen(
            [bin_path, cfg_path],
            preexec_fn=os.setsid
        )

        self.get_logger().info("MediaMTX Dual-Camera Streams Active:")
        for path in stream_paths:
            self.get_logger().info(f"  [{path}] RTSP (ROS 2):  rtsp://{pi_ip}:8554/{path}")
            self.get_logger().info(f"  [{path}] WebRTC (Web):  http://{pi_ip}:8889/{path}")

        self.timer = self.create_timer(1.0, self._check_process)

    def _get_local_ip(self) -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "192.168.1.3"

    def _check_process(self):
        if self.process.poll() is not None:
            self.get_logger().error("MediaMTX crashed! Restarting...")
            bin_path = self.get_parameter('mediamtx_bin').value
            cfg_path = self.get_parameter('config_file').value
            self.process = subprocess.Popen(
                [bin_path, cfg_path],
                preexec_fn=os.setsid
            )

    def destroy_node(self):
        self.get_logger().info("Shutting down MediaMTX and camera pipelines...")
        if hasattr(self, 'process') and self.process.poll() is None:
            os.killpg(os.getpgid(self.process.pid), signal.SIGTERM)
            self.process.wait(timeout=3)
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = MediaMTXPiNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
