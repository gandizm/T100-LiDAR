# T100 扫描轨迹、时钟和指令研究

2026-11-27，Windows，雷达 `192.168.1.10`。本文记录这台 Agras T100 的实测，普通 MID-360、Mid-360S 和 Mid-360L 的文档用于对照。

## 工作状态改变了实际扫描轨迹

保留当前全周 ROI，工作状态依次为 `2 → 1 → 2`，每段录 8 s。采集前后核对 ROI 参数、`pattern_mode=0` 和输出包头。三段点云为 16,653 / 16,666 / 16,659 包，IMU 为 1,598 / 1,600 / 1,599 包，按两路各自序号均未见跳号。由原始 XYZ 转成雷达坐标的方位角和俯仰角。只统计 0.2–30 m 有效回波，按包头和点槽顺序估算约半毫秒的相位。

| 采集 | 最强回访间隔 | 0.25° 角度格在该相位回访的比例 | 相隔该间隔的 40 ms 窗口，角度格重合中位数 | 40 ms 俯仰展开，P05–P95 的中位跨度 |
|---|---:|---:|---:|---:|
| 状态 2，前 | 1,473 ms | 4.68% | 3.27% | 16.4° |
| 状态 1 | 1,010.5 ms | 4.64% | 1.10% | 33.3° |
| 状态 2，后 | 1,473 ms | 4.96% | 4.07% | 13.7° |

复算上一轮原裁切录包，状态 2 同样出现约 1,473 ms 峰，状态 1 也有约 1,010.5 ms 峰，同时存在更强的约 1,717.5 ms 峰。分辨率改为 0.1° 后仍可找到这组时间间隔。两档都有部分轨迹回访，主要间隔随工作状态变化；在 5 ms–2 s 范围和本场景的有效回波里，未看到整条轨迹高比例复刻。零回波点槽无法从 XYZ 恢复出射方向，8 s 录包也不能排除更长的周期。两段状态 2 的有效点数量相差明显，因此这次不以点数给两档做性能排名。

数据位于 `G:/CodexResearch/t100_live_bench/trajectory_20261127_000549`，包括三段原始 PCAP、轨迹图、JSON 和 `historical_cropped` 复算结果。可以在接收网页运行时用以下命令做同类对照，脚本结束时核对恢复初始工作状态。

```powershell
$run = 'G:/CodexResearch/t100_live_bench/trajectory_next'
python -B tools/capture_target_pair.py $run --seconds 8
python -B tools/analyze_trajectory.py --output $run "$run/state_2_before.pcap" "$run/state_1.pcap" "$run/state_2_after.pcap"
```

### 状态 2 的网页观察

2026-11-27，用户在实时点云页观察到，状态 2 下「单帧扫角 −7° 至 +52°」画面不连续，切到「累积」并设为 1.0 s 后画面看起来正常。这里的「正常」指画面连续性。单帧只检查俯仰方向从下沿到上沿的覆盖，单帧成立时仍可能有方位空隙或没有目标回波。该观察未随附同场景录包，记录为用户目视对照。

## 网页 IMU 零偏与相对航向漂移

2026-11-27，雷达静置约 60 秒，取设备时间横跨 60.000 s 的 11,925 个 CRC32 通过的 IMU 样本。两次 30 秒录包衔接处最大样本间隔约 152 ms，区间总计 40 个序号缺口。加速度均值模长为 0.9984 g。三轴静止角速度均值为 **+1.475965 / −0.583739 / −1.305697 °/s**（雷达 X/Y/Z），保存为本机网页的默认值。

用计算零偏之后的两段独立静置录包回放现有姿态算法，按网页的航向定义统计约 30 秒末尾相对起点的漂移。

| 验证段 | 未扣零偏 | 扣除 60 秒零偏 |
|---|---:|---:|
| 29.983 s | +47.13° | +1.88° |
| 29.988 s | +46.29° | +0.99° |

网页的 4 秒标定先生成候选，点「确认应用 4 秒零偏」后用于当前服务会话。应用时保留当前姿态四元数、积分起点与点云显示，后续积分使用新值。下一次启动从磁盘加载 60 秒默认值。这次测量和校正均在主机端完成。 [默认值文件](G:/CodexResearch/t100_live_bench/gyro_default.json) · [回放数据与指标](G:/CodexResearch/t100_live_bench/gyro_60s_20261127/drift_comparison.json)

## Ethernet PTP 和原始时间戳

