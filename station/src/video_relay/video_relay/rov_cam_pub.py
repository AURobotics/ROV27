#!/usr/bin/env python3
import array
import platform
import threading
import time
import gi
import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Header

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import Gst,GstApp


class RovCameraPublisher(Node):
    def __init__(self) -> None:
        super().__init__("rov_camera_publisher")

        # Mode & MediaMTX connection parameters
        self.declare_parameter("use_laptop_webcam", False)
        self.declare_parameter("webcam_index", 0)
        self.declare_parameter("pi_ip", "192.168.1.3")
        self.declare_parameter("stream_path", "cam1")
        self.declare_parameter("rtsp_url", "")  # Optional full URL override

        # GStreamer & decoding performance parameters (MediaMTX defaults)
        self.declare_parameter("codec", "h264")          # "h264" or "h265"
        self.declare_parameter("decoder_mode", "auto")   # "auto" | "nvcodec" | "msdk" | "cpu"
        self.declare_parameter("latency", 0)             # 0ms for lowest ROV piloting delay
        self.declare_parameter("rtp_protocol", "udp")    # "udp" for MediaMTX, "tcp" for IP cams
        self.declare_parameter("do_rtcp", True)
        self.declare_parameter("ntp_sync", False)
        self.declare_parameter("pull_timeout_ms", 100)
        self.declare_parameter("sync", False)  # appsink sync (False for lowest latency)
        self.declare_parameter("max_buffers", 1)  # appsink max-buffers
        self.declare_parameter("drop", True)  # appsink drop
        self.declare_parameter("emit_signals", False)  # appsink emit-signals

        # ROS 2 topic parameters
        self.declare_parameter("topic_name", "/rov/cam1/image_raw")
        self.declare_parameter("frame_id", "rov_cam1_frame")

        use_webcam = self.get_parameter("use_laptop_webcam").value
        webcam_idx = self.get_parameter("webcam_index").value
        pi_ip = self.get_parameter("pi_ip").value.strip()
        stream_path = self.get_parameter("stream_path").value.strip()
        custom_url = self.get_parameter("rtsp_url").value.strip()

        codec = self.get_parameter("codec").value.lower()
        decoder_mode = self.get_parameter("decoder_mode").value.lower()
        latency = self.get_parameter("latency").value
        rtp_protocol = self.get_parameter("rtp_protocol").value.lower()
        do_rtcp = self.get_parameter("do_rtcp").value
        ntp_sync = self.get_parameter("ntp_sync").value
        sync = self.get_parameter("sync").value
        max_buffers = self.get_parameter("max_buffers").value
        drop = self.get_parameter("drop").value
        emit_signals = self.get_parameter("emit_signals").value

        self.topic_name = self.get_parameter("topic_name").value
        self.frame_id = self.get_parameter("frame_id").value
        self.pull_timeout_ns = self.get_parameter("pull_timeout_ms").value * 1_000_000

        # Depth=1 ensures subscribers always get the newest frame with zero queue buildup
        self._cb_group = ReentrantCallbackGroup()
        self.publisher_ = self.create_publisher(
            Image, self.topic_name, 1, callback_group=self._cb_group
        )

        Gst.init(None)

        if use_webcam:
            if platform.system() == "Windows":
                cam_src = f"mfvideosrc device-index={webcam_idx}"
            else:
                cam_src = f"v4l2src device=/dev/video{webcam_idx}"

            pipeline_str = (
                f"{cam_src} ! video/x-raw,width=1280,height=720,framerate=30/1 ! "
                "videoconvert n-threads=4 ! video/x-raw,format=BGR ! "
                f"appsink name=sink emit-signals={str(emit_signals).lower()} max-buffers={max_buffers} drop={str(drop).lower()} sync={str(sync).lower()}"
            )
            self.get_logger().info(f"TEST MODE (Webcam {webcam_idx}): {pipeline_str}")

        else:
            rtsp_url = custom_url if custom_url else f"rtsp://{pi_ip}:8554/{stream_path}"
            decode_chain = self._build_decode_chain(codec, decoder_mode)

            pipeline_str = (
                f"rtspsrc name=src location={rtsp_url} latency={latency} "
                f"do-rtcp={str(do_rtcp).lower()} protocols={rtp_protocol} "
                f"ntp-sync={str(ntp_sync).lower()} ! "
                f"{decode_chain} ! "
                f"appsink name=sink emit-signals={str(emit_signals).lower()} max-buffers={max_buffers} drop={str(drop).lower()} sync={str(sync).lower()}"
            )
            self.get_logger().info(f"ROV MODE ({rtsp_url}): {pipeline_str}")

        self.pipeline = Gst.parse_launch(pipeline_str)

        src_element = self.pipeline.get_by_name("src")
        if src_element is not None:
            src_element.connect("pad-added", self._on_src_pad_added)

        sink_element = self.pipeline.get_by_name("sink")
        if sink_element is None:
            raise RuntimeError("Failed to get 'sink' element from GStreamer pipeline")
        self.appsink = sink_element

        ret = self.pipeline.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Failed to set GStreamer pipeline to PLAYING")

        self.get_logger().info(f"Publishing sensor_msgs/Image on: {self.topic_name}")

        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(
            target=self._capture_loop, name="gst_capture_thread", daemon=True
        )
        self._worker_thread.start()

    def _on_src_pad_added(self, src_element: Gst.Element, pad: Gst.Pad) -> None:
        pad_name = pad.get_name()
        if "rtcp" in pad_name:
            self.get_logger().debug(f"RTCP pad active on rtspsrc: {pad_name}")

    def _build_decode_chain(self, codec: str, mode: str) -> str:
        is_h264 = codec == "h264"
        depay = "rtph264depay ! h264parse" if is_h264 else "rtph265depay ! h265parse"

        if mode == "auto":
            if Gst.ElementFactory.find("nvh264dec" if is_h264 else "nvh265dec") is not None:
                mode = "nvcodec"
            elif Gst.ElementFactory.find("msdkh264dec" if is_h264 else "msdkh265dec") is not None:
                mode = "msdk"
            else:
                mode = "cpu"

        self.get_logger().info(f"Selected decoder_mode='{mode}' for codec='{codec}'")

        if mode == "nvcodec":
            dec = "nvh264dec" if is_h264 else "nvh265dec"
        elif mode == "msdk":
            dec = "msdkh264dec" if is_h264 else "msdkh265dec"
        else:
            dec = "avdec_h264" if is_h264 else "avdec_h265"

        return f"{depay} ! {dec} ! videoconvert n-threads=4 ! video/x-raw,format=BGR"

    def _capture_loop(self) -> None:
        frames, window_start = 0, time.monotonic()
        while not self._stop_event.is_set() and rclpy.ok():
            sample = self.appsink.emit("try-pull-sample", self.pull_timeout_ns)
            if sample is None:
                continue

            caps = sample.get_caps()
            structure = caps.get_structure(0)
            width = structure.get_value("width")
            height = structure.get_value("height")

            buf = sample.get_buffer()
            success, map_info = buf.map(Gst.MapFlags.READ)
            if not success:
                self.get_logger().warning("Failed to map GStreamer buffer")
                continue

            try:
                expected_bytes = width * height * 3
                if len(map_info.data) < expected_bytes:
                    self.get_logger().warning(
                        f"Incomplete frame: got {len(map_info.data)} bytes, expected {expected_bytes}"
                    )
                    continue

                msg = Image()
                msg.header = Header()
                msg.header.stamp = self.get_clock().now().to_msg()
                msg.header.frame_id = self.frame_id
                msg.height = height
                msg.width = width
                msg.encoding = "bgr8"
                msg.is_bigendian = False
                msg.step = width * 3

                # Fast zero-copy buffer conversion (avoids slow per-byte loop in rclpy)
                data = array.array("B")
                data.frombytes(map_info.data[:expected_bytes])
                msg.data = data

                self.publisher_.publish(msg)

                frames += 1
                elapsed = time.monotonic() - window_start
                if elapsed >= 2.0:
                    self.get_logger().info(f"[{self.topic_name}] Publishing at {frames / elapsed:.1f} fps")
                    frames, window_start = 0, time.monotonic()
            finally:
                buf.unmap(map_info)

    def destroy_node(self) -> None:
        self._stop_event.set()
        if hasattr(self, "_worker_thread") and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)
        if hasattr(self, "pipeline") and self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
        super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = RovCameraPublisher()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
