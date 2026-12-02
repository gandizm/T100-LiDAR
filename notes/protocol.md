# Agras 控制协议与 Livox 功能逐项对照

核对对象为独立 Agras 雷达 1305 / 26.01.01.46。Agras 的配置 UID 是 32 位，状态推送中的参数键是 16 位。两栏对照按功能归类。

[公开证据目录](../evidence/catalog.json) · [实验笔记索引](README.md)

2026-11-29 更新。Agras 在左。用途相同的操作按功能对齐，线上的命令号、地址、包头和载荷各自保留。**实测**指本机已有操作、读回或数据证据。**样例**指作者公开的线载荷。**文档**指上游的字段表或代码。**未见**指在现有资料中没有同等入口，设备可能还有未公开功能。**Agras 额外**指普通 MID-360 系列协议表未给同等独立入口。

两份原作者仓库公开了 **12 个 DUML 命令、27 个配置 UID、现行文档 24 个状态字段**。sdcnm 初版另列三个后来移去的状态字段。Livox 官方 MID-360 系列协议列出 **15 个线协议命令、34 个参数和状态键**。SDK2 同时服务多个产品，头文件的通用枚举范围更大。 [sdcnm 协议](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md) · [AkiyamaYukina 协议](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md) · [Livox 官方 MID-360 系列协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [Livox SDK2 API 固定版本](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/include/livox_lidar_api.h)

## 1. Agras 控制指令与官方对应项

Agras 控制用 UDP 60000，`0x55` DUML 帧，常见请求为 `0x28 → 0xAD`，应答地址互换。台架点云和 IMU 分别到 UDP 60001、60003。Livox 官方控制用 `0xAA` 帧和独立校验，发现 56000、控制 56100、状态 56200、点云 56300、IMU 56400、日志 56500。Agras 内部配置的目的地址／端口有时和实际推流不同。 [端口和帧格式](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · T100 台架与数据格式（见本页来源）

| Agras | 用途及证据 | Livox 官方对应 | 差异 |
|---|---|---|---|
| `32/12` | 单读，`uid u32 + expected_len u32`。成功应答值从载荷偏移 9 开始；ROI、状态等有实测。 | `0x0101`，`QueryLivoxLidarInternalInfo` | 32 位 UID 与官方 16 位 key 不互换。 |
| `32/13` | 单写，`uid u32 + len u32 + value`。首字节 0 为成功。ROI、陀螺零偏均经实机验证。 | `0x0100`，各项 `SetLivoxLidar…` | 官方按 TLV 写。目的 IPv4、ROI 的编码见下表。 |
| `32/14` | 采样使能，载荷为 0／1，有请求应答样例及上游启流实测。 | SDK `EnableLivoxLidarPointSend` / `DisableLivoxLidarPointSend` 用 `0x0100` key `0x0003`。 | SDK 通用键 `0x0003` 未列在官方 MID-360 系列协议表。与 Agras 的目标状态设置独立。本机模式 2 中，发 0 后应答成功，实际点云和 IMU 继续推送。 [本机前后计数](sources.md#e001) |
| `32/21` | 21 帧均为 19 B 载荷，前 16 B 是设备 SN 加填零，偏移 16 类型为 `1A`。13 帧从 UDP `60010` 发到发现端口 `50000`，载荷尾部小端数为 `60010`。8 帧在控制套接字从 UDP `60000` 收到，尾部小端数为 `50000`。 [Agras 原包端口对照](sources.md#e002) | `0x0000`，SDK 自动发现 | 普通型在 56000 接收主机广播查询并应答。Agras 的两字节尾部定义待查。 |
| `32/42` | 批读，`count u16` 加 32 位 UID 列表。`26.1.1.46` 实机返回配置值。不支持键的实机应答为 `ret=1`、32 位错误键、`count=0`。部分应答的错误键只保留 UID 的低 16 位。 | `0x0101`，同一命令可查询多个 key。 | Agras 另有独立单读命令。 |
| `32/43` | 批量格式写，两字节保留加数量和 TLV。公开请求应答样例只含一项。 | `0x0100` | 支持范围和失败行为不能由单项样例推断。 |
| `32/50` | 写目标状态，键 3、值长 1；本机切换 1、2 并比过轨迹。 | `0x0100` key `0x001A`，`SetLivoxLidarWorkMode` | 官方 1 采样、2 待机、9 就绪可设。Agras 已见的是 1、2，状态 2 也曾持续输出。 |
| `32/51` | 状态查询。键 3 是当前目标，`0x80000000` 是实际状态，键 4 在两档都读到 `00`。 | `0x0101` 查询。键 3 和 `0x80000000` 分别对照 `0x001A` 和 `0x8006`。 | 实测 `2→1→2`。键 4 的用途仍待查。现有状态写入实证为 `32/50` 键 3。 |
| `32/57` | 实机主动推送。25 B 可完整解析为 2 B 项数、2 B 保留、3 项 `key u32 + len u16 + value`。 | `0x0102` 是零售的状态推送，Agras 另有 `01/02`。 | 状态 1、2 稳定推送与 `32/51` 单键查询一致。切入 1 时键 3 为 `01`，实际状态 `0x80000000` 与 `01/02` 的 `0x8006` 同报 `06`。 |
| `32/59` | 实机主动推送。5 B 封装后是 128 B 或 138 B 数据块，两者含相同的设备 SN。128 B 块与 SDK2 诊断文件头布局吻合，类型为 `1A`，内部 CRC 字段为零。138 B 块含 `LDR\0`、版本 1、长度 138 和 `AG901LD`，布局已与两份原生 L2 `.LDR` 核对。 | 普通 MID-360 协议未见对应推送 | 两类文件头。现有包未提供原始诊断点流、校准值、授时锁定状态或可读程序。 [SDK2 文件头](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/sdk_core/comm/define.h#L339-L346) · [公开 L2 原件](https://doi.org/10.11582/2024.00107) |
| `32/1B` | **Agras 额外**。Gitee 上位机作者报告 `26.1.1.46` 上的单字节转速相关操作。 | 未见独立对应命令 | 作者报告能降低点云包率，电机未因此降速。该记录也提到写入会重新出现盲区。缺原始控制应答和已验证的转速回退，未在本机测试。 [原作者实测说明](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/eff5f9d42a2e4cc85631e11e04871b94304badbf/README.md#L162-L173) |
| `01/02` | 雷达状态推送，数量、保留字、TLV。公开样例含 1 项，`26.1.1.46` 实机包含 30 项。 | `0x0102`，`SetLivoxLidarInfoCallback` 在主机接收 | 部分 TLV 键号一致。两类帧的外层编码不同。 |
| `00/00`、`00/44`、`03/D7` | 实机主动发出，载荷分别为 15、6、3 B。`00/00` 含 `LIDAR_BLACKBOX`。`00/44` 尾部两字节按小端数除以十，在 8 帧里与内核温度相差最多 `0.43 °C`。 [同次温度报文](sources.md#e002) | 尚未确认 | `00/44` 尾值有温度证据，其余字段和两种帧的用途待查。 |
| `00/01` | **同版实测**。空请求，应答 30 B。硬件名 `AG901LD10`，Loader `26.18.99.03`，App `26.01.01.46`。 | `0x0101` 读取 `0x8001`、`0x8002`、`0x8003` | T40 通用设备信息查询可复用。版本可与 Agras 状态推送交叉核对。 |
| `00/FF` | **同版实测**。空请求，状态字节 `00`，随后是设备构建字符串 `LD2001 Mid-360_01_06 APP 20250619211616` 及零填充。 | 官方公布 `0x8001` 产品信息键 | T40 将此入口列为配置信息查询。Agras 实际返回构建信息，时间字符串没有时区。 |
| `00/51` | **同版实测读到产品序列号**。单字节选择值 `03`，返回 `ret:u8`、`len:u16 LE` 和 14 B 序列号。空请求回 `01` 加 16 个零字节。 | `0x8000` 设备 SN 状态键 | 主动查询值与 `32/21` 发现及 `01/02` 键 `0x8000` 逐字节一致。 [实机原帧](sources.md#e003) |
| `00/0B` | 软件重启，空载荷；本机用于恢复开机扫描状态。 | `0x0200`，`LivoxLidarRequestReboot` | 出厂重置另有官方 `0x0201`。 |
| `00/07` | 写入模式入口。初版示例应答载荷 `00 00 00`，后移去。 | 接近升级流程中的 `0x0400`，SDK `UpgradeLivoxLidars` | **仅入口线索**。完整升级、恢复和原始双向抓包未取得。 |
| `00/68` | **同版实测 GPS 锁定**。转接板 A 面朝盲区，A9 发 PPS；`channel u8 = 0`，随后 8 B 小端是最近一个上升沿的 Unix UTC 微秒，发往 `60000/UDP`。 | `0x0202`，`SetLivoxLidarRmcSyncTime` | 对应 GPS 授时功能；普通版用类型 `2` 和纳秒。Agras 未见 `00/68` ACK，点云与 IMU 的类型和 UTC 数值验证了实际效果。[接线和逐帧证据](pps-uart.md) |

[初版 `00/07` 及授时文本](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L446-L466) · [本机轨迹和 PTP 结果](scan-imu.md)

SDK2 的 `SetLivoxLidarRmcSyncTime` 在主机解析 RMC，把 PPS 上升沿的 UTC 转成纳秒，封为 `0x0202` 的 9 字节载荷。Agras `00/68` 也用 9 字节，字节 0 为通道，后 8 字节为微秒。这个对应可复用 API 的用途、时间原点和数据宽度。校验结果取设备时标及 `0x800C`。同一台 Agras 上曾对比零售 `0x0202`，三条候选线的 72 个相关 UDP 包均收到对应的端口不可达。[SDK2 实现](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/sdk_core/command_handler/command_impl.cpp) · [零售协议对照抓包](sources.md#e004)

对三次 `00/68` 授时和一次纯串口试验的物理网口抓包重新解码，总计 402 帧 `01/02`，其中 324 帧类型 0、78 帧类型 2。两组的 `0x0019` 均为四个零字节，`0x800A`、`0x800B` 均保持零。零售的 `0x0026 time_filter` 和 `0x002B imu_sensor_cfg` 均未出现在这组状态推送里。要判断 Agras 是否开放这些设置，还需核对其独立参数入口。 [授时抓包一](sources.md#e005) · [授时抓包二](sources.md#e006) · [授时抓包三](sources.md#e007) · [串口抓包](sources.md#e008)

## 2. Agras 配置 UID

读写指两份上游公开的权限。写入与本机实测的范围见备注。Livox 半栏的号码是官方 `0x0100/0x0101` 的 16 位 **key**。

| Agras UID | 字段和长度 | Livox 对应 | 核对项 |
|---|---|---|---|
| `0x00000003` | `dev_type`，u8，读 | `0x0000` 发现应答中的 `dev_type` | 同用途。Agras 作者读到的类型值不能套官方型号枚举。 |
| `0x00000006` | `line_num`，u8，读 | 未见单独的线数 key | Agras 额外，作者样本为 4。 |
| `0x00000007` | 设备序列号，14 B，可读 | `0x8000 sn`，16 B | 原始字节等于本机状态 TLV 去掉尾部填零。 |
| `0x00000008` | MAC，6 B，可读 | `0x8005 mac`，6 B | 与本机状态 TLV 逐字节相同。 |
| `0x00010001` | `dev_idx`，u8，读 | 未见同等 key | Agras 额外。 |
| `0x00010002` | `ip_mode`，u8，读 | 配置相关 | Agras 独立的 IP 模式编码。 |
| `0x00010003–0x00010005` | 配置 IPv4、子网掩码、网关，各 4 B，小端，可读 | `0x0004 lidar_ipcfg`，12 B | 各 4 B 倒序后与状态推送相同。本机配置 IPv4 为 `192.168.1.107`，实际控制和数据源为 `192.168.1.10`。写入能力尚未验证。 |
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
| `0x00010022` | 上游命名为 `tgt_state`，u8，读 | 与 `0x001A work_tgt_mode` 作功能对照 | 本机读回 `01`，而 `32/51` 键 3 回 `02`。运行目标用 `32/51` 键 3 查询，对应状态设置为 `32/50` 键 3。 |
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
| `0x00070004` | 陀螺仪 XYZ 零偏，12 B，小端 `float32`，单位 `rad/s`。`32/12` 和 `32/42` 能读，`32/13` 能写。 | 官方公开表未列设备端零偏键 | 改值后读回一致，IMU 输出立即应用新值，`00/0B` 软重启后逐字节保留。断电和原值恢复尚未实测。 [改值记录](sources.md#e009) · [软重启记录](sources.md#e010) |
| `0x00070005` | 加速度计 XYZ 零偏，12 B，小端 `float32`，单位 `g`，实测 `32/12` 和 `32/42` 均能读 | 官方公开表未列设备端零偏键 | 与同一批次 IMU 的加速度数据核对。写入权限尚待验证。 |

[sdcnm 参数源码](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/src/t100_lidar/parameters.py) · [Akiyama 设备类型及线数](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md#L137-L151)

## 3. Agras 状态推送 TLV

Agras 的 `01/02` 推送和配置 UID 是两套编号。2026-11-29 从 `26.1.1.46` 实机收到了 6 条完整推送，每条 30 项。推送来自雷达 UDP `60000`，目的端口是发起只读查询的本地主机源端口。 [双向实机录制](sources.md#e011)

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
| `0x001A` | 1 B，上游命名目标工作状态 | `0x001A work_tgt_mode` | 本机推送为 `01`，与运行目标 `32/51` 键 3 的 `02` 并存。驱动读取运行目标时用 `32/51`。 |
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
| `00/68`，**通道 0 已锁定** | `0x0202` | `SetLivoxLidarRmcSyncTime`，GPS 时间戳。PTP 走独立以太网授时。 |
| **未见** | `0x0300` | 日志文件推送。 |
| **未见** | `0x0301` | 日志采集，`LivoxLidarStartLogger` / `LivoxLidarStopLogger`。 |
| **未见** | `0x0302` | 日志系统时钟同步。 |
| `0xAA / 0x0303`，第三方代码及调试流实测记录 | `0x0303` | 第三方上位机用 Livox 帧向 UDP 56500 请求调试流。其 `26.1.1.46` 实测记录列出 `A5 v8` 的 1102 B 回波，原始控制应答未公开。见下文。 |
| `00/07`，**仅进入加载器线索** | `0x0400` | 官方完整流程由 `UpgradeLivoxLidars` 封装，从请求开始升级起。 |
| **未见** | `0x0401` | 传输固件数据。 |
| **未见** | `0x0402` | 结束固件传输。 |
| **未见** | `0x0403` | 查询升级状态。 |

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

### Agras 原始帧与 L1 程序交叉核对

对台架已有的 125 个经典 PCAP 路径按文件 SHA-256 去重，保留 92 份记录，合计 1,486,456 个包，其中 24,336 个是可校验的 Agras DUML 帧，涉及 **15 个线上命令号**。双向配对同时要求相同命令、序号、反向 IP 与端口、反向 DUML 节点，以及应答标志。完整索引可按命令找到帧号和原始文件。串口字节流及只有 JSON 的历史操作仍以上文的各自记录为据。 [索引和帧号](sources.md#e012) · 只处理历史数据的复算脚本（本地归档）

| Agras 命令 | 在上述录制中的方向及帧数 | 证据边界 |
| --- | --- | --- |
| `00/01` | 3 对，空请求，30 B 应答。 | 设备名和版本可解。L1 的模块号相同，不能据此互换运行程序。 |
| `32/12` | 12 个 8 B 请求，6 个匹配应答。成功样本中 1、2、4 B 的值分别对应 10、11、13 B 应答。 | 12 B 三轴零偏另有独立的实机读回。L1 同包 E1E 实际列了 `32/12` 转发，MSDK 的地址及数据长度方法属于 SDK 接口声明。 |
| `32/42` | 40 对。请求长度 6、10、14、30、46 B 和 `2 + 4 × count` 一致。 | 应答可有部分成功。UID 列表和命令注册表是两套结构。 |
| `32/50` | 4 对，9 B 请求和 5 B 应答。请求是 `count:u16` 加 `key:u32, len:u16, value:u8`。 | 本轮可从已有控制帧和推流确认工作状态切换。Agras `32/50` 键 3 与原厂其他模块的同号调用需按载荷区分。 |
| `32/51` | 17 对，6 B 请求和 14 B 应答。请求是 `count:u16` 加单个 `key:u32`。应答是 `ret:u8, error_key:u32, count:u16` 加 `key:u32, len:u16, value:u8`。 | 键 3 是目标，`0x80000000` 是实际，键 4 已确认能读取且所测窗口均为零。 |
| `00/68` | 主机发出 324 帧，均为 9 B，方向 `28→AD`，未匹配到同命令 ACK。 | 通道 0 的成功由 A9 对应 PPS、两路数据转为类型 2 及 UTC 数值共同验证。L1 E1E 的 `blackbox:5` 宿主转发函数已确认，`flight:6` 终端处理及 L1 雷达本体仍待核对。 |
| `00/00`、`03/D7` | 都由 `AD→1D` 发出，分别 2,378 帧和 4,759 帧。`00/00` 是 15 B，样本为 `LIDAR_BLACKBOX\0`。`03/D7` 是 3 B，样本为 `01 09 00`。 | `1D` 与同代协议的 `blackbox:0` 角色对应。通用 DUML 分析器把 `03/D7` 标成记录日志相关；Agras 的 `01 09 00` 仍缺对应接收代码来逐字节确认。 |
| `00/44`、`01/02` | 设备主动发出 2,378 帧 6 B 温度相关包、2,384 帧状态 TLV。 | `00/44` 尾部及 `01/02` 的内核温度有成对验证。`00/44` 前四字节仍只得到实机取值。 |
| `32/21` | 2,443 帧雷达主动发出的 19 B 发现消息。两条路由的前 16 B 序列号区、第 16 字节 `1A` 一致，偏移从 0 起。 | `AD→0A` 的 65 帧为 UDP `60010→50000`，末尾小端值为 60010。`AD→F2` 的 2,378 帧从 UDP 60000 发往 30 个不同端口，末尾值恒为 50000。两条路由的末尾值均与端口有关，含义需按路由验证。此批未见主机回送 `32/21`。 [原帧字段和数量](sources.md#e013) |
| `32/57` | 4,748 帧 25 B，目的节点有 `92` 与 `28`。 | 同一批原帧可见连续序号、不同目的节点、相同三键值，统计实际状态变化时需识别这种重复上报。 |
| `32/59` | 4,774 帧，由 `AD→92` 发出。133 B 和 143 B 各 2,387 帧。 | 仅有两种头块，分别为 5 B 外封装加 128 B 或 138 B。与 L1 旧日志协议比较见下表。 |
| `1E/FE`、`21/10` | 各一个请求，无配对应答。 | T40 上可分别取得诊断温度和运行统计的程序证据。本机录制只证明此次请求可见且无匹配应答。 |

光学与工厂标定整组 0x00060000–0x0006FFFF 只读归档。19 个初期字段、全部 189 个可双读字段以及 89 个非零字段的语义分级见[配置字段复核](../topics/field-validation.md)。
