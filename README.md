# MID-360 Agras · ROS 2 驱动

用独立供电的 Agras 雷达给现有 MID-360 项目提供 `/livox/lidar` 和 `/livox/imu`。包名、两种点云消息与常用启动文件沿用 `livox_ros_driver2`。版本 0.2 默认在启动时**解除水平 ROI 裁切并进入工作状态 1**。实机验证对象为单雷达模块 `1305 / 26.01.01.46`。

[ROS 2 上手与兼容细节](docs/ROS2.zh-CN.md) · [台架研究与协议来源](https://github.com/gandizm/T100-LiDAR/tree/research)

## 快速开始

适用于 Ubuntu 22.04 / ROS 2 Humble。把本包放在单独的工作区，同一工作区只留一份名为 `livox_ros_driver2` 的包。台架雷达源地址为 `192.168.1.10`，有线网卡为 `192.168.1.20/24`，点云与 IMU 接收端口分别为 UDP 60001、60003。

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

这条 launch 给 FAST-LIO 等订阅者提供 Livox CustomMsg 与 IMU。只想看原始点云时，先停止当前驱动，在 Ubuntu 桌面终端执行下列命令；它启动一个 PointCloud2 驱动及一个配置好的 RViz。两种入口选其一。

```bash
ros2 launch livox_ros_driver2 rviz_MID360_launch.py
```

## 两条传感器话题

| 话题 | 类型与默认值 |
| --- | --- |
| `/livox/lidar` | 默认 `livox_ros_driver2/msg/CustomMsg`，约 10 Hz；`xfer_format:=0` 时为 `sensor_msgs/msg/PointCloud2`。XYZ 为米，保留每个点槽及其时间。 |
| `/livox/imu` | `sensor_msgs/msg/Imu`，台架约 200 Hz。角速度为 rad/s，加速度默认按官方驱动用 **g**。需要 SI 单位时用 `imu_accel_unit:=m_s2`。 |

两路默认使用 `livox_frame` 和 reliable QoS。0.1 版的加速度默认为 m/s²；升级时请核对下游是否自行乘以 9.80665。Agras 已识别的约 200 m 无回波方向标记默认转为零坐标，槽号、点内时标、反射率和标签保持对应；`preserve_agras_markers:=true` 可查看原始方向。[字段与零售样本对照](docs/ROS2.zh-CN.md#消息和时间)

## 启动行为

每次普通启动都显式写一次 `roi_en=0`，随后查询目标状态与实际状态，必要时切换到 1 并等待读回。开机裁切生效时 ROI 也可能读到 0，因此全周效果以数据中的方向与实际回波核验。退出默认保留本次扫描设置；雷达单独重启后，重新启动驱动即可重新应用。

| 参数 | 作用 |
| --- | --- |
| `unlock_360:=false` | 启动时跳过 ROI 写入，沿用设备当前视野。 |
| `set_work_mode_1:=false` | 启动时沿用设备工作状态（旧选项 `auto_start` 保持默认关闭时）。 |
| `passive:=true` | 仅接收推流，关闭所有设备控制，包括 ROI、模式、采样与目的地址配置。适合离线输入和被动观察。 |

默认启动以设备已向本机推流为前提。可调项见[默认配置](config/T100_config.yaml)。[兼容边界、ROS 命令与手动 RViz 教程](docs/ROS2.zh-CN.md)

同一台雷达启动前后都读回目标 1、实际 1、ROI 0。在约 5 秒的实录中，有效回波从 273/360 个方位格变为 360/360，FAST-LIO 可直接使用上述两条传感器话题。[0.2 版真机验收](https://github.com/gandizm/T100-LiDAR/blob/research/evidence/full-view-ros2.md)

## 许可

原创驱动与说明按 T100 Non-Commercial License 1.0 公开，Livox 消息定义保留 MIT 许可。[许可全文](LICENSE) · [贡献与第三方许可](NOTICE.md)
