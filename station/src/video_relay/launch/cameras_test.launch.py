"""Test launch: all 5 cameras (cameras.launch.py) + 5 OpenCV viewers.

Usage:
    ros2 launch rov_cameras cameras_test.launch.py
    ros2 launch rov_cameras cameras_test.launch.py use_webcam:=true scale:=0.5
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

PKG = "video_relay"
SUBSCRIBER_EXEC = "subscriber_test"

# (node name, topic, window title). Topics must match topic_name in the YAML files.
VIEWERS = [
    ("viewer_rtsp_cam1", "/rov/cam1/image_raw", "RTSP Cam 1"),
    ("viewer_rtsp_cam2", "/rov/cam2/image_raw", "RTSP Cam 2"),
    ("viewer_rtsp_cam3", "/rov/cam3/image_raw", "RTSP Cam 3"),
    ("viewer_rtsp_cam4", "/rov/cam4/image_raw", "RTSP Cam 4"),
    ("viewer_rtsp_cam5", "/rov/cam5/image_raw", "RTSP Cam 5"),
]


def generate_launch_description() -> LaunchDescription:
    cameras_launch = os.path.join(
        get_package_share_directory(PKG), "launch", "cameras.launch.py"
    )

    use_webcam = LaunchConfiguration("use_webcam")
    scale = LaunchConfiguration("scale")
    show_fps = LaunchConfiguration("show_fps")

    ld = LaunchDescription(
        [
            DeclareLaunchArgument("use_webcam", default_value="false",
                                  description="Forwarded to cameras.launch.py"),
            DeclareLaunchArgument("scale", default_value="0.5",
                                  description="Viewer window scale (5 windows: keep it small)"),
            DeclareLaunchArgument("show_fps", default_value="true",
                                  description="FPS overlay in each viewer"),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(cameras_launch),
                launch_arguments={"use_webcam": use_webcam}.items(),
            ),
        ]
    )

    for name, topic, window in VIEWERS:
        ld.add_action(
            Node(
                package=PKG,
                executable=SUBSCRIBER_EXEC,
                name=name,
                output="screen",
                emulate_tty=True,
                parameters=[
                    {
                        "topic": topic,
                        "window_name": window,
                        # Explicit types: "1" would otherwise parse as int and be
                        # rejected by the node's double parameter.
                        "scale": ParameterValue(scale, value_type=float),
                        "show_fps": ParameterValue(show_fps, value_type=bool),
                    }
                ],
            )
        )

    return ld
