# MID-360 Agras IMU 配置与 PPS/GPS 离线核查

本文的雷达实测记录均来自独立 MID-360 Agras 雷达。文中 T100 与 FlyCart 100 整机、遥控器、升级包和日志的引用均为外部来源，用于核对雷达模块证据。

## 当前结论

三份公开镜像的 AG901 整机包均拆出同一个 `1305 / Lidar / ag90 / v26.01.01.46` 加密映像。当前有包内清单和逐成员摘要证据，尚缺已核实的大疆验签根和雷达程序明文。2026-12-01 实机验证了 `0x00070004` 的陀螺仪零偏读写、实时生效及软重启保留，以及 `0x00070005` 的加速度计零偏读回。断电保留、恢复原值、原生 500 Hz 和 PPS/GPS 锁定仍待确认。 [改值实测](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_calibration_write_20261130T235142993487Z.json) · [软重启实测](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_soft_reboot_20261201T000957505806Z.json)

先前 Pico 的 PPS 和 UTC RMC 试验无外部锁定。发送日志能核对报文格式和秒对应关系，接收端的物理针脚和接收条件仍待确认。已有 Ethernet PTP 台架试验中，点云和 IMU 都实际切到了主时钟纪元，切换过程和保持时钟需单独处理。 [Pico 试验记录](T100_PICO_PPS.zh-CN.md) · [PTP 试验与 P100R 时间路径](T100_TRAJECTORY_TIME.zh-CN.md)

## 三个设备端接口的证据

| 接口 | T100 证据 | 还需确认 |
| --- | --- | --- |
| IMU 输出 500 Hz | 历次台架输出约 193–200 包/秒。`0x0001002B` 是 ROI 1 的俯仰起点 | 采样率配置命令、设备读回、掉电行为与恢复原值。实际输出可用雷达自身时间戳约 2 ms 的样本间隔验证 |
| 陀螺仪三轴零偏读写 | `32/12` 和 `32/42` 都能读 `0x00070004`，`32/13` 可写。数据为 XYZ 三个小端 `float32`，单位 `rad/s`。改值立即作用于 IMU 输出并在软重启后保留。 | 掉电持久性及原值恢复实测 |
| PPS/GPS 授时 | 开源 T100 文档列 `00/68` 候选，参考载荷为 1 字节通道号加 8 字节小端微秒时间戳。Pico 台架试验中点云与 IMU 仍为 `time_type=0` | 相匹配的命令应答、通道和时间原点、PPS 与时间消息的时序、实际锁定与解除。雷达端是否收到有效边沿和报文仍未知 |

