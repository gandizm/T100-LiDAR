# Agras 与 Livox MID-360 系列接口对照

左栏统一采用 Agras DUML 命令集/命令号。点云与 IMU 在本机分别发往 UDP 60001、60003；控制口为 UDP 60000，帧头为 `55`。零售设备使用另一套控制帧头 `AA`、端口和校验。控制用途相同仍应按各自协议解释。两份固定上游快照列出 12 个 DUML 命令和 27 个配置 UID。同版读回 189 个 UID，其中 162 个超出两份上游配置表。设备主动推送的状态字段在同版实录每帧有 30 项。[sdcnm 协议](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md) · [Akiyama 协议](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md) · [Livox 协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html)

## 雷达控制、主动报告与参考线索

| Agras 接口 | 用途与本版证据 | Livox 对照 |
| --- | --- | --- |
| `32/12`、`32/42` | 单 UID、批量配置查询。189 项实机取得独立读回。两者均以 32 位 UID 标识参数。 | `0101` 参数查询使用 16 位 key。 |
| `32/13`、`32/43` | 单项与批量设置。单项的 ROI、陀螺零偏已有同版实测。上游批写示例只含一项，不能外推权限或原子性。 | `0100` 参数设置。 |
| `32/14` | 采样使能。上游有启流记录。本机状态 2 给出成功应答后仍有点云和 IMU，调用结果需用实际包率核对。 | SDK 的点云发送使能键。 |
| `32/21` | 设备发现。21 个 19 B 实机载荷包含型号标记和设备标识。两种发现路径末尾的端口值不同。 | `0000` 自动发现，查询方向有差异。 |
| `32/50`、`32/51`、`32/57` | 目标工作状态设置、状态查询和主动推送。已用同一次 2 → 1 → 2 实验对照。键 3 是目标，`0x80000000` 对应实际状态，键 4 的功能待证。 | `0100/0101/0102`、目标态 `001A`、实际态 `8006`。Agras 状态 2 本机能持续采集。 |
| `32/59` | 实机两种诊断头，块长 128 或 138 B。前者与 SDK2 文件头布局吻合，后者含 LDR 魔数、版本和长度。 | 与公开诊断文件格式有交集，尚缺完整原始日志。 |
| `01/02` | 30 项状态推送，TLV 编号和配置 UID 独立。 | `0102` 状态回调。 |
| `00/00`、`00/44`、`03/D7` | 三类主动报告；首类带黑匣子文本。第二类尾值与内核温度在同组 8 帧内相差最多 0.43 °C；其余字段待证。 | 无明确对应。 |
| `00/01`、`00/FF`、`00/51` | 同版返回机型/App/加载器，构建信息，以及与主动报告一致的设备标识。 | 与零售产品、版本和 SN 信息键按用途对应。 |
| `00/0B` | 软件重启，经推流恢复和再次读回验证。 | `0200` 设备重启。缺 Agras 整机恢复出厂的实证入口。 |
| `00/68` | 已确认通道 0 与外部 PPS 配合可让两路进入 UTC。在本机几轮没有同号 ACK，用输出时间和同步状态检验。 | `0202` GPS 报时。线上时间单位、封包和端口不同。 |
| `00/07` | sdcnm 初版出现后删除的模式应答；原始双向抓包和完整恢复流程缺失。 | 仅存在升级流程方面的材料线索。 |
| `32/1B` | 第三方报告对输出包率及盲区有影响。缺本机独立复核、回退及机械转速证据。 | 零售机的速度模式各有型号限制。 |

第三方同版查看器还报告零售调试格式的回波；其公开 PCAP 录制入口仅记录接收，原始双向记录未取得。历史文件名 `cfg-0x40-*.bin` 的表结构与已知批读载荷相容，却缺完整线上帧头。其他 DJI 设备里的 `32/34`、`32/35`、相同名字的时间转换或日志通道保留其来源层级。L1 的宿主转发记录无法直接补齐 Agras 的雷达端分发表。[跨型号与来源](sources.md)

## 完整配置字典、字段及覆盖

[189 项逐项可读字典](../evidence/config-fields.json)列出 UID、长度、当前解释和工厂组标记。[89 项物理对照](field-validation.md)记录为何部分字段可命名、哪些解释已被测量排除。项目对 `0x00060000–0x0006FFFF` 整组按只读工厂标定处理。

