# MID‑360 Agras 驱动与标定台架

本仓库汇集目前已核对的 MID‑360 Agras 公开驱动和协议实现，保留原作者版本，并维护本项目的实时点云网页、台架工具与独立发现的参数。设备范围是独立 Agras 雷达。整机和遥控器资料用于核对来源。

引用研究结果时，请先看 [研究来源与实证范围](docs/RESEARCH_PROVENANCE.zh-CN.md)。该页区分上游协议、零售 MID‑360 官方资料、本项目单机实测与尚待验证的线索。

## 启动实时网页

需要 Python 3.11 或更新版本，以及接收雷达 UDP 数据的有线网卡。Windows 上从仓库根目录运行以下命令。

```powershell
git submodule update --init references/sdcnm-T100-LiDAR
python -B tools/live_point_cloud.py --bind 192.168.1.20 --source 192.168.1.10
```

打开 [本机查看器](http://127.0.0.1:18766/)。网页接收点云 `60001` 和 IMU `60003`，并通过只读状态轮询显示当前工作模式和雷达内核温度。可查看瞬时数据、逐帧或自定时长累积、有效点数、姿态、盲区和振动。有实时 IMU 姿态时会显示相对 Yaw，「航向叠加」控制点云旋转。ROI 和目标工作模式各有控件。网卡地址与接线见 [接线和首次上电](docs/HARDWARE_BRINGUP.zh-CN.md)。

点「标定陀螺零偏」采集静止数据。确认后的残差可用底部「网页零偏补偿」独立开关，只在对应模式影响网页姿态积分。要更新实机，用右上角「设备工具 → 设备端陀螺零偏」预览设备原值、实测残差和合并目标，确认后先保存原值，再写入并读回核对。标定记录和设备原值备份存到 `--capture-dir`。模式、环境或散热条件变化后，请重新等热平衡再标定。标定流程、随机游走和独立发现的命令见 [IMU 标定与依据](docs/IMU_CALIBRATION.zh-CN.md)。

## 已核对的公开驱动

| 来源 | 收录方式 | 主要用途 |
| --- | --- | --- |
| [sdcnm/T100-LiDAR](https://github.com/sdcnm/T100-LiDAR/tree/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff) | `references/sdcnm-T100-LiDAR` 子模块 | Python 协议工具、模拟器、报文依据 |
| [AkiyamaYukina 的 Agras 驱动](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/tree/2669053d7fb615bfea22bc39a3a37c83edb14f54) | `references/mid360_agras_t100_lidar_driver` 子模块 | C++ UDP 驱动、Windows 查看器、ROS 2 和 FAST-LIO |
| [xiaobai0818 的查看器](https://gitee.com/xiaobai0818/mid360-agras-viewer/tree/eff5f9d42a2e4cc85631e11e04871b94304badbf) | 固定版本索引 | 主机查看、参数读取、配置表解析 |
| [xiaobai0818 的 ROS 工程](https://gitee.com/xiaobai0818/mid360-agras-ros/tree/b5048c29afbb2f34dc128b90730f98062cf45b20) | 固定版本索引 | ROS 点云、IMU 和 RViz 配置 |
| [ZhuoSKADI-RM-BK 的 Agras 集成](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/tree/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360) | 固定版本索引 | 机器人集成、内置与外接 IMU 处理 |

原有的 `gandizm` 历史备份保留在 [发布前的固定提交](https://github.com/gandizm/T100-LiDAR/tree/5df2645b9d450cb12ee6441f7a7b66e74d1e1247)。参考仓库各自保留原许可证与历史。完整固定版本见 [references.lock.json](references.lock.json)，来源与功能核对见 [公开资料来源](docs/SOURCES.zh-CN.md) 和 [驱动功能对照](docs/T100_SDK_CAPABILITIES.zh-CN.md)。

## 实机验证与工具

- **本项目独立确认了设备端陀螺标定。** 已验证 `0x00070004` 的三轴读写、写后立即生效和软重启保留。已确认 `0x00070005` 加速度计零偏可读。复核方法见 [IMU 标定与依据](docs/IMU_CALIBRATION.zh-CN.md)。
- [设备端指令表](docs/T100_CONTROL_COMMANDS.zh-CN.md) 从 Agras 指令出发，逐项核对 Livox 官方 API。
- [扫描轨迹与 Ethernet PTP 台架记录](docs/T100_TRAJECTORY_TIME.zh-CN.md) 包含模式 1、2 的观察、设备时间戳和深度相机对时。PPS/GPS 和内置 IMU 500 Hz 仍在研究。 [IMU 与授时核查](docs/T100_IMU_PPS_OFFLINE.zh-CN.md)
- `tools/analyze_imu_calibration.py` 离线分析原始 IMU PCAP。`tools/bench_capture.py` 和 `tools/audit_t100_captures.py` 用于采集与审计。`tools/inspect_ag901_update.py` 校验固件清单和原始成员的对应关系。

当前可用的是 Windows 上的原生 Agras 台架和驱动索引。Ubuntu / ROS 2 可从对应上游开始验证，跨平台高性能转接仍在研究。PCAP、固件、台架日志和录像单独保存在 `G:/CodexResearch`。
