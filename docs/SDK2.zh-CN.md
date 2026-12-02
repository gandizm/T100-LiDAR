# 把 Agras 用在 Livox-SDK2 程序中

ROS 2 驱动和普通 C++ 程序使用同一套 SDK2。SDK2 通过已知地址确认 Agras 在线，再调用原有的设备发现、消息和状态回调。句柄沿用 SDK2 的 IPv4 句柄，回调里的设备类型按兼容的 MID‑360 数据格式报告。台架实物型号仍记录为 `1305 / 26.01.01.46`。[同版协议与证据](https://github.com/gandizm/T100-LiDAR/blob/research/topics/protocol.md)

| 既有 SDK2 调用 | Agras 上的行为 |
| --- | --- |
| `LivoxLidarSdkInit`、`SetLivoxLidarInfoChangeCallback` | 通过进程参数选用 Agras。以设备读回或有效测量包确认上线。失联后再次上线会重新通知。 |
| `SetLivoxLidarPointCloudCallBack`、`SetLivoxLidarImuDataCallback`、`LivoxLidarAddPointCloudObserver` | 由 SDK2 分发高分辨率直角点云和六轴 IMU。默认归零台架核实的 200 m 方向点，保留强度、标签、点槽、设备时间类型和时标。 |
| `SetLivoxLidarPclDataType`、`SetLivoxLidarScanPattern`、`EnableLivoxLidarImuData` | 核对已经实测的 32 位毫米点、模式字段 0 和 IMU 已启用。其他格式、扫描模式及关闭 IMU 返回不支持。 |
| `SetLivoxLidarWorkMode(Normal)` | 初次上线应用全周和工作状态 1，并读回确认。启动选项可分别控制。Agras 状态 2 仍有点云，使用 `LivoxAgrasSetWorkState` 明确选择。 |
| `SetLivoxLidarFovCfg0/1`、`EnableLivoxLidarFov`、`DisableLivoxLidarFov` | 窗口按整数度，四项分别写入并读回。跨过 0° 的窗口用两个窗口表示。启停使用 0–3 位掩码。 |
| `SetLivoxLidar*HostIPCfg`（状态、点云、IMU） | 显式调用时更改设备的目标 IP 和目标端口，并读回。雷达源端口由 Agras 决定。默认接收点云 UDP 60001、IMU 60003，修改目的端口会改变数据去向。正常启动沿用设备当前推流地址。 |
| `SetLivoxLidarInfoCallback`、`QueryLivoxLidarInternalInfo` | 用已收到的状态推送提供温度、工作态、时钟和身份等字段。查询返回设备实际提供的字段，过期的状态字段会从结果中消失。 |
| `LivoxLidarRequestReboot` | 显式软重启，成功回调表示收到设备应答。数据恢复以新的发现回调和测量包为准。 |
| `SetLivoxLidarRmcSyncTime` | 校验 RMC，将最近物理 PPS 上升沿对应的 UTC 转成微秒，经实测的 Agras 通道 0 发送。成功回调表示 UDP 已发送。授时锁定要同时检查点云和 IMU 的时间类型及实际 UTC。 |

PTP 和 gPTP 由外部主时钟运行。SDK2 保留设备包中的时间源和时标，ROS 继续按 Livox 原有规则选用时标。纯串口授时、IMU 500 Hz、独立电机转速写入及恢复出厂仍缺同版实机证据。零售 SDK2 的其他命令在 Agras 路径返回不支持；零售设备走原有后端。[授时验收](https://github.com/gandizm/T100-LiDAR/blob/research/topics/timing.md)

## Agras 扩展

官方头文件没有设备端陀螺零偏接口。`livox_lidar_agras.h` 提供 `LivoxAgrasReadImuBias` 以及 `LivoxAgrasApplyGyroResidual`。先静置并按实际模式和温度测量残差，再把读回的原始 12 字节保存在自己的标定记录中。写接口检查固件、目标和实际工作状态及当前原值，只写已经证实的陀螺零偏字段，并逐字节读回。加速度计零偏提供读取。提交 `kLivoxLidarStatusSuccess` 表示进入队列，以异步回调的结果确认最终操作。调用者在主线程结束 SDK 会话，并在回调返回前保持用户指针有效。[IMU 标定研究](https://github.com/gandizm/T100-LiDAR/blob/research/topics/imu.md)
