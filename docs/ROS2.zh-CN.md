# 在 ROS 2 里使用这份官方驱动的 Agras 移植

包名为 `livox_ros_driver2`。本仓库从官方提交 `21445540f0d100dc86a7e6df312dd70bbdb4afdf` 派生。SDK2 在 Agras 地址上负责发现、控制和 UDP 收包。ROS 使用 SDK2 原有回调，以及 Livox 驱动的组帧、队列和发布器。项目也提供独立的 Linux SDK2 安装。[原有调用与 Agras 的对应](SDK2.zh-CN.md)

## 启动与查看

在 X16 的普通交互 Bash 中，Humble 和 `~/agras_ws/install` 已自动加载。其他机器、新的后台脚本或尚未加载环境的终端可以显式运行下面第一行。先看节点列表；已经有驱动时直接使用后面的订阅命令。

```bash
source ~/agras_ws/install/setup.bash
ros2 pkg prefix livox_ros_driver2
ros2 node list
```

从没有驱动的状态开始：

```bash
# 给 FAST-LIO 等算法发布官方 CustomMsg 及 IMU
ros2 launch livox_ros_driver2 msg_MID360_launch.py
```

另开终端观察；持续运行的 `hz` 用 Ctrl+C 结束。

```bash
ros2 topic list -t
ros2 topic info -v /livox/lidar
ros2 topic echo /livox/lidar --once --field point_num
ros2 topic echo /livox/imu --once --field linear_acceleration
ros2 topic hz /livox/imu
```

| 数据 | 在 X16 上的使用 |
| --- | --- |
| `/livox/lidar` | `msg_MID360_launch.py` 默认 CustomMsg，约 10 Hz；XYZ 单位为米。绝对点时标为 `timebase + offset_time`（ns）。 |
| `/livox/imu` | `sensor_msgs/msg/Imu`。角速度 rad/s，加速度为原厂发布器的 g 值；静止时模长约 1。需要 SI 单位的下游自行乘一次 9.80665。 |
| `/agras/raw_points` | X16 显示转换器从 CustomMsg 转出的一批有效 XYZ，标准 PointCloud2，固定坐标系 `livox_frame`。 |
| `/cloud_registered`、`/Odometry`、`/path` | 来自本机 FAST-LIO。配准点、位姿及轨迹使用 `camera_init` 参考系。查看发布者可用 `ros2 topic info -v /cloud_registered`。 |

`rviz_MID360_launch.py` 会新开驱动和 RViz，适合只使用 PointCloud2 的情形。先停已有驱动再启动。单独在已有演示上练习显示设置，运行 `rviz2` 即可。

## 手动操作 RViz

1. 看原始单帧：将 **Global Options → Fixed Frame** 设为 `livox_frame`，点 **Add → By topic**，展开 `/agras/raw_points` 并选 **PointCloud2**，将 **Decay Time** 设为 0。
2. 看 FAST-LIO：将 Fixed Frame 设为 `camera_init`，点 **Add → By topic**，展开 `/cloud_registered` 选 **PointCloud2**。将 Decay Time 改成 3，可以看到最近三秒配准帧。再用相同方法给 `/Odometry` 添加 **Odometry**，给 `/path` 添加 **Path**。
3. 如果按 **By display type** 添加，显示项起初可能没有订阅话题。出现 `Error subscribing: Empty topic name` 时，双击显示项自身的 **Topic** 行右侧空白格，输入话题并按回车；若自动补全仍在编辑框，再按回车或 Tab 提交。红色 **Status → Topic** 只是错误详情。用 `ros2 node info /rviz` 能看到此窗口实际订阅的端点。
4. 官方 RViz 启动入口选择 PointCloud2 时，直接显示 `/livox/lidar`、固定坐标系 `livox_frame`。同一 ROS domain 和同一雷达专口同时只启动一套驱动。

X16 的两个专用预设可通过 `~/agras_ws/demo/rviz/show raw` 和 `~/agras_ws/demo/rviz/show map` 在该机的实体显示器打开。

## 拔插、时标和 Agras 启动设置

官方发布路径按每个点包或 IMU 包的时间类型取时间。类型 0 使用当时主机系统的时刻，PTP/GPS 类型使用设备包头的时刻；原本同步过的雷达重新上电并发回类型 0 时，新数据继续经官方路径发布。这是上游时间策略。主机收包延迟、主机与 PTP/GPS 的时间尺度差、切换处的帧边界都会影响结果。需要做 SLAM 精度评估或跨传感器回放时，选用授时已稳定且不跨重启的记录段。[官方包接收与时标](https://github.com/Livox-SDK/livox_ros_driver2/blob/21445540f0d100dc86a7e6df312dd70bbdb4afdf/src/comm/pub_handler.cpp#L98) · [官方 ROS 发布代码](https://github.com/Livox-SDK/livox_ros_driver2/blob/21445540f0d100dc86a7e6df312dd70bbdb4afdf/src/lddc.cpp)

Agras 接线和启动控制沿用本机已实测的独立协议。普通启动时，适配器发现可应答设备后显式写 ROI 0 并核实工作状态 1。重上电后，若先在无数据时失去控制应答、后又重新取得应答，则再次应用。测量接收独立于控制状态。仅观察时可传 `passive:=true`；它关闭 Agras 控制发送，不影响官方发布路径。Agras 输入层会保留全部点槽，只将两组点的 XYZ 归零。第一组为距原点 200 m ± 1 cm 且反射率为 0 的方向占位。第二组为距离 199.996–200.000 m、反射率 1–32 且标签属于 `0x47`、`0x87`、`0xC7` 的点，三个条件须同时满足。近场实录中，这组点把 FAST-LIO 的地图撑到了数百米。坐标筛选保留原始强度、标签、时标和线号。研究原始包对应的坐标可用 `preserve_agras_markers:=true`。零售 SDK2 的原生路径由 `agras:=false` 选择，使用设备对应的官方网络配置。Agras 的设备控制协议与零售硬件电气接口仍然不同。

## 录包与回放

在 X16 隔离复测中，把同一套 SDK 输入按同一顺序喂给纯官方动态库和这份移植版：两者在时钟类型切换或长间断时都继续发布，也都可能把切换前残留的点拼入边界处的一批。旧基准与新纪元相隔较大时，32 位点内时间偏移可能回绕。类型 0 长间断后还可能短时出现点数很少的追赶批次。正常订阅会恢复；离线融合应分段，精度分析应从新的稳定帧开始。驱动不会替用户清空下游地图或伪造连续的物理时间。

```bash
ros2 bag record -o agras_sample /livox/lidar /livox/imu
# 在上面那个终端按 Ctrl+C 正常结束录制，再执行：
ros2 bag info agras_sample
ROS_DOMAIN_ID=42 ROS_LOCALHOST_ONLY=1 ros2 bag play agras_sample
```

在另一个同为 domain 42 的终端中订阅回放。示例录包位于 X16 的 `~/agras_ws/demo/bags/fullview_20261202_225449`，是先前驱动版本留下的标准 ROS 消息。学习 ROS 命令可直接使用；比对驱动的实际时标、发布和性能时请记录产生数据的驱动版本。
