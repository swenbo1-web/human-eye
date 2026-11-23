# M6 029 · 单见证投影独立复核

**重载收益成立。029 达到原隔离现场门槛。暂缓 M3 接入，先修复复核中新发现的工作预算回归。** 实施提交为 `fd6ef0ac623a98761a5503029b3580e762c7ab9e`，隔离产品基线为 `ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6`。A 是当前精确基线，O 是 024 排序候选，D 是本批投影候选。[029 实施报告](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_witness_projection_029/REPORT.md)

## 收益和适用范围

| 负载 | A / O / D 暖请求中位 | D 对 A 的逐轮配对收益 | 窄相调用 A → D |
| --- | ---: | ---: | ---: |
| 独立装配 `Obj_014 → Obj_003` | 157.59 / 158.53 / 73.60 ms | 缩短 53.30%，6/6 更快 | 972 → 90 |
| Peer 重例 | 1,825.54 / 1,883.64 / 527.74 ms | 缩短 70.96%，6/6 更快 | 7,324 → 252 |
| 024 开发重例 | 263.03 / 137.73 / 242.19 ms | 缩短 7.28% | 1,324 → 1,192 |

独立装配冷启动到真实回执的配对中位缩短 5.01%。两组轻载没有实际计算新投影，配对中位分别慢 0.54% 和 3.15%，仍有较慢的单轮。开发例 D 对 O 慢 76.76%，主要因为现行本地位宽限制拒绝大部分方向或乘积。保留该差异，避免在这轮引入资产特例或扩大数值上限。[暖测原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_witness_projection_029/private/runs/warm_02/RESULTS.json) · [冷测原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_witness_projection_029/private/runs/cold_01/RESULTS.json)

独立读回核对 6,043 份原件、225,517,517 字节，复算 90 次正式暖请求、9 次缓存控制和 45 次冷请求。审核八例精确核验口径与实际源码，独立装配真值覆盖 294,272 个原三角对，保留规范行 `[16,24]` 和 12 个等距对。投影只在严格大于当前精确上界时排除，等距时继续原精确路径。实施者另提供实际进程及回执。复核未重启 Blender，历史三臂各一项旧 mock 失败和真实客户端运行中取消未运行的记录保留。[原件索引](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_witness_projection_029/private/RAW_EVIDENCE.json) · [独立真值原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_witness_projection_029/private/oracle/RESULT.json)

## 原预算下的新增回归

用原 A/O/D 内核和原上限直接运行 128×608 个各异三角形。基础顶点为 `((20,-20,0),(0,20,-20),(-20,0,20))`，每个三角形整体平移 `(s+i/4096,s-i/4096,s)`。左侧为 `s=0, i=0..127`，右侧先为 `s=1, i=0..127`，再为 `s=2, i=0..479`。近层在法向 `(1,1,1)` 相距 `√3`，切向平移后共有内部投影。精确平方为 `3`，规范行 `[0,0]`。原工作上限 `1,179,648`，原精确窄相上限 `16,384`。

| 内核 | 答复 | 工作量 | 实际投影／排除 | 旧平面排除 |
| --- | --- | ---: | ---: | ---: |
| A | 精确平方 `3`，行 `[0,0]` | 1,170,203 | 0 / 0 | 61,440 |
| O | 精确平方 `3`，行 `[0,0]` | 1,175,531 | 0 / 0 | 61,440 |
| D | `surface_work_budget` | 1,179,647 | 16,320 / 0 | 47,578 |
| D 内存原型 | 精确平方 `3`，行 `[0,0]` | 1,170,653 | 32 / 0 | 61,440 |

原型在一次请求实际做满 32 次投影且仍无证明排除时关闭后续可选投影。八个归档例的完整结果和关键工作计数与 D 一致，独立装配与 Peer 分别保留 882 和 7,072 次投影剪枝。`129×129` 仅保留近层的负对照中，A、O、D 和内存原型都在 16,384 次精算后返回 `surface_pair_budget`。这些是直接内核验证，原型的现场耗时和通用预算等价性尚未测定。029 原分母和过门结论保持，新增反例单列为接入缺口。[030 定向复测](M6_BVH_PROJECTION_YIELD_030_TASK.md)
