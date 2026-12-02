"""Historical launch name for the Agras MID-360 ROS 2 profile."""
from pathlib import Path

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource


def generate_launch_description():
    mid360 = Path(__file__).with_name("msg_MID360_launch.py")
    return LaunchDescription([IncludeLaunchDescription(PythonLaunchDescriptionSource(str(mid360)))])