| 检查项 | 本机数据 |
|---|---|
| 自由运行 | 点云和 IMU 的 `time_type=0`，三段 A/B/A 均单调。全周点包首点时间相邻步长 480 µs，包内时长字段 475 µs。IMU 约 200 Hz，包间隔中位数约 4.88–5.09 ms |
| PTP 交换 | Windows 软件时间戳，IEEE 1588-2008 UDPv4、domain 0、two-step E2E。发出 22 个 Sync 与 Follow_Up，T100 发回 22 个 Delay_Req，主机回了 22 个 Delay_Resp |
| 雷达进入 PTP | 点云和 IMU 在录制第约 6.116 s 切到 `time_type=1`，随后约 1 s 才从启动计时跳到主时钟纪元。标志改值后的一秒仍是旧时间基准 |
| 运行中连续性 | 主时钟运行段，点云在切入后观测到 4 次短回退，约 0.086–1.384 ms，IMU 没有短回退。主时钟停止后的 6 s 两路都保持 `time_type=1`，两路单调且序号连续。软件重启清除本次保持时钟，恢复全周状态 2 后再录 5 s，两路都是 `time_type=0` 且没有回退 |
| 时基与接收时延 | 此次主时钟以 Windows UTC 加 37 s 发出 PTP/TAI 时间。主时钟运行段的第 10 s 后扣回 37 s，雷达点包时间减 PCAP 接收记录的中位数约 −1.79 ms，IMU 约 −0.86 ms。差值包含 Windows 调度、网络到达和录包写入延迟 |

PTP 已在这台 T100 上实测生效。后续转接层应同时保留原始 `time_type` 与纳秒值，检测时基切换并清空组帧缓冲。等待报告的时基与数值纪元一致，再放行。单时基内对回退的点包丢弃或短窗口重排，并记录次数。已同步时按主时钟声明做 UTC/TAI 转换；自由运行时用接收端做单独的设备时钟映射。停止主时钟后观察到保持 PTP 标志，生产侧还需跟踪主时钟报文的新鲜度。

用已有汇总 JSON 单独复核了时基切换，点云和 IMU 的真实纪元分别在标志切换后 0.999 s 和 1.000 s 才改变。测试中的 37 秒换算取自该次主时钟公告参数。 [离线时基复核](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ptp_epoch_transition_audit.json)

