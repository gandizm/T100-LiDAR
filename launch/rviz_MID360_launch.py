"""Start the Agras driver and display its PointCloud2 output in RViz."""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    share = Path(get_package_share_directory("livox_ros_driver2"))
    pointcloud_format = DeclareLaunchArgument(
        "xfer_format", default_value="0", choices=["0"],
        description="RViz displays PointCloud2 (0).",
    )
    driver = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(share / "launch" / "msg_MID360_launch.py"))
    )
    rviz = Node(
        package="rviz2", executable="rviz2", output="screen",
        arguments=["-d", str(share / "config" / "display_point_cloud_ROS2.rviz")],
    )
    return LaunchDescription([pointcloud_format, driver, rviz])
