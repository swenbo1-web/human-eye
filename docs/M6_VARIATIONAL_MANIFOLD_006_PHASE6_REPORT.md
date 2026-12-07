# M6-VARIATIONAL-MANIFOLD-006（Phase 6）实验报告：局部均值谐波圆盘跨拓扑传递与在线 3-DoF 贝叶斯偏好记忆单元

**工作分支**：`codex/m6-variational-manifold-001`  
**核心实验脚本**：[`run_phase6_experiments.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase6_experiments.py)  
**结构化数据证据**：[`PHASE6_RESULTS.json`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE6_RESULTS.json)  
**多面板光学诊断图**：[`fengchi_phase6_harmonic_uv_dual_layer.png`](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-006/artifacts/fengchi_phase6_harmonic_uv_dual_layer.png)

---

## 1. Phase 6 目标与核心方法

Phase 6 针对 Phase 5 在深折痕跨拓扑映射与跨资产自适应调参中的两大瓶颈，独立实现并验证了两个纯 NumPy / 稀疏线性代数模块：

1. **局部均值谐波圆盘跨拓扑传递**（[`harmonic_disk_transfer.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/harmonic_disk_transfer.py)）：
   - **拓扑圆盘分量分解（`extract_disk_components`）**：按连通分量拆分子网格并逐片审计欧拉示性数 $\chi = V - E + F = 1$ 与单一简单边界环（解决 `Artec` 左侧眼周两块分离补丁 $\chi=2$ 直接单环展开失败的问题）。
   - **保圆盘对偶图 BFS 供体提取（`_extract_donor_disk_patch`）**：沿流形共享边（`incidence == 2`）生长，优先封闭 Case-2 凹口并拒绝在边界产生捏合顶点，从根源上避开 decimate 缺损孔洞与非流形睫毛边。
   - **Floater 均值坐标谐波 UV 双步对应（`solve_mean_value_harmonic_uv` + `sample_donor_via_harmonic_disk`）**：权重 $\tan(\alpha/2) / \|v_j - v_i\| > 0$ 在钝角三角面片下严格保持正定 M-矩阵，实现零翻转双射 UV 参数化与无布尔切割供体采样，并在后端衔接 Phase 5 的双模态先验评论器、自适应盆地扩张与局部折痕阻尼投影（`transfer_harmonic_disk_hybrid`）。