上游 AkiyamaYukina ROS 2 节点的 `to_host()` 在首样本估算固定偏移，只在设备时钟大幅回退时重算。先自由运行再切到 PTP 会发生前跳，旧偏移随之加到 PTP 纪元上。用已有汇总 JSON 里的代表性数值验证这段计算，2026 年的样本会被映射到 2083 年，超过 ROS 时间消息的有符号 32 位秒范围。适配层需要保留原始 `time_type` 并识别纪元切换，分别验证启动即 PTP 和运行中切入 PTP。 [上游时标转换](D:/ROBOCON/references/mid360_agras_t100_lidar_driver/ros2_ws/src/mid360_agras_ros/src/mid360_agras_node.cpp:59) · [离线数值复核](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ros2_ptp_epoch_switch_fixture.json) · [ROS 2 Humble 消息转换](https://github.com/ros2/rclcpp/blob/humble/rclcpp/src/rclcpp/time.cpp)

测试数据位于 `G:/CodexResearch/t100_live_bench/ptp_20261127_001350`。Windows 有两个 IPv4 地址绑定在同一适配器上，第一轮 wildcard socket 选中了另一源地址并提前停止。第二轮将发送 socket 显式绑定到雷达同网段的 `192.168.1.20`，得到上述完整结果。`tools/probe_ptp.py` 是短时软件兼容性探针，Linux 部署用实际直连网卡和 LinuxPTP，先用 `ethtool -T` 核对时间戳能力。

[Livox PTP 说明](https://livox-wiki-en.readthedocs.io/en/latest/tutorials/new_product/common/time_sync.html) · [LinuxPTP 默认配置](https://www.linuxptp.org/documentation/configs/default-cfg/)

Ubuntu 上用 `pmc -u -b 0 'GET TIME_PROPERTIES_DATA_SET'` 查询本机 `ptp4l` 公告的 `ptpTimescale`、`currentUtcOffsetValid` 和 `currentUtcOffset`。LinuxPTP 用软件时间戳当主时钟时，官网说明其宣布的标度是 Arbitrary，实际来自 UTC 系统时钟。硬件时间戳主时钟则宣布 PTP 标度，由 `phc2sys` 维护网卡 PHC 和系统 UTC 的偏移。台架 Windows 探针手动发的是 PTP 标度，含 37 秒有效偏移。在 Ubuntu 上要把两路雷达输出实际纪元与主机时钟核对一次，再决定 ROS 2 转换。USB 网卡的软件时间戳主时钟和 T100 的组合仍待实测。 [LinuxPTP 时间标度](https://www.linuxptp.org/documentation/ptp4l/) · [本机 PTP 管理查询](https://www.linuxptp.org/documentation/pmc/) · [PHC 与系统时钟](https://www.linuxptp.org/documentation/phc2sys/)

## Berxel P100R 同步

P100R 经 USB/UVC 输出。Berxel SDK 2.0.189 的 ROS 2 驱动已在开流前调用 `setSystemClock()`，厂商文档说明该接口把主机时间同步到设备，SDK 头文件还提供 `getSystemClock()` 读回。现有驱动没有检查同步调用的返回值，SDK 另提供 `setSyncHostTime(BERXEL_HAWK_SYNC_TIME_REALTIME)` 显式选取墙上时钟。P100R 示例启用 `enable_device_timestamp`，驱动将 `getTimeStamp()` 返回的微秒乘以 1000 后用作图像时标。 [相机开流前对时](D:/P100R/BerxelSDK-Linux-2.0.189/RosSDKNode/berxel_camera_ros2/src/berxel_camera_ros2_driver.cpp:316) · [ROS 2 帧时标转换](D:/P100R/BerxelSDK-Linux-2.0.189/RosSDKNode/berxel_camera_ros2/src/berxel_camera_ros2_driver.cpp:656) · [P100R 示例配置](D:/P100R/BerxelSDK-Linux-2.0.189/RosSDKNode/berxel_camera_ros2/config/berxel_ihawk_100R.yaml:20) · [Berxel SDK 开发文档](<D:/P100R/BerxelSDK-Linux-2.0.189/Documentation/Berxel SDK Developer Documentation_English.pdf>)

同一台 Ubuntu 主机可以为雷达提供 PTP，也为 P100R 提供主机时间。雷达端按实际 PTP 标度换算，再与相机帧时标比较。两者的采集事件偏差仍需用相机实测。记录相机时标、流类型、帧号和主机接收时间，确认读回时钟及帧时标都落在主机 UTC 纪元。再用两边都能看到的运动目标量固定时间差及其漂移。 [P100R 安装及 USB 接口原厂说明](https://www.berxel.com/dist/ins/P100R_Installation_Instructions.pdf)

P100R 3.0 厂商手册还列了相机 `Sync_in` 外触发，推荐 5 V 信号，最高 30 Hz，且对固件版本有要求。若需要硬件触发，可由同一时钟分别产生相机的帧触发和已核实的雷达授时信号，按各自电平规范驱动。T100 的外部 PPS／GPS 针脚方向和电平、P100R 当前固件和板卡版本均须实机核实。台架本次未识别到已连接的 P100R，未测两设备的曝光／采样时间差。

[Berxel 产品页](https://www.berxel.com/p100r3.html) · [Berxel SDK 同步函数](D:/P100R/BerxelSDK-Linux-2.0.189/Include/BerxelHawkDevice.h:112) · [P100R 3.0 外触发手册](<D:/P100R/User Manual for External Trigger Function iHawk P100R3.0(1).pdf>)

## 指令证据

对已存 PCAP、仓库历史和 PPS/GPS 试验信号的后续排查见 [T100 IMU 配置与 PPS/GPS 离线核查](T100_IMU_PPS_OFFLINE.zh-CN.md)。

| 功能 | 当前可核实的证据 | 后续确认 |
|---|---|---|
| 扫描轨迹／性能 | T100 `32/50` 写目标状态，`32/51` 读回。两个工作状态呈现不同的回访间隔。`pattern_mode=0` 两档相同，UID `0x00010020` 在 sdcnm 参数表中列为只读 | 从原厂运行日志或配套控制器的已知操作取样，核对是否还有独立电机速度或点频控制 |
| IMU 陀螺零偏 | 网页已经在接收端做三轴静止估计。TDK ICM-40609-D 数据手册有芯片本地 OFFSET_USER 寄存器 | T100 两份原仓库及 DJI 公开整机文档都未给出经验证的雷达端写入命令。需要部件级文档或原配控制器的可复现操作 |
| IMU 频率 | T100 实测约 200 Hz。Livox SDK2 将 `imu_sensor_cfg` 的 500 Hz 入口标给 Mid-360S/L。T100 的 `0x0001002B` 属于第二 ROI 窗口的俯仰起点 | 只有读到 T100 自己明确的频率字段及匹配固件证据后，才有可做的写入对照 |
| 网络对时 | 标准 UDPv4 PTP 已实机验证，无厂商配置写入。状态文档另外列出同步状态键 `0x8009` 至 `0x800C` | 在原生 Ubuntu 的已验证主时钟上复测回退与偏移；以数据时基和持续报文共同判断锁定 |
| 外部授时 | sdcnm 文档有 `00/68` 参考载荷 `channel u8, timestamp_us u64`。T100 接线说明提及 PPS/GPS 位置和插头方向依赖 | 仍需通道语义、有效电气条件与真实同步例证。此次只走 Ethernet PTP |

[T100 命令与参数原表](../references/sdcnm-T100-LiDAR/docs/protocol.zh-CN.md) · [T100 上游接线与报文](../references/mid360_agras_t100_lidar_driver/docs/protocol.zh-CN.md) · [Livox SDK2 接口](https://github.com/Livox-SDK/Livox-SDK2/blob/master/include/livox_lidar_api.h) · [TDK IMU 数据手册](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000330_icm-40609-d_v1.2.pdf) · [DJI T100 下载与部件资料入口](https://ag.dji.com/t100/downloads)
