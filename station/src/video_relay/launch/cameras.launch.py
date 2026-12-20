import os
from pathlib import Path
from urllib.parse import quote

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from dotenv import load_dotenv

PKG = "video_relay"
RTSP_CAM_EXEC = "rtsp_gst"

# IP addresses of the cameras on the ROV network. These are used to construct the RTSP URLs.
IP_CAMERAS = {
    "ip_cam1": "192.168.1.5",
    "ip_cam2": "192.168.1.7",
    "ip_cam3": "192.168.1.9",
}

USB_CAMERAS = {
    # both usb cameras are on the same pi, so they share the same IP address
    "usb_cam4": "192.168.1.11",
    "usb_cam5": "192.168.1.11",
}

# USB camera device paths. uses the pi ip
USB_PATH = {
    "usb_cam4": "8554/cam1",
    "usb_cam5": "8554/cam2",
}

load_dotenv(override=True)  # Load .env file if it exists, override existing env vars

IP_USER = os.getenv("IP_USER", "admin")
IP_PASSWORD = os.getenv("IP_PASSWORD", "")
IP_PATH = "554/Streaming/Channels/101"

"""
What does this launch file do?
This launch file is responsible for launching multiple RTSP camera nodes using the video_relay package.

What does that mean?
It is the nodes that will connect to the RTSP streams of the cameras and relay the video frames to ROS topics.
"""

def generate_launch_description() -> LaunchDescription:
    config_dir = os.path.join(get_package_share_directory(PKG), "config")
    rtsp_params = os.path.join(config_dir, "rtsp_gst.yaml")

    ld = LaunchDescription(
    )

    for name, ip in IP_CAMERAS.items():
        url = f"rtsp://{IP_USER}:{IP_PASSWORD}@{ip}:{IP_PATH}"
        ld.add_action(
            Node(
                package=PKG,
                executable=RTSP_CAM_EXEC,
                name=name,
                output="screen",
                emulate_tty=True,
                # Later entries override earlier ones; the YAML no longer sets rtsp_url.
                parameters=[rtsp_params, {"rtsp_url": url}],
            )
        )

    for name, ip in USB_CAMERAS.items():
        stream_path = USB_PATH[name]
        url = f"rtsp://{ip}:{stream_path}"
        ld.add_action(
            Node(
                package=PKG,
                executable=RTSP_CAM_EXEC,
                name=name,
                output="screen",
                emulate_tty=True,
                parameters=[rtsp_params, {"rtsp_url": url}],
            )
        )

    return ld