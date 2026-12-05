# 081 Artec 当前稿的 M4 到 M6 只读交接

**BLOCKED**。主线标准原生入口未能给权威当前稿签发照片。一次正式生产会话正常退出。原始全量网格、显示、相机和保存文件均复核恢复或保持一致。

| 实测条件 | 实际生产回包 | 产物 |
| --- | --- | --- |
| 原 Workbench、已有 1440² 正交相机 | `native_appearance_render_configuration_unsupported` | 0 图 |
| 077 同正面姿态的临时正交相机、Eevee、960² | `native_appearance_geometry_budget` | 0 图 |
| 错误登记帧控制 | `registered_frame_pick_frame_not_registered_or_expired` | 0 点 |
| 直接请求已知源面、未提供量测事实 | `source_region requested_facts must be [surface_proximity]` | 0 区域引用 |

真实完整场景有 150,002 个顶点、300,000 个三角。安装的原生入口上限为 65,536 个顶点和 131,072 个面。960² 已在像素上限内，仍然触及完整场景几何上限。测试保留全量显示和原有有序网格。

M6 既有 Workbench 参考图及两个归档工程点仍可独立复算。本轮 M4 的父帧、登记首层点和原生子图均未签发，斜视未派发。本轮只有原始和临时光学条件下的实际拒绝证据。

首次启动在读取已装宿主源码路径时退出，业务为零。只修复实验路径取证并复用同一只读副本。两次 Blender 进程启动，实测 4 次公开业务、2 次实际宿主往返、0 次原生渲染、0 次保存或模型调用。

[脱敏结果](RESULT.json)
