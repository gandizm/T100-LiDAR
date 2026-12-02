# 自己在 ROS 2 里用 Agras

本指南适用于 Ubuntu 22.04 / ROS 2 Humble，在编译好的工作区中开始。下文的主接口也可以从已有 MID-360 项目订阅。X16 上的额外显示和算法话题列在末尾。

## 两个终端入门

每个新终端先执行 `source ~/agras_ws/install/setup.bash`。这会让 ROS 找到本工作区的驱动、消息类型和依赖。先确认当前 shell 找到的包和正在运行的节点：

```bash
ros2 pkg prefix livox_ros_driver2
ros2 node list
```

若 `/livox_lidar_publisher` 已在运行，直接进入第二个终端观察。需要新启动驱动时，在第一个终端运行：

```bash
ros2 launch livox_ros_driver2 msg_MID360_launch.py
```

第二个终端中逐条执行以下命令。持续统计的命令用 Ctrl+C 结束，另一个终端的驱动会继续运行。

```bash
source ~/agras_ws/install/setup.bash
ros2 node info /livox_lidar_publisher
ros2 topic list -t
ros2 topic info -v /livox/lidar
ros2 interface show livox_ros_driver2/msg/CustomMsg
ros2 interface show livox_ros_driver2/msg/CustomPoint
ros2 topic echo /livox/lidar --once --field point_num
ros2 topic echo /livox/imu --once --field linear_acceleration
ros2 topic hz /livox/lidar
ros2 topic hz /livox/imu
```

`topic info -v` 显示哪一个节点发布、哪一个节点在听、两端选了什么 QoS。`topic hz` 统计本终端实际收到的消息频率；点云的 10 Hz 是每秒约十批，`point_num` 才是这一批里有多少点槽。上面的 `point_num` 示例适用于 CustomMsg；PointCloud2 的单行点数看 `width`。

## 手动开 RViz

**单独观察一台雷达。** 在 Ubuntu 图形桌面终端、当前驱动没有占用 UDP 数据端口时运行：

```bash
source ~/agras_ws/install/setup.bash
ros2 launch livox_ros_driver2 rviz_MID360_launch.py
```

这个入口同时启动 PointCloud2 格式的驱动和原生 RViz。若要亲手配一遍，在一个终端运行 `ros2 launch livox_ros_driver2 msg_MID360_launch.py xfer_format:=0`，另一个终端运行 `rviz2`。在左侧 **Global Options → Fixed Frame** 填 `livox_frame`；点 **Add → PointCloud2**，设置 **Topic** 为 `/livox/lidar`，**Decay Time** 为 `0`。设为 `1` 则显示最近一秒累积的点。只开窗口而不再启动驱动可使用随包配置：

```bash
rviz2 -d "$(ros2 pkg prefix --share livox_ros_driver2)/config/display_point_cloud_ROS2.rviz"
```

**同时运行 FAST-LIO。** 保持驱动的默认 `xfer_format:=1`，让算法直接订阅 `/livox/lidar`（CustomMsg）和 `/livox/imu`。另起 `rviz2`，将 Fixed Frame 设为 `camera_init`，添加 **PointCloud2 → /cloud_registered**、**Odometry → /Odometry** 及 **Path → /path**。原生 PointCloud2 显示器只接受 `sensor_msgs/msg/PointCloud2`；要同时看 CustomMsg 的原始点，可以使用转换节点。X16 实训机已提供 `/agras/raw_points` 供此用途，固定坐标系为 `livox_frame`。每个窗口都可以左键拖动旋转、中键平移、滚轮缩放。

## 消息和时间

