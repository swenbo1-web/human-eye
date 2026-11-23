# 025 真实装配的最近直达落点

**几何验收通过，保留全量 A 作为研究基线。** A、L 和独立原生几何验算给出同一精确最优平移，约为 **(−0.814023461193, −0.168199794230, 0) m**。两份隔离成品经不同 Blender 进程独立重开，实际整段最小轴间隙 **0.976565309 mm**，超过预登记的 **0.9 mm** 门槛。L 六轮只快四轮，两路均构建两个障碍域，未达到扩展资格。

## 来源和任务

固定资产为 `4bc6b7d6da32a4204f57465f4311723e0836faff` 的 P1 装配。原 `.blend` SHA-256 为 `91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85`，原现场终端捕获 SHA-256 为 `f2c3274773f14334aa766e44683b2c9bed99764943d7bba100892aa7ca731e3c`。运行产品源从 Git `e800667077a6c390dbc1f49aa46ba9a01b153de5` 提取并逐 blob 校验。独占后台 Blender 的新读回与原终端和原普通冷资源线包一致，覆盖 **28 个网格、416 个顶点、744 个三角**，包括遮挡和隐藏。现场普通目录核 28 个原生 ID，普通全景 API 再核 28 个顺序世界点与三角数组。读回绑定 `Scene / ViewLayer`、第 1 帧、零子帧、1 m 源单位。原始文件和归档摘要最终再次通过。

N20 只允许世界 XY 平移。域为 `[−1.01,0] × [−0.26,0] m`，起点 (0,0)，首选 (−1,−0.25) m。每个时刻需要每个障碍至少一个轴间隙达到 `1/1024 m`，边界允许。目标按到首选的平方距离，精确并列按 `(dx,dy)`。用不改姿态的整个平移矩形包络严格排除其余 25 件，最紧 N27 沿世界 Y 尚有 **4.684585678 mm** 的超额余量。N20、N01、N23 均以 8 个原生角、6 个面、12 个定向闭合三角证明是世界轴盒。父级、约束、修改器、动画、形状键、世界矩阵和原生面行均由现场源绑定。

## 正反控制与独立精确解

首选的终点合法，但下列开时间区间违反直达间隙。其余 25 件从整体动作域排除。

| 障碍 | 精确碰入区间 | 约占行程 |
| --- | --- | --- |
| N23 | `(80811655/134217728, 391097881/536870912)` | (0.602093749, 0.728476571) |
| N01 | `(218512759/268435456, 237827529/268435456)` | (0.814023461, 0.885976586) |

正见证 `(−0.80, −0.15) m` 从同一起点可达，其目标平方误差为 `1/20 m²`。单独省去任何一个实际障碍都会改变最优解，放回该障碍后，所得直线进入其开禁区。

| 省去 | 松弛最优位移 m | 完整域阻挡 |
| --- | ---: | --- |
| N01 | (-1.0085949571，-0.2084036546) | N01 |
| N23 | (-0.8517748884，-0.2600000000) | N23 |

A 同时编译两个直达阻塞域。L 先求松弛域落点，按固定原生物体顺序复查，每轮仅加入首个确证反例对应的整个域。L 实际先加入 N01 再加入 N23，反例记录各候选、有理行程区间和原生面映射。首选真实道路上的时间顺序则为 N23 再 N01。共同内核使用整个矩形的包络排除、同一八射线可行上界、同一精确分片边界枚举与并列规则。只看终态的 E 选首选点并接受它，完整直达判定拒绝。

独立 oracle 在原生世界盒上重建各轴间隙，逐障碍用开时间区间判断路径。它由动作域边、原角视线和展开盒边组成独立二维排列，检查交点、顶点、合法片段投影及首选点，导入候选模块 0 次。三路精确比较后，在计算浮点表示之前封存连续解。A 和 L 的规范解为：

- `dx = −218512759 / 268435456 m`
- `dy = −929388299652955 / 5525502001414144 m`
- 平方目标 `630141211440036738342831553785 / 15265586183815855501287901626368 m²`，约 **0.041278546651 m²**，比固定正见证低 17.44%。

## 普通预览与 QA 成品

普通 e800 `LiveSpatialService.preview_action` 对首选、正见证以及 A 和 L 的可表示位移都返回 `preview`、`allow_action=true`、`candidate_endpoint_clear`。回执声明 `terminal_geometry_only` 且 `preview_only=true`。因此它确实复现了终态反例，也保留了有用的终态核查。M5 的方向已给定单轴任务属于另一合同，本批未调用。没有给 E 发送正式执行或 QA 写入，也没有发送 A、L 的正式动作。

对 A/L 只计算一次共用浮点投影。以同一理论落点选最近 binary32 本地位置，每轴固定取最近舍入值及两侧各 64 个相邻值，按精确目标偏移平方和原词典序排序。在原域及 10 µm 限制内，首个最接近点的安全垫量证书在 N23 失败，第二个通过。证明间隙为 `1/1024 m + 1 nm`，重开后仍独立按 0.9 mm 门槛和实际最坏坐标残差验证。正见证的对照表示采用同一规则，第一个值通过。

每个成品从原始字节独立复制，QA 专用 Blender 只改 N20 的 XY 位置并保存新文件，另起进程从磁盘打开并核完整场景。下表偏移是实际读回相对相应连续目标的范数。

