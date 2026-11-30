# 桌面发行记录

## 主动观察集成版

本次真实 Blender 验收使用 `9.7.2+m4activeobservationdesktopintegration001`。其 147 件运行源码的 SHA-256 为 `f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775`，wheel 的 SHA-256 为 `8f06d9e3c3fbc858f5cd6b1ed1d73805aa7ada353db8c946b90beee9217b4678`。它集成了任务文字定焦、遮挡换视和同帧定位图，也保留了已注册桌面版 `9.7.2+k049ne002mm006` 的最近物入口和具名距离毫米显示。发布核对时，以实际客户端状态查询返回的发行身份为准。[桌面集成验收](https://github.com/swenbo1-web/human-eye/blob/605faeeb87c81e95e62b30fb895f964abc52e20f/verification/m4_active_observation_desktop_integration_001/REPORT.md)

## 2026-11-28 桌面基线

2026-11-28 以当时的桌面 MCP、已安装文件和原 wheel 核对以下身份。复现该发行版使用对应提交的构建步骤。[历史构建说明](https://github.com/swenbo1-web/human-eye/blob/d2c054c533ea513ad2e2a03f846d43f7a3d4a73c/docs/DEVELOPMENT.md)

| 项目 | 已核对的值 |
| --- | --- |
| Python 发行版本 | `9.7.2+k049final` |
| 插件基础版本 | `9.7.2` |
| 实现修订 | `v26-surface-scan-pair-cache-20261112` |
| 运行源码 | 145 份 Python 文件 |
| 运行源码摘要（SHA-256） | `7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c` |
| 桌面 wheel（SHA-256） | `308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964` |

桌面安装验收中，真实 Blender 场景的 11 个候选均取得有效量测，最近的 `Peer_000` 为 3.000006 毫米。迁移后的 `UserPromptSubmit` 命令也在该场景返回了空间概览。切换时五条项目 Hook 标记为 `modified`，自动触发取决于使用者的宿主审阅状态。

## 已交付的几何内核

本版对满足工作预算的表面对采用 R3 路径，在超出其保守预算等条件下分派到已交付的 032 求解器。两条路径都使用当前网格，并返回本次量测的有效性和证据。专项中的候选对比、计时原件及未发布实现可按固定提交复查。[049 验收](https://github.com/swenbo1-web/human-eye/blob/5ac2d1815b86eaeef27dbacf148a54ddcc1537e7/verification/m6_r3_final_replacement_049/REPORT.md)

## 历史验收

M1–M5 的模块分工、选区传输、联合观察与量测的原始验收均可按实验批次追溯。032 接入后的整版验收也有独立记录。[M1–M5 阶段记录](https://github.com/swenbo1-web/human-eye/blob/9f6cf33c36b523b07b16f12ee73376628c3d573c/docs/M1_M5_PROGRESS_AND_NEXT_PLAN_20261115.md) · [b32g 整版验收](https://github.com/swenbo1-web/human-eye/tree/c55442993a86bdaea4b4e9f4875b552765c79d16/verification/b32g_whole_release_acceptance_001)

2026-11-03 及更早的主线快照保留当时的报告、判定、发布脚本和接口说明。查询早期 M1–M5 验收时，请按报告记载的产品版本和运行范围解释结果。[旧主线文档目录](https://github.com/swenbo1-web/human-eye/tree/8eace8bb9ca20d647007bc384e14d10fe3fb2c0d/docs) · [旧主线验证目录](https://github.com/swenbo1-web/human-eye/tree/8eace8bb9ca20d647007bc384e14d10fe3fb2c0d/verification)