| 项目 | 默认行为与兼容细节 |
| --- | --- |
| 包、节点、坐标系 | 包 `livox_ros_driver2`，节点 `/livox_lidar_publisher`，传感器坐标系 `livox_frame`。使用工作区 overlay 后，`ros2 pkg prefix` 应指向这份安装。 |
| 点云 CustomMsg | `header.stamp`、`timebase` 是一批首点时标，`offset_time` 为各点相对首点的纳秒数。绝对点时刻为 `timebase + offset_time`。位置单位 m，`reflectivity`、`tag` 来自原始槽，`line` 按包内序号模 4 映射，与所对照的官方解码路径一致。 |
| 点云 PointCloud2 | `xfer_format:=0` 发布于同一个 `/livox/lidar`。每点 26 B，字段 `x/y/z/intensity` 为 float32、`tag/line` 为 uint8、绝对 `timestamp` 为 float64 纳秒。长纪元下 double 不能精确表示每一个纳秒。 |
| 无回波 | 官方 ROS 发布器逐槽发布。在官方普通 MID-360 室内与室外样本中都观察到全零 XYZ，所查段均无 200 m 标记。Agras 的零反射槽若半径落在 200 m ±1 cm，默认把 XYZ 归零。保留其余字段、点槽总数、顺序与时间；范围外的点以及非零反射率的点保持原值。这个识别规则来自 Agras 实测。用 `preserve_agras_markers:=true` 可重现原始坐标。 |
| IMU | `sensor_msgs/msg/Imu`，角速度 rad/s；加速度默认 g。官方驱动把包内加速度直接赋给 ROS 字段。需要标准 SI 加速度时，启动传 `imu_accel_unit:=m_s2`，驱动乘一次 9.80665。算法如已自行换算请避免重复换算。六轴 IMU 没有姿态解算，Agras 驱动用 `orientation_covariance[0]=-1` 标示。 |
| 采集时钟 | PTP/GPS 稳定时采用设备包时间。类型 0 使用共同主机偏移保留点云与 IMU 的相对设备时间；官方零售驱动在未同步时取主机接收时刻。设备授时纪元跳变或热重启后，等时钟稳定再重开驱动/录包。 |
| 主要边界 | 已对齐单雷达 Linux ROS 2 常用话题、消息、启动方式与 IMU 默认数值。Agras 的控制口与数据端口、设备发现、配置 UID、扫描工况、可用 IMU 频率由 Agras 固件决定。直接调用 Livox-SDK2 或依赖官方设备 JSON、多雷达发现的项目需单独适配。机器人自身的外参和运动精度仍须用实际安装验证。 |

官方发布代码可分别核对 IMU 取值、点数据解包和最终 ROS 消息赋值。[Livox SDK 数据到驱动](https://github.com/Livox-SDK/livox_ros_driver2/blob/21445540f0d100dc86a7e6df312dd70bbdb4afdf/src/comm/pub_handler.cpp#L119) · [官方 ROS IMU 消息](https://github.com/Livox-SDK/livox_ros_driver2/blob/21445540f0d100dc86a7e6df312dd70bbdb4afdf/src/lddc.cpp#L493) · [Livox 官方室内、室外样本](https://www.livoxtech.com/mid-360/downloads) · [Agras 上游的无回波说明](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.en.md#L74)

## 查看启动参数和录包

```bash
ros2 launch livox_ros_driver2 msg_MID360_launch.py --show-args
ros2 param get /livox_lidar_publisher imu_accel_unit
ros2 param get /livox_lidar_publisher unlock_360
ros2 param get /livox_lidar_publisher set_work_mode_1
```

这些参数反映启动设置。设备覆盖范围可用点包节拍、原裁切扇区内的方向槽和有效回波独立验收。`unlock_360:=false`、`set_work_mode_1:=false` 的含义是启动时跳过对应操作；`passive:=true` 优先于所有设备控制选项。[设备实证与 ROI 分项试验](https://github.com/gandizm/T100-LiDAR/blob/research/topics/scanning.md)

需要离线复现时，在驱动运行期间录两条标准话题。用 Ctrl+C 结束录制；在独立 ROS domain 回放，可避免和正在直播的同名话题混在一起。查看回放的终端也使用同一个 domain。

```bash
ros2 bag record -o agras_sample /livox/lidar /livox/imu
ros2 bag info agras_sample
ROS_DOMAIN_ID=42 ros2 bag play agras_sample
```

若最小安装缺少 `ros2 bag`，可安装 `ros-humble-ros2bag` 和 `ros-humble-rosbag2-storage-default-plugins`。

## 实训机上的其他话题

`/agras/raw_points` 来自 RViz 转换节点，仍是雷达坐标系的单帧。`/cloud_registered`、`/Odometry` 和 `/path` 来自 FAST-LIO 的配准和积分；只有启动对应算法才会出现输出。ROS 自身的 `/rosout` 和 `/parameter_events` 分别用于日志和参数事件。接入已有 MID-360 项目时，从两条传感器话题开始；借助 `ros2 node info` 或 `ros2 topic info -v` 检查实际连接。
