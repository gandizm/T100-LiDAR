# Agras / MID-360 · Livox ROS Driver 2

本包直接基于 Livox 官方 `livox_ros_driver2` 和 Livox-SDK2。ROS 2 的 MID-360 启动入口默认接 Agras 单雷达。官方 ROS 驱动从 SDK2 获得设备发现、控制应答、点云和 IMU。既有 C++ 程序也能使用同一份 SDK2。台架型号为 `1305 / 26.01.01.46`。[官方基线](https://github.com/Livox-SDK/livox_ros_driver2/tree/21445540f0d100dc86a7e6df312dd70bbdb4afdf) · [官方原版说明](README.upstream.md) · [实机证据与来源](https://github.com/gandizm/T100-LiDAR/tree/research)

## Ubuntu 22.04 / ROS 2 Humble

使用已经装好 ROS 2、rosdep 和 colcon 的开发机。把本包放进独立工作区；已有机器人工作区里只能有一份名为 `livox_ros_driver2` 的包。

```bash
source /opt/ros/humble/setup.bash
mkdir -p ~/agras_ws/src
git clone https://github.com/gandizm/T100-LiDAR.git ~/agras_ws/src/T100-LiDAR
cd ~/agras_ws
rosdep install --from-paths src --ignore-src -r -y
colcon build --packages-select livox_ros_driver2 --cmake-args -DCMAKE_BUILD_TYPE=Release
source install/setup.bash
ros2 launch livox_ros_driver2 msg_MID360_launch.py
```

首次构建使用固定的 SDK2 源码，校验下载文件的 SHA-256，并在构建目录应用 Agras 补丁。ROS 组件链接随包安装的 SDK2 共享库。离线构建可预先解压同版本 SDK2，再传 `-DFETCHCONTENT_SOURCE_DIR_LIVOX_SDK2=/path/to/Livox-SDK2`。[SDK2 上游版本](https://github.com/Livox-SDK/Livox-SDK2/tree/c0796f04c143143899c87a773d9f6b7136453c0b)

### Agras 与零售雷达的选择

| 用途 | 命令 |
| --- | --- |
| Agras 点云和 IMU，供 FAST-LIO 等订阅 | `ros2 launch livox_ros_driver2 msg_MID360_launch.py` |
| Agras PointCloud2 和原生 RViz | `ros2 launch livox_ros_driver2 rviz_MID360_launch.py` |
| 普通零售 MID-360 与官方 SDK2 | `ros2 launch livox_ros_driver2 msg_MID360_launch.py agras:=false` |
| 零售自定义 SDK2 网络配置 | `ros2 launch livox_ros_driver2 msg_MID360_launch.py agras:=false user_config_path:=/path/to/MID360_config.json` |
| 只接收 Agras 已经推送的流 | `ros2 launch livox_ros_driver2 msg_MID360_launch.py passive:=true` |

此前使用的 `msg_T100_launch.py` 继续转发到同一个 MID-360 配置。Agras 台架的有线网卡地址为 `192.168.1.20/24`，设备默认为 `192.168.1.10`，点云和 IMU 接收端口为 UDP 60001 和 60003。普通启动显式应用一次解除 ROI 裁切的设置并选择工作状态 1，两项开关独立。`unlock_360:=false` 与 `set_work_mode_1:=false` 分别跳过对应操作。设备开机时即使读回 ROI 0 仍可能有限制，现场覆盖以实际方向和回波为准。[全周验证](https://github.com/gandizm/T100-LiDAR/blob/research/evidence/full-view-ros2.md)

## 下游接口

- `/livox/lidar` 默认是官方 `livox_ros_driver2/msg/CustomMsg`，也可用 `xfer_format:=0` 选择 `sensor_msgs/msg/PointCloud2`。默认约 10 Hz、坐标系 `livox_frame`。Agras 输入将台架确认会在近场地图形成 200 m 点壳的两组点转换为零 XYZ，保留点槽、时间、强度和标签。研究原始数据可加 `preserve_agras_markers:=true`。[筛选条件与回放对照](https://github.com/gandizm/T100-LiDAR/blob/research/evidence/official-driver-ros2.md)
- `/livox/imu` 为 `sensor_msgs/msg/Imu`。官方发布路径以 rad/s 输出角速度、以 g 输出加速度；静止加速度模长约为 1。需要 SI 的下游可乘一次 9.80665。
- `/diagnostics` 与 `/agras/temperature` 提供 Agras 状态与内核温度。诊断标注读数是否过期，时钟类型取自设备推送。
- 官方 HAP、AVIA2、MID-360S/L、混合设备和 ROS 1 启动文件沿用上游配置。单台 Agras 可从 MID-360 的 ROS 2 launch 接入。自行加载驱动组件的工程可以设置 `agras: true` 或给进程设置 `LIVOX_AGRAS_DEVICE_IP`。

启动文件的参数可用 `ros2 launch livox_ros_driver2 msg_MID360_launch.py --show-args` 查看。[ROS 2 与 RViz 操作教程](docs/ROS2.zh-CN.md)

## 在 Linux 上单独使用 SDK2

构建和安装不需要 ROS。动态链接程序可以为单次运行指定新库及 Agras 地址。已经静态链接的程序从原源码重新链接下面的安装前缀。

```bash
cmake -S . -B build/sdk2 -DLIVOX_AGRAS_SDK_ONLY=ON -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PWD/install/sdk2"
cmake --build build/sdk2 --parallel
cmake --install build/sdk2
LIVOX_AGRAS_DEVICE_IP=192.168.1.10 LIVOX_AGRAS_BIND_IP=192.168.1.20 \
  LD_LIBRARY_PATH="$PWD/install/sdk2/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  /path/to/livox_lidar_quick_start /path/to/mid360_config.json
```

设备用已确认的 Agras 地址和 UDP 端口接收。旧二进制如果指定了绝对库路径，需把它的加载路径指向新库。以普通 SDK2 接口接入应用的点云和 IMU，用同一组函数操作已确认的功能；完整映射、已知限制及校准用扩展见 [SDK2 接口对照](docs/SDK2.zh-CN.md)。

## 许可

Livox 官方代码和所附第三方文件保留 [上游许可](LICENSE.txt)；Agras 原创集成采用 [T100 非商业许可](LICENSE)。[来源和适用范围](NOTICE.md)
