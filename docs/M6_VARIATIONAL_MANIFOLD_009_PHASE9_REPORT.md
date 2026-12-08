# M6 变分流形 Phase 9（M6-VARIATIONAL-MANIFOLD-009）收口与统一内核报告

> 测试环境：Blender 5.2.1 LTS（独立无污染 `--factory-startup` 进程），Worktree 分支 `codex/m6-variational-manifold-001`（Phases 1–8 文件零修改，暂不集成主插件）。

## 1. Phase 9 核心突破与统一架构

围绕 Phase 8 暴露的三大结构性短板（局部阻尼级联雪崩、高噪窄凹陷负迁移、Phase 7 与 Phase 8 双引擎割裂），Phase 9 交付 **6 个全新文件**，将 `m6_variational_lab` 收口为单一标准化内核：

1. **平滑扩散安全投影 + 解折叠感知守卫 + 空间相干防噪门控**
   - 模块：[smooth_safety_guard.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/smooth_safety_guard.py)
   - `apply_diffused_fold_damping_projection`：用 1-ring 单调平滑阻尼标量场 $s(v) \in [0, 1]$ 取代逐点硬衰减；在严格模式下经 `apply_safety_projection` 终验并通过对比均匀截断的位移 RMS 选优，消除局部高频折痕引发的全局级联过阻尼（使 `FaceCap wide_dent` 修复率由 Phase 8 的 `+12.55%` 跃升至 **`+40.13%`**）。
   - `evaluate_unfold_aware_safety_guard`：以宏参考法向区分原本健康三角面（严格零翻转且二面角增量 $\le \text{limit}$）与预先倒置/塌陷受损三角面（`dot0_ref < 0.10`，允许朝光滑宏观法向展开复原）。
   - `compute_spatial_coherence_noise_gate`：基于内部边位移自相关 `corr_dm` 与供体法向一致性 `qn_coh` 联合连续置信度 `g_global` 判别非结构化扫描白噪，对高噪伪信号自动执行 `zero_ref_fallback`（配合零参考保底正则约束 `max_flank_rings=0` 与 `keep_eff >= 4.0`，消除 `corrupted_025_noise004 / narrow_dent` 的 `-3.23%` 负迁移）。
2. **Phase 7 + Phase 8 + Phase 9 单入口统一变分流形引擎**
   - 模块：[unified_manifold_engine.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/unified_manifold_engine.py)
   - `solve_unified_m6_manifold` 串联：空腔剔除 SE(3) + 有限包络 RBF 对齐 $\rightarrow$ 零重建内在滑移自动路由（欧氏 BVH vs 调和圆盘 UV）$\rightarrow$ 多尺度 DoS + 硬钳位活跃盆地二阶段重构 $\rightarrow$ Neumann 预解维纳谱解耦 + 空间相干防噪门控 $\rightarrow$ 可选 4-DoF 偏好记忆条件化 $\rightarrow$ 平滑扩散安全守卫与双层保护法线公平化，输出标准化 `m6_unified_v2` JSON 诊断契约。
   - `propose_unified_preference_gallery` 串联 `ListwisePreferenceMemoryCell` 4 候选解耦画廊生成与安全校验。

## 2. 单元测试与全量回归验证

- Phase 9 专项单元测试（[test_phase9.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase9.py)）：**7/7 OK**（`4.259s`）。
- 全量 Phase 1–9 回归套件（`python.exe -B -m unittest discover -s m6_variational_lab -p "test_*.py" -v`）：**45/45 OK**（`8.872s`，无跳过、无降级断言）。

## 3. Blender 5.2.1 基准实验量化结果

实验脚本：[run_phase9_experiments.py](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase9_experiments.py) | 结果汇总：[PHASE9_RESULTS.json](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE9_RESULTS.json)（总壁钟耗时 `7900.9 ms`）。

### 3.1 健康零干扰与 `LeePerrySmith` 供体鲁棒性（Exp Z1）

- **健康表面零漂移**：`facecap_healthy_squint` 与 `artec_healthy_original` 在 Phase 9 下均保持 `n_basin = 0`、`healthy_no_op`，许可区与硬保护区漂移峰值均为 **`0.0`**（Phase 5 分别为 `0.00116` 与 `0.01184 mm`）。
- **`decimated_055_rigid` 稀疏减面供体（相对 Phase 8 全面提升，`extra_folds = 0, hard_drift = 0.0`）**：
  - `narrow_dent`：`14.16% -> +15.16%`（`unfold_aware = +15.16%`）
  - `medium_dent`：`4.38% -> +6.61%`（`unfold_aware = +3.85%`）
  - `wide_dent`：`2.82% -> +3.87%`（`unfold_aware = +3.85%`）
