# M6 变分流形 Phase 11（M6-VARIATIONAL-MANIFOLD-011）稀疏代数与 BVH-PDAS 加速报告

> 测试环境：Blender 5.2.1 LTS（独立无污染 `--factory-startup` 进程），Worktree 分支 `codex/m6-variational-manifold-001`（Phases 1–10 文件零修改，暂不集成主插件）。

## 1. Phase 11 核心加速内核

针对 Phase 10 在 `>2,000` 自由度高密局部网格（稀疏 PCG）、`300K` 面供体裁剪及密集障碍物 PDAS 穿透检查中的计算耗时瓶颈，Phase 11 新增两套加速模块，共交付 **6 个全新仓内文件**：

1. **纯 NumPy 高速稀疏矩阵向量乘 + 调和热启动 + 分解式预处理器 + BVH-PDAS**
   - 模块：[fast_sparse_solver.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/fast_sparse_solver.py)
   - `fast_csr_matvec`：以向量化 `np.add.reduceat` 替换逐元素散射 `np.add.at`（支持 1D/2D 向量及含空行矩阵）。
   - `solve_fast_biharmonic_extension` & `solve_fast_damped_biharmonic`：先利用质心平移后 2 阶调和方程 `L_II x_h = -L_IB b_s` 做低条件数热启动，再用近似 $L_{II}^{-1} M_I L_{II}^{-1}$ / $(L_{II} + \sqrt{WM})^{-1} M_I (L_{II} + \sqrt{WM})^{-1}$ 的阻尼 Jacobi 分解式预处理器求解 4 阶双调和系统，迭代收敛残差 $< 10^{-6}$。
   - `align_collar_fast_compact_se3`：单次 AABB 紧致裁剪（`tight_pad_factor = 0.30`，不足时自动扩窗至 `3.5`）+ 背向空腔面片剔除 + 紧致顶点表重映射，在构建 BVH 前削减无关三角面与顶点规模。
   - `resolve_interpenetration_bvh_pdas`：用预构建 `SpatialHashTriangles` + 重心法向插值伪法线替换 `O(V * F)` 暴力有符号距离扫描，将 KKT 原对偶活跃集求解降至亚毫秒/迭代。
2. **Phase 11 高速生产级引擎入口**
   - 模块：[fast_production_engine.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/fast_production_engine.py)
   - `prepare_fast_m6_session` / `solve_fast_from_session` / `propose_fast_preference_gallery` / `solve_fast_production_m6`：无缝沿用 `ProductionM6Config`、`PreparedM6Session` 与 `m6_production_v3` 诊断契约（标注 `engine_backend = "phase11_fast_sparse"`），并在 Stage 1 全局缓存 `ctx1` 供体样本，避免 Stage 2 重复执行 BVH 最近点查询。

## 2. 单元测试与全量回归验证

- Phase 11 专项测试（[test_phase11.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase11.py)）：**6/6 OK**（`15.016s`）。
- 全量 Phase 1–11 回归套件（`python.exe -B -m unittest discover -s m6_variational_lab -p "test_*.py" -v`）：**58/58 OK**（`36.043s`，无跳过、无降级断言）。

## 3. Blender 5.2.1 基准量化加速与零回退验证

实验脚本：[run_phase11_experiments.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase11_experiments.py) | 结果汇总：[PHASE11_RESULTS.json](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE11_RESULTS.json)（总壁钟耗时 `11837.8 ms`）。

| 对比基准场景 | Phase 10 基线耗时 / 指标 | Phase 11 加速耗时 / 指标 | 实测倍率 / 精度变化 |
| --- | --- | --- | --- |
| **`81x81` 高密网格（`6,561` 顶点, `n_basin=1,997`, `sparse_pcg`）** | `5887.80 ms`（`+97.0325%`） | **`1161.66 ms`**（`+97.0325%`） | **快 `5.07x`**，最大点差 `4.63e-8`，`0` 折叠 |
| **`41x41`（`3,200` 面）眼球 BVH-PDAS 防穿模** | `479.48 ms` | **`10.01 ms`**（`25 -> 0` 穿透，间隙 `+0.0040`） | **快 `47.90x`**，`0` 折叠，`hard_drift = 0.0` |
| **`Artec` 30 万面供体修复（紧致裁剪+缓存）** | `277.74 ms`（`300K -> 145.7K` 面） | **`235.07 ms`**（`116.8K -> 84.4K` 面，画廊 `36.93 ms`） | **快 `1.18x`**，RMS **`+49.66%`**、`outside_tol +7.40%`、`clean_peak = 0.0426 mm` |
| **凤池穴 `V21` 双层法线 + 冷重启** | `40.04 ms` | **`37.14 ms`** | `protected_loops_byte_drift = 0`，可逆性 `1.0000085` |

### 核心精度零回退验证（Exp V4）
- **`FaceCap`**：健康表面漂移严格 **`0.0`**；`medium_dent = +14.00%`、`wide_dent = +41.15%`（较 Phase 10 微升，`0` 折叠、`hard_drift = 0.0`）。
- **`LeePerrySmith dec55_rigid`**：`narrow / medium / wide` 分别取得 **`+15.14% / +6.61% / +4.04%`**（`extra_folds = 0, hard_drift = 0.0`）。
- **`Lee cor25_noise004`**：`narrow / medium / wide` 全部正确触发 `donor_rejected = True` 并稳健修复 **`+0.03% / +0.34% / +1.86%`**（零负迁移）。

## 4. 临时文件清理回执

已清理 `D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-011\tmp`、`blender_cfg` 与工作树 `__pycache__`，清理回执位于 [CLEANUP_RECEIPT.json](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-011/CLEANUP_RECEIPT.json)。
