import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

"""
This launch file runs the cameras.launch.py launch file, which launches all the RTSP camera nodes, 
and also launches a subscriber_test node for each camera to view the video streams.
"""

PKG = "video_relay"
SUBSCRIBER_EXEC = "subscriber_test"

# (node name, topic, window title). Topics must match topic_name in the YAML files.
VIEWERS = [
    ("viewer_cam1", "/rov/cam1/image_raw", "Cam 1"),
    ("viewer_cam2", "/rov/cam2/image_raw", "Cam 2"),
    ("viewer_cam3", "/rov/cam3/image_raw", "Cam 3"),
    ("viewer_cam4", "/rov/cam4/image_raw", "Cam 4"),
    ("viewer_cam5", "/rov/cam5/image_raw", "Cam 5"),
]

def generate_launch_description() -> LaunchDescription:
    cameras_launch = os.path.join(
        get_package_share_directory(PKG), "launch", "cameras.launch.py"
    )

    scale = LaunchConfiguration("scale")
    show_fps = LaunchConfiguration("show_fps")

    ld = LaunchDescription(
        [
            DeclareLaunchArgument("scale", default_value="0.5",
                                  description="Viewer window scale (5 windows: keep it small)"),
            DeclareLaunchArgument("show_fps", default_value="true",
                                  description="FPS overlay in each viewer"),
            IncludeLaunchDescription(PythonLaunchDescriptionSource(cameras_launch)),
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
