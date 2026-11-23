# M3 032 · 私有发布验收通过，正式升级单独决策

**M6 到 M3 的算法交接已完成。保留固定候选，正式环境继续使用现行版本。** `654c1f692462989e3edb8552d943927b0149251f` 是候选源码，`6bda5e36e76e1120ccb6a3d1cc2fce3290eb34c5` 是独立仓库的验收提交。私有发行版为 `9.7.2+b32g`，运行源码摘要 `0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241`。[实施报告](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/REPORT.md)

## 固定候选通过的范围

- 独立复核 157 份提交文件，及两层本机清单的 3,369／1,698 份原件。Git 基线 `ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6` 到候选仅变更 `surface_proximity.py`。候选内核 SHA-256 `df3b00d1facd0048b101b189fbd811009eb99fd23d74dcffd2246dbb15dd9c89` 与冻结的 031 相同。A/G 两个发行包的 wheel、安装源、绑定和 launcher 一致。源码增量 bundle 验证通过，以 `ba79e2f1` 为前置。[证据索引](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/EVIDENCE.json) · [安装与启动身份](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/install/READY.json)
- 80/80 次真实工具通过，其中 24 次是业务正确性验证，24 次是主暖测，24 次是目录预热，另有 2 次缓存对照和 6 次冷测。业务验证覆盖普通测距、最近排序、复合关系、无图闭盒选区、全场扫描及编辑后更新。全场扫描六份简报每份覆盖 276 对，保留 REPEAT 零新求解与 EDIT 10 次新求解。简报按实际公开字段核对，源点和方向仅在发布这些字段的请求中核对。两条工作预算反例和原窄相超限未知均保持合同结果。四组单终态、后继 ping 使用原服务循环和验证适配器。基线的客户端运行中取消无对应协议入口。[正确性和预算原件](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/numeric/REPORT.md) · [真实工具原件](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/actual_harness/ACTUAL_REPORT.md)
- 实施的 80 次真实业务走受控 launcher 和普通 stdio，外层有用于验证源字节执行的审计包装器。独立复核另按私有固定模板直接启动 A/G 的受控 launcher，不加包装器，两臂的初始化、工具目录、ping 和 EOF 均通过，未调用 Blender。Windows wheel 生成的 console.exe、正式 Hook、正式客户端环境均未运行。实施阶段数值适配器有一份失败回包未在断言前落盘，这项证据缺口保留。

## 性能决定

| 真实入口时段 | 私有 A → G 中位 | 配对中位变化 |
| --- | ---: | ---: |
| 重载暖请求 | 158.93 → 101.90 ms | 缩短 35.79%，6/6 更快 |
| 轻载暖请求 | 27.74 → 27.06 ms | 缩短 1.99%，3/6 更快 |
| 重载从冷启动到完成回执 | 1,860.69 → 1,789.25 ms | 缩短 2.97%，3/3 更快 |
| 重载从冷启动到全部关闭 | 2,229.49 → 2,167.41 ms | 缩短 2.78%，3/3 更快 |

轻载最慢轮增加 39.10%，总计多 10.68 ms，分段上宿主采集多 10.75 ms，任务事实阶段少约 0.03 ms。重载窄相从 972 降至 375。两次暖缓存控制单列，其中 G 回执慢 1.70 ms。完整关闭时间含后置原生 QA，全部计时含原现场包装与审计开销。结论适用于已测几何入口，算法线按既定门槛收口。[现场计时](/C:/Users/Administrator/.codex/visualizations/2026/11/06/01a1afc7-b09d-7272-be04-53b3e76ee71c/m3-bvh-work-credit-032/candidate_source/verification/m3_bvh_work_credit_integration_032/actual_harness/ACTUAL_RESULTS.json)

## 正式发布判断

当前 `D:/hefe` 的 `human_eye_live` 实际绑定 `9.7.2+20261110.scale.opt.r1`。读取已安装发行和绑定，确认它是 `v24-surface-nearest-observe-20261107`，运行源码摘要 `3fc2651e108ad7ac252394871d78e1abaee1200c92a018125984b2fc240193bd`。它的 137 个运行源相对 G 为 119 个同字节、18 个改动。G 另新增 6 个运行源。改动涉及正式服务、采集、缓存和查询契约。当前已安装内核没有 G 所依赖的 `_nearest_tree`、`_queue_distance` 和 `measure_spatial_relation`，单贴补丁缺少对应内核结构。[当前正式启动绑定](/D:/hefe/.human-eye/releases/9.7.2+20261110.scale.opt.r1/admin/RUNTIME_BINDING.json)

发布应作为整版迁移单独决定。当前发行的原产品提交是 `df016079b0265ee327f884c90dd4815c392016b6`，历史验收的 G60 闭壳与间隙、D48 全局最近可作为当前版本与 G 的同题对照。另按既有入口复核当前场景只读观察。先在新隔离配置核对真实 MCP、Hook 和受保护状态的差异，生成基于最新现场的迁移与恢复材料。正式回退目标是当前 `scale.opt.r1` 的匹配入口、依赖、配置和最新账本。032 的私有 A 包用于研究对照和候选源回退。本批没有变更正式配置、Hook、生产运行或竞争分支。[正式版本历史验收](/D:/hefe/docs/LOCAL_DEFAULT_SCALE_OPT_ACCEPTANCE.md)