2. **在线 3-DoF 贝叶斯 Pareto 偏好记忆单元**（[`preference_memory.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/preference_memory.py)）：
   - **尺度与拓扑不变 6D 补丁描述符（`extract_patch_context_features`）**：对活动子网格做质心与包围直径归一化后计算 6 维几何/信任特征 $\phi(X) \in \mathbb{R}^6$（偏置项、曲率尺度的对数、表面异常 `p90`、供体信任 `g_global`、归一化光顺残差、1-ring 法向折角中位数），完全屏蔽米/毫米单位制差异与顶点索引顺序。
   - **共轭矩阵正态在线记忆单元（`BayesianPreferenceMemoryCell`）**：维护 $\phi \mapsto \theta = [c_0, c_1, c_2, \log k_{\text{keep}}]$ 的精确闭式高斯后验 $(\Lambda, H, W)$，同时支持直接参数回执更新（`update_direct`）与正交画廊成对偏好更新（`propose_gallery` / `update_pairwise`），并支持 JSON 持久化（`to_dict` / `from_dict`）。
   - **安全流形候选合成（`synthesize_preference_candidate`）**：结合 $k_{\text{keep}}$ 皮肤纹理保留正则、3-DoF 正交双调和模态基及局部折痕阻尼投影，确保硬保护边界零漂移与折痕安全阈值受控。

---

## 2. 实验 T：局部均值谐波圆盘 UV 跨拓扑传递（`Exp T`）

### 2.1 全资产拓扑与双射 UV 健康度总览

改进保圆盘对偶 BFS 后，四个基准全部实现 **100% UV 命中率与零翻转、零回退**：

| 实验场景 | 目标连通分量审计 | `uv_hit_ratio` | `target_uv_inversions` | `donor_uv_inversions` | `fallback_vertices` | `hard_drift` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `T1_deep_fold_benchmark`（13×13 → 19×19 深切向折痕） | 1 disk ($\chi=1$) | **1.000** | **0** | **0** | **0** | 0.0 |
| `T2_facecap_cross_expr`（`healthy / narrow / medium / wide` 4 工况） | 1 disk ($\chi=1$) | **1.000** | **0** | **0** | **0** | **0.0** |
| `T3_artec_two_component`（双分量独立圆盘） | 2 disks: `(740v,1365f,loop=113)` & `(612v,1121f,loop=101)`，均 $\chi=1$ | **1.000** | **0** | **0** | **0** | **0.0 mm** |
| `T4_fengchi_dual_layer`（Fengchi V21 ← Archive） | 1 disk ($\chi=1$) | **1.000** | **0** | **0** | **0** | 0.0 mm |

### 2.2 分场景几何对比与诚实局限分析

1. **T1 深沟切向错位基准（`rms_before = 0.18981`）**：
   - **原始对应点误差**：传统 3D 欧氏最近点为 `0.13908`，局部谐波 UV 采样降至 `0.07616`（**对应误差降低 45.24%**）。
   - **完整求解器恢复率**：`HarUV-Direct` 为 **`+26.40%`**（`rms_after = 0.13969`, `24.50 ms`），`HarUV-Hybrid` 为 **`+18.71%`**（`0.15430`, `25.27 ms`），均高于 Phase 5 `Euc-Hybrid` 的 `+17.25%`（`0.15706`, `7.81 ms`），且全部通过安全守护（`safety_passed = true`）。
2. **T2 FaceCap 跨表情（Squint 目标 ← 0.65× 减面中性供体）**：
   - **宽凹陷（`wide_dent`）**：`HarUV-Hybrid` 恢复率达到 **`+19.76%`**（`0.03393 -> 0.02722`），明显优于 Phase 5 `Euc-Hybrid` 的 `+15.56%`（`0.02865`）。
   - **局限性记录**：在中等凹陷（`medium_dent`：`+12.53%` vs `+14.88%`）与窄深凹陷（`narrow_dent`：`-2.12%` vs `-0.34%`）、健康表面零干扰漂移（`0.00163` vs `0.00116`）上，由于中性表情与 `squint` 边界环存在跨表情非等距剪切，谐波 UV 相比直接 3D 投影略微柔化了高频局部对齐细节（`g_global` 约 `0.43–0.45`），且求解耗时由 `8.3–14.4 ms` 升至 `30.5–32.4 ms`（其中谐波 UV 模块占 `22.9–24.0 ms`）。
3. **T3 Artec 真人扫描双分量（`before_rms_mm = 0.30515`）**：
   - 两个分离拓扑圆盘均被 `extract_disk_components` 自动拆解并完成零翻转谐波传参：
     - `HarUV-Hybrid` 受损区 RMS 降至 `0.25618 mm`（**`+16.05%`**），剂量 `dose_sum_mm = 16.91 mm`，洁净许可区峰值位移 `0.07375 mm`，**硬保护区域移动 `0` 顶点**，**额外折痕 `0`**（`max_fold_increase_deg = 7.999° <= 8.0°`）。
     - **对比 Phase 5 `Euc-Hybrid`**：`Euc-Hybrid` 在此近等距镜像配对上 RMS 恢复更高（`0.23807 mm`, `+21.98%`）且速度更快（`263.6 ms` vs `HarUV` 的 `1993.9 ms`，因当前 `_closest_points_with_barycentrics` 含 Python 逐点投影开销）；但 `HarUV` 对清洁区域扰动剂量更低（`16.91` vs `28.61 mm`）。在健康原扫 `original_mm` 上，`HarUV` 仅产生 `0.01121 mm` 漂移与 `0.0 mm` 硬边界漂移。
4. **T4 Fengchi V21 双层法线 + 冷重载与多视口斑马纹诊断**：
   - `HarUV-Hybrid` 耗时 `71.54 ms`（谐波 UV `41.57 ms`）。经受保护双层自定义法线（`solve_protected_normal_fairing` + `apply_isolated_custom_normals`）增强后：
     - **许可区法线离散度**：输入中位数 `33.06°`（`>3°` 顶点 `132` 个）→ `Euc-Hybrid` 几何层 `31.98°` → `HarUV-Hybrid` 几何层 `31.84°` → **`HarUV Dual-Layer` 降至 `5.58°`**（`>3°` 顶点降至 `104` 个）。
     - **2D 斑马纹与多尺度光学对比**：`multiscale_zebra_fracture` 的 `fracture_p90` 从输入 `0.1275` 降至 `HarUV-Hybrid` 的 `0.1191` 与 `HarUV Dual-Layer` 的 `0.1089`；结合 [`fengchi_phase6_harmonic_uv_dual_layer.png`](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-006/artifacts/fengchi_phase6_harmonic_uv_dual_layer.png) 可见左侧四联图中的 Clay 与 Zebra 面板在下眼睑棱面断裂处反射条纹显著连续柔顺，而右侧对比网格直观呈现了从输入锯齿、仅几何层平滑到双层法线后斑马纹贯通的光学改进。
     - **冷重载字节级审计**：`protected_loops_byte_drift = 0`，`protected_loops_normal_max_diff = 0.0`，形态键可逆（`shape_key_peak_mm = 0.9007 mm`, `shape_key_reversible = true`），下游 `1 mm` 表情叠加实测 `1.000008 mm`。

---

## 3. 实验 U：在线 3-DoF 贝叶斯偏好记忆单元（`Exp U`）

本实验在 **12 个训练补丁**（`FaceCap` + `LeePerrySmith`）与 **6 个严格保留的测试补丁**（含未见跨拓扑资产 **`Artec` 真人扫描受损/健康补丁**）上，评估 3 种不同风格倾向的美术师人格：

| 美术师人格 (`Persona`) | 训练方法 | Held-out 参数误差 $\mathbb{E}\|\hat{\theta}-\theta^*\|$ | 参数误差降幅 | Held-out 3D 网格误差 (`% span`) | 网格误差降幅 | 不确定度收缩比 ($\bar{\sigma}_{\text{after}}/\bar{\sigma}_0$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`Crisp_Detail_Preserver`** | Fixed Prior (基线) | 1.2962 | — | 0.1352% | — | 1.000 |
| | **Direct Online (12 clicks)** | **0.1267** | **-90.23%** | **0.0225%** | **-83.32%** | 0.200 |
| | **Pairwise 3D Gallery (3 rounds)** | **0.4021** | **-68.98%** | **0.1027%** | **-24.02%** | 0.249 |
| **`Silky_Smooth_Fairing`** | Fixed Prior (基线) | 2.7288 | — | 0.3684% | — | 1.000 |
| | **Direct Online (12 clicks)** | **0.2111** | **-92.26%** | **0.0133%** | **-96.39%** | 0.200 |
| | Pairwise 3D Gallery (3 rounds) | 2.0118 | -26.28% | 0.4586% | +24.49% *(劣于先验)* | 0.231 |
| **`Adaptive_Balanced_Artist`** | Fixed Prior (基线) | 0.8957 | — | 0.1987% | — | 1.000 |
| | **Direct Online (12 clicks)** | **0.1400** | **-84.37%** | **0.0265%** | **-86.69%** | 0.200 |
| | Pairwise 3D Gallery (3 rounds) | 0.9577 | +6.92% | **0.1890%** | **-4.90%** | 0.235 |

### 核心发现与工程界限

1. **直接回执模式（`Direct`）跨拓扑泛化能力极强**：仅用 `FaceCap` 与 `LeePerrySmith` 上 **12 次在线点击**，全部 3 种人格在未见过的新地形（含 **`Artec` 毫米级真人扫描**）上参数误差降低 **`84.37%–92.26%`**，3D 几何恢复与风格吻合度误差降低 **`83.32%–96.39%`**。在 `Artec` 受损补丁上，3D 网格误差由先验的 `0.178%–0.194%` 骤降至 `0.0036%–0.0135%`。
2. **成对 3D 画廊对比（`Pairwise`）的诚实局限性**：
   - 在 `Crisp_Detail_Preserver` 上成对对比稳健生效（参数误差 `-68.98%`，3D 误差 `-24.02%`），在 `Adaptive_Balanced_Artist` 上 3D 误差也小幅改善（`-4.90%`）；但在 **`Silky_Smooth_Fairing`** 上虽然参数误差降低了 `26.28%`，3D 网格误差却较先验退步了 `24.49%`（主要在 `lee_heldout_corrupt` 与 `lee_heldout_clean` 上）。
   - **根因诊断**：在基于整个 3D 网格 RMSE 做单对 `win/lose` 排序时，凸顶高度 `u0` 与保留系数 `log_keep` 在平滑区域产生多组近似等值面的非可辨识抵消（两个参数截然不同的候选网格在整体 RMS 上非常接近），叠加单次伪目标权重 `0.75` 使矩阵线性更新出现耦合偏差；说明多自由度风格偏好学习若仅依赖成对 3D 总误差反馈，需要更多查询轮次或分轴排序反馈（Listwise / Disentangled Axis Comparison），而一旦提供滑块微调后的直接参数确认（`Direct`），记忆单元即可瞬间锁定偏好。
3. **安全性、一致性与实时开销**：
   - **安全性**：全流程生成的 **100%** 候选网格通过拓扑安全守护（`all_candidates_safety_passed = true`），**硬保护边界漂移严格为 `0.0`**。
   - **JSON 持久化精确性**：`json_roundtrip_max_theta_diff = 0.0`。
   - **实时延迟**：单次后验更新平均仅 **`0.0628 ms`**，4 卡片画廊生成平均 **`0.145 ms`**，缓存双调和模态基后单候选 3D 网格合成平均 **`16.79 ms`**，完全满足交互式美术工作流毫秒级响应需求。

---

## 4. Phase 1–6 全阶段技术演进与验证总览

| 阶段 | 代号 | 核心突破 | 关键验证里程碑 |
| :--- | :--- | :--- | :--- |
| **Phase 1–2** | `001 / 002` | 受保护 Clamped 双调和流形 + 3-DoF 谱基 + CAD 四视图光学放大渲染 | `16` 个受保护安全域 `0` 违例；Zebra 比原生强 `24.6x` 检出 |
| **Phase 3** | `003` | 拓扑无关对称镜像 & Collar ICP 跨拓扑微分传递 + 双层自定义法线 | `Artec` 受损补丁 `+22.2%`、`Fengchi` 法线离散度由 `33°` 降至 `~5.5°`、冷重载 `0` 字节漂移 |
| **Phase 4** | `004` | 零真值内蕴曲率异常 Critic + 供体可信度闸门 (`trust_critic`) + 2D Zebra Critic | 健康表面零干扰漂移最高抑制 `>95%`，劣质/噪声供体自动抑制 |
| **Phase 5** | `005` | `MortonBlockBVH` / `Blender BVHTree` 双后端加速 + 先验对齐异常 Critic + 自适应盆地扩张 + 局部折痕阻尼投影 | ICP 最高提速至亚秒/数十毫秒级，全仓库 `20/20` 测试通过 |
| **Phase 6** | `006` | **多分量均值谐波圆盘跨拓扑传递（无布尔切割、钝角 0 翻转）+ 尺度不变在线 3-DoF 贝叶斯偏好记忆单元** | 4 个真实/基准场景全部 **`1.000` UV 命中与 `0` 翻转**；Direct 在线学习仅需 12 步跨拓扑（含未见 `Artec`）将 3D 风格误差降低 **`83.3%–96.4%`**，`26/26` 单元测试通过 |

---

## 5. 本阶段交付物清单

1. [`harmonic_disk_transfer.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/harmonic_disk_transfer.py)
2. [`preference_memory.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/preference_memory.py)
3. [`test_phase6.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase6.py)
4. [`run_phase6_experiments.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase6_experiments.py)
5. [`PHASE6_RESULTS.json`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE6_RESULTS.json)
6. [`M6_VARIATIONAL_MANIFOLD_006_PHASE6_REPORT.md`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/docs/M6_VARIATIONAL_MANIFOLD_006_PHASE6_REPORT.md)