- **`corrupted_025_noise004` 极高噪供体（全部通过空间相干噪声门控 `donor_rejected = True` 转为正增益，无一负迁移）**：
  - `narrow_dent`：Phase 8 `-3.23%` $\rightarrow$ Phase 9 **`+0.03%`**（`corr_dm = 0.173, qn_coh = 0.716, g_global = 0.119`）
  - `medium_dent`：**`+0.34%`**（`corr_dm = 0.200, qn_coh = 0.721`）
  - `wide_dent`：**`+1.86%`**（优于 Phase 5 的 `+1.15%`）

### 3.2 `FaceCap` 跨表情与 `Artec` 真实扫描（Exp Z2）

| 工况 | Phase 5 | Phase 8 | Phase 9 统一内核 | 安全性与健康保护 |
| --- | --- | --- | --- | --- |
| `FaceCap / narrow_dent` | `-0.34%` | `0.0%` | **`0.0%`**（`healthy_no_op`） | `0` 折叠，`hard_drift = 0.0` |
| `FaceCap / medium_dent` | `+14.88%` | `+14.11%` | **`+13.15%`**（`n_basin = 55`） | `clean_peak = 0.0`，`0` 折叠 |
| `FaceCap / wide_dent` | `+15.56%` | `+12.55%` | **`+40.13%`**（`alpha = 0.8367`） | `clean_peak = 0.0`，`0` 折叠 |
| `Artec` 真实扫描 RMS | `+21.98%` | `+49.64%` | **`+49.64%`**（`0.3051 -> 0.1537 mm`） | `0` 折叠（最大增角 `6.85 deg`） |
| `Artec outside_tol` | `-20.40%` | `+7.37%` | **`+7.37%`**（`59.70 -> 55.30 mm^2`） | `clean_peak = 0.0429 mm`，`43/729` |

### 3.3 内在滑移自动路由、Plackett-Luce 偏好闭环与凤池穴冷重启（Exp Z3 & Z4）

- **深褶皱 vs 等距面路由（Exp Z3）**：剪切深褶皱自动激活调和圆盘路由（`route_decision = "harmonic_uv"`, `slip_gamma = 0.9993`, `uv_hit_ratio = 1.0`, `safety.passed = True`）；等距曲面精确走欧氏分支（`route_decision = "euclidean"`, `slip_gamma = 1.54e-5`）。
- **6 轮偏好画廊闭环（Exp Z3）**：通过 `propose_unified_preference_gallery` 与 `ListwisePreferenceMemoryCell.update_listwise` 进行 6 轮在线迭代，归一化参数误差由 `2.7137` 单调收敛至 **`0.3875`**（全部 24 张候选卡片均 `safety.passed = True`）。
- **凤池穴 V21 双层冷重启（Exp Z4）**：统一内核联合 `enable_normal_fairing=True` 实测 `extra_folds_above_limit = 0`、`hard_drift_mm = 0.0`、`protected_loops_byte_drift = 0`、`protected_loops_normal_max_diff = 0.0`、`shape_key_reversible = True`、`downstream_1mm_expr_actual_mm = 1.0000085`。

## 4. 如实说明的残余物理局限

1. **`FaceCap narrow_dent` 粗网格检出阈限**：该局部细凹陷幅值低于 `FaceCap` 嘴角表情几何噪声基底，当前策略仍保守触发 `healthy_no_op`（`0.0%` 改动）以确保健康表情零误伤。
2. **`Lee dec55 / wide_dent` 严格护栏上限**：因受损网格与真值间固有 `119` 处面翻转与 `56.82 deg` 二面角增量，在严格的 `12 deg` 零新增折叠护栏内合法位移仍受限于拓扑可展度（`+3.87%`）。

## 5. 临时文件清理回执

已清理 `D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-009\tmp`、`blender_cfg` 与工作树 `__pycache__`，清理回执位于 [CLEANUP_RECEIPT.json](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-009/CLEANUP_RECEIPT.json)。