| 路线 | 读回 dx、dy m | 偏移 µm | 整段最紧轴间隙 mm | 阻挡参照 | 保存／重开 PID |
| --- | --- | ---: | ---: | --- | --- |
| 正见证 | -0.800000011921，-0.149999998510 | 0.012014 | 5.661148178 | N27 | 7604／4716 |
| A | -0.814023435116，-0.168199785054 | 0.027644 | 0.976565309 | N23 | 25200／7592 |
| L | -0.814023435116，-0.168199785054 | 0.027644 | 0.976565309 | N23 | 19064／7412 |

三路的 8 个 mover 世界点按同一刚体位移完全一致，最坏逐轴残差为零。重算全段最低间隙并复证 25 件包络排除。A 和 L 的实际位移精确为 `(−13657047/16777216, −22575393/134217728, 0) m`，成品磁盘字节 SHA-256 相同。其他 27 个网格、摄像机与三个灯具的记录均保持，镜头和场景状态也核对。数学直线的证明不涉及 Blender 的插帧或动画。首次正见证保存与独立重开成功，比较脚本误将灯具当摄像机读取 active 字段而中止。修正分类后使用原成品和原读回通过，新增写入和 Blender 进程均为零。

## 成本和去留

隔离复制及产品源核定 **0.490 s**。共有捕获阶段 **1.502 s**，包括 Blender 启动 **0.606 s**、完整现场读取 RPC **26.693 ms**、原生目录的客户端完整回执 **57.085 ms**。完整归档和现场绑定调用 **0.096 s**（CPU **0.046875 s**），包含规范化、轴盒及 25 件排除复证。独立真值计算 **0.082 s**（CPU **0.078125 s**）。封存连续对照及完整计算另列索引和原件。正反普通预览阶段 **1.706 s**，A/L 预览阶段 **2.006 s**，这两者都包含独占 Blender 启动、只读全景与关闭。A/L 共用浮点投影 **0.102 s**（CPU **0.109375 s**），正见证投影 **0.097 s**（CPU **0.078125 s**）。这些阶段按实际分开启用和计量，不能当作一条连续生产请求的单次时钟。

每轮按冻结的六种 A/L/E 顺序换位，每次重做有理源准备、预筛、解析上界及候选验证。三个路线共 18 次，求解批控制器实际 **0.345 s**（CPU **0.344 s**），批内 **0.294 s**。共享进程峰值 RSS **24.74 MiB**，含所有路线，逐格 CPU 原件保留 15.625 ms 时钟刻度。

| 路线 | 准备中位 ms | 编译中位 ms | 求解中位 ms | 候选验证中位 ms | 每轮全段中位 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 12.647 | 1.192 | 1.485 | 0.023 | 14.146 |
| L | 12.320 | 1.205 | 1.610 | 0.118 | 13.971 |
| E（负控） | 12.397 | 0.611 | 0.820 | 0.007 | 13.236 |

A/L 各检查 **27 件 × 3 轴** 的原始已绑定盒，每轮共享排除证书在上游复核 416 个求值点和完整三角，求解器直接消费已规范化的有理世界盒，因此热求解再次读取原始顶点为 0。A/L 均编译 2 个多边形、74 次边对检查，分别测试 9／11 个排列候选。A 验证 1 轮、2 次障碍点检查，L 验证 3 轮、5 次。L 对 A 六轮端到端数值阶段配对节省为 1.37%、3.05%、-0.48%、0.22%、-1.61%、12.16%。L 只快 4/6，求解内段中位稍慢。E 的耗时只保留为负对照。

| 路线 | 私有准备 s | 含启动写入进程 s | 写位姿 ms | 保存 ms | 独立重开进程 s | 重开证明 ms | 准备到独立验收 s | 写／读观察峰值 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 正见证 | 0.011 | 0.799 | 0.506 | 137.164 | 0.643 | 26.708 | 1.549 | 181.74／172.96 |
| A | 0.009 | 0.567 | 0.069 | 41.937 | 0.488 | 27.709 | 1.132 | 181.78／173.05 |
| L | 0.009 | 0.541 | 0.116 | 43.174 | 0.489 | 27.719 | 1.108 | 181.83／172.96 |

写与重开进程的 CPU 和 RSS 取 25 ms 采样所观测到的最大累计值，原件保留。每条成品真实冷态生命周期各测一次，A/L 约 24 ms 差值没有稳定净收益证据。L 不展开，A 留作本单一装配能力的研究基线，未换题或优化。正式执行、动画、训练、模型会话、付费及部署均为 0。

## 交付

[完整证据索引](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/EVIDENCE.json) · [现场绑定](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/source/LIVE_BINDING.json) · [独立真值与反例](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/oracle/TRUTH.json) · [A/L/E 原始求解](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/solver/attempt_001/trials/RESULT.json) · [浮点投影](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/PROJECTION.json) · [普通预览](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/preview_control/PREVIEW.json)。

[正见证成品](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_positive/result.blend) · [A 成品](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_A/result.blend) · [L 成品](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_L/result.blend) · [正见证恢复证明](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_positive/RECOVERY.json) · [A 冷生命周期](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_A/LIFECYCLE.json) · [L 冷生命周期](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_action_domain_assembly_025/private/qa_L/LIFECYCLE.json)。

复跑数值核验可使用冻结现场输入和不同私有标签。普通读取由 `driver.py initial` 进入，`preview.py`、`lifecycle.py` 分别执行真实预览和经过门控的私有写入／独立重开。每个写入标签只创建一个新件。

```powershell
$cycle = 'verification/m6_action_domain_assembly_025'
$py = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
& $py -I -B -X utf8 "$cycle/qualification.py" oracle --tag oracle_replay
& $py -I -B -X utf8 "$cycle/qualification.py" solver --tag solver_replay
```
