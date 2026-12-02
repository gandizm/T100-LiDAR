# L1、T40 与 Agras 的跨型号边界

T40 数字雷达、ESC 和 L1 宿主程序各有不同角色。本页记录可追溯的消息语义和局限。设备端指令是否存在，以同机型的接收端或同固件实测为依据。

[公开证据目录](../evidence/catalog.json) · [实验笔记索引](README.md)

### 用 T40 程序验证三项接口的可迁移性

把 leommxj 公开的 14 条 T40 串口日志帧直接交给 Agras 解码器，帧头和两种 CRC 全部通过。T40 上层程序中识别了 57 个具有同一静态记录格式的条目，能在其中核对通用的 `00/07` 和 `00/0B`。这组记录里未见 `00/68` 或 `0x32` 命令组。该检查只覆盖符合这类静态记录布局的处理函数。T100 的 ROI、状态和 UID 在 `0x32`，普通 MID-360/S 的控制是 Livox `0xAA` 封装。T100 与普通 MID-360 的 UDP 数据口都能提供 60 B IMU 包及六个浮点测量值，主机端数据解码有复用空间。 [T40 原始串口日志](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/) · [Livox 官方线协议](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [独立分发表及帧校验](sources.md#e106)

| 用户要找的接口 | T100 Agras 现有证据 | T40 本地明文的实际用途 | MID-360 / MID-360S 资料 |
|---|---|---|---|
| IMU 输出 500 Hz | 约 200 Hz，未取得自己的频率读写 UID。`0x0001002B` 已是 ROI 1 俯仰下界。 | ESC 明文有 MPU6500 驱动。Digital `1E/0B` 接收 26 B 遥测并送日志，未找到可迁移的 ODR 或网络输出率入口。T40 作者台架的约 4.3 Hz 是这一路遥测推送速率。 | 两款官方规格均列 ICM40609。SDK 将 `0x002B` 三字节频率及量程配置标给 360S/L。普通 MID-360 的 `13.18.0244` 实机对该 key 的读和写均回 `0x20`。同一 IMU 型号也要核对雷达固件开放的接口。 |
| 陀螺三轴零偏读、写、恢复 | `0x00070004` 可读写，三轴 `rad/s`。写后立即生效，软重启保留。断电保留和原值恢复还未实测。 | `1E/0B` 处理函数 `0x3ED08` 验证 26 B 后复制缓存，并交给日志项 `0x3082`。其定义列了 `gyro_exist`、`gyro_calib_valid`、`gyro_calib_x/y/z`、`gyro_x/y/z`。这证明校准值可以出现在 T40 的内部状态，当前证据没有把它连到用户写入或 NVM 恢复入口。 | TDK ICM-40609-D 手册确有芯片内部用户偏置寄存器。零售产品的公开 Livox API 未列出这组三轴设备端读写。T100 上芯片具体型号及雷达固件映射还未确认。 |
| PPS/GPS 授时 | `00/68` 的公开描述为 9 B，即 `channel u8 + 时间戳 u64`，单位 µs。通道 0＋A9 秒脉冲已在本机使两路数据锁定 GPS 时间，未见命令 ACK。Ethernet PTP 则已在单雷达测试中同步点云与 IMU。 | Digital `1E/27` 在 `0xC2078` 注册至 `0x5E0FC`，检查 **82 B** 并复制到同步状态。作者另在 ESC 上辨认出 PC7 脉冲输入，启动日志分别记录脉冲周期和报文周期。由 `1E/27` 可定向搜 T100 的整机通信日志，现有材料未在 T100 上找到此帧。 | 官方 `0x0202` 发送 `type=2` 和纳秒时标，配合 PPS。SDK 将主机的 RMC 先转换成纳秒时标。官方 M12 的 PPS 和 GPS 串口输入另走硬件。 |

[T40 Digital 的收包记录](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_link_protocols.md#L171-L230) · [T40 ESC 的 IMU 推送](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/DUML_V1_Protocol.md#L260-L266) · [普通 MID-360 实机 `0x20`](https://github.com/atinfinity/livox-mid360-core/issues/11) · [普通 MID-360 官方规格](https://www.livoxtech.com/mid-360/specs) · [MID-360S 官方规格](https://www.livoxtech.com/mid-360s/specs) · [TDK 手册第 16 节](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000330_icm-40609-d_v1.2.pdf#page=81) · [Livox RMC SDK 实现](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/sdk_core/command_handler/command_impl.cpp#L944-L954)

## L1 的雷达相关宿主接口

L1 组件为 V07.00.01.10 中的宿主 0802 / 10.00.07.16，雷达模块编号为 1305 / 11.01.03.64。下表描述宿主端调用。L1 雷达内层程序缺少独立验证，Agras 1305 / 26.01.01.46 没有据此获得完整的设备端分发表。 [DJI 官方 L1 下载页](https://www.dji.com/downloads/products/zenmuse-l1)

| L1 命令 | 在 L1 中能证实什么 | Agras 对照 |
|---|---|---|
| 32/12 | 宿主读取通用参数，也读取回波和扫描配置。 | 单读有实机应答，两机具体参数分别举证。 |
| 32/14 | 采样控制，开和关分别处理。 | 有本机控制样例，停止应答与实际推流曾不一致。 |
| 32/1E | 连接后由宿主发起。 | 缺同版受支持的应答。 |
| 32/21 | 宿主监听发现并可做连接应答。 | 捕获两条设备主动路由，现有片段未见主机回送。 |
| 32/23 | 宿主定期发送心跳。 | 缺同版双向证据。 |
| 32/34 | 移动端原帧转发并处理应答。 | 本机已证实的零偏写入用 32/13。 |
| 32/35 | E1E 转发日历授时。4,100 组本地换算样本覆盖微秒截断与整点。 | 本机成功路径为 00/68，载荷使用 UTC 微秒。 |
| 00/68 | RTK 宿主注册该消息。接收点不等于雷达内层固件的处理点。 | 本机独立雷达可用通道 0 加物理 PPS 锁定。 |
| 0F/74 | RTK 日历输入参与转发到 32/35。 | 缺同版数据流。 |
| 22/5B、22/5F、22/61 | RTK 宿主分别处理记录、飞控 IMU、飞控位姿，回调做过本地合成数据验证。 | 缺同版 Agras 雷达接收端证据。 |

L1 宿主所称 sample rate 是点云端的一字节设置。其 SD 卡用户标定恢复功能另有明确文件动作和设备路径，不能据此认定 Agras 陀螺零偏有同样的恢复入口。现有跨代资料没有证明 Agras GPS UART 的物理接点、默认使能状态或内置 IMU 500 Hz 设置。

## 可核对的原件摘要

[L1 宿主控制路径记录](sources.md#e113) · [L1 日历转换样本与注册键](sources.md#e114) · [Agras 设备原帧配对索引](sources.md#e012)
