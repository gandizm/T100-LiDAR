# 接口、实测方向与转接板草案

[交互引脚图的源文件](pinout.html)可下载后直接用浏览器打开。选一个触点，观察设备公头、有线束母座和台架转接板各侧的位置。图上 A 面指接口靠壳边的一侧，B 面指朝机身中心的一侧。记录同时保留雷达端朝向、观察方向和排针丝印，避免把翻转与左右镜像混为一谈。

| 实物问题 | 记录 |
| --- | --- |
| 怎样识别设备和转接板？ | 原作者的接口图和认证照片保留在原始出处。台架断电测得转接板 A9 与 B4 导通，A8 与 B5 分开。 [原作者接线图](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/images/pinout.zh-CN.png) · [Agras 内部照片，第 17 页](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) |
| 哪种连接有同步证据？ | A 面朝盲区，板 A9 输入 PPS，加以太网报 UTC。两路时间戳均已验证。串口 RX 的内部走线与上电配置仍缺直接证据。[授时记录](../topics/timing.md) |
| 零售型内部构造有什么对照？ | 数字板、接口板、扫描组件及接口朝向可通过公开照片对照。认定电气网络需要连续性测量或网表。[MID-360 拆解](https://fastriver.dev/2024/12/08/mid360-teardown/) · [MID-360S 对照照片](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=46) · [各型号证据范围](../topics/sources.md) |

板与板、收发光路、转子与编码器的对应部位可按原图逐项检查。[机械结构逐图对照](structure.md)

## 一线转接板 Rev A

[原始草案](one-cable-rev-a.md)按提交 `0980a5a` 归档，保留设计意图、候选连接和照相机同步排针。该草案的成板电气验证尚缺，应结合上面的实测方向阅读。[原提案与讨论 #4](https://github.com/gandizm/T100-LiDAR/pull/4)
