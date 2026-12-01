# 原作者来源与用户备份的区别

核对日期：2026-11-26。用户明确要求：直接拉取原本公开的两个仓库，gandizm/T100-LiDAR 原本用于备份，不应作为原始上游。

## 正式参考

| 原作者仓库 | 本地路径 | 固定提交 |
|---|---|---|
| https://github.com/sdcnm/T100-LiDAR | `references/sdcnm-T100-LiDAR` | `7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff` |
| https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver | `references/mid360_agras_t100_lidar_driver` | `2669053d7fb615bfea22bc39a3a37c83edb14f54` |

均直接从原作者 URL 完整克隆，保留 Git 历史与许可证，未改动源码。submodule 固定对应提交。

`gandizm` 备份的 `docs/SOURCE.md` 指向 sdcnm/T100-LiDAR；直接访问 sdcnm 仓库后核对了其当前源码和文档。备份记录的协议来源快照为 `cd7964b3e664633a2ee3e3e4318121dcb4cf65f9`，该记录与本次克隆的当前 HEAD 不是同一个概念。

## 备份仅供对照

原先克隆的 `references/T100-LiDAR` 用于台架期的备份对照。发布到同一个 GitHub 仓库时，历史备份直接通过固定提交访问，两个原作者的引用仍是独立子模块。 [历史备份固定提交](https://github.com/gandizm/T100-LiDAR/tree/5df2645b9d450cb12ee6441f7a7b66e74d1e1247)

按两个固定提交的 Git blob 哈希比较：sdcnm 原版有 27 个受 Git 跟踪的文件；这些路径在 gandizm 备份中均存在，其中以下 4 个文件内容不同，此外备份还有新增文件和整合工程：

- `README.md`
- `README.zh-CN.md`
- `src/t100_lidar/protocol.py`
- `tests/test_protocol.py`

内容不同不能直接证明代码有错；本次只纠正参考来源，尚未完成对备份修改的正确性审计。

## 原逆向使用的上位机

2026-11-27 复核。AkiyamaYukina 最初的 `mid360_fov.py` 提到用一个上位机做逆向和校验，另有注释说 ROI 实现镜像了参考上位机的 `apply_roi`。两处都没有软件名、版本或抓包链接。启动脚本明确提到 `dji-radar/setup/lidar_web.py`，这是作者机器上的网页点云服务，运行驱动前会让出 UDP 60001。公开代码索引中只找到该服务的引用，无法确认它是否发过控制指令，或是否就是 `apply_roi` 的来源。作者另有 Jetson 直连单雷达的实测记录。 [原注释](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/89b204934b6ba9b70f5298887be183a6a12acdbd/tools/mid360_fov.py#L19) · [ROI 注释](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/89b204934b6ba9b70f5298887be183a6a12acdbd/tools/mid360_fov.py#L225) · [启动脚本](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/scripts/run.sh#L14) · [原作者实测记录](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/dc7615a1c61a7fcec6b6ce6fe7d3fb4c11a67dac/README.md)

sdcnm 首次上传仅含双语 README，已经列出请求和应答十六进制示例。后续公开的 Python 工具和 Wireshark 解析器没有交代这些示例的原始采集条件，也没有原始双向 PCAP。两份上游公开报文的地址和三版 T100 整机升级清单里的 `AG901_V1` 至 `Lidar` 路由相符。这与整机内部通信的解释相容，同时开源工具在单雷达直连时也能主动填写这对地址。DJI 官网列名的整机维护工具为 DJI Assistant 2 for MG。两位作者的公开资料都未将它列为逆向所用软件。 [sdcnm 首次公开提交](https://github.com/sdcnm/T100-LiDAR/commit/1756a04) · [上游交叉核对](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/dc7615a1c61a7fcec6b6ce6fe7d3fb4c11a67dac/docs/SOURCE.md) · [三版清单与报文地址对照](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_three_interface_endpoints.json) · [DJI T100 下载页](https://ag.dji.com/t100/downloads)

DJI SDK 技术支持明确回复 Agras T100 不支持 Payload SDK，因而官方 PSDK 接入 Jetson 读取整机感知数据这一路可排除。回复未涉及整机内部网络抓取或独立雷达调试软件。 [DJI SDK 技术支持答复](https://github.com/dji-sdk/Payload-SDK/issues/371#issuecomment-3652761368)

### xiaobai0818 上位机与 `apply_roi` 的代码对照

2026-11-30 补充用户转述。xiaobai0818 表示其资料来自分析别人出售的软件。卖家最初如何得到协议、软件名称与原文件、Aki 的 `apply_roi` 是否也来自该软件均待核实。

xiaobai0818 公开的程序名为 **MID360 Agras 上位机**，Windows x64 便携文件为 `mid360-agras-viewer.exe`，项目使用 Electron。作者的 ROS 驱动明确以同账户的上位机为控制协议来源。便携版 README 说明曾在 Agras `26.1.1.46` 上实测。 [便携版 README](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/80ab3e2c746fef5e2b8d5977d4576334c99092b6/README.md#L1-L9) · [ROS 驱动来源说明](https://gitee.com/xiaobai0818/mid360-agras-ros/blob/b5048c29afbb2f34dc128b90730f98062cf45b20/README.md#L1-L5)

2026-11-30 离线比对。xiaobai0818 的 `setAgrasRoi` 最早出现在 Gitee 提交 `4dd9793`，提交时间为 11 月 18 日。它与 AkiyamaYukina 11 月 24 日导入的 `set_roi` 都把一般的跨零度扇区拆为 `起点–360°` 与 `0°–终点`，将第一个窗口的俯仰上下限复制给第二个窗口，最后启用两个窗口。xiaobai 的实现先取原值、暂时关闭 ROI、逐项写入并回读，遇到错误尝试恢复。Aki 的这段实现直接写入各边界再设置使能，读取不到俯仰值时使用 `−7°/52°`。当结束角恰为 `0°` 时，xiaobai 使用单窗口，Aki 仍设置双窗口。两份公开实现有共同做法，函数名和精确行为有区别。此处比对固定提交的源码，首个便携 EXE 内的 `src/lidar.js` 与同提交的仓库文件哈希不同。以上能确定一个公开候选，仍缺原作者引用、参考程序原文件或抓包来确认关联。 [xiaobai 首次公开的 ROI 实现](https://gitee.com/xiaobai0818/mid360-agras-viewer/blob/4dd97933ec609015e3bc7800ef6d102334143bdd/src/lidar.js#L681) · [Aki 初版 ROI 实现](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/89b204934b6ba9b70f5298887be183a6a12acdbd/tools/mid360_fov.py#L225)

Aki 的 `fastlio_walk.sh` 会将 `dji-radar/setup/lidar_web.py` 的真实启动命令写入 `walk.log`，随后可通过 `lidar-web` 服务或原命令恢复网页点云。公开仓库里的 Windows Viewer 则直接导入 `mid360_fov.py` 调用控制。能将参考上位机与 Linux 服务关联起来的材料仍是原 `dji-radar` 源码、服务启动文件或作者说明。 [Linux 日志记录位置](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/scripts/fastlio_walk.sh#L106-L111) · [Windows Viewer 的控制来源](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/89b204934b6ba9b70f5298887be183a6a12acdbd/windows_viewer/mid360_viewer.py#L47-L52)

### sdcnm 最早报文的逐字节核对

- 首次上传的中英文 README 各有同一组 **21 帧**，包括 10 组请求和应答，以及一帧独立状态推送。两套代码校验均通过。核对的六份早期 README 保留相同顺序和字节。`aebb2c4` 把协议迁入 `docs/` 时，两种语言同时少了序号 `0x4810` 的 `00/07` 应答，余下 20 帧沿用原字节。原提交与迁移提交没有交代采集工具或删去该应答的原因。 [最早的应答示例](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L456-L466) · [迁移后的段落](https://github.com/sdcnm/T100-LiDAR/blob/aebb2c402b4b05f36e86a4a29c715bc2973bc17c/docs/protocol.zh-CN.md#L454-L462)
- 后发表的 sdcnm 模拟器在输入这些示例请求后，可以逐字节复现 **10 条应答**。这说明模拟器通过了文档向量，校验值和应答字节无法反推最初是哪个程序、设备或录包生成了示例。说明书也没有记录网络帧和抓包时间，图文排列不能还原交互顺序。 [模拟器首次提交](https://github.com/sdcnm/T100-LiDAR/blob/9419e43236f55da55c1ef73fdaea5d786db44f8a/src/t100_lidar/simulator.py#L90)
- 独立的 `01/02` 状态示例里的接收地址为 **`0x4D`**，载荷只含 `0x8006=2`。模拟器发同一状态时用 `0x28`，发送者、序号、命令和载荷都可生成相同值。按地址位域，`0x4D` 可拆为类型 13、索引 2。在本地三版 AG901 整机升级清单中均未找到对应的 `0x0d02` 路由，因此该字节暂不能指认接收模块或上位机。 [首版独立推送](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L437-L442) · [逐帧审计 JSON](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/sdcnm_first_examples_audit.json)
- 初版 21 帧里没有 `00/68` 请求或应答。同步状态 `0x8009` 至 `0x800C` 出现在文字表里，该状态推送没有带这些字段。500 Hz、陀螺零偏读写及恢复也没有对应帧。 [初版同步说明](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L424-L454) · [可复跑审计脚本](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/audit_sdcnm_first_examples.py)

两仓库的公开 Releases、Actions 工件、标签及议题未找到原始材料。GitHub 的精确报文搜索只返回用户备份里的文档和测试。名称相近的 `dienstagfpv/dji-radar-communication` 成立于 2017 年，公开树只有一个四字节 README。GitLab 搜索与 PyPI 发行名检查也未找到目标。Codeberg 和 grep.app 此次返回限流，未得到索引结果。 [同名仓库](https://github.com/dienstagfpv/dji-radar-communication) · [GitHub 查询记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/public_repository_surfaces_20261127.json) · [其他索引查询记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/cross_registry_checks_20261127.json)

### `0x4D` 与被删应答的来源线索

- 旧 DUML 枚举把类型 13 称作 `DM368_GROUND`，`0x4D` 是类型 13 的索引 2。T100 的 `0xAD` 也是类型 13，索引 5 在本机已有的整机升级清单中明确对应 `1305 / Lidar`。旧名称无法确认 T100 上索引 2 是遥控器、整机内部进程还是测试端。以后查到日志应按帧头的接收地址匹配 `0x4D`，避免误把命令号同为 `0x4D` 的其它帧算进来。 [旧 DUML 地址表](https://github.com/o-gs/dji-firmware-tools/blob/master/comm_mkdupc.py) · [T100 清单地址对照](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/ag901_three_interface_endpoints.json)
- 被删的 `00/07` 应答发往 `0x28`。三个整机清单都将其对应路由 `0x0801` 的 `AG901_V1` 标记为升级中心。旧 DUML 解码器也将 `00/07` 列作进入加载器的通用命令。对这条应答，应分别找整机升级中心的带时间戳配对日志，或独立上位机的原始控制抓包。独立状态推送的 `0x4D` 接收端并未出现在这条应答中，两条线索单凭地址无法归到同一次会话。 [初版应答](https://github.com/sdcnm/T100-LiDAR/blob/1756a042c4d5cc8a19c818e59a182c92ac8675d6/README.md#L456-L466) · [旧 DUML 通用命令表](https://github.com/o-gs/dji-firmware-tools/blob/master/comm_dissector/wireshark/dji-dumlv1-general.lua)
- GitHub 的仓库公开事件发生于 11 月 23 日 01:36:25，`main` 分支发布事件为 01:41:46，北京时间。记录中的协议迁移推送于 23:40:29，从 `cd7964b` 到 `aebb2c4`。事件没有附带抓包或上位机链接。GH Archive 在对应小时及若干相邻小时未复现该仓库的事件，因此用 GitHub 原始事件接口为日期依据。Wayback 没返回仓库快照，删除的完整应答在公开代码及议题搜索中也没有索引命中。 [GitHub 事件及其他归档结果](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/sdcnm_independent_event_sources.json) · [GH Archive 分时筛查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/sdcnm_opening_events_gharchive.json)

### AG901_V1 的维修日志与配套遥控器

- 本地三份 AG901 整机 TAR 分别有 56、56、63 个成员，均为 `.sig`，可读清单全部列在机身组 `ac`。成员目录没有单独的日志、抓包、遥控器固件或 App 安装包。三份可读清单均未命中 sdcnm 删去的应答。`0802 / AG901_V1` 引用 `libeagle_md_up.so`，`1305 / Lidar` 引用 `libstandard_md_up.so`，两种库名在已有的 T40 清单里也出现，且 AG901 同版清单中有数十条模块记录引用后者。库名无法指认独立上位机。封装内的加密程序块不在本次检查范围内。 [TAR 成员、清单和应答匹配记录](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/ag901_upgrade_center_archive_audit.json)
- T100 搭配的 DJI RC Plus 2 型号为 `TKPL2`。大疆为机身 `01.40.12.08` 列出的遥控器固件和农业 App 分别为 `02.31.40.28`、`9.7.388`，为机身 `01.31.11.01` 列出的组合是 `02.31.31.33`、`9.4.313`。按型号和确切版本查过本地公开固件目录及公开下载入口，尚未取得这些配套文件。T70 的一版也使用农业 App `9.7.388`，它配的是遥控器固件 `02.31.40.29`，也未取得公开包。这些是厂商列出的版本搭配，无法据此认定 sdcnm 当时使用了其中一套。 [T100 官方发布记录](https://dl.djicdn.com/downloads/t70_t100/RN/20260206/T100_Release_Notes_cni.pdf) · [大疆版本对照表](https://repair.dji.com/help/content?customId=01700008554&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [T70 官方发布记录](https://dl.djicdn.com/downloads/t70_t100/RN/20260206/T70_T70P_Release_Notes_cni.pdf) · [固件目录核查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/ag901_paired_remote_catalog_audit.json)
- 大疆农业售后将 T100 归入「基础日志」，另有「自定义上传」的 App 日志和遥控器日志入口。公开手册和售后文档给出了日志上传流程，没有提供 AG901_V1 升级会话的日志样本，也未说明上传内容是否包含双向 DUML 原始帧。当前没有能与删去应答配对的同次升级会话。 [大疆农业基础日志说明](https://repair.dji.com/help/content?customId=01700009035&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [App 和遥控器日志说明](https://repair.dji.com/help/content?customId=01700009016&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17)

### 实际导出日志的样本检索

2026-11-27 在当前工作区及 G 盘台架工作目录筛出 8 个日志文件，均为本机点云台架输出或固件读取器输出。逐文件搜索 `00/07`、序号 `0x4810` 配对报文的原始字节和十六进制写法，均未命中。未纳入以往点云抓包或调参软件文件。 [本地日志清点](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/exported_log_local_triage.json)

维修帖、公开调查档案及数据集索引未找到可下载且可确认来自 T100 的原始维修或升级日志。社区查到的一条实际遥控器诊断分享标明为 RC-N1。大疆的农业遥控器 USB 导出文档对 RC Plus 2 列出了录屏和截图目录，未列出升级会话日志样本。符合条件的 T100 日志样本数为 0，现阶段无法判断导出日志是否包含 `AG901_V1` 双向 DUML 帧，或将删掉的 `00/07` 应答与某次设备会话配对。 [社区附件所在帖子](https://bbs.dji.com/pro/detail?tid=368533) · [农业遥控器导出文档](https://repair.dji.com/help/content?customId=01700008545&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [公开数据索引查找结果](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/t100_host_provenance/exported_log_public_index_audit.json)

### 整机上位机假设与板卡实拍

- 大疆确认遥控器上运行的软件名为「大疆农业 App」，随遥控器固件更新，官方不单独分发。T100 支持资料记载实时激光点云成像和遥控器上的障碍物操作。这确认了整机有原配客户端。目前没有公开样本把它的某个请求或函数和 AkiyamaYukina 的 `apply_roi`、`dji-radar/setup/lidar_web.py`，或 sdcnm 的 `00/07` 应答联系起来。AkiyamaYukina 公开的单雷达直连实测和两项目之间的请求字节交叉验证，也未给出各自最早的采集来源。 [大疆农业 App 分发方式](https://repair.dji.com/help/content?customId=01700006558&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17) · [DJI T100 支持页](https://www.dji.com/support/product/t100) · [AkiyamaYukina 来源记录](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/dc7615a1c61a7fcec6b6ce6fe7d3fb4c11a67dac/docs/SOURCE.md)
- 两份 SGS 认证照片与普通 MID-360 的独立拆解可以比照板卡。T100 与普通 MID-360 的圆形接收板均有 `PP002397.06` 丝印。T100、普通 MID-360 与 MID-360S 的上层板均可读到 `PP002388.05`，主板布局也很接近。按板号和软件标识搜索公开可索引资料后，仍没有把板卡证据关联到两位作者的软件或 PCAP。板号可以指向共享设计，控制命令和固件版本仍需协议记录核对。 [板号放大对照](G:/CodexResearch/t100_live_bench/teardown_comparison/PCB-silkscreen-review.jpg) · [T100 第 16–21 页](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=16) · [普通 MID-360 拆解实拍](https://fastriver.dev/2024/12/08/mid360-teardown/) · [MID-360S 铭牌及开盖](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=46)

## 接线与供电的来源边界

- sdcnm 原版主要提供 UDP 协议、Python 工具、模拟器和测试，未给出 Type-C 针脚图或 11V 供电实测。
- Type-C A 面针脚、11V/0.345A 工作点和固定 IP 等实机记录，来自 AkiyamaYukina 仓库，尚未由用户实物复核。
- 已用 Git blob 哈希核对：gandizm 备份导入的 Agras `README.md` 与 `docs/images/pinout.zh-CN.png`，分别和本次直接拉取的 AkiyamaYukina 对应文件相同。这说明之前引用的这些文件内容没有因备份而变化，但它们仍是同一个作者来源，不能算两份独立验证。
- gandizm 整合文档所说的旧 24pin 图冲突，不是 sdcnm 原版提供的另一份针脚定义。不得把备份的叙述作为原版证据。

本项目自己的测量流程属于调试建议，不能视为厂商额定参数或实物测试结果。供电、引脚、时序和协议字段分别保留证据来源，后续用真实测量和原始数据验证。
