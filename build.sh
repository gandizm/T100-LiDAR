#!/usr/bin/env bash
set -e

package_dir="$(cd "$(dirname "$0")" && pwd)"
workspace="$(cd "$package_dir/../.." && pwd)"
case "${1:-}" in
  ROS2|humble|jazzy)
    distro="${ROS_DISTRO:-}"
    if [[ "$1" != ROS2 ]]; then distro="$1"; fi
    cd "$workspace"
    colcon build --packages-select livox_ros_driver2 --cmake-args \
      -DROS_EDITION=ROS2 "-DDISTRO_ROS=$distro"
    ;;
  ROS1)
    # catkin requires the ROS1 manifest during configuration. Restore the user's copy on exit.
    original="$(mktemp "$package_dir/.package.xml.XXXXXXXX")"
    cp -p "$package_dir/package.xml" "$original"
    trap 'mv -f -- "$original" "$package_dir/package.xml"' EXIT
    cp "$package_dir/package_ROS1.xml" "$package_dir/package.xml"
    cd "$workspace"
    catkin_make -DROS_EDITION=ROS1
    ;;
  *)
    echo "usage: $0 {humble|jazzy|ROS2|ROS1}" >&2
    exit 2
    ;;
esac
