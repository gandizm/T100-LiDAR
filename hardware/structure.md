# 机械结构逐图对照

按结构区域列出原图、拍摄页和可见范围。个别型号只有官方外形图或线图。表格保留取景缺项，供核对实际可见的零件。

## 接口与线束

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| 机身外的插座 | [Agras 底面插座 · FCC 实拍](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=16) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/851d20f7b9f64838a34cd02351370894/Livox/Livox_Mid-360_User_Manual_CHS.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_en.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=8) | Agras 原照中底面有椭圆口和左右固定孔。普通 MID-360 和零售 MID-360S/L 的 M12 在侧面。画面对齐的是连接器中心，图片比例按视图归一。 |
| 开盖看接口周边 | [壳边插座、固定螺钉和周围板件](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) | [侧面的 M12 组件 · 实拍](https://fastriver.dev/2024/12/08/mid360-teardown/) | [装入割草机时的线束入口 · 实拍](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=46) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=8) | Agras 开盖后，类 C 口还在壳边，左右有固定件。普通 MID-360 的拆解作者记录 M12 组件通过内部连接器接到 B 板。割草机装配照的接头被包覆。Agras 的逐针走向没有拍清。 |
| 移开数字板，接头旁边还有什么 | [去掉下层数字板后的插座与上层板](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=18) | [拆出的 M12 一侧壳腔与中心孔](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | Agras 移开数字板后仍拍到了插座和上层电路板，壳体下方可见金属支架。普通 MID-360 照片拍到拆开后的壳腔。可见结构支持物理位置比对，针脚到板内的导通仍未知。 |
| 原配线束与 UP 标记 | [Agras 原配线束 · 公开配件实拍](https://nuwayag.com/products/laser-radar-signal-cable-t100) | [圆形 M12 母端及一分三线 · 官方线图](https://terra-1-g.djicdn.com/851d20f7b9f64838a34cd02351370894/Livox/Livox_Mid-360_User_Manual_CHS.pdf#page=8) | [MID-360S 一分三线 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_en.pdf#page=8) | [MID-360L 一分三线 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=8) | Agras 配件照片可看到线束上的「激光雷达线」、插头外壳上的 UP 和螺丝固定耳。三种零售款手册画的是一分三束。Agras 线束的导体排列和端到端通断未公开。 |
| 原配插头近照与 M12 针号 | [插头端面、UP 及两侧固定螺丝](https://nuwayag.com/products/laser-radar-signal-cable-t100) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/851d20f7b9f64838a34cd02351370894/Livox/Livox_Mid-360_User_Manual_CHS.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_en.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=8) | 原装插头端面暗部难以辨认所有触点；零售型手册提供 M12 端面针号。 |
| 端面针脚图和外部接线 | [开源上游 A 面图 · A4/A8 授时未复现](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/blob/2669053d7fb615bfea22bc39a3a37c83edb14f54/docs/images/pinout.zh-CN.png) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/851d20f7b9f64838a34cd02351370894/Livox/Livox_Mid-360_User_Manual_CHS.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_en.pdf#page=8) | [公座正面和针号 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=8) | 上游图的观察方向和本次双头转接板不同。台架断电测得 A9/B4 导通。在 A 面朝盲区的接法中，板 A9 输入 PPS 配合以太网报时使两路锁定 UTC。GPS UART 接点仍待确认。 |
| 沿接口往里看上层板元件面 | [Agras B 板元件面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=19) | [MID-360 B 板元件面](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S B 板元件面](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=48) | — | 三款都能看到两个大电感、中央磁件位置和邻近的控制芯片。普通 MID-360 拆解可读磁件 MNC H1631CA，并辨认出 SPINTROL 芯片。Agras 和 360S 照片的芯片丝印不足以核实到同料号。 |
| 上层板 TX/RX 测试点 | [Agras · PP002388.05 和 TX/RX 标记](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=19) | [MID-360 · PP002388.05 和 TX/RX 标记](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S · PP002388.05 和 TX/RX 标记](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=48) | — | 三款 B 板有相同丝印 PP002388.05，TX/RX 字样与一排探针点同样可见。这些是 PCB 上的标记，现有证据无法把它们定为以太网线对、UART 或某几个外部针脚。 |

## 外壳与散热

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| 光学罩、散热筋与外壳 | [Agras 半球窗与散热筋](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=16) | [普通 MID-360 与分层图](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 的半球窗与散热筋](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=46) | [MID-360L 外壳与底面 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=7) | Agras 和 MID-360S 是实物照片。普通 MID-360 同组为产品外形与拆解作者绘制的分层示意，MID-360L 为官方外形图。 |
| 底盖、密封与导热界面 | [Agras 底盖与插座](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=16) | [普通 MID-360 底盖内侧及导热材料](https://fastriver.dev/2024/12/08/mid360-teardown/) | [确认为 MID-360S 的底盖铭牌](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=47) | [MID-360L 底面 · 官方线图](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360L/UM/20261013/Livox_Mid-360l_User_Manual_zh-cn.pdf#page=7) | Agras 底盖是接口所在面。普通 MID-360 拆解照中能看到底盖内面的导热胶。右图的铭牌确认了 MID-360S 的型号。 |
| 固定螺孔与密封边缘 | [Agras 开盖后的固定孔及密封边缘](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) | [普通 MID-360 底盖螺孔附近的树脂](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 开盖后的壳体边缘](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=47) | — | Agras 开盖照看到壳体周边的密封界面和固定孔。普通 MID-360 作者拍到了底盖螺孔附近的透明树脂。 |
| 拆下的零件总览 | [Agras 开盖后可见内部叠层](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=18) | [普通 MID-360 拆解零件合照](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 开盖实拍](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=47) | — | 普通 MID-360 拆解者把外壳、板卡、测距和扫描组件摆在同一张照片里。Agras 与 MID-360S 的认证相片按部件分开拍摄，本组选用两款的开盖照定位。 |

## 数字主板

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| 主板在壳内的位置 | [Agras 下层板在机内](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) | [普通 MID-360 下层板在机内](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 下层板在机内](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=47) | — | 用主板的大封装和四个固定区对齐。Agras 的壳边插座和胶带、普通 MID-360 的导热胶、MID-360S 的导热残留均保留在画面中。 |
| 主板 A 元件面 | [Agras 数字主板元件面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) | [普通 MID-360 主板元件面，红框来自作者](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 数字主板元件面](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=49) | — | 按板边和两个大封装对齐。普通 MID-360 拆解作者辨认为 Zynq XC7Z020 与配套存储。两张认证照可比较布局，各芯片料号仍待确认。 |
| 主板 A 背面 | [Agras 数字主板背面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=18) | [普通 MID-360 数字主板背面](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 数字主板背面](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=49) | — | 根据板边连接器和四角孔位对齐焊盘。部分测试点和焊位在三个样本中能对应，照片未给出电路网络。 |
| 主板连接器与排线 | [Agras 主板板边连接器](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=17) | [普通 MID-360 板边连接器近照](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 主板板边连接器](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=49) | — | 用板边连接器作为放大中心。可核对接口类型、连接位置与走线露出的部分。 |

## 上层板

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| B 板板对板连接器面 | [Agras B 板连接器面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=19) | [普通 MID-360 B 板连接器面](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S B 板连接器面](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=48) | — | 对齐两个长连接器、板边缺口及固定孔。三款都可查到相同的 PP002388.05 丝印。 |
| 沿接口往里看上层板元件面 | [Agras B 板元件面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=19) | [MID-360 B 板元件面](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S B 板元件面](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=48) | — | 三款都能看到两个大电感、中央磁件位置和邻近的控制芯片。普通 MID-360 拆解可读磁件 MNC H1631CA，并辨认出 SPINTROL 芯片。Agras 和 360S 照片的芯片丝印不足以核实到同料号。 |
| 上层板 TX/RX 测试点 | [Agras · PP002388.05 和 TX/RX 标记](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=19) | [MID-360 · PP002388.05 和 TX/RX 标记](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S · PP002388.05 和 TX/RX 标记](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=48) | — | 三款 B 板有相同丝印 PP002388.05，TX/RX 字样与一排探针点同样可见。这些是 PCB 上的标记，现有证据无法把它们定为以太网线对、UART 或某几个外部针脚。 |

## 收发与光路

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| 固定 ToF 收发器、透镜与盖片 | [Agras 测距组件透镜面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=20) | [普通 MID-360 测距组件透镜面](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 以正中的透镜对齐外形。普通 MID-360 作者将其辨认为固定 ToF 收发组件。Agras p20 外形一致；MID-360S 和 MID-360L 未见此层照片。 |
| 固定测距组件背面与接收电路 | [Agras 测距组件背面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=20) | [普通 MID-360 拆下的接收板电路面](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | Agras 的 p20 与 p21 拍到了组件背面及拆出的圆形接收板。普通 MID-360 接收板实拍可看到去盖后的电路布局。 |
| 接收板收光面和同版号 | [Agras 接收板收光面 · PP002397.06](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=21) | [普通 MID-360 接收板收光面 · PP002397.06](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 两块板都可读到 PP002397.06。图片将印字放到感光区下方。样本上的批次码不同。 |
| 接收板电路面 | [Agras 接收板电路面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=21) | [普通 MID-360 接收板电路面](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 两张图来自圆形板背面，普通版照片的电路面更清楚。Agras 照片保留了暗部和原始分辨率。 |
| 发射板与激光器 | [Agras 测距组件 · 发射板仍未单独拆出](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=20) | [普通 MID-360 发射板和激光发射器](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 有单独发射板照片。Agras 已取得的图中，发射板仍在测距组件里，左图显示的是可见的上表面。 |
| 发射板盖片 | [Agras 发射组件可见面](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=20) | [普通 MID-360 发射板对应盖片](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 作者拆下的对应盖片。Agras 照片可见总成外侧。 |
| 固定透镜和折转棱镜座 | [Agras 固定测距件的透镜](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=20) | [普通 MID-360 透镜与折转棱镜座](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 有拆出的镜片与棱镜座。Agras 这张图拍到透镜前面。 |
| 收发光路剖面 | — | [普通 MID-360 固定收发器 · 原作者示意](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 图为普通 MID-360 拆解作者根据实物绘制的光路，Agras 未见相同视角。 |
| 发射光路 | — | [普通 MID-360 发射 · 原作者示意](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 拆解作者的光路示意。 |
| 回波光路 | — | [普通 MID-360 接收 · 原作者示意](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 拆解作者的光路示意。 |

## 转子与编码器

| 部位 | Agras | MID-360 | MID-360S | MID-360L | 图像能说明什么 |
| --- | --- | --- | --- | --- | --- |
| 半球窗下的扫描头 | [Agras 保留光学窗的扫描头](https://fccid.io/SS3-T100A2411/Internal-Photos/Internal-Photos-8274575.pdf#page=16) | [普通 MID-360 揭开半球窗后的光机](https://fastriver.dev/2024/12/08/mid360-teardown/) | [MID-360S 保留光学窗的扫描头](https://fccid.io/2BFWS-LUBA3SH/Internal-Photos/SZCR2509004228AT-Appendix-InternalPhoto-part1-8960989.pdf#page=46) | — | Agras、360S 有罩内外观。普通 MID-360 已拆开罩壳，能看到棱镜组件，不同拍摄角度不能用于测量尺寸。 |
| 壳内转子和定子线圈 | — | [普通 MID-360 转子和线圈仍在外壳](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 本组只有普通 MID-360 拍到实际线圈和棱镜座。 |
| 拆出的扫描模组 | — | [普通 MID-360 的扫描总成](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 本组只有普通 MID-360 露出完整扫描模组，轴承未见逐件分解。 |
| 楔棱镜、环形定子与线圈 | — | [普通 MID-360 楔棱镜和线圈](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 能看到普通 MID-360 的中心楔棱镜与环形线圈。 |
| 上层旋转棱镜 | — | [普通 MID-360 上层棱镜及夹座](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 从上部座中分离了三角棱镜。 |
| 两组旋转件位置 | — | [普通 MID-360 两组转子 · 原作者示意](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 拆解作者用剖面示意标出了两组旋转件的位置。 |
| 环形角度编码器板 | — | [普通 MID-360 环形编码器板](https://fastriver.dev/2024/12/08/mid360-teardown/) | — | — | 普通 MID-360 的编码器 PCB 实拍。其他版本缺这一层的可信公开照片。各机照片均不足以定位 IMU 封装，MID-360L 官方规格确认内置 ICM40609。 |

