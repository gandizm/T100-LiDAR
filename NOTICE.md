# 来源与许可

| 范围 | 来源与许可 |
| --- | --- |
| Agras ROS 2 节点及启动、构建文件 | 来自 gandizm/T100-LiDAR 的原生 C++ 兼容驱动，原提交 c131dc1。该包声明采用 T100 Non-Commercial License 1.0。 |
| CustomMsg、CustomPoint 消息接口 | Livox ROS Driver 2，Copyright (c) 2022 Livox，MIT 许可。 |
| 协议基础 | sdcnm/T100-LiDAR 提供 Agras 数据包和控制协议的公开实现。根目录保留 sdcnm 的原始非商业许可。 |
| 独立对照 | AkiyamaYukina 的 C++、ROS 2 和 FAST-LIO 工程作为研究对照，原工程采用 GPL-2.0。 |

本次整理将既有 C++ 兼容驱动提升至仓库根目录，统一节点和启动文件的台架默认地址与被动接收行为，共用两种历史启动名的实现，并在安装目录附带许可文件。项目原创 C++ 驱动、构建文件及新增说明由 gandizm 按根目录非商业条款提供。Livox 消息保留其 MIT 许可。

[本仓库原生节点的来源提交](https://github.com/gandizm/T100-LiDAR/tree/c131dc1ac2c2185b54f6726ad91d7f27e4467c27/ros2/livox_ros_driver2) · [sdcnm 固定版本](https://github.com/sdcnm/T100-LiDAR/tree/7e0aa6ad1ee3c70ca1c11a704b24db6245aecbff) · [AkiyamaYukina 固定版本](https://github.com/AkiyamaYukina/mid360_agras_t100_lidar_driver/tree/2669053d7fb615bfea22bc39a3a37c83edb14f54) · [Livox 消息定义](https://github.com/Livox-SDK/livox_ros_driver2/tree/21445540f0d100dc86a7e6df312dd70bbdb4afdf/msg) · [非商业许可](LICENSE) · [Livox MIT 许可](licenses/Livox-MIT.txt)
