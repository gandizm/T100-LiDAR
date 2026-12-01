# T100 / MID360-agras 与 Livox MID-360 系列指令核对表

2026-11-29 更新。Agras 在左。用途相同的操作按功能对齐，线上的命令号、地址、包头和载荷各自保留。**实测**指本机已有操作、读回或数据证据。**样例**指作者公开的线载荷。**文档**指上游的字段表或代码。**未见**指在现有资料中没有同等入口，设备可能还有未公开功能。**Agras 额外**指普通 MID-360 系列协议表未给同等独立入口。

两份原作者仓库公开了 **12 个 DUML 命令、27 个配置 UID、现行文档 24 个状态字段**。sdcnm 初版另列三个后来移去的状态字段。Livox 官方 MID-360 系列协议列出 **15 个线协议命令、34 个参数和状态键**。SDK2 同时服务多个产品，头文件的通用枚举范围更大。 [sdcnm 协议](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md) · [AkiyamaYukina 协议](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md) · [Livox 官方 MID-360 系列协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [Livox SDK2 API 固定版本](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/include/livox_lidar_api.h)

## 1. Agras 控制指令与官方对应项

Agras 控制用 UDP 60000，`0x55` DUML 帧，常见请求为 `0x28 → 0xAD`，应答地址互换。台架点云和 IMU 分别到 UDP 60001、60003。Livox 官方控制用 `0xAA` 帧和独立校验，发现 56000、控制 56100、状态 56200、点云 56300、IMU 56400、日志 56500。Agras 内部配置的目的地址／端口有时和实际推流不同。 [端口和帧格式](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [T100 台架与数据格式](T100_VS_MID360.zh-CN.md)

| Agras | 用途及证据 | Livox 官方对应 | 差异 |
|---|---|---|---|
| `32/12` | 单读，`uid u32 + expected_len u32`。成功应答值从载荷偏移 9 开始；ROI、状态等有实测。 | `0x0101`，`QueryLivoxLidarInternalInfo` | 32 位 UID 与官方 16 位 key 不互换。 |
| `32/13` | 单写，`uid u32 + len u32 + value`。首字节 0 为成功。ROI、陀螺零偏均经实机验证。 | `0x0100`，各项 `SetLivoxLidar…` | 官方按 TLV 写。目的 IPv4、ROI 的编码见下表。 |
| `32/14` | 采样使能 0 停／1 开，有请求应答样例及上游启流实测。 | SDK `EnableLivoxLidarPointSend` / `DisableLivoxLidarPointSend` 用 `0x0100` key `0x0003`。 | SDK 通用键 `0x0003` 未列在官方 MID-360 系列协议表。与 Agras 的目标状态设置独立。 |
| `32/21` | 雷达先主动向 UDP 50000 广播，文档列出 19 B 发现载荷。 | `0x0000`，SDK 自动发现 | 普通型在 56000 接收主机广播查询并应答。 |
| `32/42` | 批读，`count u16` 加 32 位 UID 列表。`26.1.1.46` 实机返回配置值。不支持键的实机应答为 `ret=1`、32 位错误键、`count=0`。部分应答的错误键只保留 UID 的低 16 位。 | `0x0101`，同一命令可查询多个 key。 | Agras 另有独立单读命令。 |
| `32/43` | 批量格式写，两字节保留加数量和 TLV。公开请求应答样例只含一项。 | `0x0100` | 支持范围和失败行为不能由单项样例推断。 |
| `32/50` | 写目标状态，键 3、值长 1；本机切换 1、2 并比过轨迹。 | `0x0100` key `0x001A`，`SetLivoxLidarWorkMode` | 官方 1 采样、2 待机、9 就绪可设。Agras 已见的是 1、2，状态 2 也曾持续输出。 |
| `32/51` | 读目标状态，键 3；本机有读回。 | `0x0101` key `0x001A` | 实际状态另看 `0x8006`，目标状态和扫描图样分别核对。 |
| `32/57` | 实机主动推送。25 B 可完整解析为 2 B 项数、2 B 保留、3 项 `key u32 + len u16 + value`。收到的键和值是 `3→02`、`4→00`、`0x80000000→02`。 | 尚未确认 | 键 3 的值与同轮 `32/51` 一致。另两键含义待查。 |
| `32/59` | 实机主动推送。载荷分别为 5 B 头加 128 B 或 138 B，两个数据块含相同的 14 字符设备标识。138 B 块包含 `LDR\0`、版本 1、长度 138 和 `AG901LD`，文件头布局已与两份原生 L2 `.LDR` 对照。 | 普通 MID-360 协议未见对应推送 | Agras 点云数据头。未观察到校准值、授时锁定状态或可读程序。 [公开 L2 原件](https://doi.org/10.11582/2024.00107) |
| `32/1B` | **Agras 额外**。Gitee 上位机作者报告 `26.1.1.46` 上的单字节转速相关操作。 | 未见独立对应命令 | 作者报告能降低点云包率，电机未因此降速。该记录也提到写入会重新出现盲区。缺原始控制应答和已验证的转速回退，未在本机测试。 [原作者实测说明](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/eff5f9d42a2e4cc85631e11e04871b94304badbf/README.md#L162-L173) |
| `01/02` | 雷达状态推送，数量、保留字、TLV。公开样例含 1 项，`26.1.1.46` 实机包含 30 项。 | `0x0102`，`SetLivoxLidarInfoCallback` 在主机接收 | 部分 TLV 键号一致。两类帧的外层编码不同。 |
| `00/00`、`00/44`、`03/D7` | 实机主动发出的三种帧。载荷长度分别为 15、6、3 B，`00/00` 含 `LIDAR_BLACKBOX`。 | 尚未确认 | 实机用途待确认。 |
| `00/0B` | 软件重启，空载荷；本机用于恢复开机扫描状态。 | `0x0200`，`LivoxLidarRequestReboot` | 出厂重置另有官方 `0x0201`。 |
| `00/07` | 写入模式入口。初版示例应答载荷 `00 00 00`，后移去。 | 接近升级流程中的 `0x0400`，SDK `UpgradeLivoxLidars` | **仅入口线索**。完整升级、恢复和原始双向抓包未取得。 |
| `00/68` | 外部授时候选。文档给 `channel u8 + timestamp_us u64`。生成器的通道 `0` 是离线默认值，缺少实机请求应答和锁定记录。 | `0x0202`，`SetLivoxLidarRmcSyncTime` | **未确认对应**。普通 MID-360 的载荷为 `type=2` 加最近一次 PPS 上升沿的纳秒时间。Agras 的通道、时间原点、边沿和 A8 输入语义仍待核对。 [Agras 授时证据](T100_IMU_PPS_OFFLINE.zh-CN.md#agras-0068-与-a4a8-的实证边界) |

[初版 `00/07` 及授时文本](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L446-L466) · [本机轨迹和 PTP 结果](T100_TRAJECTORY_TIME.zh-CN.md)

## 2. Agras 配置 UID

读写指两份上游公开的权限。写入与本机实测的范围见备注。Livox 半栏的号码是官方 `0x0100/0x0101` 的 16 位 **key**。

| Agras UID | 字段和长度 | Livox 对应 | 核对项 |
|---|---|---|---|
| `0x00000003` | `dev_type`，u8，读 | `0x0000` 发现应答中的 `dev_type` | 同用途。Agras 作者读到的类型值不能套官方型号枚举。 |
| `0x00000006` | `line_num`，u8，读 | 未见单独的线数 key | Agras 额外，作者样本为 4。 |
| `0x00010001` | `dev_idx`，u8，读 | 未见同等 key | Agras 额外。 |
| `0x00010002` | `ip_mode`，u8，读 | `0x0004 lidar_ipcfg` 给 IP、掩码、网关 | 部分对应。Agras 单项 UID 未见可改设备 IP。其 `0x0004` 状态 TLV 提供 12 B 地址。 |
| `0x00010012` | 1 B，实机批读 `01` | 未确定 | `0x0012` 状态 TLV 另有 24 B。 |
| `0x00010014` | `imu_en`，u8，读 | `0x001C imu_data_en`，`Enable/DisableLivoxLidarImuData` | 用途相近，普通型官方可写，Agras 当前 UID 表仅列读。 |
| `0x00010015` | `coord_type`，u8，读 | `0x0000 pcl_data_type` 同时选择坐标格式和分辨率 | 部分对应。 |
| `0x00010017` | 1 B，实机单读及批读均为 `00` | 未确定 | 用途、可写性及默认值语义待查。 |
| `0x00010018` | 1 B，实机批读 `FF` | 未确定 | `0x0018` 状态 TLV 同次录制为 `00`。 |
| `0x00010019` | `host_msg_ip`，4 B，读写 | `0x0005 state_info_host_ipcfg`，`SetLivoxLidarStateInfoHostIPCfg` | Agras 单写 IP 用倒序，官方合并包用点分字节顺序。 |
| `0x0001001A` | `host_msg_port`，u16，读写 | `0x0005 state_info_host_ipcfg` | Agras 分字段。 |
| `0x0001001B` | `host_pcl_ip`，4 B，读写 | `0x0006 pointcloud_host_ipcfg`，`SetLivoxLidarPointDataHostIPCfg` | 写入可改变实际点流去向。 |
| `0x0001001C` | `host_pcl_port`，u16，读写 | `0x0006 pointcloud_host_ipcfg` | Agras 分字段。另注意此 UID 尾号和官方 IMU 开关 key 重叠。 |
| `0x0001001D` | `host_imu_ip`，4 B，读写 | `0x0007 imu_host_ipcfg`，`SetLivoxLidarImuDataHostIPCfg` | Agras 分字段，IP 倒序。 |
| `0x0001001E` | `host_imu_port`，u16，读写 | `0x0007 imu_host_ipcfg` | Agras 分字段。 |
| `0x0001001F` | `sample_mode`，u8，读 | 未见同等模式 key | Agras 额外，尚无枚举和作用验证。 |
| `0x00010020` | `pattern_mode`，u8，读 | `0x0001 pattern_mode`，`SetLivoxLidarScanPattern` | 官方列 0 非重复，1/2 两种重复设置暂不支持。Agras 状态 1、2 实录均读到 0，运动轨迹仍不同。 |
| `0x00010021` | `pcl_data_type`，u8，读 | `0x0000 pcl_data_type`，`SetLivoxLidarPclDataType` | Agras 实机收到 32-bit XYZ，未验证写方式。官方还列 16-bit XYZ 和球坐标，360L 不支持球坐标。 |
| `0x00010022` | `tgt_state`，u8，读 | `0x001A work_tgt_mode` | Agras 写走 `32/50`，本机已测。 |
| `0x00010023` | `roi_en`，u8，读写 | `0x0017 fov_cfg_en`，`Enable/DisableLivoxLidarFov` | 两窗位掩码用途相同。Agras 已独立测过 ROI 开关与目标状态切换。 |
| `0x00010024` | `roi_cfg0.yaw_start`，i32，读写 | `0x0015 fov_cfg0`，`SetLivoxLidarFovCfg0` | 头尾各为整数角度，Agras 每项独立。 |
| `0x00010025` | `roi_cfg0.yaw_stop`，i32，读写 | `0x0015 fov_cfg0` | Agras 公开写例覆盖这个字段。 |
| `0x00010026` | `roi_cfg0.pitch_start`，i32，读写 | `0x0015 fov_cfg0` | 负角度按有符号解释。官方尾号同 `time_filter`，层级不同。 |
| `0x00010027` | `roi_cfg0.pitch_stop`，i32，读写 | `0x0015 fov_cfg0` | 普通型的完整窗为 20 B。 |
| `0x00010028` | `roi_cfg0.rsvd`，4 B，读 | `0x0015 fov_cfg0` 保留字 | 不赋新含义。 |
| `0x00010029` | `roi_cfg1.yaw_start`，i32，读写 | `0x0016 fov_cfg1`，`SetLivoxLidarFovCfg1` | **尾号冲突**。官方 `0x0029` 是点频模式。 |
| `0x0001002A` | `roi_cfg1.yaw_stop`，i32，读写 | `0x0016 fov_cfg1` | Agras 分字段。 |
| `0x0001002B` | `roi_cfg1.pitch_start`，i32，读写 | `0x0016 fov_cfg1` | **尾号冲突**。官方 `0x002B` 是 3 B 的 IMU 频率及量程配置。 |
| `0x0001002C` | `roi_cfg1.pitch_stop`，i32，读写 | `0x0016 fov_cfg1` | Agras 分字段。 |
| `0x0001002D` | `roi_cfg1.rsvd`，4 B，读 | `0x0016 fov_cfg1` 保留字 | 不赋新含义。 |
| `0x00070004` | 陀螺仪 XYZ 零偏，12 B，小端 `float32`，单位 `rad/s`。`32/12` 和 `32/42` 能读，`32/13` 能写。 | 官方公开表未列设备端零偏键 | 改值后读回一致，IMU 输出立即应用新值，`00/0B` 软重启后逐字节保留。断电和原值恢复尚未实测。 [改值记录](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_calibration_write_20261130T235142993487Z.json) · [软重启记录](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_soft_reboot_20261201T000957505806Z.json) |
| `0x00070005` | 加速度计 XYZ 零偏，12 B，小端 `float32`，单位 `g`，实测 `32/12` 和 `32/42` 均能读 | 官方公开表未列设备端零偏键 | 与同一批次 IMU 的加速度数据核对。写入权限尚待验证。 |

[sdcnm 参数源码](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/src/t100_lidar/parameters.py) · [Akiyama 设备类型及线数](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md#L137-L151)

## 3. Agras 状态推送 TLV

Agras 的 `01/02` 推送和配置 UID 是两套编号。2026-11-29 从 `26.1.1.46` 实机收到了 6 条完整推送，每条 30 项。推送来自雷达 UDP `60000`，目的端口是发起只读查询的本地主机源端口。 [双向实机录制](G:/CodexResearch/t100_live_bench/agras_read_only_20261129_230748_173508/broadcast_and_uid_followup.pcap)

| Agras 状态 key | 长度和含义 | Livox 官方状态 key | 证据或差异 |
|---|---|---|---|
| `0x0000` | 1 B 点云数据格式 | `0x0000 pcl_data_type` | 文档。 |
| `0x0001` | 1 B 扫描模式 | `0x0001 pattern_mode` | 文档。Agras 配置另见 `0x00010020`。 |
| `0x0004` | 12 B 雷达 IPv4、掩码、网关 | `0x0004 lidar_ipcfg` | 文档。Agras 未见同等的设备 IP 写入 UID。 |
| `0x0005` | 8 B 消息目的 IP、端口、保留 | `0x0005 state_info_host_ipcfg` | 文档。 |
| `0x0006` | 8 B 点云目的 IP、端口、保留 | `0x0006 pointcloud_host_ipcfg` | 文档。 |
| `0x0007` | 8 B IMU 目的 IP、端口、保留 | `0x0007 imu_host_ipcfg` | 文档。 |
| `0x0012` | 24 B，实机当前全零 | `0x0012 install_attitude` | 对应零售安装外参的编号及长度。Agras 的 32 位 `0x00010012` 只返回 1 B。 |
| `0x0015` | 20 B ROI 窗口 0 | `0x0015 fov_cfg0` | 文档。 |
| `0x0016` | 20 B ROI 窗口 1 | `0x0016 fov_cfg1` | 文档。 |
| `0x0017` | 1 B ROI 窗口使能掩码 | `0x0017 fov_cfg_en` | 文档。 |
| `0x0018` | 1 B，实机当前 `00` | `0x0018 detect_mode` | Agras 的物理含义未独立验证。 |
| `0x0019` | 4 B，实机当前 `00 00 00 00` | `0x0019 func_io_cfg` | 零售普通 MID-360 的默认值将 IN0 用于 PPS、IN1 用于 GPS 报文。Agras 针脚、电气及串口接收仍待确认。 |
| `0x001A` | 1 B 目标工作状态 | `0x001A work_tgt_mode` | 文档。Agras 实机目标状态可经 `32/51` 单独读回。 |
| `0x001C` | 1 B IMU 使能 | `0x001C imu_data_en` | 文档。 |
| `0x8000` | 16 B 序列号 | `0x8000 sn` | 文档。 |
| `0x8001` | 64 B 产品信息 | `0x8001 product_info` | 文档。 |
| `0x8002` | 4 B App 固件版本 | `0x8002 version_app` | 实机 `1A 01 01 2E`，即 `26.1.1.46`，与同包产品信息一致。 |
| `0x8003` | 4 B Loader 固件版本 | `0x8003 version_loader` | 实机 `1A 12 63 03`。 |
| `0x8004` | 4 B 硬件版本 | `0x8004 version_hardware` | 文档。 |
| `0x8005` | 6 B MAC | `0x8005 mac` | 文档。 |
| `0x8006` | 1 B 实际工作状态 | `0x8006 cur_work_state` | 有上游推送帧，样例值为 2。 |
| `0x8007` | 4 B 有符号内核温度，0.01 °C | `0x8007 core_temp` | 文档。 |
| `0x8008` | 4 B 上电计数 | `0x8008 powerup_cnt` | 文档。 |
| `0x8009` | 8 B 本地时间，ns | `0x8009 local_time_now` | 实机递增，采样间隔接近 1 秒。 |
| `0x800A` | 8 B 上次同步时间，ns | `0x800A last_sync_time` | 实机未同步基线为 0。 |
| `0x800B` | 8 B 有符号时间偏移，ns | `0x800B time_offset` | 实机未同步基线为 0。 |
| `0x800C` | 1 B 时钟同步类型 | `0x800C time_sync_type` | 实机未同步基线为 0，点云和 IMU 同期的 `time_type` 均为 0。 |
| `0x800E` | 2 B 模块异常等级 | `0x800E error_code` | 文档。 |
| `0x8010` | 1 B 固件镜像类型 | `0x8010 FW_TYPE` | 实机 `01`，同包产品信息显示 `FmType:App`。 |
| `0x8011` | 32 B 八个诊断码 | `0x8011 hms_code` | 文档。 |

[现行推送字段](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md#L398-L438) · [初版推送字段](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L406-L439)

## 4. Livox 官方 MID-360 系列反查

### 全部 15 个官方线协议命令

| Agras 对应 | Livox 官方命令 | SDK2 入口或协议用途 |
|---|---|---|
| `32/21`，发现方向相反 | `0x0000` | 设备类型查询、SDK 自动发现。 |
| `32/13`、`32/43`、`32/50` | `0x0100` | 参数配置，按 key 调用各项 `SetLivoxLidar…`。 |
| `32/12`、`32/42`、`32/51` | `0x0101` | 查询，`QueryLivoxLidarInternalInfo`。 |
| `01/02` | `0x0102` | 状态推送，`SetLivoxLidarInfoCallback` 注册接收。 |
| `00/0B`，已实测 | `0x0200` | `LivoxLidarRequestReboot`。 |
| **未见** | `0x0201` | `LivoxLidarRequestReset`，恢复出厂设置。 |
| `00/68`，**候选** | `0x0202` | `SetLivoxLidarRmcSyncTime`，GPS 时间戳。PTP 走独立以太网授时。 |
| **未见** | `0x0300` | 日志文件推送。 |
| **未见** | `0x0301` | 日志采集，`LivoxLidarStartLogger` / `LivoxLidarStopLogger`。 |
| **未见** | `0x0302` | 日志系统时钟同步。 |
| `0xAA / 0x0303`，第三方代码及调试流实测记录 | `0x0303` | 第三方上位机用 Livox 帧向 UDP 56500 请求调试流。其 `26.1.1.46` 实测记录列出 `A5 v8` 的 1102 B 回波，原始控制应答未公开。见下文。 |
| `00/07`，**仅进入加载器线索** | `0x0400` | 官方完整流程由 `UpgradeLivoxLidars` 封装，从请求开始升级起。 |
| **未见** | `0x0401` | 传输固件数据。 |
| **未见** | `0x0402` | 结束固件传输。 |
| **未见** | `0x0403` | 查询升级状态。 |

### 同版 Agras 的第三方上位机记录

ZhuoSKADI-RM-BK 记录了 2026-11-18 对 `26.1.1.46` 的实测。其 Electron 工具的调试入口用 `0xAA` 帧向 UDP 56500 发 `0x0303`，代码检查应答的首字节。实测说明报告收到 `A5 v8` 调试回波，方向分量是偏移 42、46、50 的小端 Q24，测距在偏移 54，单位为毫米。该说明称原始抓包、设备标定备份和实验脚本保存在作者本地，现有公开资料未提供 `0x0303` 的双向原包。查看器自带的 PCAP 功能记录接收侧 UDP，控制发送不经过该录制入口。 [调试控制代码](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/src/lidar.js#L284-L320) · [Livox 封包和命令号](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/src/protocol.js) · [实测记录](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/docs/fov-validation.md#L10-L19) · [PCAP 写入代码](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/src/lidar.js#L923-L939)

该项目的 500 Hz 路径是外置串口 IMU。内置 IMU 处理器标注名义速率 200 Hz，并在主机收到样本后减掉估算的陀螺零偏。随附 SDK 的 `SetLivoxLidarRmcSyncTime` 仍走 `0xAA / 0x0202`，当前公开记录没有同版 Agras 的成功应答或对时结果。 [内外置 IMU 说明](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/README.md#L53-L56) · [主机补偿代码](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/livox_ros_driver2/src/builtin_imu_processor.cpp#L436-L444) · [SDK 授时实现](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/Livox-SDK2/sdk_core/command_handler/command_impl.cpp#L790-L801)

该上位机另有独立的 `parseAgras40Table()`，注释明确提到历史文件 `cfg-0x40-*.bin` 会省略 DUML 载荷首字节。完整载荷从偏移 5 读 16 位项数，历史文件从偏移 4 读，每项依次为 32 位键、16 位长度和原始值。它没有输入 DUML 帧头，布局与已知 `32/42` 应答相同。用合成载荷验证了完整和去首字节两种解析方式，文件名和结构无法证明线上命令是 `32/40`，也无法判定条目可写。两个公开分支的 41 个可达提交中未找到这些 `.bin` 或原始 PCAP。当前也没有证据表明这些文件就是实验记录提到的设备标定备份。 [表解析源码](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/src/agras-tables.js#L1-L18) · [已知批读应答](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md#L266-L277)

### Gitee 上游上位机与协议文档来源

`xiaobai0818/mid360-agras-ros` 明确以同一账户下的 `mid360-agras-viewer` 为控制协议上游。Gitee 历史、ZhuoSKADI-RM-BK 和 Gitee 首次公开的 Windows 便携包中，`agras-tables.js` 的 Git blob 摘要完全一致。Gitee 与 GitHub 工作区中的 11 月 18 日实测记录也逐字节一致。这能定位上一节那份 Electron 上位机和实测记录的来源。AkiyamaYukina 提到的 `apply_roi` 仍缺关联证据。 [ROS 驱动的来源说明](https://gitee.com/xiaobai0818/mid360-agras-ros/blob/b5048c29afbb2f34dc128b90730f98062cf45b20/README.md#L1-L5) · [Gitee 表解析源码](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/bd200ebb85ac148850de5cef9efb6653171803dc/src/agras-tables.js) · [首次公开便携包的提交](https://gitee.com/xiaobai0818/mid360-agras-viewer/commit/80ab3e2c746fef5e2b8d5977d4576334c99092b6)

Gitee 在 2026-11-19 先在转速说明中提到《激光雷达通信协议 v1.2》，32 秒后新增协议表并称其为 Agras 定制协议 v1.2，再过 21 秒删除该段的版本号和 PDF 字样。当时 README 唯一可点开的协议文档指向 Livox 的 MID-360 系列 Wiki，作者将这个链接列为对照。两个项目的公开活动流没有相关帖子或附件。此前检查的 41 个上位机提交、3 个 ROS 提交和五版便携程序也未取得 PDF、`cfg-0x40-*.bin` 或原始双向抓包。现有文字不足以确认在引用的是 Livox 的某一版，还是另一份 Agras 材料。 [最早的文档名](https://gitee.com/xiaobai0818/mid360-agras-viewer/commit/7e56e8bc99412ad970606e84874d6c9efe45a72f) · [新增协议表](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/6f9d78fd3360e8e35384b7228b7c903be17f6146/README.md#L43-L58) · [证据审计](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/gitee_xiaobai_viewer_provenance_20261127.json)

Livox 零售协议确有 2022-06-02 的 v1.2，版本表记录的是日志命令变更。官方中文 Wiki 的首个公开 Git 快照已列到 v1.4.7，控制帧为 `0xAA`，与 Gitee 摘录的 `0x55` DUML 格式有区别。`0x002B imu_sensor_cfg` 和 500 Hz 选项在 2026-07-17 加入公开 Wiki。Gitee 摘录的 32 位 UID `0x0001002B` 则对应第二个 ROI 窗口的俯仰下界。这个版本号和编号都不足以确认 Agras 的内置 IMU 配置。 [Livox 最早的公开中文快照](https://github.com/Livox-SDK/livox_wiki_cn/blob/82df5f540aa3ae7b00163fe99dd57ba945c0d30f/source/tutorials/new_product/mid360/livox_eth_protocol_mid360.md) · [公开文档新增 `0x002B`](https://github.com/Livox-SDK/livox_wiki_cn/commit/b0e57136724fd5e3212ede23c3f77893a2d1c1bf) · [Gitee 的 ROI UID](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/6f9d78fd3360e8e35384b7228b7c903be17f6146/README.md#L85-L93)

Gitee 历史中名为「修复建图时间同步和静止漂移」的提交使用已有的设备时间戳，检查 `timeType` 和时钟回退，在上位机估算并减掉陀螺零偏。接线说明仍将 A4、A5、A8、A9 的用途列为未确认。该记录没有给出设备端外部授时锁定、零偏读写或内置 IMU 500 Hz 的实证。 [建图同步实现](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/44d46f34fd23edecad31b33a991a5819fab6c595/src/slam-sync.js#L49-L93) · [接线说明](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/eff5f9d42a2e4cc85631e11e04871b94304badbf/README.md#L13-L21)

### 34 个官方 key 的覆盖及缺项

第 3 节包括此次实测新增的 `0x0012`、`0x0018`、`0x0019`，三项的零售配置接口列在下方。第 2 节另有独立的 Agras UID 权限比较，例如设备 IP、扫描图样、点云格式和 IMU 使能存在同用途字段，Agras 写入入口未验证。

| Agras 对应 | Livox 官方 key | SDK2 用途及型号限制 |
|---|---|---|
| 实机状态字段，配置入口待查 | `0x0012 install_attitude`，24 B | `SetLivoxLidarInstallAttitude`。安装姿态和位置，供信息查询，雷达内部不把它应用到点云。 |
| 实机状态字段，配置入口待查 | `0x0018 detect_mode`，1 B | `SetLivoxLidarDetectMode`。普通／灵敏探测。 |
| 实机状态字段，配置入口待查 | `0x0019 func_io_cfg`，4 B | `SetLivoxLidarFuncIOCfg`。配置零售型 M12 的 PPS、GPS、输出和镜像。Agras 24 针接头需要独立确认。 |
| **未见独立转速设置** | `0x0021 speed_mode`，1 B | SDK `SetLivoxLidarEscMode`。协议列 0 正常、1 低速（360S）、2 高速（360L）。Agras 台架的 `32/50` 会改变扫描行为。 |
| **未见** | `0x0026 time_filter`，1 B | `SetLivoxLidarTimeFilterMode`，SDK 注明 360S/L。决定 GPS 同步时是否丢弃时间戳回退的点云。 |
| **未见** | `0x0029 pc_freq_mod`，1 B | `SetLivoxLidarPclFreqMod`。协议和 SDK 注释均指 360L，枚举 0／1／2 对应 80k／50k／100k 点每秒。 |
| **未见** | `0x002B imu_sensor_cfg`，3 B | `SetLivoxLidarImuRange`，SDK 注明 360S/L。三字节依次是输出频率、加速度量程、陀螺量程。500 Hz 的第一字节为 1。`0x0001002B` 在 Agras 属于 ROI。 |

SDK2 通用 `ParamKeyName` 还有 23 个未列入 MID-360 系列协议表的键。此处列名便于核对 SDK，具体固件支持需另找证据。

| Agras 对应 | SDK2 通用键，超出上述官方系列表 |
|---|---|
| `32/14`，同用途 | `0x0003` 点云发送使能 |
| **未见** | `0x0002` 双发射、`0x0008` 控制主机 IP、`0x0009` 日志主机 IP、`0x0010` 车速、`0x0011` 环境温度、`0x0013` 盲区设置、`0x0014` 帧率 |
| **未见** | `0x001B` 玻璃加热、`0x001D` 功能安全使能、`0x001E` 强制加热、`0x0020` 开机工作状态、`0x0022` FOV 模式、`0x0024` 回波模式、`0x0025` NTP、`0x0027` ITO 控制、`0x0028` 雾噪滤波 |
| **未见同等键** | `0x7FFF` 日志参数、`0x800D` 状态码、`0x800F` Flash 状态、`0x8012` 玻璃加热状态、`0xFFFE` ROI 模式、`0xFFFF` 诊断查询 |

公开 Livox 参数表没有列出陀螺仪三轴零偏键。本机验证了 Agras 原生读写和软重启保留。雷达启用这组新偏置后，网页此次启动时跳过了旧的主机补偿，以免重复扣减。 [实机读回和量化校验](T100_IMU_PPS_OFFLINE.zh-CN.md#2026-12-01-实机零偏读回) · [官方线协议和参数表](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html)

## 复现 T40 的取包步骤

公开镜像 AG601 `01.03.1005` 的整包摘要、成员摘要和解包后明文 MD5 已核验。`2400 / RAD_ESC` 是 GD32 MCU 程序。`2403 / RAD_Digital` 的 ZIP 内含 `recover_image.ub`。从其内嵌 Linux initramfs 的 `home/root/app.zip` 找到 **`app.elf`**，完整 ARM ELF 共 1,491,188 字节，入口 `0xA534`。先前只检查了 initramfs 的直接文件，漏查了嵌套 ZIP。恢复出的处理函数地址与 leommxj 发布的多条地址一致。 [作者原文](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/) · [原解包校验](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/same_reader_strict_comparison.json) · [恢复出的 T40 程序](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/T40_2403/recovery_app.elf) · [嵌套路径、摘要与分发表核对](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/t40_protocol_dispatch_evidence_20261127.json)

用完全相同的公开工具和选项读取 T100 `1305 / v26.01.01.46` 时，T40 的验证公钥对应 256 字节签名，T100 成员的签名是 384 字节，读取器未导出程序。再用独立解包实现处理三份载荷，将签名适配和明文判定分别核验。六个有公开资料的候选之中，T40 两个模块仅同一个候选同时通过两项明文验证，T100 六个均未通过明文校验和与清单 MD5。T100 的分块头只列一个加密雷达块。当前没有可据以查找命令处理函数的 T100 程序。 [封装头对比](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/t40_t100_header_comparison.json) · [以 T40 作对照的独立明文校验](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/t40_positive_control_independent_payload_check.json)

### 用 T40 程序验证三项接口的可迁移性

把 leommxj 公开的 14 条 T40 串口日志帧直接交给 Agras 解码器，帧头和两种 CRC 全部通过。T40 上层程序中识别了 57 个具有同一静态记录格式的条目，能在其中核对通用的 `00/07` 和 `00/0B`。这组记录里未见 `00/68` 或 `0x32` 命令组。该检查只覆盖符合这类静态记录布局的处理函数。T100 的 ROI、状态和 UID 在 `0x32`，普通 MID-360/S 的控制是 Livox `0xAA` 封装。T100 与普通 MID-360 的 UDP 数据口都能提供 60 B IMU 包及六个浮点测量值，主机端数据解码有复用空间。 [T40 原始串口日志](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/) · [Livox 官方线协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [独立分发表及帧校验](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/t40_protocol_dispatch_evidence_20261127.json)

| 用户要找的接口 | T100 Agras 现有证据 | T40 本地明文的实际用途 | MID-360 / MID-360S 资料 |
|---|---|---|---|
| IMU 输出 500 Hz | 约 200 Hz，未取得自己的频率读写 UID。`0x0001002B` 已是 ROI 1 俯仰下界。 | ESC 明文有 MPU6500 驱动。Digital `1E/0B` 接收 26 B 遥测并送日志，未找到可迁移的 ODR 或网络输出率入口。T40 作者台架的约 4.3 Hz 是这一路遥测推送速率。 | 两款官方规格均列 ICM40609。SDK 将 `0x002B` 三字节频率及量程配置标给 360S/L。普通 MID-360 的 `13.18.0244` 实机对该 key 的读和写均回 `0x20`。同一 IMU 型号也要核对雷达固件开放的接口。 |
| 陀螺三轴零偏读、写、恢复 | `0x00070004` 可读写，三轴 `rad/s`。写后立即生效，软重启保留。断电保留和原值恢复还未实测。 | `1E/0B` 处理函数 `0x3ED08` 验证 26 B 后复制缓存，并交给日志项 `0x3082`。其定义列了 `gyro_exist`、`gyro_calib_valid`、`gyro_calib_x/y/z`、`gyro_x/y/z`。这证明校准值可以出现在 T40 的内部状态，当前证据没有把它连到用户写入或 NVM 恢复入口。 | TDK ICM-40609-D 手册确有芯片内部用户偏置寄存器。零售产品的公开 Livox API 未列出这组三轴设备端读写。T100 上芯片具体型号及雷达固件映射还未确认。 |
| PPS/GPS 授时 | `00/68` 的公开描述为 9 B，即 `channel u8 + 时间戳 u64`，单位 µs。没有该命令的真实应答、锁定证据或已核实的通道含义。Ethernet PTP 则已在单雷达测试中同步点云与 IMU。 | Digital `1E/27` 在 `0xC2078` 注册至 `0x5E0FC`，检查 **82 B** 并复制到同步状态。作者另在 ESC 上辨认出 PC7 脉冲输入，启动日志分别记录脉冲周期和报文周期。由 `1E/27` 可定向搜 T100 的整机通信日志，现有材料未在 T100 上找到此帧。 | 官方 `0x0202` 发送 `type=2` 和纳秒时标，配合 PPS。SDK 将主机的 RMC 先转换成纳秒时标。官方 M12 的 PPS 和 GPS 串口输入另走硬件。 |

[T40 Digital 的收包记录](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_link_protocols.md#L171-L230) · [T40 ESC 的 IMU 推送](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/DUML_V1_Protocol.md#L260-L266) · [普通 MID-360 实机 `0x20`](https://github.com/atinfinity/livox-mid360-core/issues/11) · [普通 MID-360 官方规格](https://www.livoxtech.com/mid-360/specs) · [MID-360S 官方规格](https://www.livoxtech.com/mid-360s/specs) · [TDK 手册第 16 节](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000330_icm-40609-d_v1.2.pdf#page=81) · [Livox RMC SDK 实现](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/sdk_core/command_handler/command_impl.cpp#L944-L954)

沿 T40 处理函数名、校准字段名和镜像结构查了 T100 对应资料，尚未取得 `1305` 明文或覆盖三项操作的双向记录。`1305` 的逻辑 LIDA 块后有 7 字节余量，仍在同一封装载荷内，封装外无附加文件。三份 AG901 整包及公开维修来源的复查记录见离线文档。整机链路的 `1E/27` 和 `radar_imu_inter` 仍是从 T40 得到的检索线索。全程没有向雷达发送指令。 [T100 独立恢复镜像追查](T100_IMU_PPS_OFFLINE.zh-CN.md#独立恢复镜像与维修包追查)

## 三项的实测判据

| 功能 | 已知状态 | 生效判据 |
| --- | --- | --- |
| IMU 输出 500 Hz | 已有台架约 200 样本/秒。T100 设置和原值读回接口未知 | 设备自身 IMU 时间戳连续，样本间隔约 2 ms。恢复后回到记录的原输出配置 |
| 陀螺三轴零偏 | `0x00070004` 的读回、`32/13` 改值、立即生效和软重启保留均已实测。 | 三轴原值、写后值和软重启值均已读回。还需实测断电保留及原值恢复。 |
| PPS/GPS | `00/68` 为未确认候选。此前 PPS 加 UTC RMC 时两路数据均为 `time_type=0`，已另行实测 Ethernet PTP 可切换到主时钟 | 点云与 IMU 的时基一致，时间戳与输入的 UTC 秒边沿对应并持续运行。若雷达推送 `0x8009～0x800C`，同步核对本地时间、上次同步时间、偏移和同步源 |

接回单雷达只想确认基线时，可以用原仓库的 `capture` 被动保存已经在播的点云和 IMU。涉及比较 GPS 或 PPS 的记录同时保留雷达原始时间戳和同步源。没有原配主控的双向控制记录或可验证的模块程序，本表没有依据确定更改三个设备端设置的指令。 [授时实试与原始数据](T100_PICO_PPS.zh-CN.md) · [先前的 T100 离线核查](T100_IMU_PPS_OFFLINE.zh-CN.md)

## 2026-11-29 跨代雷达协议与 Agras 实机读回

| 机型 | 首要雷达模块或架构 | 能用于单雷达协议核对的证据 |
|---|---|---|
| T16、T20 | T16 为 DBF 成像雷达，T20 规格列 `RD2428R` | 尚未取得可核对的命令表或双向原包。官方维修项里的雷达探测角度校准适用于这代机身。 [T16 手册](https://dl.djicdn.com/downloads/t16/20201204/T16%E7%94%A8%E6%88%B7%E6%89%8B%E5%86%8Cv1.6-%E4%B8%AD.pdf) · [T20 支持页](https://www.dji.com/support/product/t20) · [校准说明](https://repair.dji.com/help/content?customId=01700009042&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) |
| T10、T30 | `RD2424R` 全向、`RD2414U` 上视雷达 | 官方确认 T10/T30 全向雷达可互换。尚未取得线协议。 [T10 规格](https://ag.dji.com/t10/specs) · [T30 规格](https://ag.dji.com/t30/specs) · [互换性说明](https://ag.dji.com/t30/faq) |
| T20P、T40 | `RD2484R` 全向、`RD2484B` 后下视雷达 | T40 的 `RD2484R` 已有包格式、固件和串口记录。T20P 的整机手册确认同型号，尚缺单独的抓包核对。 [T20P 规格](https://ag.dji.com/t20p/specs) · [T40 固件和串口记录](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/) |
| T25、T50 | `RD241608RF/RB` 前后相控阵雷达 | 尚未取得可核对的雷达命令表或双向原包。 [厂商联合手册](https://dl.djicdn.com/downloads/t50_t25/20240718/T50_T25_User_Manual_v1.0_CHT.pdf) |
| T25P、T60 | `RD241608RFV2/RBV2` 前后相控阵雷达 | 有明确硬件型号。尚缺包格式或实际同步和校准流量。 [厂商联合手册](https://dl.djicdn.com/downloads/t60_t25p/20250901/T60_T25P_%E7%94%A8%E6%88%B7%E6%89%8B%E5%86%8C_v1.2_%E4%B8%AD.pdf) |
| T70、T70P、T55 | 可核对的官方整机资料描述毫米波雷达和视觉 | 暂未找到可据以映射 `1305` 单雷达命令的双向记录或固件。 [T70 安装资料](https://repair.dji.com/help/content?customId=01700008604&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [T70P 原厂说明](https://www.dji.com/media-center/announcements/dji-release-dji-agras-t70p) · [T55 规格](https://ag.dji.com/t55/specs) |
| T100 | 激光 `mid360-agras`，905 nm，另配毫米波雷达 | 台架对象为这类激光雷达单件，实机软件版本 `26.1.1.46`。公开控制和实机录制共同确认 UDP `60000` 上的 DUML v1。 [T100 快速指南](https://dl.djicdn.com/downloads/t70_t100/20250612_multi/T100_Quick_Start_Guide_v1.0_4lans.pdf) |
| T70S、T100S | 激光 `Mid-360 V3(AG)`，940 nm | 是同类传感器的另一硬件型号。未取得它与 905 nm 版的协议兼容性证据。 [T100S/T70S 快速指南](https://dl.djicdn.com/downloads/t100s_t70s_t55/20251118/T100S_T70S_%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E6%8C%87%E5%8D%97_v1.0_%E4%B8%AD.pdf) |
| T200 | 官方技术资料索引列有此机型 | 索引的下载入口返回 404，这次未取得雷达型号的原厂手册或原始协议。 [DJI 机型索引](https://repair.dji.com/help/content?customId=01700009427&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) |

T40 的 Zynq 应用将 UDP `50007` 用于飞控 DUML v1，`40204` 用于感知和黑匣子 DUML v2 上行。ESC 还在 CAN 与 UART 上传 DUML v1。其 `1E/27` 处理器除检查 82 B 长度，还在 `0x5E138` 检查内部状态值 `6`，读取载荷开头的报文计数，以及偏移 `0x06` 的带符号角度字段。`0x5E3F0` 至 `0x5E418` 用偏移 `0x49` 开始的 64 位值计算本地与飞控时基差。沿日志结构 `0x3039 radar_time_sync` 对应到 `rdtt_timeline_us`、`grating_timeline_us`、`fc_timeline_us_low`、另一 32 位飞控时标字段和 `err_code`。这组证据把 T40 的报文定位为飞控时间与雷达自身旋转时间线的配对。它给 Agras `00/68` 提供了一个待证假设，微秒值可能来自上游控制器的时间线，要用实机记录判断是否为 UTC。 [T40 链路说明](https://raw.githubusercontent.com/leommxj/dji-agras-radar/main/radar_client/radar_link_protocols.md) · [T40 导出的应用 ELF](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/T40_2403/recovery_app.elf)

本机 `01/02` 的 `0x0019` 为四个零字节，字段编号、宽度和默认值与普通 MID-360 的 `func_io_cfg` 一致。零售定义前两字节默认分配给 PPS 和 GPS 报文输入，因此 Agras 保留两种功能输入是目前有协议证据的假设。实际触点、A8 是否接受 RMC、是否仍需 UDP 均待验证。`32/42` 读 `0x00000019` 返回 `01` 并回显该键，`0x00010019` 成功读到 4 B 广播 IP。`0x0000800C` 和普通 IMU 频率键 `0x0000002B` 也作为配置 UID 被拒绝。 [零售字段定义](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [键号对照实机应答](G:/CodexResearch/t100_live_bench/agras_read_only_20261129_230748_173508/status_key_aliases.json)

7 秒数据录制得到 1,399 条 IMU，按设备原始时标计算 200.01 Hz。点云和 IMU 的 `time_type=0`，没有观测到时标倒退。6 份状态包的 `0x8009` 递增，`0x800A`、`0x800B` 和 `0x800C` 都为 0。三个新读到的 UID 均为 1 B，暂未找到它们与 500 Hz 或陀螺零偏的关联。此次仅发 `32/12`、`32/42`、`32/51` 只读查询。 [数据和对照结果](G:/CodexResearch/t100_live_bench/agras_read_only_20261129_230748_173508/summary.json) · [实机双向状态](G:/CodexResearch/t100_live_bench/agras_read_only_20261129_230748_173508/uid_followup.json)

2026-11-30 核对设备能否回报自己的接口。向同一台单雷达发出六份 `32/42` 只读请求，首份只点名一个 UID，后五份覆盖 30 个已公开或已实测的不同 UID。六份应答的序号、方向与 CRC 均匹配，每个应答只含该请求点名的键，30 个键均成功读回。旁听收到三份 `01/02`，每份含 30 个状态 TLV，以及已记录的主动推送。配置 UID、状态 TLV 和 DUML 命令号属于三类编号。这次验证了前两类读回，在现有公开材料和实机应答中仍未找到让雷达枚举所有命令的接口。 [原始 DUML 请求与实机应答](G:/CodexResearch/t100_live_bench/agras_query_surface_20261130_000743_240706/query_and_status.pcap) · [逐项汇总](G:/CodexResearch/t100_live_bench/agras_query_surface_20261130_000743_240706/summary.json)

### 从运行程序核对命令是否注册

在 T40 `2403` 的可读 ELF 中，从初始化代码的调用沿注册函数 `0x139C8` 追到 `0x14AB8`。该函数读取清单地址、数量和每条记录的命令、掩码、处理函数指针，再加入运行时链表。22 个直接调用点中，21 个能回溯出固定清单地址，合计提取了 54 个不同命令号。另一个调用点 `0x3A1F0` 会用传入的命令集和命令号现场构造记录。固件还有独立注册入口 `0x139D8`。因此 54 个是已追实的固定注册项，无法作为全量计数。 [T40 应用 ELF](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/T40_2403/recovery_app.elf) · [T40 作者的分发格式](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_link_protocols.md)

`1E/27` 可以回溯到初始化调用点 `0x5D960`，其描述符在 `0x177684`，表项在 `0xC2078`，处理函数在 `0x5E0FC`。在接收侧，`0x1464C` 遍历注册组，逐项按 12 B 步长取键、掩码和指针。`0x146B8` 到 `0x146BC` 执行异或与掩码匹配，`0x146F4` 间接调用匹配的函数。这样可以从注册清单和收包分发两侧校验命令号，再跟进处理函数区分读写、长度检查和应答条件。对 Agras 应先以实测 `32/12`、`32/42` 定位已知的控制分发路径，再追同一注册入口及其它入口，查是否存在 `00/68`。T40 的地址和数据布局只用来验证方法。

离线复核了本机已有的四份双向控制录制，145 个通过 DUML 校验的帧中没有 `00/68`。其中 `32/59` 两类包的前部长度分别声明 128 B 和 138 B，与各自去掉 5 B 头后的实际长度一致，后一类的 `LDR\0` 数据头布局已与两份公开 L2 原文件核对。两种载荷都带有同一设备标识，尚无命令清单证据。同版 `1305 / 26.01.01.46` 仍只有升级包密文，封装之外没有可直接反汇编的程序。核对命令分发表需要同版明文、可校验的运行程序，或实际可读的运行时注册表。本次没有向雷达发包。

### 本机 `1305 / 26.01.01.46` 的程序取得条件

离线重解已有 `01/02` 状态录制，三帧均给出 `0x8002=1A 01 01 2E`、`0x8003=1A 12 63 03`、`0x8010=01`。应用版本和同版升级件匹配。沿 Loader 字段对应的 `26.18.99.3` 追查，尚未发现该单雷达的公开 Loader 镜像或只读导出入口。现有网口协议里的 `00/07` 是进入写入模式的入口。电脑当前也没有枚举到可供读取的串口或调试器。认证照片能对照存储器候选位置，芯片料号、接口和可否取得应用均未确认。 [本机状态录制](G:/CodexResearch/t100_live_bench/agras_query_surface_20261130_000743_240706/query_and_status.pcap) · [Agras 数字主板认证照片](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17)

同版模块级明文可用清单 `md5_unsign=a95a9c9f61cb6a591a5d92470a5df3c3` 核对。若材料是从运行系统读出的应用或内存，需检查模块身份、应用版本和读出地址。运行时应用与升级模块包的文件组成可以不同。定位分发使用两个已证实的处理特征。`32/12` 读 8 B 请求并取一个 32 位 UID 和期望长度，成功应答的值从偏移 9 开始。`32/42` 请求为 16 位数量加 32 位 UID 列表，成功应答按 UID、长度和值逐项返回。要等两个分支都落实到实际代码，再枚举注册项并核对 `00/68` 的长度、通道分支和时钟来源。当前没有新取得的应用镜像或运行时表，本轮没有向设备发送指令。 [同版封装及校验](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/agras_1305_ufie_parameter_provenance_20261127.json)
