# M6 变分流形 Phase 8（M6-VARIATIONAL-MANIFOLD-008）技术报告

> 测试环境：Blender 5.2.1 LTS（独立无污染 `--factory-startup` 进程），Worktree 分支 `codex/m6-variational-manifold-001`（不改 Phase 1–7 已有文件，暂不集成主插件）。

## 1. 本阶段核心算法升级

针对 Phase 5–7 留存的两大结构性瓶颈与跨姿态匹配偏差，Phase 8 新增两套正交内核模块，共交付 **6 个全新文件**：

1. **空腔剔除 SE(3) 点到面 Gauss-Newton Collar ICP + 有界正则化 RBF 非刚性领圈扭曲**
   - 模块：[nonrigid_collar_icp.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/nonrigid_collar_icp.py)
   - `align_collar_point_to_plane_se3`：在构建局部 BVH 前按 `(fn_c @ mean_collar_normal) > 0.05` 过滤供体裁剪子网格中的口腔/耳道/眼眶背向内腔三角面（保持 `rv_crop` 完整顶点表以严格同步面片索引），随后以质心中心化 + MAD Huber 稳健权重求解 6-DoF SE(3) 点到面 Gauss-Newton 增量，避免内腔三角面吸附导致的旋转符号反转（如 `LeePerrySmith`）。
   - `fit_collar_nonrigid_warp`：在刚性对齐后，仅基于边界领圈锚点（farthest-point sampling $\le 64$ 点）拟合正则化高斯 RBF 残差位移场，并对位移模长施加以 `0.15 * collar_span` 为上限的硬包络夹紧；仅当 `warped_collar_rms < 0.92 * rigid_collar_rms` 时激活。
2. **多尺度 DoS 辅助判别 + 拐点单调翼降硬钳位活跃盆地重构 + Neumann 预解谱维纳宏微解耦**
   - 模块：[clamped_basin_solver.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/clamped_basin_solver.py)
   - `compute_multiscale_dos_signal`：在双调和亏格 `e_I = x0_sub[I] - x_base_I` 上计算平滑差分（`dos_low_k=1` vs `dos_high_k=10`），剔除全局宏观曲率偏置同时增强平滑宽凹陷信号；叠加清洁区域 `raw_ref_disp_I` 门控，防止 3-ring 平滑光晕污染健康外围皮肤。
   - `extract_slope_stopping_basin`（两阶段斜率止步 + 拐点单调翼降重构）：当存在损坏种子时，除沿 `a_I >= stop_floor (0.08)` 扩展外，借助符号投影 `d_signed = (x0_I - x_base_I) @ seed_dir` 沿单调下降凹陷侧翼（`d_signed >= 0.20 * d_peak` 且严格低于盆内邻点深度）跨过高斯拐点（$r = \sigma$ 处曲率变号带）；随后基于 `active_basin_global` 重新构建二阶段紧凑稀疏上下文 `ctx2`，将周围健康皮肤设为严格硬 Dirichlet 边界 `B2`（`u = 0` 精确零泄漏），替代 Phase 5 全局弱弹簧。
   - `spectral_macro_micro_filter`：构造 `I` 上正边权零行和 Neumann 余切拉普拉斯 `L_neu`，求解精确维纳预解式 `(M_I + tau * L_neu) delta_macro_I = M_I delta_ref_I`（常值/低频姿态偏置 100% 落入 `delta_macro_I`，`delta_micro_I` 保持零直流局部纹理/皱纹细节），再按领圈法向偏角 `theta_collar_med_deg` 与 `g_fit / g_dsnr` 分通道门控。

## 2. 单元测试与回归验证

- Phase 8 专项测试（[test_phase8.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase8.py)）：**6/6 OK**（`1.776s`）。
- 全量 Phase 1–8 回归套件（`python.exe -B -m unittest discover -s m6_variational_lab -p "test_*.py" -v`）：**38/38 OK**（`4.614s`，无跳过、无降级断言）。

## 3. Blender 5.2.1 基准实验量化对比

实验脚本：[run_phase8_experiments.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase8_experiments.py) | 结果汇总：[PHASE8_RESULTS.json](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE8_RESULTS.json)（总运行耗时 `4201.6 ms`）。

### 3.1 健康表面零干扰（Exp X1a）

| 测试场景 | Phase 5 RMS 漂移 | Phase 5 Peak | Phase 8 RMS 漂移 | Phase 8 Peak | `n_basin` / 模式 | 硬保护漂移 |
| --- | --- | --- | --- | --- | --- | --- |
| `facecap_healthy_squint` | `0.001157` | `0.003886` | `0.0` | `0.0` | `0` / `healthy_no_op` | `0.0` |
| `artec_healthy_original` | `0.011843 mm` | `0.044440 mm` | `0.0 mm` | `0.0 mm` | `0` / `healthy_no_op` | `0.0 mm` |

### 3.2 `Artec` 真实扫描无历史对称眼修复（Exp Y1，最核心突破）

