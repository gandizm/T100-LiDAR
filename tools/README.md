# 点云网页与离线分析

网页用于独立雷达台架。可以在同一屏观察点云、有效点数、姿态和温度，分开切换 ROI 与工作状态，并按工作模式和温度保存陀螺标定。驱动的 ROS 2 快速开始见 [main](https://github.com/gandizm/T100-LiDAR/tree/main)。

## 启动网页

需要 Python 3.11 和 Git。基础接收与网页使用 Python 标准库及仓库内固定版本的 sdcnm 子模块。

```bash
git clone --branch research --recurse-submodules https://github.com/gandizm/T100-LiDAR.git agras-research
cd agras-research
python tools/live_point_cloud.py
```

浏览器打开 `http://127.0.0.1:18766/`。雷达源地址默认 `192.168.1.10`，点云和 IMU 分别使用 UDP 60001 和 60003。启动时程序也会轮询设备状态。建议单独运行网页或 ROS 接收器，以免争用本机端口。存盘目录默认为 `captures/web_recordings/`，可用 `--capture-dir` 指定。网页补偿可独立切换，设备端合并写入使用单独的入口。温度、设备端零偏和采集工况的关系见 [IMU 实验](../topics/imu.md)。

## 在已有数据上复算

| 工具 | 输入与用途 |
| --- | --- |
| [verify_timing.py](../evidence/verify_timing.py) | 随仓库公开的时间戳表。Python 标准库即可复算，不需要雷达。 |
| [audit_t100_captures.py](audit_t100_captures.py) | 本地 PCAP 的帧、控制应答、时钟类型和时间戳。可加 `--sync`。 |
| [analyze_imu_calibration.py](analyze_imu_calibration.py) | 本地 PCAP 的惯性数据、静止筛选及零偏估算。 |
| [analyze_trajectory.py](analyze_trajectory.py) | 同场景 PCAP 的扫描轨迹与回访，依赖 NumPy 和 SciPy。 |
| [analyze_bench.py](analyze_bench.py) | 历史台架采集目录的包率、频谱和绘图，依赖 NumPy、SciPy 和 Matplotlib。 |

```bash
python evidence/verify_timing.py
python tools/audit_t100_captures.py --help
python tools/analyze_imu_calibration.py --help
```
