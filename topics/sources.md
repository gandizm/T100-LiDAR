# 硬件与研究来源

## 台架硬件和接口照片

实验使用独立 Agras 单雷达、Windows、USB 以太网、类 C 接口的转接板。外部报时用 Raspberry Pi Pico，串口复核另用 CH340。原装线束、设备公头、转接母座、转接板排针是不同观察面。图纸方向和排针连通需随连接方式记录。台架最初的准备包括断电连通性、对地和供电测量、独立供电与以太网检查。常规 USB-C 与零售雷达 M12 的电气定义不能直接移植。

机主断电实测 A9/B4 上下导通，A8/B5 两侧独立。两份原厂认证照片的雷达内部图逐一核到相同图像。数字板可读 `PP002405.06`，接口板 `PP002388.05` 有 TX/RX 标记。照片缺少从外部触点经过接口板、板间连接器到接收器的电气连续性。零售 MID‑360、360S、360L 的拆机照、机壳、接口位置和公开结构图提供机械对位参考。单凭同板号不能判定装配变体、启动配置和闪存版本。普通 MID‑360 的公开 GPS UART 成功示例可作对照，Agras 同版纯 UART 仍未验证。[Agras 认证内部照片](https://fccid.io/SS3T100A2411/Internal-Photos/Internal-Photos-8274575) · [同批照片](https://fccid.io/SS3T100A2411/Internal-Photos/Internal-Photos-8274661) · [普通 MID‑360 同步实录](https://github.com/InfiniteSenseLab/SimpleSensorSync/wiki/SDK-Operation-and-Synchronization)

## 独立贡献和上游

| 作者或项目 | 本研究采用的材料 | 归属和边界 |
| --- | --- | --- |
| [sdcnm/T100-LiDAR](https://github.com/sdcnm/T100-LiDAR/tree/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff) | 公布的双向帧示例、基础协议、单读批读和报时载荷 | 初版就有请求应答。作者最初的工具、实物接点和原始控制抓包未核实。 |
| [AkiyamaYukina/mid360_agras_t100_lidar_driver](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/tree/2669053d7fb615bfea22bc39a3a37c83edb14f54) | C++ 驱动、Jetson/ROS 2、FAST-LIO、ROI | 文中有参考上位机 `apply_roi` 和 `dji-radar` 网页服务，缺软件名、版本或两者关联证据。 |
| [xiaobai0818](https://gitee.com/xiaobai0818/mid360-agras-viewer/tree/eff5f9d42a2e4cc85631e11e04871b94304badbf) | 第三方查看器和配置表 | 作者资料来源存在机主转述。公开代码能支持载荷结构对照，缺可确认来源的早期私有软件、`cfg-0x40-*.bin` 原始归档及带帧头双向抓包。 |
| [gandizm 的历史备份](https://github.com/gandizm/T100-LiDAR/tree/5df2645b9d450cb12ee6441f7a7b66e74d1e1247) | 固定版本、整合和后续独立台架实验 | 公开协议的原始贡献按上列作者署名。本项目新增零偏 UID 与实际效果验证、独立工况分解、PPS 锁定和时标对照。 |
| [Livox SDK2](https://github.com/Livox-SDK/Livox-SDK2/tree/c0796f04c143143899c87a773d9f6b7136453c0b) | 零售 MID‑360 系列控制 API 和数据定义 | 每项 Agras 兼容性需要同版数据确认。 |

查过作者提交、桌面程序不同历史版本、公开实验帖子与归档描述，以及基础日志、维修与升级资料。公开资料里提及的“协议 v1.2”无法单独确定 Agras 专用 PDF 的出处。原始上位机名称和最早现场记录仍列为缺项。

## 同编号雷达和原厂软件

| 对象 | 已获得的证据 | 可以支持的范围 |
| --- | --- | --- |
| Agras `1305 / 26.01.01.46` | 多份官方整机档案指向同一模块，三份原厂成员逐字节一致。 | 有升级容器和清单摘要，缺通过清单校验的雷达端程序明文；固件内指令分发表和 GPS UART 启动状态待证。 |
| T40 / T20P | 已公开的 T40 恢复程序与带校验日志可核对雷达/飞控计时报文。 | 飞控侧 `1E/27` 为不同的 82 B 结构。T40 的 `00/68` 比单雷达通道 0 多出字段。其他机型同号命令需逐个核验。 |
| T70、T100S、FlyCart 100 | T70 五版清单和不同模块容器，T100S 规格、FlyCart 备件和导出日志线索。 | T70 `2403` 未取得通过清单校验的程序。T100S 和 FlyCart 没有可对应本颗 Agras 的同版单雷达读片/维修镜像。 |
| Zenmuse L1 `1305 / 11.01.03.64` | 外层结果与清单摘要相同，内部 Livox 传输数据与预期程序摘要不同。同包宿主可离线分析。 | `0F/74` 经宿主转换为 `32/35` 日历时间。宿主转发 `00/68` 至飞控逻辑目标，尚无此跳的真实 L1 雷达接收应答。宿主 SD 卡标定恢复涉及雷达到 IMU/相机外参文件，Agras 内置陀螺零偏恢复入口待证。 |
| MID‑360、360S、360L、Avia 与 L2 | 零售手册、SDK、相邻版本说明、公开采集样本和日志文件格式。 | 零售扫描/时钟/IMU API 的型号限制须分别核对。加密正文变化的页位置无法独立证明 IMU 函数的改动。 |

L1 同包 RTK 宿主的 `22/5B` 用最近 20 对计数值和 UTC 做双向插值。离线运行原厂宿主函数，验证了 154 次范围内换算、4 次范围外返回，以及跨年日历。L1 的 `22/5F`、`22/61` 转发飞控 IMU 和位姿，另有 PPK RTCM 转发通道。上述证据属于宿主代码，Agras 的雷达端能力以本机实验为准。原厂 Assistant、Delivery、其他版本的恢复工具和调试接口只作对照；原始软件、升级包、内部照片和工厂标定备份按其来源单独保存。[DJI L1 原厂发布页](https://www.dji.com/downloads/products/zenmuse-l1) · [T40 作者项目](https://github.com/leommxj/dji-agras-radar)