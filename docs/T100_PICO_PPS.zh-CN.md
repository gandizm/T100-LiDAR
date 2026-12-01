# T100 雷达 PPS 台架测试

本机连接器上 PPS 和 UART 的接收触点仍待确认。下文保留台架接法、工具的适用条件及原始结果。已实机复现的授时路径在 [Ethernet PTP 记录](T100_TRAJECTORY_TIME.zh-CN.md#ethernet-ptp-和原始时间戳)。

使用第一代 Raspberry Pi Pico（RP2040）、一根 USB 数据线、两根信号线和一颗 1 kΩ 电阻。雷达仍用原有电源和网线。

| Pico 引脚 | 雷达侧 |
| --- | --- |
| 第 3 脚 GND | 已确认的雷达电源负极 |
| 第 4 脚 GP2 | 串 1 kΩ 到核对过的 A4（上游将其标为 3.3 V PPS 输入） |

**A5、A8、A9 在首次测试留空。** A5、A9 用途未知。A8 仅在另行确认它的方向、电平和接收协议后，才考虑接 Pico 的第 6 脚 GP4（UART TX）。[T100 上游接线说明](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver#接线和供电) · [Pico 引脚图](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html)

1. 雷达和 Pico 断电。确定当前 Type-C 插头的 A 面朝向，并检查 A4 与现用电源正极、负极没有短接。普通 Type-C 板上 A4 可能并入 VBUS。
2. Pico 保持断开，单独给雷达上电。用直流电压档量 A4 对雷达负极。若超过 3.3 V、出现负压，或 A 面与板子走线无法确认，先只做 USB 验证。网线能通无法确认 PPS 引脚朝向。
3. 雷达再次断电，按表接线。按住 Pico 的 BOOTSEL，再用 USB 连电脑，出现 `RPI-RP2` 后松手。雷达的供电留在原回路，Pico 由电脑 USB 供电。电脑把 UF2 复制到板上，然后从 USB 串口接管，Pico 启动时 GP2、GP4 都是高阻。

## 电脑端

需要正在接收原始点云、IMU 的本地 viewer 和 pyserial。结束或拔去 Pico 前，记录信号撤除后的雷达时基。脚本通过 viewer 录包和 USB 串口控制 Pico，探测期间只被动接收雷达 UDP 数据。

```powershell
python -B tools/run_t100_pps_pico.py
python -B tools/run_t100_pps_pico.py --run PPS --seconds 10 --output G:/CodexResearch/t100_live_bench/pps_trial_01
```

第二条命令在核对接线后运行。默认收集四秒基线、十个 1 Hz 脉冲（高电平 100 ms）和四秒撤除后的数据。输出含三份 PCAP 和 USB 边沿/应答日志。脉冲结束后 GP2 回到高阻。若点云和 IMU 都留在启动时钟 `time_type=0`，只能说明未观测到时基切换。单独 PPS 没有提供 UTC 整秒。

`--run WEAK` 从头到尾把 GP2 保持为输入。先关闭上下拉并做约两秒数字采样，只有采样值全低才试用芯片内部弱上拉、下拉。日志会记录低到高是否实际达到 Pico 的数字输入阈值，以及雷达两路数据的时基。这个检查无法测量 A4 的实际电压或确认雷达端已经接受 PPS。弱上拉拉不动时，本次没有验证 PPS。

`--observe` 只读取 GP2，不输出信号。`--run DIRECT` 同样先监听，稳定低才开始，以 RP2040 最低驱动档拉高。每次升沿约 2 µs 后读回电平，读不到高立即停，低电平阶段关闭输出驱动。脚本在停机后继续收完 PCAP。读回结果表示 Pico 侧是否识别出数字高电平，实际电流、电压和雷达是否接收均需相应的测量或记录来判断。

`--run GPS` 需要已经核对的额外 UART 信号通路，发送与边沿对应的模拟 GPRMC（9600 8N1）。判断依据为两路数据都出现 `time_type=2`，时间戳与输入 UTC 对应，并检查连续性和撤除后的行为。电脑时钟模拟了 GPS 时间，仅用于台架功能验证。

测试 **A8=PPS、A5=GPS 报文** 这一组合时，第 4 脚 GP2 接 A8，第 6 脚 GP4（UART1 TX）接 A5，第 3 脚 GND 和雷达电源负极共地。GPS 模式会检查两路空闲状态和 GPIO 电平读回，随后每次 PPS 上升沿约 150 ms 后发送一条 GPRMC，并通过 USB 记录发送的 UTC、报文校验和及延时。测试结束后两路恢复高阻。

## 本机记录（2026-11-27）

| 雷达引脚 | Pico 侧读回 | 雷达数据 |
| --- | --- | --- |
| A4 | 弱上拉 10 次均未抬到数字高电平；直连最低驱动第一次读回仍低，随即恢复高阻 | 两路 `time_type=0`；点云包间隔从 480.00 µs 变为 319.68 µs，发生在停止输出约 11.7 s 后 |
| A8 | 第一次监听 2,200 次采样中看到 214 次变化；后续两段边沿采集和一次复测保持低。直连测量记录 10 个相隔约 1 s 的起沿；结束回到高阻 | 前、中、后三段点云和 IMU 时基均为 `time_type=0`；仅测试秒脉冲 |
| A5 | 2,200 次空闲采样全低。直连记录 10 个起沿，周期为 999,998–1,000,002 µs，结束回到高阻 | 前、中、后三段两路时基均为 `time_type=0`。无时间戳倒退、重复或大于 100 ms 的间隔。点云包间隔为 480 µs |

[A4 直连日志](G:/CodexResearch/t100_live_bench/rp2040_tools/a4_direct_20261127_010407/fixture_probe.json) · [A8 监听记录](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_trace_20261127_010756.json) · [A8 直连日志](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_direct_20261127_010839/fixture_probe.json) · [A5 直连日志](G:/CodexResearch/t100_live_bench/rp2040_tools/a5_direct_20261127_011128/fixture_probe.json) · [A5 时间戳对比](G:/CodexResearch/t100_live_bench/rp2040_tools/a5_direct_20261127_011128/timing_comparison.json)

### GP2→A8 送 PPS，GP4→A5 送 UTC GPRMC

最初的高阻检查中 A8 有跳变。复测在约 2.2 s 窗口内不加偏置有 128 个边沿，内部弱下拉时为 0 个，A5 的 2,200 个空闲采样为低。Pico 固件用其内部弱下拉保持 PPS 的低电平，并检查每个起沿。UART1 使用 9600、8N1。有效试验内 Pico 读回 20 个 PPS 起沿，并发出 20 条模拟 GPRMC。逐条检查了 UTC 秒和校验和，UART 报文在对应 PPS 后 150.179–150.468 ms 开始发送。

| 录制阶段 | 点云包 | IMU 包 | 报文时基 |
| --- | ---: | ---: | --- |
| 发送前 | 8,302 | 797 | 两路均为 `0` |
| 发送窗口（约 25 s） | 52,074 | 5,000 | 两路均为 `0` |
| 撤除后 | 8,314 | 799 | 两路均为 `0` |

点云和 IMU 的时间戳继续从雷达启动时间增长，未切到 Unix UTC。三个窗口内两路都没有倒退、重复或超过 100 ms 的间隔。点云的设备包间隔中位数是 480 µs，IMU 在发送窗口内约 4.974 ms。本次接法、时序及报文未触发可观测的 GPS 授时。Pico 已撤除信号并回到 `IDLE`。

[信号线测量](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_a5_line_precheck_20261127_011707.json) · [PPS 与 RMC 日志](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_pps_a5_rmc_20261127_011828/fixture_probe.json) · [实际时间戳对比](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_pps_a5_rmc_20261127_011828/timing_comparison.json) · [测试窗口 PCAP](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_pps_a5_rmc_20261127_011828/during.pcap)

### 接收路径的证据缺口

A8 在高阻时的 63 个相邻上升沿间隔为 18.911–20.323 ms，中位数 19.997 ms，约 50 Hz。加 Pico 内部弱下拉即消失，符合高阻线路受耦合的表现，干扰来源尚未确认。这份记录没有显示 1 Hz 输入。根据每条 RMC 的发送延时与字节串行化时间倒推，记录的 PPS 目标 UTC 秒到实际起沿加 USB 回传延时的合计约为 4.5–6.3 ms。这个估算只覆盖 Pico 和主机一侧。

失败试验缺少雷达侧对两个输入的独立确认。GP2 的数字读回不含传感器接收端的电平、阈值或到达记录，GP4 的 UART 发送记录也无法证明 A5 是雷达的 UART RX，或对应固件接受 GPRMC 及这个起沿关系。两份公开接线图对 PPS 和 GPS 脚的定义冲突，且较新的图明确将 A8 的 GPS 报文功能记为未验证。要定位具体故障，优先确认雷达端的连接器方向和两信号在接收端的实际波形，再用本机模块的原配线束资料或固件确认授时传输方式。已有网络 PTP 试验给出单独的同步路径，两路已实测切换到 `time_type=1`，同时记录了切入期间短暂的纪元滞后与点云回退。

较早的接线图把 A5 标作 GPS 脉冲，没有指明 `9600 8N1` 的串口接收。AkiyamaYukina 的台架资料则把 A5 列为用途未确认，并把 A8 标为待验证的 GPS 报文入口。`GP4→A5` 发送 UART 的组合来自试验假设，接收协议仍待证据。 [较早接线图转录](D:/ROBOCON/references/T100-LiDAR/README.md:82) · [上游台架引脚描述](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver#接线和供电)

PPS 试验开始前，点云和 IMU 已处在 `time_type=0`。开始发送后以及结束后两路也都保持启动计时。原配激光雷达线束 `YC.XC.XX001498.06` 的公开实物照片显示接头有 `UP` 方向标记。现有照片和目录没有接点电气图，无法单凭外壳方向核实转接板上 A5、A8 对应的实际信号。 [三段授时状态记录](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_pps_a5_rmc_20261127_011828/timing_comparison.json) · [原配线束图片](https://nuwayag.com/products/laser-radar-signal-cable-t100) · [线束料号](https://hnvuxs.com/interactive-parts-diagram/)

若母座转接板与雷达之间用了普通 C-to-C 线，即使转接板引出了全部 24 针，信号仍会受那根线的实际走线影响。USB-IF 表 3-10 的全功能线在两个插头之间将 `A8/SBU1` 连到对端 `B8/SBU2`，`B8` 连到对端 `A8`。表 3-11 的 USB 2.0 C-to-C 线两根 SBU 都悬空。插头翻面也会改变落到母座哪一侧，`A5` 一侧则涉及 CC 接点。上游台架报告还指出，电源和以太网在插头翻面后仍可工作。网口通了依然无法确认授时信号落脚。本机用线及实际接点对应没有通断记录。这提供了一个可定位的物理断点，适合用断电的转接板和线束做端到端通断检查。 [USB-IF Type-C 规范表 3-10、3-11](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf#page=75) · [T100 上游接线说明](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver#接线和供电)

上游研究提到的 A4 在普通 USB-C 规范里属于 VBUS。表 3-10 和 3-11 都要求标准插头内部并接 VBUS 触点。如果本机连接经过标准 C-to-C 线，转接板的 A4 也有可能通过线内并接触点接到其他电路。此前拉高后仍读到低的结果只证明 Pico 侧没达到数字高电平，实际原因还需要独立确认。 [USB-IF Type-C 母座表](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf#page=68) · [A4 已有实测](G:/CodexResearch/t100_live_bench/rp2040_tools/a4_direct_20261127_010407/fixture_probe.json)

按 Pico 串口记录离线复核了 20 条 RMC。报文校验和、经纬度格式、状态标记和配对的 UTC 秒都通过检查，发送源码附加 CRLF。报文带 `posMode`，采用未带 `navStatus` 的 RMC 字段布局。`navStatus` 是 NMEA 4.10 起增加的字段。T100 接收器接受的具体 NMEA 版本和字段布局仍未知。 [Pico 报文检查](G:/CodexResearch/t100_live_bench/oem_20261127/upstream_packages/pico_transmitted_rmc_format_audit.json) · [u-blox RMC 字段说明](https://content.u-blox.com/sites/default/files/documents/u-blox-M10-SPG-5.30_InterfaceDescription_UBXDOC-304424225-20395.pdf)

[PPS 信号路径记录](G:/CodexResearch/t100_live_bench/rp2040_tools/a8_pps_a5_rmc_20261127_011828/pps_signal_path_evidence.json) · [T100 PTP 实测](T100_TRAJECTORY_TIME.zh-CN.md#ethernet-ptp-和原始时间戳)