| 指标 | Phase 5 基线 | Phase 8（硬钳位活跃盆地） | 变化结论 |
| --- | --- | --- | --- |
| 损伤区 RMS 修复率 | `+21.98%`（`0.3051 -> 0.2381 mm`） | **`+49.64%`**（`0.3051 -> 0.1537 mm`） | 提升 `+27.66` 个百分点（翻倍以上） |
| 超差面积缩减率 `outside_tol` | `-20.40%`（恶化） | **`+7.37%`**（`59.70 -> 55.30 mm^2`） | 由负转正，净消减超差区 |
| 健康皮肤受扰动顶点数（总 `729`） | `729 / 729`（全量泄漏） | **`43 / 729`**（仅盆缘过渡） | 非盆地 686 顶点精确锁零 |
| 健康皮肤最大漂移峰值 | `0.1014 mm` | **`0.0429 mm`** | 下降 `57.7%` |
| 领圈非刚性对齐 RMS（刚性 -> 扭曲） | — | `0.4893 -> 0.1805 mm` | 领圈拟合残差下降 `63.1%` |
| 额外折叠与硬边界漂移 | `0` 折叠，`0` 漂移 | **`0` 折叠**（最大增角 `6.85 deg`），`0` 漂移 | 完全满足安全守卫 |

### 3.3 `LeePerrySmith` 稀疏减面与损坏供体鲁棒性（Exp X1b）

- **空腔剔除效果**：`decimated_055_rigid` 供体三角面由 `9725` 个筛选保留 `5661–5784` 个前向表面，精准锁回真实 Z 轴 `6 deg` 旋转矩阵分量 `R[0, 1] = -0.1052 ~ -0.1054`（对应 $-\sin 6^\circ \approx -0.1045$），领圈 RMS 降至 `0.00210–0.00212`。
- **对比汇总**：
  - `decimated_055_rigid / narrow_dent`：`g_global` 由 Phase 5 `0.0186` 升至 **`0.995`**，RMS 修复率 **`+0.12% -> +14.16%`**。
  - `decimated_055_rigid / medium_dent`：`g_global` 由 `0.0074` 升至 **`0.968`**，修复率 **`+0.44% -> +4.38%`**。
  - `decimated_055_rigid / wide_dent`：`g_global` 由 `0.00007` 解锁至 **`0.692`**，外流法向中位偏差由 `42.91 deg` 降至 **`13.28 deg`**，安全护栏内修复率由 `+1.15%` 提升至 **`+2.82%`**。
  - `corrupted_025_noise004`：噪声供体下 `g_global` 受控抑制在 `0.001–0.119`，`medium / wide` 分别取得 `+1.10% / +1.86%`（`extra_folds = 0, hard_drift = 0.0`）。

### 3.4 `FaceCap` 跨表情保留与深折痕 / 凤池穴冷重启验证（Exp X2 & Exp Y2）

- **`FaceCap` 跨表情修复（Exp X2）**：
  - `medium_dent`：引入符号单调侧翼下降跨拐点扩展后，活跃盆地从 `25` 扩展至 `55 / 74`，修复率达 **`+14.11%`**（外围清洁皮肤漂移峰值 `0.0`）。
  - `wide_dent`：`n_basin = 71 / 74`，修复率 **`+12.55%`**，外围清洁皮肤漂移峰值 `0.0`，`alpha = 0.5615`。
  - `narrow_dent`：`0.0%`（`healthy_no_op`，避免了 Phase 5 的 `-0.34%` 负向过冲）。
- **深折痕极限安全守卫（Exp Y2a）**：在 `fold_limit = 6.0 deg` 高压工况下，`max_fold_increase_deg = 5.934 <= 6.0`，`flipped_faces = 0`，`extra_folds_above_limit = 0`，`hard_drift = 0.0`，修复率 `+7.15%`。
- **凤池穴 V21 双层法线公平化与冷重启（Exp Y2b）**：`n_basin = 70 / 133`，`extra_folds_above_limit = 0`，`hard_drift_mm = 0.0 mm`，冷重启检查 `protected_loops_byte_drift = 0`、`protected_loops_normal_max_diff = 0.0`、`shape_key_reversible = True`、`downstream_1mm_expr_actual_mm = 1.0000085`。

## 4. 如实说明的残余局限

1. **`FaceCap narrow_dent` 粗网格检出阈限**：该局部细凹陷面积小于 `FaceCap` 嘴角天然表情褶皱尺度，局部异常分数峰值 `anomaly_max = 0.1807 < 0.25`、`dos_max = 0.0`，本阶段保守触发 `healthy_no_op`（`0.0%` 改动，避免误修健康表情纹）。后续可通过局部几何密度自适应尺度的跨表情对齐残差提升微凹陷检出。
2. **`LeePerrySmith dec55_wide` 合成真值自身的折叠上限**：直接验证表明，`LeePerrySmith` 上人为施加的高深度 `wide_dent` 即使恢复到未凹陷原始真值 `healthy_w`，相对 `dented` 基线也包含 `119` 个翻转面与 `56.82 deg` 二面角增量；因此无保护目标虽可达到 `+23.28%`，但在 `12.0 deg` 严格流形零折叠护栏约束下，合法可释放修复上限被物理安全截断至 `+2.82%`（已高于 Phase 5 的 `+1.15%`）。
3. **`corrupted_025_noise004 / narrow_dent` 极高噪供体扰动**：当供体仅剩 `25%` 面片且叠加 $\sigma = 0.04$ 高斯白噪时，`g_global = 0.1185`（刚落于零参考回退硬阈值边界之上），导致细凹陷出现 `-3.23%` 轻微负迁移；需在后续阶段收紧小盆地下的噪声 DSNR 退避阈值。

## 5. 临时文件清理回执

已清理 `D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-008\tmp`、`blender_cfg` 及工作树 `__pycache__`，清理记录保存于 [CLEANUP_RECEIPT.json](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-008/CLEANUP_RECEIPT.json)。