三版 AG901 升级清单的 `V1` 路由均将 `0x0801` 分配给 `0802 / AG901_V1`，将 `0x0d05` 分配给 `1305 / Lidar`。按 DUML v1 地址字节的低 5 位取类型、高 3 位取索引，开源 T100 报文的 `0x28 → 0xAD` 恰好对应这两个路由。用开源解析器验证了中文文档的 20 条报文示例的 CRC8 和 CRC16，其中 9 对请求与应答使用这两个地址并将方向互换。没有 `00/68` 示例或应答。升级路由支持确认报文的对象，运行时命令的定义仍需额外证据。 [清单与帧逐项核对](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_three_interface_endpoints.json) · [DUML v1 地址位定义](https://github.com/o-gs/dji-firmware-tools/blob/master/comm_dissector/wireshark/dji-dumlv1-proto.lua#L2976-L2982) · [开源 T100 原始协议](https://github.com/sdcnm/T100-LiDAR/blob/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff/docs/protocol.zh-CN.md)

### 2026-12-01 实机零偏读回

用已验证的 `32/42` 读取配置组，再用 `32/12` 单独读回 12 字节，两种方式逐字节一致。`0x00070004` 原值为 `[0.051707007, 0.002959291, -0.039862860] rad/s`，`0x00070005` 原值为 `[-0.000868849, 0.005150388, -0.000397293] g`。把对应偏置加回每个观测值，再除以相应量化步长，14,492 个包的六轴结果全部落在整数的 `0.001` 计数以内。陀螺三轴最大残差小于 `0.000007` 计数，加速度三轴最大残差小于 `0.00021` 计数。该结果给出零偏字段、轴顺序、单位和减法方向。这一阶段只保存原始 12 字节和请求应答。 [双命令读取与量化核验](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_accel_bias_dual_read_and_packet_proof_20261201.json) · [IMU 原始 PCAP](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_imu_observation_20261130T161737Z.pcap)

之后按 `新设备零偏 = 旧设备零偏 + 静止输出均值` 换算，并用 `32/13` 写入 `0x00070004`。雷达返回 `0x00`，`32/12` 读回与新值逐字节一致，写后 IMU 量化关系立即切到新补偿。短窗三轴均值的合成值由 `2.131°/s` 降到 `0.081°/s`。一次 `00/0B` 软重启后，点云和 IMU 在约 `13.1 s` 恢复，新值的 12 字节仍一致。此处只验证软重启，断电保存和写回原值仍待实测。 [换算记录](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_stationary_conversion_20261201.json) · [写入与实时生效](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_calibration_write_20261130T235142993487Z.json) · [软重启记录](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_gyro_soft_reboot_20261201T000957505806Z.json)

同次 75 秒采样收到 14,492 个有效 IMU 包，序号连续，按设备时间计算为 `193.26 Hz`。其中 1,672 对相邻包的六个浮点测量值逐字节相同。这个结果描述网络输出节拍，尚不能测得芯片内部采样率。点云与 IMU 都报告 `time_type=0`。七份状态推送的上次同步时标、时间偏移、同步类型均为 0，固件版本为 `26.01.01.46`。 [采样统计](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_imu_observation_20261130T161737Z.json) · [原始时间状态](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_read_only_bank_0002_and_timing_state_20261201.json)

对同份抓包按相邻包时间差拟合测量值的刷新周期，得到约 `4.98 ms`。以一秒为块重采样得到 `4.93–5.05 ms`。1,006 对间隔超过 `2.5 ms` 的相邻包仍有完全相同的六轴值，间隔超过 `5.5 ms` 的相邻包未出现该现象。该模型估计发包程序所见数据的刷新节拍，芯片本身可能用不同频率采样。在较短的状态 1、2 抓包里，缺少足够的长间隔包估计背景重复率。 [离线刷新周期拟合](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_imu_effective_refresh_offline_model_20261201.json)

把此次读回的两个零偏加到 11 月 26 日的开机模式包和 11 月 27 日的三份状态 1、2 抓包，也能恢复相同量化格点。合计五份抓包 20,383 包，全部六轴通过。格点方法分辨不出相差整数个计数的零偏，因此尚未验证原始字节的跨上电持久性。作为硬件对照，普通 MID-360 规格标注 ICM40609。TDK 的 ICM-40609-D 数据表列有 200 Hz 和 500 Hz，芯片内陀螺与加速度零偏寄存器分别按 `1/32 °/s` 与 `0.5 mg` 量化。Agras 读回的六个浮点值均不落在该寄存器格点上，和网络数据在数字换算后减去浮点零偏的观察一致。Agras 芯片丝印和该参数的写入入口仍待核对。 [跨日量化结果](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_imu_bias_chip_and_cross_day_wire_quantization_20261201.json) · [Livox 零售型号规格](https://www.livoxtech.com/mid-360/specs) · [TDK 数据表](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000330_icm-40609-d_v1.2.pdf#page=81)

xiaobai0818 的历史 `cfg-0x40-*.bin` 解析器可离线解析本机 159 条通过 CRC 的 `32/42` 应答，含两项零偏。完整载荷与去掉首字节的历史格式都通过同一脚本，截断和多余尾字节被拒绝。由于载荷结构兼容，仅凭历史文件内容或文件名无法确定导出命令。若后续取得原件，需要一并核对含命令号的帧头和请求。该对照只使用已有抓包。 [公开历史表解析器](https://github.com/34fdsf232sa/ZhuoSKADI-RM-BK/blob/9ccf2980acafbc1be1bec4f85021f17a3242b1fa/agras_mid360/mid360-agras-viewer/src/agras-tables.js) · [159 条原始应答核验](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_historical_40_parser_against_real_32_42_20261201.json)

按 IMaH 封装声明逐块检查了三个整机包的 175 个分块。每版的唯一明文块均为 `0000 / CNFG` 升级清单，`1305` 和 `0802` 的程序块均声明 `UFIE` 加密。再次获取镜像公开目录，目标条目还是已取得的三版。这一轮未连接雷达，也未写入或刷机。 [分块核查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_three_interface_clear_chunk_audit.json) · [目录复核](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/catalog_followup_three_interfaces.json)


### 大疆运服／农服移动应用的离线对照

两份公开移动应用的原生库保留了雷达 SDK 符号。实际跟踪指令后，`LidarDataSampleRate` 访问 `24/39`、`24/3A`，使用官方定义的点云点频枚举。应用中的 `32/34` 写扫描模式、回波模式与高灵敏度，通过负载雷达对象发出。与 Agras 单雷达的接收路径和零偏写入仍无对应证据。 [大疆运服分发](https://service-adhoc.dji.com/dji-delivery) · [DJI 点频定义](https://developer.dji.com/api-reference/android-api/Components/Lidar/DJILidar.html) · [机器码与地址](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_delivery_native_official_control_findings_20261201.zh-CN.md)

`03/D8` 由飞控 GPS 时间读取入口构造，`00/6A` 由飞控墙钟差值计算入口构造，`ImuUid` 走 `00/51` 的标识读取。AG901 飞控类继承的雷达标定回调注册在 App 服务状态推送上，只读取一个状态字节。两份应用的已核对路径没有证明 Agras `00/68` 的通道、PPS 边沿或锁定条件，也没有新增 IMU 500 Hz、零偏写入和恢复的接口。 [33 个选定例程的静态记录](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_delivery_native_time_and_setup_paths_20261201.json) · [Antigravity 独立核对](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/antigravity_sync/apk_libdjisdk_lidar_audit_20261201.json)


## 独立恢复镜像与维修包追查

用已保存的 T40 `2403` 做阳性对照。沿 FIT、gzip 内核、内嵌 initramfs 与 `home/root/app.zip` 重新展开，实读得到 1,491,188 字节的 ARM `app.elf`，SHA-256 与上轮保存的运行程序一致。随后对三份 AG901 TAR 的实际成员边界、成员间填充、IMaH 封装末端和 TAR 尾部做了复查。三份共 175 个归档成员，TAR 尾部均为 1,024 个零字节。成员之间没有未计入内容，各成员也无 IMaH 封装外数据。三个明文 XML 不含 `app.zip`、`recover_image` 等引用或长编码数据块。 [恢复路径及三包范围审计](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_recovery_container_audit_20261127.json)

`1305 / LIDA / ag90` 在三包里字节相同。其 5,629,504 字节声明载荷中，逻辑块长 5,629,497 字节，余下 7 字节仍在已核对摘要覆盖的封装载荷内。当前没有在加密层之外找到可直接展开的雷达恢复镜像。清单保留 `md5_unsign=a95a9c9f61cb6a591a5d92470a5df3c3`，可核验同一版的完整明文模块。若后续拿到的是独立执行文件，仍需靠维修镜像来源、硬件和模块版号建立对应。 [1305 清单](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/ag901_01.40.1208_manifest.xml) · [封装边界与摘要](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_recovery_container_audit_20261127.json)

按 `mid360-agras`、`1305 / ag90 / 26.01.01.46`、备件号 `BC.AG.SS001166`、两款飞行器型号及封装和明文摘要交叉找包。本地公开目录按这些标识命中原有三份整机更新包。Internet Archive 的精确型号和软件条目查询无匹配项。查到的维修指南与备件页面分别提供维护流程与实体备件。FCC 的 `Operational Description` 和 `SDR Software` 项仅列元数据。FlyCart 100 的官方文件同样标称 `mid360-agras`，尚未找到能核对模块版本的原始恢复或维修包。现有本地项目和常用 DJI 缓存位置也没有新的候选。 [T100 官方快速入门](https://dl.djicdn.com/downloads/t70_t100/20250612_multi/T100_Quick_Start_Guide_v1.0_4lans.pdf) · [FlyCart 100 官方型号](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20251127/DJI_FlyCart_100_Safety_Guidelines_v1.0.pdf) · [FCC 附件索引](https://fccid.io/SS3-T100A2411) · [备件页](https://agdronec.com/repuestos/BC.AG.SS001166/) · [公开维修指南](https://www.reveretacticaltechnologies.com/blogs/repair-wiki/dji-agras-t100-t70p-repair-guide)

目前没有取得可定位 T100 运行时命令表的 1305 程序。IMU 500 Hz 配置、陀螺零偏读写及恢复、`00/68` 的 PPS/GPS 语义仍未确认。本轮没有向设备发送命令或脉冲。

### FlyCart 100 单雷达维修来源

两机的原厂手册都列出 905 nm 的 `mid360-agras`。HNVUXS 在按 FlyCart 100 查询的备件目录中，将激光雷达**总成** `BC.AG.SS001166.01` 明确列为两机共用。另两家备件商把同系列编号列为 T100 海外版。HNVUXS 另外有一项 `BC.AG.SS001096.01`，该商品只列 T100。共享总成页的照片是占位图，无法从中读出 PCB 版本或模块序号。选取维修件时需记录完整料号和供件来源。 [FlyCart 100 型号](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20251127/DJI_FlyCart_100_Safety_Guidelines_v1.0_i.pdf) · [共享激光雷达总成](https://hnvuxs.com/product/bc-ag-ss001166-01/) · [海外版料号](https://agdronec.com/repuestos/BC.AG.SS001166/) · [另一条 T100 总成记录](https://hnvuxs.com/product/bc-ag-ss001096-01/)

官方保养手册列出遥控器的「日志上传 → 自定义上传 → 雷达/视觉日志」，官方支持页说明可在无网络时暂存本地。公开增值服务说明和备件页未提供单雷达恢复包或原机闪存备份，也未取得该日志的原始样本。带模块清单的原始维修文件若出现，先核对是否标为 `1305 / LIDA / ag90 / 26.01.01.46`。同版封装可用已有 SHA-256 比对，同版完整明文模块可用清单记录的 `md5_unsign` 比对。若是整片闪存备份，先识别分区并确定雷达模块文件，再比对该文件。共用备件号本身只支持硬件备件层的匹配。本轮三个设备接口仍无新证据。 [官方保养手册第 10 页](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20251226/DJI_FlyCart_100_Maintenance_Manual_v1.0_en.pdf#page=10) · [官方日志导出说明](https://www.dji.com/support/product/flycart-100) · [售后来源与比对摘要](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/flycart100_lidar_repair_sources_20261127.json)

#### 公开支持工单的原始附件核查

从 FlyCart 100 的公开 SDK 支持工单下载 `errorGoHomeAltitude.zip` 和 `FailAuthoritySwitch.zip`，在内存中解开外层及内嵌的 ZIP。两份 `.log` 都记录了 `FlyCart 100` 和 `Extension-Lite Port` 初始化，共解析出 27,976 条 `V1-Send` / `V1-Recv` 摘要。摘要的发送方与接收方中共有 21,235 条 `0x0801 → 0x0A07`，没有 `0x0D05`。唯一字面命中 `<0xd05>` 是相邻递增的日志编号，同行路由为 `0x0A07 → 0x0200`。按行扫描连续和分隔的十六进制字节串，没有取得可验 CRC 的 DUML v1 原始帧。两份附件归属于载荷端 PSDK 调试日志。 [工单原始附件](https://github.com/dji-sdk/Payload-SDK/issues/535#issuecomment-4980461267) · [T100 路由基准](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/ag901_01.40.1208_manifest.xml) · [附件 SHA-256 与逐包核查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/flycart100_actual_support_attachments_20261127.json)

按总成号和机型查询公开工单、维修资料及存档索引，仍未取得单模块恢复包、原机闪存备份或遥控器导出的雷达/视觉日志。官方个案入口需登录查看已登记的案例。现有附件没有建立到 `1305` 的固件对应关系，三项目标接口仍待原始材料。此轮未重开备件目录或整机包，也未与设备通信。 [大疆个案查询说明](https://repair.dji.com/help/content?customId=zh-cn03400006870&lang=zh-CN&re=CN&spaceId=34)

#### 遥控器「雷达/视觉日志」暂存

逐帧核对了 FC100 原厂实拍教程。约 `00:29` 的「自定义日志上传」列出「雷达/视觉日志」。`00:53` 的「基本问题」示例用 `[日志-300]` 等标签选择历史时段，提供「暂存本地」。约 `00:58` 的弹窗同时显示压缩后的大小和「暂存本地 (R3)」。`01:03–01:05` 的「本地未上传」队列示例只展示「充电设备问题」和 `APP_DATABASE_55` 两个其他类别的任务，以及删除和开始上传按钮。截图未给出雷达/视觉日志的文件名、扩展名或磁盘路径。视频能够确认暂存和压缩步骤，容器格式仍待原包。 [大疆原厂教程](https://cdn.djivideos.com/watch/edb5ae8b-4a1a-42ed-a8fa-6f104c775148) · [时间点截图](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/fc100_log_export_tutorial_detail.jpg)

大疆另有 `文件 → 内部存储空间 → DJI-HMS-XXX.dat` 的导出说明，适用于 DJI Pilot 2 的「飞行器日志」。FlyCart 30 保养手册展示的 `FC30_飞行器20231225091230.dat` 也是该机型的整机飞行器日志例子。按这些命名线索与 FC100 的准确菜单标签查询公开分享，未取得 FC100 雷达/视觉日志原包，目前无法核对 `1305` 或确认三个设备接口。 [Pilot 2 导出说明](https://support.dji.com/help/content?customId=01700043571&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [FlyCart 30 保养手册](https://dl.djicdn.com/downloads/DJI_FlyCart_30/DJI_FlyCart_30_%E4%BF%9D%E5%85%BB%E6%89%8B%E5%86%8CI.pdf) · [遥控器导出查证记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/flycart100_rc_radar_vision_export_20261127.json)

#### DJI Delivery 安装包与 TKPL2 运载版固件

大疆的 FC100 发布说明给出的遥控器固件和 DJI Delivery 版本分别配对为 `02.35.30.35 / 9.7.532`、`02.35.20.09 / 9.7.215`、`02.35.01.14 / 9.6.104`、`02.35.01.09 / 9.6.26`。说明写明 DJI Delivery 随遥控器固件更新。检查原厂下载页、第三方公开固件目录、公开存档和本机研究目录，尚未取得这四组版本中的 APK 或 TKPL2 运载版固件。镜像站按 `FlyCart 100` 命中的 `EA600 16.01.0002` 是 D-RTK 3 基站/中继固件，命中原因是版本说明提到了新增 FC100 支持。 [FC100 中文发布说明](https://terra-1-g.djicdn.com/6189933d30024fc1b331bffe4fe41837/flycart-100/RN/20260629/DJI_FlyCart_100_Release_Notes_cn_20260629.pdf) · [FC100 下载页](https://www.dji.com/cn/flycart-100/downloads) · [D-RTK 3 版本说明](https://dl.djicdn.com/downloads/d-rtk-3/RN/20251211/D-RTK%203_Release_Notes_en.pdf)

当前缺少能离线定位日志打包和写盘实现的 DJI Delivery 程序。雷达/视觉日志的文件名、路径和包格式均未得到新证据，也尚未取得原包与 `1305` 比对。 [安装包和固件来源核查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/flycart100_dji_delivery_binary_sources_20261127.json)

## 原作者使用的上位机

AkiyamaYukina 首次发布的控制脚本写明配置协议来自对一款可用上位机的逆向，并记录参考上位机的 `apply_roi`。脚本没有给出该上位机的名称、版本或下载地址。随后发布的早期来源记录注明有 2026-11-05 到 2026-11-22 的实机测量。该记录还注明 A8 报文输入未验证能用。用这份驱动的编码器重新生成了 sdcnm 公布的 5 条早期请求，所得字节逐一匹配。这只能交叉验证这几条请求的编码。 [首次发布的配置脚本](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/89b204934b6ba9b70f5298887be183a6a12acdbd/tools/mid360_fov.py#L19) · [早期实测来源记录](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/dc7615a1c61a7fcec6b6ce6fe7d3fb4c11a67dac/docs/SOURCE.md#L15) · [请求复核](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/upstream_historical_provenance.json)

sdcnm 的初次提交已经公开配置请求和应答示例，未注明它们来自哪款上位机、整机抓包还是其他资料。`00/68` 自首次提交就是授时参考格式，尚无实机应答样本。 [sdcnm 首次提交](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md)

以首版脚本中的 `apply_roi`、`nml_xfer`、`host_pcl_port` 等 12 个标识作为线索，检查了现有 4 份 Agras 和 1 份 Delivery Assistant 安装包内的 ASCII 和 UTF-16 字面值。这五份样本无命中，尚无法将作者的上位机对应到公开版 Assistant。按部件料号及 `1305 / ag90 / v26.01.01.46` 检索公开售后和备件资料后，仍未获得同版工厂镜像或维修包。 [上位机特征核查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/reference_host_fingerprint_assistant.json) · [公开备件目录](https://www.eegroup.com.au/dji-agriculturedrones-parts-t100) · [大疆公开售后入口](https://dealersystem.dji.com/en/)

可从同款上位机或原配航电的外部行为继续。拿到上位机安装文件后可先离线检查命令编码和参数表。拿到原配设备的控制记录后可按同一操作前、后、恢复三个阶段对照雷达收发帧，并按反向地址和序号配对应答。仅能看见原配软件实际走到的命令路径。PPS/GPS 的实物验证还需要有原配授时连接时的信号方向、边沿和报文内容，以及雷达点云和 IMU 的时基变化。

## DJI Assistant 2 和售后资料补查

从 [DJI T100 官方下载页](https://ag.dji.com/t100/downloads)取得 Windows ZIP 版 DJI Assistant 2（Agras Series）V2.2.0.3208、Assistant 发行说明、T100 整机固件发行说明和 T100 用户手册。离线解包并检查 `DJIApp/app.asar` 的 1,915 个文件条目（对所选代码、配置等文件逐项检索）和 `DJIApp` / `DJIEngine` 中 150 个原生模块或配置文件。ZIP SHA-256 为 `ddf1223b464aa95a771e26079f8df00de21c2156e52561285b69f987f1531195`。三份抽查的 ZIP 内程序没有 Windows Authenticode 签名。本次以官方 CDN URL 标记来源，哈希用于复核这份样本。未启动 Assistant，也未将它连到设备。

| 核查对象 | 观察 | 对 T100 单雷达的结论 |
| --- | --- | --- |
| Assistant 的 `gyrobias` 命中 | `aircraft.js`、`locale.js`、`m210*.js` 等七个打包脚本里的同一 `gyroBiasWrong` 多语言告警 | 未拿到雷达零偏写入的命令、三轴数据格式、单位、存储行为或回退办法 |
| Assistant 的 IMU 500 Hz 线索 | 以 `imu_sensor_cfg`、`imu_rate`、`imu_frequency`、`500hz`、`500 hz` 及 Livox、MID-360 等标识交叉搜索，所选内容无这组字面命中 | 未拿到单雷达 500 Hz 的写入、读回或回到 200 Hz 的路径 |
| DJI 用户手册、Assistant 发行说明、维修帮助 | 用户手册 §3.7 只介绍 LiDAR 光窗维护，§7.1 的 Assistant 升级对象是整机或遥控器。Assistant 的 T100 条目列出升级、日志导出、模拟器。售后文章说明安装方向与位置 | 公开维修资料没给出单雷达 IMU 校准命令或该模块的可下载固件 |
| 官方固件页面 | 公开页列出 2026-09-29 整机版本 v01.52.0102 的发行说明。手册描述通过联网的 Assistant 登录后选择整机固件 | 后续从公开镜像取得较早的 `AG901 v01.40.1208`，拆出 `Lidar 1305 v26.01.01.46` 的签名密文。见下文 |

静态字符串只能确定这些关键词、告警和公开文档的内容，无法判断固件是否存在无符号的编码命令。后续若取得与模块料号、版本可对应的原厂镜像或合法维修日志，优先核对独立雷达的接收端和帧，再核对参数长度、三轴顺序与单位、读回值、掉电持久性以及恢复旧值的入口。`0x0001002B` 已有别的用途，继续保留为 ROI 参数。

扩大到 155 个安装包侧文件并同时搜索 ASCII、UTF-16LE。宽松匹配给出模拟器频率、通用机载 IMU 校准文案和媒体比特率等结果，没有单雷达的命令路由或寄存器映射。

[Assistant 发行说明](https://dl.djicdn.com/downloads/dji_assistant/20260702_AG/DJI%20Assistant%202%20%28Agras%20Series%29%20Release%20Notes%282.2.0.3208%29.pdf) · [T100 用户手册](https://terra-1-g.djicdn.com/6189933d30024fc1b331bffe4fe41837/t100_t70/UM/20260702/T100_User_Manual_v1.0_en.pdf) · [T100 固件发行说明](https://terra-1-g.djicdn.com/6189933d30024fc1b331bffe4fe41837/t100_t70/RN/20260929/T100_Release_Notes_en.pdf) · [DJI 售后雷达安装方向](https://repair.dji.com/help/content?customId=01700008604&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17)

[精确命中清单](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_offline_exact.json) · [宽松匹配结果](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_offline_matches.json) · [零偏告警上下文](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_aircraft_context.json)

## 从 AG901 整机包定位单雷达映像

2026-11-27 从公开镜像取得 `AG901 v01.40.1208` 的 381,614,080 字节 TAR，整包 SHA-256 为 `52a5b3f7f7a920f72d4a7b29564f4f63c9f5ea8f7fb7f0896d9cb57d80ac5f6c`，与目录记录一致。大疆提交的 FCC 文件信息将 AG901 和 T100 对应起来。整包内的明文升级清单指定 `Lidar / 1305 / ag90 / 26.01.01.46`，签名成员名为 `ag901_1305_v26.01.01.46_20250619_ag90.pro.fw.sig`。内嵌类型为 `LIDA`。该成员与单独下载的文件逐字节一致，成员 MD5 与包内清单一致，密文 SHA-256 与模块内嵌摘要一致。镜像来源及这些完整性检查未替代对大疆根公钥的验证。

成员为 IMaH v2 格式，声明 `PRAK` 签名和 `UFIE` 加密。当前六组公开候选均未通过 1305 明文校验。固定版本工具内可用的 RSA-3072 公钥未通过这两个成员的 RSA-PSS 签名核验。清单提供 `md5_unsign`，可用于后续确认读到的明文。三份目录 `01.31.0906`、`01.31.1101`、`01.40.1208` 均索引到相同的 1305 载荷摘要。整机清单或模块头的反回滚字段适用哪个升级层仍需区分。读回旧采样率、陀螺零偏、持久性与恢复还需要可验证的模块程序或厂商接口说明。

用 cryptography 和 PyCryptodome 独立实现了上述读取流程的交叉核验，并使用合成数据通过正常与错误条件检查。对真实 1305，两个实现一致，六组公开候选的结果均未通过封装头的明文校验和或清单的明文 MD5。 [两种密码库的离线复核](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_cipher_backend_crosscheck.json)

1305 清单条目的 `resp_get_ver=true` 和 `post_check_ver=true` 表明升级流程预期收取并核对模块版本。相同条目还标记 `loader_needed=true` 和 `post_reset=true`。这些是整机 OTA 的流程要求，未提供单雷达网络上的版本查询，也未列出读取或恢复校准值的方法。

[AG901 固件目录](https://aerotab.ru/hackdji/firmware/dji-ag901-01-40-1208) · [大疆提交的 AG901 T100 认证附件](https://fccid.io/SS3-RD602412/User-Manual/AG901-T100-Quick-Start-Guide-for-certification-EN-8328668) · [TAR 原始清单](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/archive_manifest.json) · [整机明文升级清单](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/ag901_01.40.1208_manifest.xml) · [签名与读取验证](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/ag901_auth_and_lidar_read_results.json)

随后下载并解析了较早两版的配置成员。三份清单的 1305 硬件串、版本、签名文件 MD5 和 `md5_unsign` 完全一致。三份清单的整机 `antirollback` 都是 0。DJI 发布说明明确指出 `01.31.0906` 升级后不能降到较早版本。清单字段无法单独确定有效的回退路径，也未给出运行时校准值的恢复方式。 [较早版本实际清单对比](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_independent_release_manifest_comparison.json) · [官方发布说明](https://dl.djicdn.com/downloads/t70_t100/RN/20251113/T100_Release_Notes_en.pdf)

三个公开整机 TAR 包均已取得并校验。`01.31.0906`、`01.31.1101` 和 `01.40.1208` 分别有 56、56 和 63 个成员，清单指定的 55、55 和 62 个固件成员全部匹配长度及 MD5，所有成员也通过内嵌载荷 SHA-256。三份包抽出的 `1305` 签名成员逐字节相同，机载中枢 `0802` 和配套 `1502` 在三个整机版本间有不同映像。各版的这两个配套成员也没有用公开候选通过明文校验。 [三版完整对比](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_complete_release_set_comparison.json) · [01.31.0906 配套成员](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.31.0906/ag901_companion_module_read_results.json) · [01.31.1101 配套成员](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.31.1101/ag901_companion_module_read_results.json)

大疆的中文发行说明直接列出 T100 `01.40.12.08`，其售后版本表给出同版配套电池固件 `47.04.01.80` 和 `47.04.05.80`。三个镜像版本的清单分别与大疆售后表中的两种配套电池版本吻合。这些交叉证据支持产品和版本的归属。TAR 的下载来源仍是公开镜像，大疆根公钥签名尚未核验。 [大疆中文发行说明](https://dl.djicdn.com/downloads/t70_t100/RN/20260206/T100_Release_Notes_cni.pdf) · [大疆售后版本对照](https://repair.dji.com/help/content?customId=01700008554&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [三组清单对照结果](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_official_battery_release_crosscheck.json)

新增的 AG901 离线取包检查工具读取本地 TAR，核对整包 SHA-256（若提供期望值）、IMaH 载荷摘要和清单中的 1305 文件 MD5，并对照封装头、清单和文件名的模块版本。工具可导出原样签名成员与 XML，保留 1305 加密层。三份原始 TAR 和八项离线测试均通过，覆盖错误整包摘要、修改成员、版本不符、链接和重复条目。 [离线取包检查工具](D:/ROBOCON/tools/inspect_ag901_update.py) · [验证结果](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_inspector_check_results.json)

```powershell
python -I -B D:/ROBOCON/tools/inspect_ag901_update.py G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_01.40.1208.tar --expected-sha256 52a5b3f7f7a920f72d4a7b29564f4f63c9f5ea8f7fb7f0896d9cb57d80ac5f6c
```

若来源允许按成员下载，`--members MANIFEST LIDAR` 可直接核验原始签名清单 `.cfg.sig` 和雷达成员 `.fw.sig`。使用来源给出的完整文件名。三份已知发布的两文件核验结果都与原整包一致，修改雷达载荷一个字节会触发摘要错误。该方式可记录成员 SHA-256 和清单中的 `md5_unsign`，整包摘要另需整包。 [独立成员验证结果](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_separate_signed_member_verifier_results_20261201.json)

## Mac 版调参软件的校准线索

离线拆开官方 macOS `2.2.0.3208` 安装包，飞机服务的原生符号 `fillEnumerator_ag901` 直接引用 `lidar` 组件名。两个原生二进制均可追到 `GetCalibrationFileDownloadUrl` 的直接调用方 `DownloadCameraCalibrationFileBySn`，其命名和入口指向相机校准文件。这里没有找到 1305 的陀螺零偏、频率或恢复接口。调参软件保留通用整机文件请求路径。大疆 T100 手册明确将选择并下载固件放在登录并连接飞行器的流程内，公开下载中心未提供相应的整机二进制链接。 [Mac 安装包来源](https://ag.dji.com/t100/downloads) · [Mac 原生调用依据](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/assistant_mac_package/mac_native_calibration_symbol_evidence.json) · [大疆 T100 手册](https://terra-1-g.djicdn.com/6189933d30024fc1b331bffe4fe41837/t100_t70/UM/20260702/T100_User_Manual_v1.0_en.pdf)

从历史官网快照取得首版支持 T100 的 Agras Mac `2.2.0` 和后续 Windows `2.2.0.2971` 的原始 DJI CDN 链接，并离线对照 Delivery Mac `2.0.2.14.3208`。各包均有 `lidar` 组件名的命中。安装包文件名清单没有 `1305` 固件，选定核心二进制也未定位对应的 IMU 或 PPS 参数。DJI 提交的射频测试附件把 T100 和 FlyCart 100 列为同一电路设计、PCB 布局及内接线的受测系列。零件目录将同料号 `YC.XC.XX001498.06` 的激光雷达线束列为两机共用。这两条线索仍待核对单雷达固件版本和连接器授时引脚。 [原厂射频测试附件](https://device.report/m/d72a167b829881b8dc305e550425dbe9eb4b77748e2ec9d7288eeb9fa0784af8) · [共享线束目录](https://hnvuxs.com/interactive-parts-diagram/) · [历史官网链接记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/assistant_mac_package/wayback_official_installer_links.json) · [调参软件静态比对](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/assistant_platform_variant_comparison.json)

T100 快速指南与 FlyCart 100 安全指南分别明确列出同一个 LiDAR 型号 `mid360-agras`。这个型号用于继续找第二条整机固件来源。两份文件的雷达规格表提供光学参数，未给出 IMU 采样设置、陀螺零偏或授时针脚。当前查到的公开 DDD 目录仅列出 `Flycart (ta101)`，其版本对应 FlyCart 30。 [T100 快速指南](https://dl.djicdn.com/downloads/t70_t100/20250612_multi/T100_Quick_Start_Guide_v1.0_4lans.pdf) · [FlyCart 100 安全指南](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20251127/DJI_FlyCart_100_Safety_Guidelines_v1.0_i.pdf) · [公开目录查询记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ddd_public_catalog/public_dji_model_lookup.json)

T100S/T70S 原厂快速指南把激光雷达型号列为 `Mid-360 V3(AG)` 和 940 nm。T100 与 FlyCart 100 的资料列出的 `mid360-agras` 为 905 nm。排查 1305 时按原厂型号找对应映像，尚无证据将 T100S/T70S 的配置套到 T100。 [T100S/T70S 快速指南](https://dl.djicdn.com/downloads/t100s_t70s_t55/20251118/T100S_T70S_%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E6%8C%87%E5%8D%97_v1.0_%E4%B8%AD.pdf)

## 早期航测自标定线索

大疆 T100 发布说明记录了 `01.20.0000` 新增激光雷达航测自标定。2025 年 5 月 22 日与 6 月 19 日的记录都标同一飞行器版本，遥控器由 `01.31.0512` 变为 `01.31.0517`，农业 App 由 `9.3.114` 变为 `9.3.117`。6 月记录提到航测建图修复。三个较晚整机包中的 1305 成员文件名含 `20250619`，其封装头日期字段却为 `20250627`。这份成员无法代替 5 月或 6 月实际发布的映像，仍需两次发布的旧包或模块清单才能追踪改动。 [2025 年 7 月汇总发布说明](https://dl.djicdn.com/downloads/t70_t100/RN/20250717/T100_Release_Notes_cn_20250717.pdf) · [2025 年 6 月单期发布说明](https://dl.djicdn.com/downloads/t70_t100/RN/T100_Release_Notes_cn_20250619.pdf) · [1305 封装头记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/from_verified_ag901_01.40.1208/archive_manifest.json:508)

补得 2025 年 5 月 22 日的原厂 PDF，共 4 页、497,118 字节，SHA-256 为 `b8a0041f7a44b08c8147ae4e7a0554120d0fc9d0274c8b77c94c357bad5bf43b`。第 2 页确认激光雷达航测新增自标定。附件表和页面链接均未给出升级包。另有一处历史记录差异。3 月 28 日当日 PDF 写遥控器 `01.31.0329`，5 月版 PDF 回顾同一批时写 `01.31.0330`，两处写的飞行器版本都是 `01.15.0001`。这两个遥控器版本均可用于识别旧记录，仍需核对原始升级记录确认单雷达成员。 [5 月当期原厂记录](https://dl.djicdn.com/downloads/t70_t100/RN/T100_Release_Notes_cn_20250522.pdf#page=2) · [3 月当期原厂记录](https://dl.djicdn.com/downloads/t70_t100/RN/T100_Release_Notes_cn_20250328.pdf) · [5 月原件副本](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/T100_Release_Notes_cn_20250522.pdf)

T100 用户手册把姿态传感器 IMU 的校准写在航电模块告警表里。航测自标定的发行说明也未描述单雷达三轴零偏写入、原值读回、参数单位或恢复方法。大疆农业 App 随遥控器固件更新。公开产品下载页未提供单独安装包，已查镜像也没有匹配上述两版遥控器固件的条目。 [T100 中文用户手册](https://dl.djicdn.com/downloads/t70_t100/20250926/T100_%E7%94%A8%E6%88%B7%E6%89%8B%E5%86%8C_v1.2_%E4%B8%AD.pdf) · [大疆 App 下载方式](https://support.dji.com/help/content?customId=zh-cn03400006558&lang=zh-cn&re=CN&spaceId=34)

将三个整机包的成员进行同样的日期核对，175 个成员中共有 150 个文件名日期与封装头日期字段不同。后续追溯发布批次时以实际整包、清单及模块摘要为依据。 [成员日期对照](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_manifest_name_and_header_date_comparison.json)

### Agras 历史单雷达成员与零售 IMU 差分对照

2026-11-30 只读比较三个已存档的 `1305 / Lidar / ag90` 成员。`01.31.0906`、`01.31.1101`、`01.40.1208` 各自带的雷达成员都是 `26.01.01.46`。三个签名成员全文件 SHA-256 一致。每对相邻发布包的 5,629,504 B 加密正文相差 0 字节。原厂发行说明能确认更早的 `01.15.0001`（2025-03-28）、`01.17.0000`（2025-04-22）和 2025-05-22 发布的 `01.20.0000`，但还没取得这三批的 `1305/ag90` 成员，无法确认当时的雷达版本和内容。 [3 月原厂记录](https://dl.djicdn.com/downloads/t70_t100/RN/T100_Release_Notes_cn_20250328.pdf) · [4 月原厂记录](https://dl.djicdn.com/downloads/t70_t100/RN/T100_Release_Notes_cn_20250422.pdf) · [5 月发布所在汇总](https://dl.djicdn.com/downloads/t70_t100/RN/20250717/T100_Release_Notes_cn_20250717.pdf)

零售 MID‑360S 的原厂记录把 IMU **量程**配置列为 `35.01.0112` 的功能。用三份与原厂 MD5 一致的镜像，以 256 B 为单位比较加密正文。`0111→0112` 有 3,181 页不同，其中 369 页在 `0113` 中仍与 `0112` 字节完全相同，位置是正文偏移 `0xD00–0xE00`、`0x2CED00–0x2D6E00`、`0x386900–0x395800`（末端不含）。这些区间是该次升级后保留的密文变化，具体功能归属仍需可读程序确认。现有证据未把这些区间对应到 IMU 采样率、零偏或 Agras 的函数。 [Livox 原厂记录](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/RN/Livox_Mid-360S_Release_Notes_CHS_V35.1.0113.pdf#page=2) · [两组离线比对结果](G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_historical_member_and_retail_imu_delta_20261130.json)

2026-11-30 补查公开存档。Dank Drone Downloader 网页的内置机型表和 DJI Firmware Releases 的 `devices/categories.js`、`devices/index.js` 都列有其他 Agras 机型，均无 `AG901/T100`。Internet Archive 的软件和数据目录组合检索没有命中相应原件。Wayback URL 查询对 AeroTab 的 AG901 型号页与三个按目录命名推定的历史版本页均返回空快照。AeroTab 实时目录的直连复核超时，Common Crawl 的两条原厂 CDN 前缀查询也未取得有效结果，两处的结果不用于判断是否存在馆藏。现有本地、已校验的镜像仍只证实 `26.01.01.46`。 [Dank Drone Downloader 机型表](https://github.com/cs2000/DankDroneDownloader#ddd-is-currently-supplying-files-for) · [DJI Firmware Releases 公共机型表](https://dji-firmwares.pages.dev/devices/categories.js)

继续核对公开分发来源。AeroTab 将 DJI Updates API 的发布元数据与可下载镜像分开列示，`V…_dji_official.tar` 是镜像展示的文件名，不能由此推导原厂直链。独立静态分析在同一 DJI 升级库上记录了 `firmware-dl.djicorp.com`，因此补查此前未覆盖的域名。Arquivo.pt 在该域名下针对 AG901、1305 和目标版本的索引查询无记录；Wayback 的目录查询超时，精确入口页面无快照。Internet Archive 扩大到通用 DJI 固件与农业软件馆藏后也未找到包含目标成员的候选。两处区域经销商的 T100 下载页只列发布说明、手册和工具，本轮没有取得更早的单雷达清单或镜像。 [镜像站对发行来源的说明](https://aerotab.ru/hackdji/firmware/dji-ea610relay-19-01-0058) · [独立升级库静态记录](https://github.com/chaffed/avinox-ride-privacy-review#4-firmware-distribution) · [西语下载页](https://djiagriculture.com/dji-agras-t100-descargas/) · [巴西下载页](https://guimaraesagro.com.br/downloads-100/)

后来通过 AeroTab 的公开机型列表打开了 AG901 型号页，补足本机直接访问超时的检查。页面列出 3 个公开版本、0 个 Premium 版本，仍只有 `01.31.0906`、`01.31.1101`、`01.40.1208` 三个已核验批次。 [AeroTab AG901 型号页](https://aerotab.ru/hackdji/model/ag901)

对 Wayback 的原始响应按 `Content-Encoding: gzip` 解压后读取页面下载清单。T100 2025 年 8 月 10 日下载页的 `firmwares` 列表为空，7 月 21 日产品首页也没有升级包链接。相同方法从 6 月 19 日的 M400 下载页读出 3 条固件链接，确认检查方法能识别历史包条目。补查大疆中、英、日入口，目标日期附近只取得这两张 T100 英文页面的快照。 [T100 8 月快照](https://web.archive.org/web/20250810020936/https://ag.dji.com/t100/downloads) · [M400 6 月快照](https://web.archive.org/web/20250619090350/https://enterprise.dji.com/matrice-400/downloads) · [实际下载清单及压缩响应记录](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_wayback_decoded_t100_assets_20261130.json)

另用 Common Crawl 原始索引按地址范围查 2025 年 3 月末至 9 月的 7 批存档。找到 5 月 23 日及 6 月 23 日的 T100 产品页索引条目，显示为 HTTP 301 或 302。读到的 5 月中文下载入口转向英文路径，产品页和详情页随后转向 404。5 月英文下载入口本身的索引状态为 302，档案服务返回 503，未能读取该条的跳转目标。8 月 14 日下载页成功恢复正文，结构化固件列表为空。部分索引范围读取也返回 503，已在核查记录中保留。 [原始索引记录](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_historical_commoncrawl_raw_index_20261130.json) · [历史 HTTP 响应](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_early_product_commoncrawl_replay_20261130.json)

按大疆手册指向的民航局 AMOS 公开证件入口取得 `TC0100A-ZN` 型号数据单 `Rev. 00`，签发日期为 2025 年 4 月 27 日。数据单第 2、7 页给出当期《DJI-T100 产品设计说明》`DAT100-OA-MC1-DR-001 v1.4`，第 7 页另列《DJI-T100 持续适航文件清单》`DAT100-OA-MC1-DR-007 v1.0`。此次公开查询只附型号数据单。原件 8 页、146,502 字节，未嵌入附件，正文无 `1305/ag90` 或单雷达版号。两个文件编号可用来核对后续发现的资料来源。 [民航局证件入口](https://amos.caac.gov.cn/#/certificate) · [下载的原始数据单](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_TC0100A-ZN_CAAC_datasheet.pdf) · [查询和原件摘要](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_caac_TC0100A-ZN_public_datasheet_20261130.json)

2026-12-01 核对巴西 Anatel 原始认证 CSV。`02360-25-07248` 同时登记 `3WWDZ-U75A` 和 `E2MTR-100A`，技术合规证书同为 `TÜV 25.0060`，签发于 2025 年 5 月 16 日，早于 5 月 22 日发布批次。CSV 不含单雷达版本、归档案件号或附件 URL。旧详情入口转到登录。美国 FCC 的公开射频报告 `SZCR241000403004` 写明受测设备于 2024 年 10 月 30 日收到，2025 年 3 月 4–19 日开展测试。另直接取得四份公开报告原始 PDF，从正文和附件表均未找到雷达模块固件线索。 [Anatel 原始数据入口](https://informacoes.anatel.gov.br/paineis/certificacao-de-produtos/consulta-de-produtos) · [目标行和来源 SHA-256](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_anatel_official_2025_case_rows_20261130.json) · [FCC 测试报告](https://device.report/m/d72a167b829881b8dc305e550425dbe9eb4b77748e2ec9d7288eeb9fa0784af8) · [四份 PDF 摘要和检查记录](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_fcc_march_public_test_reports_module_lookup_20261130.json)

在 AeroTab 实时检索表单精确查询 `01.15.0001`、`01.17.0000`、`01.20.0000`、`01.30.0301`、`mid360-agras` 和 `E2MTR-100A`，均无记录。`ag90` 只返回三份已核验的 AG901 整包，`1305` 返回两条 T50/T25 的整机版本 `00.02.1305`。另检查 6,553 条本地目录记录的所有字段，`FlyCart 100` 的额外命中来自 D‑RTK 3 基站 `EA600 / 16.01.0002` 的兼容说明。本轮未取得新单雷达原件。 [AeroTab 实时目录](https://aerotab.ru/hackdji) · [实时检索记录](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_mirror_exact_version_public_search_20261201.json)

检查了公开航测原档作为早期雷达版本的旁证。大疆智图中英文样例各有 594 个 ZIP 目录条目，分类为二维、三维、多光谱和热红外，共同列出的唯一 `.bin` 名称以 `PPKRAW.bin` 结尾，采集名含 `20230215`，文件开头未见 IMaH 标记。读取了英文样例四个嵌套项目压缩包开头，见 `mission.json` 和 `AT` 项目目录，未检查其完整内部目录。此次只读取字节范围，没有保存两份约 10 GB 的原包。DataCite 和 Dryad 的目标型号检索无结果。西语经销商和 Midwest Drone Barn 的公开媒体接口分别返回 133 和 83 个 T100 媒体条目，未见固件、清单或日志归档附件。 [大疆智图样例页](https://terra.dji.com/user-manual/en/dev-tools/open-api/mapping-api.html) · [ZIP 目录及字节范围检查](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_early_history_terra_sample_zip_directories.json) · [西语经销商资料](https://djiagriculture.com/dji-agras-t100-descargas/) · [Midwest Drone Barn 资料](https://midwestdronebarn.com/product/dji-agras-t100-application-drone/)

检查另一条 `mid360-agras` 供件线索。DJI 的 2025-08-05 FlyCart 100 安全指南已将激光雷达标为 `mid360-agras / 905 nm`，早于 AeroTab 已存档最早的 T100 整包。FlyCart 100 的 2025-09-10 原厂发布说明追溯到 `01.15.00.09`（8 月 11 日）、`01.15.00.11`（9 月 1 日）和 `01.16.01.07`（9 月 10 日）。读取两份原厂 PDF 的嵌入附件表和链接，未见升级清单或固件下载。公开经销商的支持页和版本跟踪页未提供这些原包。已有本地镜像目录精确筛选 `ta201`、`ta301`、`ag902` 也无条目。另一代 T100S/T70S 文件写的是 `Mid-360 V3(AG) / 940 nm`。FlyCart 同型号仍是一条来源线索，需原始清单中的 `Lidar / 1305 / ag90` 与摘要确认，当前没有可比对成员。 [2025 年 8 月原厂型号](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20250805/DJI_FlyCart_100_Safety_Guidelines.pdf) · [2025 年 9 月原厂发布记录](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20250910/DJI_FlyCart_100_Release_Notes_cn_20250910.pdf) · [版本跟踪页](https://updatemystuff.com/dji/dji-flycart-100) · [T100S/T70S 原厂型号](https://dl.djicdn.com/downloads/t100s_t70s_t55/20251118/T100S_T70S_%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E6%8C%87%E5%8D%97_v1.0_%E4%B8%AD.pdf)

### Matrice 原厂离线包中的相邻旋转雷达版本

从 2025-07-09 的大疆官网下载页存档恢复了 Matrice 400 首发 `14.01.00.11` 的原厂 ZIP 链接。大疆发布记录将这版列在 2025-06-10。按 HTTP Range 读取首发和 `19.01.10.03` 的目录、升级清单与单雷达成员。两版均有同一个 `1305 / LIDA / ld03 / 21.02.01.44`，另一个 `1305 / LIDA` 成员的目标硬件是 `ld04`，从 `28.02.02.45` 变为 `28.02.02.46`。四个原始雷达成员均通过 ZIP CRC、清单 MD5 和封装载荷 SHA-256 核对。`ag90 / 26.01.01.46` 与这些 `ld04` 的逻辑长度和清单 `md5_unsign` 都不同。对密文按 256 B 对照，`ld04` 两个 Matrice 400 版本之间及与 Agras 之间均无相同页。此比较未取得程序明文。 [首发批次说明，第 7 页](https://dl.djicdn.com/downloads/Matrice_400/20250818RN/Matrice_400_Release_Notes_en.pdf#page=7) · [旧下载页存档](https://web.archive.org/web/20250709150946/https://enterprise.dji.com/matrice-400/downloads) · [核验原始摘要](/G:/CodexResearch/t100_live_bench/agras_1305_broad_search_20261130/agras_adjacent_rotating_lidar_1305_official_zip_manifest_20261130.json)

另从原厂包按成员读取 M4D、M4TD、M4E 和 M4T 的 `ld04 / 27.02.02.36`。前两款模块 ID 为 `1905`，后两款为 `2405`。四份均对应同一明文长度和清单 `md5_unsign`，实际签名文件和密文正文的 SHA-256 各不相同。对同一程序的跨机型分发，清单里的目标硬件、版本和明文摘要比外层文件名或密文是否相同更有辨识力。检出的这几份全部标为 `ld04`，尚未补上 Agras 的第二份 `ag90` 原件。两组检查只读取原厂 ZIP 的必要字节范围。 [Dock 3 与 M4D 系列固件](https://enterprise.dji.com/dock-3/downloads) · [Matrice 4 系列固件](https://enterprise.dji.com/matrice-4-series/downloads)

## 单雷达设置与回退的进一步核查

FlyCart 100 当前及存档的官方产品下载页另做了链接分类。含下载内容的样本只列文档和桌面调参器，未发现 TA201 整机包。两款飞机的保养资料都有单独的激光雷达行。T100 英文用户手册 §7.3 第 74 页列 700 小时/36 个月，FlyCart 100 中文保养手册第 11 页列 500 小时/36 个月。这些是各整机应用的维护周期，一并记录作台架使用参考。手册没有给出独立模块台架寿命、扫描状态的振动限值、授时针脚或陀螺仪标定写入办法。 [T100 用户手册第 74 页](https://dl.djicdn.com/downloads/t70_t100/20251106/T100_User_Manual_v1.0_en.pdf#page=74) · [FlyCart 100 中文保养手册第 11 页](https://dl.djicdn.com/downloads/DJI_FlyCart_100/20251127/DJI_FlyCart_100_Maintenance_Manual_v1.0_zh-cn.pdf#page=11) · [FlyCart 下载页离线库存](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/flycart100_crosscheck/flycart100_official_public_download_inventory.json)

| 证据 | 实际发现 | 对这颗 T100 的影响 |
| --- | --- | --- |
| Livox SDK2 源码固定到 `c0796f04c143143899c87a773d9f6b7136453c0b` | `SetLivoxLidarImuRange` 将采样率、加速度量程和陀螺量程一起作为长度 3 的 `0x002B` 键值发出。公开注释标注 Mid-360S/L，设备枚举分别为 35、41，普通 Mid-360 为 9 | T100 上游记录将独立设备的 `dev_type` 读为 10，该数值在公开 Livox 枚举中出现在另一个设备类别。两者使用不同协议封装。已有原始 T100 记录将 `0x0001002B` 解为 ROI1 的俯仰起点，不能借它设置 IMU |
| Assistant 2 主程序、设备库和七个原生服务插件 | `DJIUavService.dll` 可找到和电调、RTK、飞控并列的 `Lidar`、`lidar`、`V3 Lidar`、`IMU` 组件名。对三类 LiDAR 名称追踪到相同的原生调用路径，未见相应采样率、陀螺零偏或恢复参数的接口。通用升级界面有固件列表，但无单雷达对应的公开回退条目 | 组件名称可以继续作为检索线索，当前没有把名称对应到 T100 单雷达的版本或网络命令 |
| DJI 提交的 FCC 硬件照片 `SS3-T100A2411` | 两份公开照片中，第 16–21 页可见带 Type-C 接口的雷达本体及内部板卡。光学子板可读到 `PP002397.06`，照片清晰度和可见标记不足以确认 IMU 芯片型号 | 这是一块板的丝印，无法代替用户模块的料号或固件版本。针对零偏寄存器的推断还缺实物芯片和固件映射 |
| 扩展抓包复扫和已有诊断 | 59 个路径去重为 36 份 PCAP，共识别 629,988 个点云包、56,810 个 IMU 包，只含数据平面。保存的实机诊断可见 `imu_en=1`，没有采样率、零偏值或独立固件版本 | 复扫只能确认已有样本的内容。点云查看器的录包入口记录点云和 IMU 数据，用它无法核实写入、应答或持久化行为 |

回退取决于设备端可读出的原值和实际持久化行为。公开 Livox 的采样率选项 `0` 表示 200 Hz，但整个三字节同时包含两档量程，恢复需要原来的完整参数。T100 的 500 Hz 和陀螺零偏写入连同原值读取、掉电保存、恢复入口均还缺同一固件版本的证据。网页零偏校准属于主机端补偿。此轮没有向 T100 写入 IMU 配置，也没有把正常重启当成回退验证。现在缺的是 1305 的可验证明文及其与手头设备版本的对应关系，或厂家能提供的运行时接口说明。

[Livox SDK2 固定版本的 IMU 方法](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/sdk_core/command_handler/command_impl.cpp#L789) · [Livox 设备枚举](https://github.com/Livox-SDK/Livox-SDK2/blob/c0796f04c143143899c87a773d9f6b7136453c0b/include/livox_lidar_def.h#L60) · [原生模块检查](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_native_routing.json) · [名称附近的组件](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_lidar_neighbor_symbols.json) · [组件名称的原生调用](G:/CodexResearch/t100_live_bench/oem_20261127/assistant_native_lidar_reference_disassembly.json) · [FCC 硬件照片](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf) · [扩展抓包审计](G:/CodexResearch/t100_live_bench/oem_20261127/t100_expanded_pcap_audit_20261127_012155.json)

## 早期 IMU 与协议证据

以下保留本轮整机包研究开始前的协议与台架材料。该阶段使用既有录包、原作者仓库的 Git 历史和厂商公开资料。PPS/UART 本地试验向量为生成的数字波形，与另一份实机台架记录分别存放。当前三小时的整机包研究没有重扫这些 PCAP。

## 录包与原始证据

`G:/CodexResearch/t100_live_bench` 中 26 条 PCAP 路径对应 18 个文件，另 8 条路径是硬链接别名。对雷达 `192.168.1.10` 的 IPv4/UDP 做双向统计，共有 340,354 个点云包和 29,514 个 IMU 包。这些台架 PCAP 由应用在收包侧生成，IPv4/UDP 头由录包器重建。全部记录均从雷达到主机，缺少主机到设备的配置请求、控制应答和外部授时完整交互。先前标准 PTP 探针的交换计数另存 JSON。PCAP 里的点云与 IMU 只有 `time_type=0/1`，没有 GPS 锁定样本。

同时逐帧校验两份协议文档里的十六进制样例，通过 CRC8/CRC16 的样例包含已知的单项参数操作、采样/目标状态等；没有 `00/68` 请求或 ACK 样例。Git 历史中最早可追溯至 sdcnm 首次上传 `1756a04`，内容只描述参考载荷。后来 CLI 的 `frame time-sync` 只构建帧；模拟器对该命令给 `03` 并注明真实 ACK 布局未知。这些材料证实了参考格式的出处，不能确定设备对某个通道值、时间原点或输入边沿的实际处理。

- [离线审计结果](G:/CodexResearch/t100_live_bench/offline_controls_20261127_002811/pcap_command_evidence.json)
- [sdcnm 最早版本](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md) · [离线帧生成代码](../references/sdcnm-T100-LiDAR/src/t100_lidar/cli.py#L81) · [模拟器](../references/sdcnm-T100-LiDAR/src/t100_lidar/simulator.py#L152)

## IMU 500 Hz 与零偏写入

| 候选 | 证据与适用范围 | T100 目前的验证结论 |
|---|---|---|
| Livox SDK2 `imu_sensor_cfg=0x002B` | 载荷前三个字节分别是采样率、加速度量程、陀螺量程。首字节 `1` 代表 500 Hz。SDK 头文件标记 Mid-360S/L | T100 配置协议不同，`0x0001002B` 在原始参数表中已明确是 ROI 窗口 1 的俯仰起点。现有数据只验证了约 200 Hz 输出 |
| TDK `OFFSET_USER` | ICM-40609-D 数据手册提供芯片串行接口本地寄存器及各轴零偏位域 | 尚缺这批独立 T100 模块的芯片身份、寄存器到雷达网络命令的映射，以及存储与恢复语义。现有网页标定只在接收端扣除零偏 |
| DJI AGRAS / Payload SDK | DJI 公开整机文档涉及 LiDAR 功能及整机维护。Payload SDK 的授时 API 是外置载荷与飞机时钟转换 | 公开资料未给出独立 T100 雷达对应的 IMU 写入、500 Hz 或零偏写入命令 |

后续优先取同硬件、固件版本的原配主机双向流量，或模块级服务文档。在有真实设置入口时，使用设置前、设置后与恢复后的原始控制和数据三段对照。500 Hz 用雷达**自己**的时间戳与序号核对约 2 ms 周期，零偏用静置后原始 IMU 三轴均值和读回核对。未知 UID 的枚举或写入无法提供可验证的回退。

[T100 参数表](../references/sdcnm-T100-LiDAR/docs/protocol.zh-CN.md#7-扫描窗口和角度设置) · [Livox SDK2 头文件](https://github.com/Livox-SDK/Livox-SDK2/blob/master/include/livox_lidar_api.h) · [TDK ICM-40609-D 数据手册](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000330_icm-40609-d_v1.2.pdf) · [DJI T100 下载中心](https://www.dji.com/downloads/products/t100) · [DJI Payload SDK 授时](https://developer.dji.com/doc/payload-sdk-tutorial/en/function-overview/basic-function/time-syn.html)

## PPS、GPS 串口、UDP 的区别

| 路径 | 已有资料 | 开始接雷达前缺什么 |
|---|---|---|
| PPS + UART | 普通 MID-360 使用 1 Hz PPS 加 GPRMC/GNRMC，9600 8N1，RMC 的 UTC 对应 PPS 上升沿。按其参考时序，可在升沿后 150 ms 开始发 RMC | T100 上游报告标记 A4 为 3.3 V PPS 输入，A8 GPS 报文入口未验证。需核实本机插头 A/B 朝向、转接板无源连通、电平及 A8 串口条件 |
| PPS + UDP | 普通 MID-360 SDK2 用 `0x0202`，`type=2` 加最近一次 PPS 上升沿对应的 **ns**。T100 的 `00/68` 参考格式为 `channel u8` 加 **µs** 时间戳 | T100 通道含义、时间原点、实机应答、成功证据与回退均待确认 |
| Ethernet PTP | 已在实机验证点云和 IMU 都能切入外部主时钟 | 雷达与相机只需共用主机时钟时，这是当前可复现路线 |

### 最少硬件

- **验证信号源本身**，一块 RP2040 或 STM32F103 开发板、USB 供电、能同时观察两路信号的示波器或逻辑分析仪。定时器输出 1 Hz，硬件 UART 发对应 UTC 秒的 RMC。可从 USB 给板子写入试验 UTC 起点；这是功能测试，误差受板载时钟和 USB 对时影响。
- **需要真实 UTC**，使用一块同时提供 1PPS 和有效 UTC RMC 的 GNSS 模块，核对哪条消息对应哪次边沿。它的两路输出若已满足经确认的雷达电气条件，可直接作为信号源。MCU 主要用于延时、重编排或额外输出相机触发。
- **接入 T100 前**，先验证裸转接板的 A4、A8 与供电/GND 的连通关系，再确认雷达端的方向和允许电平。普通 Type-C 的 A4 属于 VBUS，某些转接板会把 VBUS 触点并联。雷达以太网或供电正常不能验证授时触点的方向。5 V 相机触发与雷达授时电平单独核对，模块电源仍使用原已验证的回路。

在全程有已确认输入规格的前提下，可先验证 PPS + UART，不依赖 `00/68`。从没有 PTP 主时钟的启动基线开始。按秒核对点云、IMU 是否报告 `time_type=2`，时间纪元是否与输入 UTC 对应，连续性是否合格。停止信号并核验撤除后的时基；上次软件重启只验证了清除 PTP 保持状态，需要单独核对 GPS 路径的恢复。

[Livox GPS 时序与输入要求](https://livox-wiki-en.readthedocs.io/en/latest/tutorials/new_product/common/time_sync.html) · [普通 MID-360 的 0x0202](https://github.com/Livox-SDK/livox_wiki_en/blob/master/source/tutorials/new_product/mid360/livox_eth_protocol_mid360.md) · [原作者 T100 接线证据](../references/mid360_agras_t100_lidar_driver/README.md#接线和供电) · [USB-IF Type-C 触点定义](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf) · [转接板上电前检查](HARDWARE_BRINGUP.zh-CN.md) · [RP2040 规格](https://www.raspberrypi.com/products/rp2040/specifications/) · [STM32F103C8 规格](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8.html) · [u-blox TIMEPULSE 配置](https://content.u-blox.com/sites/default/files/documents/MAX-M10M-00B_IntegrationManual_UBX-22038241.pdf)

### Agras `00/68` 与 A4/A8 的实证边界

2026-11-29 更新。`26.1.1.46` 实机开始向只读查询的源端口推送完整 `01/02`。已抓到 `0x0019` 功能线候选字段及 `0x8009`～`0x800C` 的未同步基线。T40 `1E/27` 的飞控微秒时基也已沿日志结构复核。见 [跨代资料与本机读回](T100_CONTROL_COMMANDS.zh-CN.md#2026-11-29-跨代雷达协议与-agras-实机读回)。

- **通道和边沿。** sdcnm `1756a04` 首次公开的是 9 字节参考载荷。`9419e43` 的离线生成器把调用者提供的通道和微秒整数按 `<BQ` 原样打包，通道和时间戳的默认值都是 `0`，输出明确标为 `sent: false`。代码没有 UTC 转换或 PPS 边沿选择。三个上游仓库的公开 Git 历史未见原始抓包附件，仍缺同版 Agras 的 `00/68` 请求、匹配应答及同时段 PPS 记录。通道取值、时间原点、边沿极性以及时间戳关联前一次还是后一次 PPS 均待确认。 [首版说明](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L450-L455) · [生成器初版](https://github.com/sdcnm/T100-LiDAR/blob/9419e43236f55da55c1ef73fdaea5d786db44f8a/src/t100_lidar/cli.py#L54-L86)
- **A4/A8。** AkiyamaYukina 的早期来源记录说 PPS 和 GPS 报文标注同在 11 月 22 日加入，明确写着 A8 未验证。认证照片可定位类 C 插座，触点到板内信号的线路看不清。现有 Pico 实机录制采用 A8 发 PPS、A5 发 RMC，没有覆盖 A4 发 PPS、A8 接收 GPS 报文的组合，因此 A8 是否接收 UART RMC，以及是否必须有 UDP，均待确认。 [早期来源记录](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/dc7615a1c61a7fcec6b6ce6fe7d3fb4c11a67dac/docs/SOURCE.md#L17-L25) · [认证照片第 17–18 页](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) · [Pico 实机记录](T100_PICO_PPS.zh-CN.md)
- **状态字段。** `0x8009`～`0x800C` 的编号、长度和字段含义也见于 Livox 普通 MID-360 官方表，其中 `0x800A` 在官方 GPS 模式下表示上次接受的 PPS 上升沿时间，`0x800C=2` 表示 GPS。Agras 若在实机状态中推送这些字段，可用来交叉核对。两份文档的状态字段对应关系没有确定 Agras `00/68` 的载荷语义。另有一份 `test_gps_timing.pcap` 虽然 8 包全标 `time_type=2`，测量区都是零，两路时间戳和乱序模式完全相同，捕获时间逐包固定比设备时间晚 200 µs，文件没有控制包或 PPS 通道。此文件只适用于检查数据解析，未计入实机锁定证据。 [Livox 官方状态表与 `0x0202`](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/mid360/livox_eth_protocol_mid360.html) · [本地解析样本](G:/CodexResearch/t100_live_bench/rp2040_tools/test_gps_timing.pcap)

可判定授时的录制需要同时覆盖雷达端 PPS 的两侧边沿、对应绝对秒的 RMC 或授时命令、双向网口，以及点云和 IMU。按 Agras 公开字段定义，两条数据流的包头偏移 `11` 应进入 `time_type=2`。偏移 `28` 的设备纳秒时标应在连续多个秒边沿上与同一参考时钟吻合。若能读到 `0x800A`，同时查看它是否随新边沿更新。检查秒标签是否前后差一秒，并区分边沿偏差与网口接收延迟。若波形和网络的捕获时基已对齐，可将 `00/68` 中的时标分别与前后脉冲和两侧边沿对照。

同版雷达从未同步状态开始，在只接 PPS 和 UART RMC、全程无授时 UDP 时持续锁定，可证实直收 RMC 路径。若同版雷达从未同步状态开始，在无 UART 报文时凭 PPS 和带匹配实机应答的 `00/68` 持续锁定，可证实 PPS 加 UDP 路径。若只看到串口与 UDP 同时存在时锁定，仍需在相同初始状态下分开核对两条路径，才能判断依赖关系。ACK 只证明收到应答，锁定要由传感器输出与参考边沿复核。

## T40 外部同步脉冲的固件复核

T40 `2400 / RAD_ESC` 的 `time_sync_init`（`0x0802F164`）注册 `PC7` 的 EXTI 回调。沿 GPIO 驱动追到 `0x08024118`，配置结果是置 EXTI 第 7 路的 `RTEN`、清 `FTEN`，对应上升沿触发。回调 `0x0802FE10` 记录时间戳，并在 `0x0802FE32` 写入相邻边沿的间隔。`check_sync_pulse_period`（`0x080202FC`）读取同一字段、除以 1000 得到毫秒，并接受 48–52 ms。该固件检查的中心周期约 50 ms，对应约 20 Hz。PPS 电平、脉宽和 UTC 关系未由这些指令确定。 [T40 原作者板上接口记录](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/) · [GD32 EXTI 寄存器定义](https://www.gd32mcu.com/data/documents/userManual/GD32F30x_User_Manual_Rev3.0.pdf) · [固件地址与复核记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t40_method_comparison/t40_protocol_dispatch_evidence_20261127.json)

把作者公开的 UART3 录制按收包块拼接，得到 19 个通过帧长和两层 CRC 校验的 DUML 帧。`00/0E` 日志明确报出 `pulse_period: 0, pack_period: 0`，其中未见 `1E/27` 授时帧。T40 Digital 的 `1E/27` 处理器位于 `0x5E0FC`，在 `0x5E19C` 核对 82 B 长度并拷贝至同步状态。公开录制因此能证明诊断日志在运行，外部同步锁定仍无实测记录。也没有证据能把该 82 B 载荷对应到 Agras 的 `00/68`。 [T40 串口原始记录](https://www.leommxj.com/2026/04/20/dji-t40-RD2484R-radar-reverse-engineering/#uart3-921600-8n1) · [T40 Digital 协议分析](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/re_notes.md#L220-L227)

两份 Agras 公开资料分别提供不同的线索。AkiyamaYukina 给出 A4 为 PPS、A8 为待验证 GPS 报文入口，驱动未实现外部授时。sdcnm 的首版给出 `00/68` 参考载荷，但无同版实机收发或锁定记录。已有 Pico 的双信号试验用的是 A8 发 PPS、A5 发 RMC，未覆盖 AkiyamaYukina 所述的组合。其 1 秒脉冲与 PPS 后约 150 ms 开始发 RMC 的时序落在普通 MID-360 公布的范围内，雷达收端的触点、方向和协议仍待核实。 [Agras 针脚说明](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/protocol.zh-CN.md#L18-L25) · [`00/68` 首版出处](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L450-L455) · [Pico 台架原始记录](T100_PICO_PPS.zh-CN.md) · [Livox 公开 GPS 时序](https://livox-wiki-cn.readthedocs.io/zh-cn/latest/tutorials/new_product/common/time_sync.html)

### 2026-11-30 追查 `1E/27` 原始流量

T40 作者在源码中留下了 241 秒台架录制的确切路径 `cap1/radar_capture_20260417_005657/can/duml.jsonl`，以及同目录的原始 CAN 日志文件名 `raw_can.log`。`duml.jsonl` 记录桥接方向 `CAN_TO_UDP` / `UDP_TO_CAN`、CAN ID、完整 DUML 十六进制帧。`ts` 是记录主机在记录时调用 `time.time()` 得到的时间。`v1_raw/` 由 UDP 接收函数写入，客户端的 UDP 发送只打印摘要。台架目录即使能取得，还需确认其中是否真的包含原厂飞控到数字雷达的链路，且是否出现 `1E/27`。通过作者公开仓库的完整提交历史、11 个可见分叉的所有公开分支、发布页、作者文章及其链接的拆机视频，未找到该录制原件。公开分叉均指向同一提交。另一位 RD2484R 实测作者的文章也未链接双向原包。 [241 秒录制的源码引用](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_min_client.py#L400-L411) · [UDP 收包及 CAN 记录代码](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_min_client.py#L2261-L2338) · [公开分叉](https://github.com/leommxj/dji-agras-radar/network/members) · [另一份台架实测](https://blog.mxpkx.com/index.php/archives/351/)

隔离执行了公开客户端中的纯载荷生成函数。它创建 82 个零字节，只写入前部计数器和标志，`0x49` 开始的 8 字节飞控时标始终为零。固件确实读取这 8 个字节来计算时基差。源码默认 10 Hz 是台架客户端调度值，不能据此给原厂报文定周期或给其时标定纪元。V3(AG) 方面，官方指南与 `R-R-dji-midv3` 登记支持确认模块身份，按登记号、完整型号和实测附件搜索尚未找到双向帧。 [台架载荷生成代码](https://github.com/leommxj/dji-agras-radar/blob/45f38c1b5d0649c9d0f9f5d35ac556be0f49e8b8/radar_client/radar_min_client.py#L371-L378) · [T40 固件时基复核](T100_CONTROL_COMMANDS.zh-CN.md#2026-11-29-跨代雷达协议与-agras-实机读回) · [V3(AG) 厂商指南](https://dl.djicdn.com/downloads/t100s_t70s_t55/20251118/T100S_T70S_%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E6%8C%87%E5%8D%97_v1.0_%E4%B8%AD.pdf) · [V3(AG) 模块登记](https://fccid.io/R-R-dji-midv3)

回到 Agras，`00/68` 的 1 字节 `channel` 与 `0x0019` 功能线状态的前两个字节仍没有映射证据。若取得原厂控制流量，需要先匹配 `00/68` 请求、同序号应答及方向，再用多个连续报文和独立边沿记录判断 64 位整数的单位和纪元。相邻数值相差约一秒只能检验比例。区分 UTC 和控制器计数还需要绝对时间或主控重启边界。T40 的飞控时基只提供待证假设。本轮未向雷达发包，Pico 未连接。

## 2026-11-30 T100 包的获取方法与 T100S、T70 解包记录

先从 DJI 发布记录核对机型与飞行器版本。官方升级流程由 DJI Assistant 2 在连接相应设备并选择版本后下载。本机已有的三版 `AG901` 整包来自 HackDJI 公开镜像。镜像的 T100 整包下载页本次实测重定向到 `dji.storage.yandexcloud.net`，返回有效 TAR 首记录。已有 `01.40.1208` TAR 的整包 SHA-256 复核为 `52a5b3f7f7a920f72d4a7b29564f4f63c9f5ea8f7fb7f0896d9cb57d80ac5f6c`。 [DJI 下载中心](https://ag.dji.com/t100/downloads) · [T100 官方手册](https://terra-1-g.djicdn.com/6189933d30024fc1b331bffe4fe41837/t100_t70/UM/20260702/T100_User_Manual_v1.0_en.pdf) · [AG901 镜像目录](https://aerotab.ru/hackdji/model/ag901)

只需 `1305` 时，可以直接取 `ag901_1305_v26.01.01.46_20250619_ag90.pro.fw.sig`，约 5.63 MB。下载后用清单的 `md5=67322cea08952a60cd2583dd5584f330` 检查完整签名成员。还可核对 IMaH 内层存储载荷的 SHA-256。整包可用仓库的 `tools/inspect_ag901_update.py` 查同样两层信息并按需导出。`01.31.0906`、`01.31.1101`、`01.40.1208` 三版的 `1305 / ag90` 签名成员逐字节一致。`md5_unsign=a95a9c9f61cb6a591a5d92470a5df3c3` 用于验证完整的模块明文，现有成员为 `UFIE` 加密载荷，DJI 根签名尚未验证。 [1305 单成员下载](https://aerotab.ru/hackdji/firmware/dji-ag901-01-40-1208/file/16/download) · [离线检查器](../tools/inspect_ag901_update.py) · [三版核对结果](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_complete_release_set_comparison.json)

| 对象 | 查到的解包证据 | 与 T100 的关系 |
|---|---|---|
| T70 系列 `AG811` | 官方 T70 系列的 `01.40.12.12` 与镜像 `01.40.1212` 对应。已直接取得 `01.22.0001`、`01.31.0803`、`01.31.0903`、`01.40.1212`、`01.45.0502` 的五份签名配置成员，并逐份解出可读 XML 清单。`01.40.1212` 镜像的整包端点也返回有效 TAR 首记录。抽取 `2400` 和 `2403` 验证签名成员 MD5 与清单相符，程序载荷均标 `UFIE`，未取得可验证明文。 | 五份清单中的 `2400/2401/2403/2404` 分别是上、下视雷达的 ESC 和雷达本体，每个模块跨五版的清单 MD5 一致，清单中未出现 T100 的 `1305`。 [原厂版本](https://dl.djicdn.com/downloads/t70_t100/RN/20260330/T70_T70P_Release_Notes_cn.pdf) · [AG811 镜像](https://aerotab.ru/hackdji/code/ag811) · [五份清单核对](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/public_ag811_manifest_comparison.json) · [模块摘要](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/evidence.json) |
| T100S | DJI 说明书和发布记录给出 Assistant 2 下载及升级流程。用机型名、认证型号 `3WWDZ-U85A` 及所查官方发布记录里的五个飞行器版本比对公开目录，未找到能核验身份的整包、解出清单的记录或模块明文。 | 原厂规格列 `Mid-360 V3(AG)`，与本机 `1305` 的对应关系仍需模块清单或程序证据。 [发布记录](https://dl.djicdn.com/downloads/t100s_t70s_t55/RN/20260511/T100S_T70S_Release_Notes_cn.pdf) · [官方升级手册](https://dl.djicdn.com/downloads/t100s_t70s_t55/20260427/T100S_T70S_%E7%94%A8%E6%88%B7%E6%89%8B%E5%86%8C_v1.2_%E4%B8%AD.pdf) · [激光雷达型号](https://dl.djicdn.com/downloads/t100s_t70s_t55/20251118/T100S_T70S_%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E6%8C%87%E5%8D%97_v1.0_%E4%B8%AD.pdf) |

### T70 `2403` 实际解包与第三方实现核对

对 `AG811 2403 / ro04 / 81.25.05.26` 的程序载荷实际解包。完整签名成员 MD5、密文 SHA-256 和 IMaH 密文校验均一致。两套独立密码库对公开工具的六组 `UFIE` 参数给出逐字节一致的结果，带填充的合成对照通过。六组候选都未通过 `md5_unsign=724d718ae0a82661893a8e393ac2d018`，也未通过 IMaH 明文校验 `4c6218de`。公开的 3072 位 PRAK 参数未通过本包的签名验证，结果单独记录。 [解包试验记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/t70_2403_ufie_decode_20261130.json) · [o-gs 核对版本](https://github.com/o-gs/dji-firmware-tools/blob/c93bc056312776c940f3f024a060025aa51e6295/dji_imah_fwsig.py)

Auster 和 `djift` 的 IMaH 解包脚本与本次试验的 o-gs 版本逐字节相同。DJI-Calib-UI 附带的脚本有五组 `UFIE` 参数，均已在六组对照中覆盖。`fvantienen/dji_rev` 的公开格式笔记未给出 `2403` 的解包实现。Nozomi 对 Mavic 3 Classic 的解包确实成功，文中新增参数的出处和发布日期与现有 `UFIE-2021-08` 注释所指的公开资料一致，未找到适用于本枚 `2403` 的新参数或可复核输出。HackDJI 可以下载相同签名成员，`2403` 的解包视图返回 404。 [Auster](https://github.com/Auster/dji-firmware-tools/blob/96d913c281c80569d93d54d8ad1dd052a66d29df/dji_imah_fwsig.py) · [djift](https://github.com/alwaysofferguidance/djift/blob/HEAD/dji_imah_fwsig.py) · [DJI-Calib-UI](https://github.com/goldfinv/DJI-Calib-UI/blob/a105e50f63cddccaffc0b47feae00d0d11ece9ba/dji_imah_fwsig.py) · [fvantienen 格式笔记](https://github.com/fvantienen/dji_rev/tree/64d3551e3087c56268506674b7f56fdd51189bdf) · [Nozomi 原文](https://www.nozominetworks.com/blog/dji-mavic-3-drone-research-part-1-firmware-analysis) · [镜像下载与解包视图验证](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/public_download_and_vfs_check.json)

`2403` 和 `1305 / 26.01.01.46` 均使用 IMaH v2、384 字节签名、`PRAK`、`UFIE` 和单个从偏移 0 开始的加密段。封装解析与明文校验方法可以复用。`2403` 尚无通过校验的明文，解密参数是否通用也未得到验证。本轮没有再尝试解密 `1305`，没有向雷达发包。 [两枚模块的原始字段对照](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/t70_2403_vs_t100_1305_ufie_envelopes_20261130.json)

#### Nozomi 原版出处与 T70 独立原件追查

核对了 Nozomi 2023-03-29 的网页存档及现版图 9。2023 年原文链接到 o-gs 上游和 Felix Domke 的公开账号，未附改过的 `dji_imah_fwsig.py`、补丁或输出文件。图 9 显示 `wm2605_0802_v10.00.81.36_20221207.pro.fw.sig` 输出了一个数据段，同时签名验证失败。原文后续确认该段能作为 JAR/Android OTA 解包。2025-08-15 上游的 `15a411d` 独立记录了同一作者、同一公开日期的 Mavic 3 参数，命名为 `UFIE-2021-08` 和 `TBIE-2021-08`。现有证据能追到公开参数的出处，仍无法核对 Nozomi 当时使用的脚本副本，也无法据此确认其余改动。 [2023 年原文存档](https://web.archive.org/web/20230329171426/https://www.nozominetworks.com/blog/dji-mavic-3-drone-research-part-1-firmware-analysis/) · [现版文章](https://www.nozominetworks.com/blog/dji-mavic-3-drone-research-part-1-firmware-analysis) · [上游提交](https://github.com/o-gs/dji-firmware-tools/commit/15a411d)

在 `AG811 2403 / ro04` 外，沿 T70P 前相控阵雷达标识 `RD241608RFV3.1`、`RD702412` 及维修件号查公开仓库、维修与认证附件。查到认证内部照片和维修件记录，未查到能定位至 `ro04 / 81.25.05.26` 的独立解包实现或明文。`2403` 原件的校验目标仍为 16,671,794 字节和 `md5_unsign=724d718ae0a82661893a8e393ac2d018`。本轮没有新增明文候选可供校验，`1305` 的离线解密验证未启动。雷达通信全程未启用。 [T70P 官方硬件型号](https://dl.djicdn.com/downloads/t70_t100/20250926/T70P_User_Manual_v1.0_en.pdf) · [前雷达认证内部照片](https://fccid.io/SS3-RD702412/Internal-Photos/Internal-Photos-8200451) · [维修件](https://nuwayag.com/products/front-radar-module-t70p)

#### RD702412 板号与闪存备份追查

从内部图 PDF 提取原始 JPEG。第 7 页的矩形板正面可读板号 `PP004117`、尾码 `02` 和大芯片上的 `ZYNQ`。芯片型号后缀被残留物和反光遮挡。紧邻的矩形封装与背面八脚器件均无可辨料号，无法确认哪颗是启动存储器或判定其型号。第 2 页的圆板是另一块 PCB，其大芯片也被胶覆盖。 [第 7 页原图](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/embedded-024.jpg) · [板号局部](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/crop-pcb-code.png) · [主控局部](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/crop-processor.png)

按 `PP004117`、带 `02` 的拼写变体和第 6 页柔性板疑似丝印 `PF002794` 追查公开代码库、点位图、拆机帖和维修附件。柔性板小板的 Data Matrix 能解出一串追踪码，Zynq 封装上的码无法解读，未取得芯片料号。公开 T70P 拆机帖未见读片附件。芯讯植保板修区有《T60雷达主板芯片标注图》，附件要求登录，且公开页面没有证据能将该 T60 板号对应到 `PP004117 02`。现有资料没有 `2403 / 81.25.05.26` 闪存备份可供 `md5_unsign` 复核，未启动 `1305` 验证，未与雷达通信。 [柔性板丝印](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/crop-flex-silk.png) · [T70P 拆机帖](https://www.douyin.com/video/7641591037266423985) · [芯讯板修区](https://www.gzksoft.top/forum.php?fid=9&mod=forumdisplay) · [T60 芯片标注帖](https://www.gzksoft.top/forum.php?mod=viewthread&tid=126)

#### 芯讯公开维修画面的板号复核

逐段查看芯讯科技的公开雷达预览 `BV1hKN86EESZ`。约 12 秒拍到一块雷达圆形底板，丝印可读为 `PP003915.03`。它和 RD702412 第 7 页矩形板的 `PP004117 02` 是不同位置和板号。视频标题并列多款机型，画面没有给这块圆板标具体机型，也未展示论坛所列标注图或可读的矩形主板丝印。其他公开视频里的雷达运行、局部教学图和板修画面未提供读片文件。 [芯讯原视频 12 秒](https://www.bilibili.com/video/BV1hKN86EESZ/?t=12) · [原帧](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/t60_xinxun_bv1hkn86eesz_12s.jpg) · [丝印放大](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/t60_xinxun_silkscreen_12s.png)

追查公开转载的文件目录。2026-02-28 的合集已有一段雷达 BIOS 读写视频，目录未给该视频对应的雷达型号或闪存原件。11 月转载的可见目录没有目标标注图。芯讯的另一条《T60航电V1和E3TB字库修复文件》公开标题指向航电。未取得标注图原件、`PP004117 02` 启动闪存型号，或可用 `md5_unsign` 复核的 `2403 / 81.25.05.26` 程序段。未与雷达通信。 [早期转载目录](https://linux.do/t/topic/1668281) · [11 月转载目录](https://linux.do/t/topic/3116361) · [芯讯航电资料帖](https://gzksoft.top/forum.php?mod=viewthread&tid=167)

#### CPU999 雷达 BIOS 读写视频与配套文件复核

定位到夸克分享中的同名 MP4，元数据为 65,715,896 字节、790 秒。已播放同名文件公开提供的前 120 秒。开头的雷达和约 95 秒的编程器操作与 CPU999 2023-02-09 发布的 B 站版画面吻合。同名文件预览的最后一帧显示实际编程器为 `RT809H`，软件版本 `20221212`，桌面有“大疆T30雷达固件”文件夹。预览结束时 SmartID 还未显示识别结果，`PC817` 是初始选中项。公开画面未能核对 `PP004117 02` 或看到保存对话框。 [原片分享](https://pan.quark.cn/s/883d08b5606c) · [同名预览末帧](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/cpu999_bios_119s_rt809h.png) · [CPU999 公开版](https://www.bilibili.com/video/BV1Pe4y1P7cF/)

B 站版末段的实际日志显示文件已保存、用时 39.73 秒、平均 3,378,501 字节/秒，估算缓冲区约 128 MiB。显示的 32 位累加和为 `0x9DE6DEC8`。同一分享的 `30flash.bin` 位于 T30 单片机目录，实际网盘元数据只有 196,608 字节。文件大小已排除其作为该次约 128 MiB 的读片原件或 16,671,794 字节的 T70 `2403 / 81.25.05.26` 完整程序段。未找到视频里实际保存的 `.bin`，未执行 `md5_unsign` 对比，未与雷达通信。 [原作者读片日志帧](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag811_t70_check_20261130/rd702412_photo_review/cpu999_bios_116s_read_saved.png) · [`30flash.bin` 的公开目录路径](https://linux.do/t/topic/1668281)

#### Agras `1305` 数字主板追查

回到 `mid360-agras` 单雷达。第 17 页的装机和拆板两张照片可交叉读出数字 A 板 `PP002405.06`。`PP002388.05` 是上层 B 板丝印。普通 MID-360 拆解把数字板上相同位置的器件标为 Winbond 存储器，Agras 照片中该位置只能读到封装表面的 `2`，不能据此确认生产商、完整料号或启动介质。照片确认的是公开拆解样本的板号，用户实机版次尚无开盖记录。 [Agras 公开拆解第 17 页](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) · [数字板丝印放大](G:/CodexResearch/t100_live_bench/teardown_comparison/agras-digital-board-silkscreen.png) · [同位置的零售版拆解参考](https://fastriver.dev/2024/12/08/mid360-teardown/)

按 `PP002405.06`、`mid360-agras`、`AG901LD` 和 `1305 / 26.01.01.46` 查公开维修资料、拆机发布和代码库，未找到可对应的原机读盘或同版程序。完整模块明文的校验值为 `a95a9c9f61cb6a591a5d92470a5df3c3`。目前缺少能验证 IMU 500 Hz、陀螺零偏读写与恢复、PPS/GPS 授时处理代码的样本。本轮未与雷达通信。 [1305 模块完整性记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/agras_1305_ufie_parameter_provenance_20261127.json)

两份公开内部照 `8274575` 和 `8274661` 的数字主板照片为同一张 `954 × 635` JPEG，提取后的 SHA-256 均为 `e8d2ab9d3b733454c94e0e95d0777cb3f2a01b0337e34643b8e171b1400f8e5a`。航修实验室的短片在约 4–10 秒实际拿出 T100 单独激光雷达，但只展示外壳和光学窗。另核对了 `BC.AG.SS001096.01`、`BC.AG.SS001166.01` 与商家公开的五件维修套件。总成图和套件图片未露出数字板，套件展示光学罩、压环和密封件。未取得可辨识 Agras 启动闪存料号的照片或维修商读片文件，`1305` 明文校验未执行，未与雷达通信。 [数字主板原始 JPEG](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/fcc_original_lidar_images/8274575_p17_img82.jpeg) · [另一份内部照](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274661) · [单雷达实拍](https://www.bilibili.com/video/BV1ur4t6AETP/?t=4) · [维修套件照片](https://aresacres.com/products/dji-agras-t100-oem-laser-radar-repair-kit-5-pcs)

## 本地试验向量

已生成跨 UTC 午夜的三秒 VCD 与 JSON。脉冲高电平 100 ms，UART 在每次升沿后 150 ms 开始。VCD 仅表示数字时序，未连接开发板或雷达。可以用它比对实际 MCU 输出。

[PPS/UART 波形](G:/CodexResearch/t100_live_bench/offline_controls_20261127_002811/pps_fixture/pps_gprmc.vcd) · [UTC 秒与 RMC 校验数据](G:/CodexResearch/t100_live_bench/offline_controls_20261127_002811/pps_fixture/pps_gprmc.json)

```powershell
python -B tools/audit_t100_captures.py G:/CodexResearch/t100_live_bench --document references/sdcnm-T100-LiDAR/docs/protocol.zh-CN.md --document references/mid360_agras_t100_lidar_driver/docs/protocol.zh-CN.md
python -B tools/make_pps_gprmc_fixture.py G:/CodexResearch/t100_live_bench/pps_fixture_next --start 2026-11-26T23:59:59Z --seconds 3
```
