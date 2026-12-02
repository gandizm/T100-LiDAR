# Agras / MID-360 · Livox ROS Driver 2

本包直接基于 Livox 官方 `livox_ros_driver2`。ROS 2 的两个 MID-360 启动入口默认接 Agras 单雷达。Agras 适配位于设备收包和启动控制端，沿用官方 `livox_ros::DriverNode`、`Lds`、`Lddc`、消息定义及 ROS 发布路径。台架型号为 `1305 / 26.01.01.46`。[官方基线](https://github.com/Livox-SDK/livox_ros_driver2/tree/21445540f0d100dc86a7e6df312dd70bbdb4afdf) · [官方原版说明](README.upstream.md) · [实机证据与来源](https://github.com/gandizm/T100-LiDAR/tree/research)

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

驱动优先使用已安装的 Livox-SDK2。自定义安装位置可在 colcon 的 `--cmake-args` 后加入 `-DLIVOX_LIDAR_SDK_ROOT=/path/to/sdk-prefix`。干净主机首次构建时会下载固定 [SDK2 源码](https://github.com/Livox-SDK/Livox-SDK2/tree/c0796f04c143143899c87a773d9f6b7136453c0b)，校验 SHA-256 并将 SDK2 核心静态链接进驱动组件。准备离线构建可预先解压同版本 SDK2，再传 `-DFETCHCONTENT_SOURCE_DIR_LIVOX_SDK2=/path/to/Livox-SDK2`。要仅接受已安装的 SDK2，可以传 `-DLIVOX_FETCH_SDK2=OFF`。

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
- 官方 HAP、AVIA2、MID-360S/L、混合设备和 ROS 1 启动文件保留上游配置。Agras 适配覆盖单台雷达的 ROS 2 入口；其他设备的协议能力、安装外参和时间源仍需按对应型号核对。裸启动组件的 `agras` 参数默认为 false，MID-360 的两个 ROS 2 launch 显式选用 Agras。

启动文件的参数可用 `ros2 launch livox_ros_driver2 msg_MID360_launch.py --show-args` 查看。[ROS 2 与 RViz 操作教程](docs/ROS2.zh-CN.md)

## 许可

Livox 官方代码和所附第三方文件保留 [上游许可](LICENSE.txt)；Agras 原创集成采用 [T100 非商业许可](LICENSE)。[来源和适用范围](NOTICE.md)
