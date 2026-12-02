# MID‑360 Agras · ROS 2 驱动

把独立供电的 MID‑360 Agras 点云和 IMU 发布到 `/livox/lidar` 与 `/livox/imu`。适配台架为雷达模块 `1305`、固件 `26.01.01.46`。原生 C++ 节点直接接收 UDP，默认启动和退出均保持设备配置。

依赖 **Ubuntu 22.04、ROS 2 Humble、colcon**。包名、默认启动文件和消息名沿用 `livox_ros_driver2`，已按这些入口编写的订阅端可以复用。编译前请准备一个只包含本驱动的工作区，同一工作区出现两个同名包会阻止 colcon 构建。

## 快速开始

以下命令适用于已安装 ROS 2 Humble、rosdep 和 colcon 的主机。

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

台架接收时，使用独立有线网卡 `192.168.1.20/24`，雷达源地址为 `192.168.1.10`。节点默认监听 UDP `60001`（点云）与 `60003`（IMU）。驱动启动前请确认雷达已向这台主机推流。若话题存在但没有数据，可先在雷达网卡上观察这两个端口的入站流量。

在新终端载入同一工作区，查看实际输出频率，或单独运行最后一条命令录包。

```bash
source ~/agras_ws/install/setup.bash
ros2 topic hz /livox/imu
# Ctrl-C 结束后检查点云，或录制两路
ros2 topic hz /livox/lidar
ros2 bag record /livox/lidar /livox/imu
```

## 消息与配置

| 话题 | 消息类型 | 数据约定 |
| --- | --- | --- |
| `/livox/lidar`（默认） | `livox_ros_driver2/msg/CustomMsg` | XYZ 单位为米，`timebase` 与头时间取本批首点，`offset_time` 为相对首点的纳秒数。保留点槽、反射率和原始标签，`line` 按包内索引模 4 填充。 |
| `/livox/lidar`（`xfer_format:=0`） | `sensor_msgs/msg/PointCloud2` | 字段为 `x/y/z/intensity/tag/line/timestamp`，`timestamp` 为浮点纳秒。RViz 可使用这种格式。 |
| `/livox/imu` | `sensor_msgs/msg/Imu` | 逐包发布三轴角速度（rad/s）与线加速度（m/s²）。姿态未估计，`orientation_covariance[0] = -1`。 |

默认坐标系为 `livox_frame`，两路使用 reliable QoS。点云按主机定时器聚合，默认每秒发布 10 批，每批所覆盖的实际扫描角度取决于工作模式。IMU 频率由设备决定，本项目的 Agras 台架记录约为 200 Hz。点内时间间隔由包头 `time_interval × 100 / dot_num` 计算并向下取整至纳秒。

启动参数可以设置格式、发布频率、雷达源地址及监听地址。下面以 RViz 使用的 PointCloud2 格式为例。

```bash
ros2 launch livox_ros_driver2 msg_MID360_launch.py xfer_format:=0 publish_freq:=10.0
```

配置文件还列出坐标系和端口等参数。历史启动名 `msg_T100_launch.py` 指向同一入口。接入定位建图项目时，另行核对订阅消息类型、点字段、机身外参和传感器时基。兼容性实测范围见下表。[完整默认配置](config/T100_config.yaml)

## 时间戳与验证

| 设备时间类型 | 节点行为 | 使用条件 |
| --- | --- | --- |
| 0 · 启动时钟 | 用首个有效包建立主机系统时间与设备时钟的固定偏移，两路共用该偏移。 | 保留两路相对时间。绝对值含首次收包延迟。 |
| 1 · PTP / 2 · GPS | 原样使用包头的纳秒数。 | 开始录制前检查实际年月日以及两路是否都已稳定。PTP 主时钟采用的时间尺度决定是否需要 UTC 换算。 |

节点只接收启动后首次识别的时间类型。切换授时方式或雷达重启后，请等设备时间稳定，再重新启动驱动并开始新录制。类型标记可能早于时钟真正完成切换，只看类型无法排除跨时段跳变。

| 离线检查 | 范围 |
| --- | --- |
| Humble 构建 | 在 Ubuntu 22.04 / ROS 2 Humble 上用 colcon 构建 C++ 节点及两条 Livox 消息。 |
| ROS 发布与订阅 | 将类型 0、稳定类型 1 的实采样本分别送入隔离回环网络，每组 96 个点槽和 1 个 IMU 样本。两种点云格式、IMU 单位和两路设备时间差均通过 ROS 订阅核对。启动到退出共收到 0 个设备控制数据报。 |
| 实物集成 | 历史抓包来自单雷达台架。本次发布的离线检查未覆盖目标 Ubuntu 主机网卡、定位建图精度或多雷达部署。 |

## 研究与许可

实验网页、接线、标定、授时、上游版本及实证记录集中在独立研究分支。[打开研究分支](https://github.com/gandizm/T100-LiDAR/tree/research)

本项目的原创驱动与说明按 T100 Non-Commercial License 1.0 公开，仅供非商业使用。Livox 消息定义保留 MIT 许可。贡献和来源分别列于署名文件。[许可全文](LICENSE) · [来源与第三方许可](NOTICE.md)
