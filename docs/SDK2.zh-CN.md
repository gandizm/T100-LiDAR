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
| `SetLivoxLidarInfoCallback`、`QueryLivoxLidarInternalInfo` | 用状态推送提供温度、工作态、时钟和身份等字段。查询点云和 IMU 网络配置时主动向雷达读取目的地址。两路实收的网络端点由状态回调一并提供。 |
| `LivoxLidarRequestReboot` | 显式软重启，成功回调表示收到设备应答。数据恢复以新的发现回调和测量包为准。 |
| `SetLivoxLidarRmcSyncTime` | 校验 RMC，将最近物理 PPS 上升沿对应的 UTC 转成微秒，经实测的 Agras 通道 0 发送。成功回调表示 UDP 已发送。授时锁定要同时检查点云和 IMU 的时间类型及实际 UTC。 |

PTP 和 gPTP 由外部主时钟运行。SDK2 保留设备包中的时间源和时标，ROS 继续按 Livox 原有规则选用时标。纯串口授时、IMU 500 Hz、独立电机转速写入及恢复出厂仍缺同版实机证据。零售 SDK2 的其他命令在 Agras 路径返回不支持；零售设备走原有后端。[授时验收](https://github.com/gandizm/T100-LiDAR/blob/research/topics/timing.md)

## 查询推流地址

`QueryLivoxLidarInternalInfo` 的标准字段 `0x0006` 和 `0x0007` 各为 8 字节。前 6 字节是**设备配置的目的 IPv4 和 UDP 端口**，首次查询直接批量读回这四个配置值，常规查询无需等待第一帧状态推送。后 2 字节是最近有效测量包的源端口。六秒内未观测到该流时，源端口为 0。网络配置读回失败时，查询返回错误。

`SetLivoxLidarInfoCallback` 的 JSON 对象 `agras_streams` 中，`point_cloud` 和 `imu` 各有三个具名字段。 `configured_destination` 取设备状态推送的配置值，`observed_source` 和 `observed_destination` 取有效测量包的网络地址。点云和 IMU 各自根据最近一次有效收包判断是否过期。实例中，设备配置的目的地址为 `192.168.1.5:56301` 和 `192.168.1.5:56401`，而网口实际接收地址为 `192.168.1.20:60001` 和 `192.168.1.20:60003`。

## Agras 扩展

官方头文件没有设备端陀螺零偏接口。`livox_lidar_agras.h` 提供 `LivoxAgrasReadImuBias` 以及 `LivoxAgrasApplyGyroResidual`。先静置并按实际模式和温度测量残差，再把读回的原始 12 字节保存在自己的标定记录中。写接口检查固件、目标和实际工作状态及当前原值，只写已经证实的陀螺零偏字段，并逐字节读回。加速度计零偏提供读取。提交 `kLivoxLidarStatusSuccess` 表示进入队列，以异步回调的结果确认最终操作。调用者在主线程结束 SDK 会话，并在回调返回前保持用户指针有效。[IMU 标定研究](https://github.com/gandizm/T100-LiDAR/blob/research/topics/imu.md)
