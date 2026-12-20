import os
from urllib.parse import quote

from ament_index_python.packages import get_package_share_directory
from dotenv import find_dotenv, load_dotenv
from launch import LaunchDescription
from launch_ros.actions import Node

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

# USB camera stream paths on the pi (MediaMTX)
USB_PATH = {
    "usb_cam4": "8554/cam1",
    "usb_cam5": "8554/cam2",
}

IP_PATH = "554/Streaming/Channels/101"

"""
What does this launch file do?
This launch file is responsible for launching multiple RTSP camera nodes using the video_relay package.

What does that mean?
It is the nodes that will connect to the RTSP streams of the cameras and relay the video frames to ROS topics.

Credentials:
IP_USER (default "admin") and IP_PASSWORD are read from a .env file, found by searching up from
the directory you run `ros2 launch` from. A variable already exported in the shell wins over the file.
Node names here must match the section names in config/rtsp_gst.yaml.
"""


def generate_launch_description() -> LaunchDescription:
    load_dotenv(find_dotenv(usecwd=True) or find_dotenv(), override=True)

    user = quote(os.getenv("IP_USER", "admin"), safe="")
    password = os.getenv("IP_PASSWORD")
    if not password:
        raise RuntimeError("IP_PASSWORD is not set. Put it in a .env file (see .env.example).")
    password = quote(password, safe="")  # URL-encode so '@', ':' or '/' in it can't break the URL

    config_dir = os.path.join(get_package_share_directory(PKG), "config")
    rtsp_params = os.path.join(config_dir, "rtsp_gst.yaml")

    ld = LaunchDescription()

    urls = {
        name: f"rtsp://{user}:{password}@{ip}:{IP_PATH}" for name, ip in IP_CAMERAS.items()
    }
    urls.update(
        {name: f"rtsp://{ip}:{USB_PATH[name]}" for name, ip in USB_CAMERAS.items()}
    )

    for name, url in urls.items():
        ld.add_action(
            Node(
                package=PKG,
                executable=RTSP_CAM_EXEC,
                name=name,
                output="screen",
                emulate_tty=True,
                # Later entries override earlier ones; the YAML does not set rtsp_url.
                parameters=[rtsp_params, {"rtsp_url": url}],
            )
        )

    return ld