### 已公开的配置入口与同版补充

| Agras UID | 字段和长度 | Livox 对应 | 核对项 |
|---|---|---|---|
| `0x00000003` | `dev_type`，u8，读 | `0x0000` 发现应答中的 `dev_type` | 同用途。Agras 作者读到的类型值不能套官方型号枚举。 |
| `0x00000006` | `line_num`，u8，读 | 未见单独的线数 key | Agras 额外，作者样本为 4。 |
| `0x00000007` | 设备序列号，14 B，可读 | `0x8000 sn`，16 B | 原始字节等于本机状态 TLV 去掉尾部填零。 |
| `0x00000008` | MAC，6 B，可读 | `0x8005 mac`，6 B | 与本机状态 TLV 逐字节相同。 |
| `0x00010001` | `dev_idx`，u8，读 | 未见同等 key | Agras 额外。 |
| `0x00010002` | `ip_mode`，u8，读 | 配置相关 | Agras 独立的 IP 模式编码。 |
| `0x00010003–0x00010005` | 配置 IPv4、子网掩码、网关，各 4 B，小端，可读 | `0x0004 lidar_ipcfg`，12 B | 各 4 B 倒序后与状态推送相同。设备配置地址和实际推流源地址曾不同。写入能力尚未验证。 |
| `0x00010012` | 1 B，实机已批读 | 未确定 | `0x0012` 状态 TLV 另有 24 B。 |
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
| `0x00070004` | 陀螺仪 XYZ 零偏，12 B，小端 `float32`，单位 `rad/s`。`32/12` 和 `32/42` 能读，`32/13` 能写。 | 官方公开表未列设备端零偏键 | 改值后读回一致，IMU 输出立即应用新值，`00/0B` 软重启后逐字节保留。断电和原值恢复尚未实测。 |
| `0x00070005` | 加速度计 XYZ 零偏，12 B，小端 `float32`，单位 `g`，实测 `32/12` 和 `32/42` 均能读 | 官方公开表未列设备端零偏键 | 与同一批次 IMU 的加速度数据核对。写入权限尚待验证。 |

### 同版状态数据中的 30 项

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

### 零售 15 个线协议命令的去向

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

### 零售 34 个参数和状态键的差异

上述 30 个状态编号在零售表中有同号项。以下补充本机只见状态、仍无对应配置入口的三项，以及本机状态表缺失的四项。

| Agras 对应 | Livox 官方 key | SDK2 用途及型号限制 |
|---|---|---|
| 实机状态字段，配置入口待查 | `0x0012 install_attitude`，24 B | `SetLivoxLidarInstallAttitude`。安装姿态和位置，供信息查询，雷达内部不把它应用到点云。 |
| 实机状态字段，配置入口待查 | `0x0018 detect_mode`，1 B | `SetLivoxLidarDetectMode`。普通／灵敏探测。 |
| 实机状态字段，配置入口待查 | `0x0019 func_io_cfg`，4 B | `SetLivoxLidarFuncIOCfg`。配置零售型 M12 的 PPS、GPS、输出和镜像。Agras 24 针接头需要独立确认。 |
| **未见独立转速设置** | `0x0021 speed_mode`，1 B | SDK `SetLivoxLidarEscMode`。协议列 0 正常、1 低速（360S）、2 高速（360L）。Agras 台架的 `32/50` 会改变扫描行为。 |
| **未见** | `0x0026 time_filter`，1 B | `SetLivoxLidarTimeFilterMode`，SDK 注明 360S/L。决定 GPS 同步时是否丢弃时间戳回退的点云。 |
| **未见** | `0x0029 pc_freq_mod`，1 B | `SetLivoxLidarPclFreqMod`。协议和 SDK 注释均指 360L，枚举 0／1／2 对应 80k／50k／100k 点每秒。 |
| **未见** | `0x002B imu_sensor_cfg`，3 B | `SetLivoxLidarImuRange`，SDK 注明 360S/L。三字节依次是输出频率、加速度量程、陀螺量程。500 Hz 的第一字节为 1。`0x0001002B` 在 Agras 属于 ROI。 |

[Livox SDK2 固定版接口](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/include/livox_lidar_api.h) · [Livox 官方 MID-360 系列协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html)
