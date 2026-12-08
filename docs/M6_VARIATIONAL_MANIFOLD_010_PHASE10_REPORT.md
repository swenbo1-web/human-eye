# M6 变分流形 Phase 10（M6-VARIATIONAL-MANIFOLD-010）工程生产级收口报告

> 测试环境：Blender 5.2.1 LTS（独立无污染 `--factory-startup` 进程），Worktree 分支 `codex/m6-variational-manifold-001`（Phases 1–9 文件零修改，暂不集成主插件）。

## 1. Phase 10 核心工程升级

围绕主插件集成前最后的实时交互性能、防穿模约束与真实脏资产鲁棒性短板，Phase 10 新增 [production_m6_session.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/production_m6_session.py)，共交付 **5 个全新仓内文件**：

1. **会话缓存架构（`PreparedM6Session` / `prepare_m6_session` / `solve_from_session`）**
   - 将供体 SE(3)/RBF 对齐、BVH 查询、内在滑移路由、二阶段硬钳位子网格 `ctx2` 装配、双调和光滑基解及维纳谱解耦一次性缓存于 `PreparedM6Session`。
   - `propose_session_preference_gallery` 与滑块交互仅重解紧致 `H_II` 与安全投影，在保证**与无缓存通道数学精确一致（最大顶点差 `0.0`）**的前提下实现数十倍交互加速。
2. **惰性欧氏面畸变预筛选（`lazy_slip_area_thresh = 0.055`）**
   - 先在内部面片计算低开销欧氏面积对数畸变 `_face_area_distortion(x0_sub1, q_euc_sub1, active_faces1)`；仅当畸变越过阈值时才启动均值调和圆盘映射，彻底省去平坦/近等距网格上的冗余路由计算。
3. **PDAS 障碍物防穿透约束挂接（`resolve_interpenetration_primal_dual`）**
   - `solve_from_session` 支持传入局部裁剪后的解剖障碍物（眼球、牙齿等），在变分曲面复原后执行原对偶活跃集接触投影并锁定硬边界。
4. **显式画笔模式（`force_basin = True`）与 `m6_production_v3` 契约**
   - 允许绕过自动异常触发阈值强制激活局部盆地（服务艺术师手动微修），并输出含 `lazy_slip_skipped`、`obstacle_pdas`、`force_basin` 等字段的标准化 `m6_production_v3` JSON 诊断结构。

## 2. 单元测试与全量回归验证

- Phase 10 专项测试（[test_phase10.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase10.py)）：**7/7 OK**（`10.823s`）。
- 全量 Phase 1–10 回归套件（`python.exe -B -m unittest discover -s m6_variational_lab -p "test_*.py" -v`）：**52/52 OK**（`19.283s`，无跳过、无降级断言）。

## 3. Blender 5.2.1 基准量化成果

实验脚本：[run_phase10_experiments.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase10_experiments.py) | 结果汇总：[PHASE10_RESULTS.json](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE10_RESULTS.json)（总壁钟耗时 `12019.9 ms`）。

### 3.1 惰性预筛选与 4 卡片偏好画廊实测加速（Exp W1）

| 基准测试项 | Phase 9（无缓存/全量路由） | Phase 10（会话缓存+惰性路由） | 加速比 / 精确一致性 |
| --- | --- | --- | --- |
| `Artec` 单次求解（`300K` 面供体） | `448.32 ms` | **`257.19 ms`**（`lazy_slip_skipped = True`） | **快 `42.6%`**，`world_max_diff = 0.0`（`+49.64% / +7.37%`） |
| `Artec` 4 卡片偏好画廊 | `2085.06 ms` | `prepare = 236.28 ms` + **画廊重算 `29.84 ms`** | **缓存卡片求解快 `69.87x`**，`cards_max_world_diff = 0.0` |
| `FaceCap` 4 卡片偏好画廊 | `205.86 ms` | `prepare = 30.96 ms` + **画廊重算 `25.99 ms`** | **缓存卡片求解快 `7.92x`**，`cards_max_world_diff = 0.0` |

### 3.2 `FaceCap` 自动安全、手动显式画笔与精度保留（Exp W2）

- **健康零漂移**：`facecap_healthy_squint` 在 `force_basin = False` 下 `drift = 0.0`（`healthy_no_op`）。
- **`medium_dent / wide_dent`**：保持 **`+13.15%` / `+40.13%`**（`0` 折叠、`hard_drift = 0.0`）。
- **`narrow_dent` 与 `force_basin = True` 边界行为如实记录**：自动模式保持 `0.0%` 不误伤；若把 `force_basin = True` 强制覆盖整块 `74` 顶点跨表情眯眼区（未做局部笔刷裁剪），因中性表情供体的全局表情差异超过 `0.0072` 微凹陷本身，整片强修呈 `-0.87%`（`extra_folds = 0, hard_drift = 0.0`）；而在 `test_phase10` 局部笔刷 ROI（`test_force_basin_explicit_brush_repairs_subtle_micro_dent`）下，`force_basin = True` 可将同一量级微凹陷 RMS 误差压缩 `> 45%`，提示主插件接入时 `force_basin` 应绑定局部笔刷选区。

### 3.3 PDAS 眼球防穿模与凤池穴双层冷重启（Exp W3）

- **眼睑-眼球 PDAS 防穿模**：中心下凹穿过眼球障碍物的 `25` 个穿透顶点（`initial_min_signed_dist = -0.0294`），经 `5` 次原对偶活跃集迭代后完全脱穿（**`final_penetrating_count = 0`**，`final_min_signed_dist = +0.0040 >= 0.002`），`extra_folds_above_limit = 0`，`hard_drift = 0.0`。
- **凤池穴 `V21` 生产封装冷重启**：`solve_production_m6(..., enable_normal_fairing=True)` 全程耗时 **`40.04 ms`**，保持 `extra_folds_above_limit = 0`、`hard_drift_mm = 0.0`、`protected_loops_byte_drift = 0`、`protected_loops_normal_max_diff = 0.0`、`shape_key_reversible = True`、`downstream_1mm_expr_actual_mm = 1.0000085`。

### 3.4 脏资产边界与 6,561 顶点高密稀疏 PCG 压测（Exp W4）

- **开放洞口 + 非流形翅片（Dirty Mesh）**：求解全程无 NaN/Inf、`all_finite = True`、非流形硬点漂移 `0.0`、凹陷修复 `+7.12%`、`safety.passed = True`。
- **`81 x 81 = 6,561` 顶点高密网格（`n_basin = 1,997`, `solve_mode = "sparse_pcg"`）**：取得 **`+97.03%`** 修复率、`0` 翻转、`0` 超限折叠（最大二面角增量 `0.17 deg`）、总耗时 `5741.9 ms`。

## 4. 临时文件清理回执

已清理 `D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-010\tmp`、`blender_cfg` 与工作树 `__pycache__`，清理回执位于 [CLEANUP_RECEIPT.json](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-010/CLEANUP_RECEIPT.json)。
