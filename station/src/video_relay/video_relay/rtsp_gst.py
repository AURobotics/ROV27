import gi
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Header

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import Gst, GstApp


class RtcpGst(Node):
    def __init__(self) -> None:
        super().__init__("rtcp_gst")

        self.declare_parameter(
            "rtsp_url",
            "rtsp://admin:au-robotics1@192.168.1.2:554/Streaming/Channels/101",
        )
        self.declare_parameter("codec", "h265")  # "h265" or "h264"
        self.declare_parameter("latency", 50)
        self.declare_parameter("do_rtcp", True)
        self.declare_parameter("rtp_protocol", "tcp")  # "udp", "udp-mcast", or "tcp"
        self.declare_parameter("multicast_iface", "")  # e.g., "wlp0s20f3" (empty = default), use the ip -br link show to know
        self.declare_parameter("ntp_sync", False)
        self.declare_parameter("topic_name", "/camera/image_raw")
        self.declare_parameter("frame_id", "camera_optical_frame")
        self.declare_parameter("poll_period", 0.01)

        rtsp_url = self.get_parameter("rtsp_url").get_parameter_value().string_value.strip()
        codec = self.get_parameter("codec").get_parameter_value().string_value.lower()
        latency = self.get_parameter("latency").get_parameter_value().integer_value
        do_rtcp = self.get_parameter("do_rtcp").get_parameter_value().bool_value
        rtp_protocol = self.get_parameter("rtp_protocol").get_parameter_value().string_value.strip()
        multicast_iface = self.get_parameter("multicast_iface").get_parameter_value().string_value.strip()
        ntp_sync = self.get_parameter("ntp_sync").get_parameter_value().bool_value
        self.topic_name = self.get_parameter("topic_name").get_parameter_value().string_value
        self.frame_id = self.get_parameter("frame_id").get_parameter_value().string_value
        poll_period = self.get_parameter("poll_period").get_parameter_value().double_value

        if codec == "h264":
            pay_parse_dec = "rtph264depay ! h264parse ! avdec_h264"
        else:
            pay_parse_dec = "rtph265depay ! h265parse ! avdec_h265"

        mcast_iface_prop = f' multicast-iface="{multicast_iface}"' if multicast_iface else ""

        self.publisher_ = self.create_publisher(Image, self.topic_name, 10)

        Gst.init(None)
        pipeline_str = (
            f"rtspsrc name=src location={rtsp_url} latency={latency} "
            f"do-rtcp={str(do_rtcp).lower()} protocols={rtp_protocol}{mcast_iface_prop} "
            f"ntp-sync={str(ntp_sync).lower()} ! "
            f"{pay_parse_dec} ! "
            "videoconvert ! video/x-raw,format=BGR ! "
            "appsink name=sink emit-signals=false max-buffers=1 drop=true sync=true"
        )

        self.get_logger().info(f"Starting DS-2CD1321G0-I RTCP/RTSP pipeline: {pipeline_str}")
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

        self.timer = self.create_timer(poll_period, self.timer_callback)

    def _on_src_pad_added(self, src_element: Gst.Element, pad: Gst.Pad) -> None:
        pad_name = pad.get_name()
        if "rtcp" in pad_name:
            self.get_logger().debug(f"RTCP pad active on rtspsrc: {pad_name}")

    def timer_callback(self) -> None:
        sample = self.appsink.try_pull_sample(10_000_000)
        if sample is None:
            return

        caps = sample.get_caps()
        structure = caps.get_structure(0)
        width = structure.get_value("width")
        height = structure.get_value("height")

        buf = sample.get_buffer()
        success, map_info = buf.map(Gst.MapFlags.READ)
        if not success:
            self.get_logger().warning("Failed to map GStreamer buffer")
            return

        try:
            expected_bytes = width * height * 3
            if len(map_info.data) < expected_bytes:
                self.get_logger().warning(
                    f"Incomplete frame buffer: got {len(map_info.data)} bytes, expected {expected_bytes}"
                )
                return

            frame = np.frombuffer(map_info.data, dtype=np.uint8, count=expected_bytes).reshape(
                (height, width, 3)
            )

            msg = Image()
            msg.header = Header()
            msg.header.stamp = self.get_clock().now().to_msg()
            msg.header.frame_id = self.frame_id
            msg.height = height
            msg.width = width
            msg.encoding = "bgr8"
            msg.is_bigendian = False
            msg.step = width * 3
            msg.data = frame.tobytes()

            self.publisher_.publish(msg)
        finally:
            buf.unmap(map_info)

    def destroy_node(self) -> None:
        if hasattr(self, "pipeline") and self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
        super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = RtcpGst()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()