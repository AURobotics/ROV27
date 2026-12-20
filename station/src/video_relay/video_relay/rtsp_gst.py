import array
import threading
import time
import gi
import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import Image
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
from std_msgs.msg import Header

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import Gst, GstApp


class RtcpGst(Node):
    def __init__(self) -> None:
        super().__init__("rtcp_gst")

        self.declare_parameter(
            "rtsp_url",
            "rtsp://admin:au-robotics1@192.168.1.5:554/Streaming/Channels/101",
        )
        self.declare_parameter("codec", "h265")  # "h265" or "h264"
        # "auto" | "nvv4l2" (Jetson/NVIDIA) | "vaapi" (Intel/AMD VA-API) | "cpu"
        self.declare_parameter("decoder_mode", "auto")
        self.declare_parameter("latency", 100)
        
        self.declare_parameter("do_rtcp", True)
        self.declare_parameter("rtp_protocol", "tcp")  # "udp" or "tcp"
        self.declare_parameter("ntp_sync", False)
        self.declare_parameter("sync", False)
        self.declare_parameter("topic_name", "/camera/image_raw")
        self.declare_parameter("frame_id", "camera_optical_frame")
        self.declare_parameter("pull_timeout_ms", 100)
        self.declare_parameter("max_buffers", 2)
        self.declare_parameter("drop", True)
        self.declare_parameter("emit_signals", False)

        rtsp_url = self.get_parameter("rtsp_url").get_parameter_value().string_value.strip()
        codec = self.get_parameter("codec").get_parameter_value().string_value.lower()
        decoder_mode = self.get_parameter("decoder_mode").get_parameter_value().string_value.lower()
        latency = self.get_parameter("latency").get_parameter_value().integer_value
        do_rtcp = self.get_parameter("do_rtcp").get_parameter_value().bool_value
        rtp_protocol = self.get_parameter("rtp_protocol").get_parameter_value().string_value
        ntp_sync = self.get_parameter("ntp_sync").get_parameter_value().bool_value
        sync = self.get_parameter("sync").get_parameter_value().bool_value
        self.topic_name = self.get_parameter("topic_name").get_parameter_value().string_value
        self.frame_id = self.get_parameter("frame_id").get_parameter_value().string_value
        self.max_buffers = self.get_parameter("max_buffers").get_parameter_value().integer_value
        self.drop = self.get_parameter("drop").get_parameter_value().bool_value
        self.emit_signals = self.get_parameter("emit_signals").get_parameter_value().bool_value
        self.pull_timeout_ns = (
            self.get_parameter("pull_timeout_ms").get_parameter_value().integer_value * 1_000_000
        )

        self._cb_group = ReentrantCallbackGroup()
        qos = QoSProfile(
                    reliability=ReliabilityPolicy.RELIABLE,
                    history=HistoryPolicy.KEEP_LAST,
                    depth=1,
                    durability=DurabilityPolicy.VOLATILE,
                )
        self.publisher_ = self.create_publisher(Image, self.topic_name, qos, callback_group=self._cb_group)

        Gst.init(None)
        decode_chain = self._build_decode_chain(codec, decoder_mode)

        pipeline_str = (
            f"rtspsrc name=src location={rtsp_url} latency={latency} "
            f"do-rtcp={str(do_rtcp).lower()} protocols={rtp_protocol} "
            f"ntp-sync={str(ntp_sync).lower()} ! "
            f"{decode_chain} ! "
            f"appsink name=sink emit-signals={str(self.emit_signals).lower()} max-buffers={self.max_buffers} drop={str(self.drop).lower()} sync={str(sync).lower()}"
        )

        self.get_logger().info(f"Starting DS-2CD1321G0-I GStreamer pipeline: {pipeline_str}")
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
            raise RuntimeError("Failed to set RTCP/RTSP GStreamer pipeline to PLAYING")

        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(target=self._capture_loop, name="gst_capture_thread", daemon=True)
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
            return f"{depay} ! {dec} ! videoconvert n-threads=4 ! video/x-raw,format=BGR"

        if mode == "msdk":
            dec = "msdkh264dec" if is_h264 else "msdkh265dec"
            return f"{depay} ! {dec} ! videoconvert n-threads=4 ! video/x-raw,format=BGR"

        dec = "avdec_h264" if is_h264 else "avdec_h265"
        return f"{depay} ! {dec} ! videoconvert n-threads=4 ! video/x-raw,format=BGR"
    
    def _capture_loop(self) -> None:
        frames, window_start = 0, time.monotonic()
        while not self._stop_event.is_set() and rclpy.ok():
            sample = self.appsink.try_pull_sample(self.pull_timeout_ns)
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
                        f"Incomplete frame buffer: got {len(map_info.data)} bytes, expected {expected_bytes}"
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
                # array.array skips rclpy's slow per-byte conversion of bytes
                data = array.array("B")
                data.frombytes(map_info.data[:expected_bytes])
                msg.data = data

                self.publisher_.publish(msg)

                frames += 1
                elapsed = time.monotonic() - window_start
                if elapsed >= 2.0:
                    self.get_logger().info(f"Publishing at {frames / elapsed:.1f} fps")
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
    node = RtcpGst()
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