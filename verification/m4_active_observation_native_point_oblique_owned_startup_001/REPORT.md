# 原生图点选换视正式对照

**M4-ACTIVE-OBSERVATION-NATIVE-POINT-OBLIQUE-OWNED-STARTUP-001_BLOCKED**

新冷 Blender 4/5，冻结技术验收 3/5，已证拥有式进程退出 4/4。
原 A01 仅计一次。累计正式 Blender 5/6，累计实际业务 37 次，实际制图 10 张。原批冻结评分 0/6 保留。上次恢复仅派发一次驱动，退出码 1，Blender、业务和制图均为零。

| 槽 | 实际关闭 | 首层点 | 背景 | 斜视结论 | 同面点 | 未知点 | 业务 | 制图 | 执行秒 |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| B01 | closed | 3 | 1 | observed_same_surface | 3 | 0 | 9 | 4 | 17.47 |
| B02 | closed | 3 | 1 | observed_same_surface | 3 | 0 | 9 | 4 | 19.28 |
| A02 | closed | 3 | 1 | baseline_refused | 0 | 0 | 9 | 1 | 9.757 |
| A03 | started_or_reserved | — | — | — | — | — | 1 | 0 | 3.124 |
| B03 | not_started | — | — | — | — | — | — | — | — |

点号对应原释放顺序。斜视图用几何着色，原生图保留实际材质外观。

| 槽 | 点号 | 原首层 | 斜视结果 | 角度° | 原因 |
| --- | ---: | --- | --- | ---: | --- |
| B01 | 1 | unique | observed_same_surface | 45.0 | — |
| B01 | 2 | unique | observed_same_surface | 45.0 | — |
| B01 | 3 | background | background_unknown | — | background_pixel |
| B01 | 4 | unique | observed_same_surface | 45.0 | — |
| B02 | 1 | unique | observed_same_surface | 45.0 | — |
| B02 | 2 | unique | observed_same_surface | 45.0 | — |
| B02 | 3 | background | background_unknown | — | background_pixel |
| B02 | 4 | unique | observed_same_surface | 45.0 | — |
| A02 | 1 | unique | baseline_no_per_point_side_mode | — | — |
| A02 | 2 | unique | baseline_no_per_point_side_mode | — | — |
| A02 | 3 | background | baseline_no_per_point_side_mode | — | — |
| A02 | 4 | unique | baseline_no_per_point_side_mode | — | — |

模型、构建、安装、新资产、现场资格、替补和新增 API 均为零。
历史回放单列。只用正式原图、首交和离散像素判断当前同一表面。完整线包及几何留在本机。

首个阻断为 A03 的已启用序列编辑器触发原生外观保护，首包未出图。


## 实际同点换视与孔板阻断

B01 开放角色的三个首层点均在 45° 斜图上核回同一连续表面点。
B02 的两个近处挡片点和一个外露皮肤点也均通过。挡片后的表面可见性仍保留未知。
B02 的两个不同像素各自通过首交和像素归属复核，领取的是同一张已登记的斜图。
两候选槽各有三个冷点的斜图回包，分别产生三个和两个不同帧凭据，暖读零新构图。
两候选槽各一个背景点均诚实未知。
A02 的三个真实原生首层和一个背景均复核通过，保留基线实际斜视拒绝。

A03 在首个正式原生图调用返回 native_appearance_image_pipeline_unsupported。
公开回包、生产回包和宿主原回复一致。渲染与光栅预留均为零。Blender、生产服务和 Thin 各退出 0，
驱动因原生首包失败退出 1，进程树无残留。缺少首图后的捕获和点查是后续评分失配。
没有实际取得孔板点查或候选封闭未知的正式结果。B03 未派发。

只读保存数据复核确认，孔板的场景启用了现有序列编辑器，触发原生外观入口的保护条件。
