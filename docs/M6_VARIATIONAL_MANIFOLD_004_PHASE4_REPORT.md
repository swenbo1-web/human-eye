# M6 第四阶段实验报告：拓扑无关局部语境批评器与置信度门控混合求解器 (`M6-VARIATIONAL-MANIFOLD-004`)

## 1. 阶段目标与方法架构

前三阶段分别构建了**受保护变分曲面求解（Phase 1）**、**稀疏 CSR/PCG + PDAS 去穿插 + `INT16_2D` 双层隔离（Phase 2）**与**跨拓扑/跨对称/跨表情差分迁移（Phase 3）**。但在工程落地与通用化上仍存在两大缺口：
1. **何时该修、该修多深（Zero-GT Anomaly Critic）**：无条件对健康表面运行跨拓扑/镜像迁移会引入不必要形变（如健康 `Artec` 因天然左右不对称产生的 `0.111 mm` 漂移）；
2. **何时信任跨拓扑供体（Donor Trust Critic）**：在 `Phase 3 实验 H` 中已暴露出“重度抽面 + 缺失微观细节供体 + 欧氏最近点采样噪声”带来的负迁移风险。

为此，Phase 4 在 `m6_variational_lab/context_critic.py` 中实现了纯 NumPy、完全拓扑与单位尺度无关的**局部语境批评器与混合求解器**：
- **双通道纯内在异常批评器（`score_surface_anomaly_critic`）**：
  - 使用完全位于边界 $B$ 内部的无污染三角面子集（`b_faces = sub_faces[B[sub_faces].all(axis=1)]`）进行护城河基线校准，彻底隔绝损坏区与保护圈交界斜坡的跨界污染。
  - **通道 1（同量纲 1-Ring 法向粗糙度超额）**：比较目标网格与 $C^1$-clamped 双调和光滑基面 $x_{\text{base}}$ 在 1-Ring 邻域的法向均方根偏转角超额 $\Delta\phi_i = \max(0, \phi_{\text{deg}}(x_0)_i - \phi_{\text{deg}}(x_{\text{base}})_i)$，由无污染护城河 1-Ring 基准 $\max(\text{MAD}_\phi, 0.35\,\text{med}_\phi, 1.5^\circ)$ 归一化。
  - **通道 2（内在面积尺度挠度）**：以可动区总表面积的平方根 $L_{\text{area}} = \sqrt{\text{Area}(I)}$ 替代易受狭长拓扑拉伸的外包盒对角线，计算 $\|x_{0, i} - x_{\text{base}, i}\| / (0.025 \cdot L_{\text{area}})$。
  - 两通道在可动区内部各自经 2 轮 1-Ring 平滑后取最大值融合（`z_thresh = 1.6, z_scale = 1.5`），映射为逐顶点异常置信度 $a_i \in [0, 1]$。
- **跨拓扑供体信任批评器（`score_reference_trust_critic`）**：
  - 仅利用护城河 $B$ 与局部投影几何计算**护城河法向一致性 $g_{\text{norm}}$**、**护城河贴合度 $g_{\text{fit}}$** 与 **护城河高通采样抖动 vs 细节信噪比 $g_{\text{dsnr}}$**（$\text{DSNR} = \text{rms}(\delta_{\text{ref}}) / \text{rms}(r_{\text{hf}})$），输出全局信任度 $g_{\text{global}}$ 与逐顶点局部信任度 $g_i$。
- **Rayleigh 弯曲模态刚度匹配的混合求解器（`solve_critic_gated_hybrid`）**：
  - 构造混合先验 $x_{\text{hybrid}, I} = x_{\text{base}, I} + g_I \cdot (\text{detail\_scale} \cdot \delta_{\text{ref}, I})$，并按实际位移场在双调和算子 $A_{II}$ 下的低频弯曲 Rayleigh 商 `rayleigh_scale = (d_I^T A_II d_I) / (d_I^T M_I d_I)` 标定保持项与数据项权重（避免高频对角刚度 `diag(A_II)` 将低频修复模态锁死），保留硬保护区严格零漂移。
- **2D 光学斑马纹结构张量批评器（`compute_zebra_continuity_score`）**：
  - 在 `Quad-Reflex` 的 Zebra 反射通道 ROI 上用 7-tap 可分离高斯平滑结构张量计算方向相干度 `coherency_mean` 与双倍角方向场弯折能量 `kink_energy`。

---

## 2. 单元测试验证 (`test_phase4.py`)

执行 `D:\Tools\blender5.2\5.2\python\bin\python.exe -B D:\HumanEye\worktrees\m6-variational-manifold-001\m6_variational_lab\test_phase4.py -v`：
- **测试规模**：`Ran 4 tests in 0.225s` — **4/4 全部通过（OK）**。
- **验证覆盖**：健康弯曲曲面零干扰及硬保护 `0.0`、受损/强噪错配供体识别（`g_global < 0.25`）并自动回退零参考修复、稀疏 `PCG` 与稠密 `Cholesky` 一致性（`< 1e-4`）、以及 2D Zebra 结构张量对光滑平行条纹与局部折痕/噪声条纹的区分能力。

---

## 3. 实验 L / M / N / O 实测数据与客观分析

所有实验均在隔离 Blender 5.2.1 LTS 环境下执行（总耗时 `226.04 s`），完整指标见 `m6_variational_lab/PHASE4_RESULTS.json`。

### 3.1 实验 L1：健康网格零干扰验证

| 健康测试场景 | Phase 3 无条件迁移漂移 (RMS / Peak) | Phase 4 批评器门控漂移 (RMS / Peak) | 健康漂移降幅 | Anomaly Critic (`mean / p90 / is_healthy`) | 判定模式 / 硬保护漂移 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `FaceCap` 健康 Squint 表情 | 0.005359 / 0.016896 | **0.001182 / 0.005554** | **77.95%** | `0.0036 / 0.0000 / true` | `healthy_no_op` / **0.0** |
| `Artec` 健康 `original_mm` | 0.111008 / 0.301406 mm | **0.011844 / 0.044451 mm** | **89.33%** | `0.0004 / 0.0000 / true` | `healthy_no_op` / **0.0 mm** |

- 在保持对健康交叉参考真实信任评估（`g_global = 0.6699 / 0.8856`）的同时，异常批评器准确识别出目标网格本身处于健康连续态，使无谓漂移分别削减 **77.95%** 与 **89.33%**。

---

### 3.2 实验 L2：LeePerrySmith 恶劣抽面/噪声供体自动拒斥与负迁移消除

复现 Phase 3 实验 H（`ratio=0.55` 抽面+刚性偏移）并增加极端恶劣供体（`ratio=0.25 + 顶点高斯噪声 std=0.04`）：

| 供体质量 | 畸变尺度 | 修复前 RMS | Phase 1 零参考 | Phase 3 无条件跨拓扑 | Phase 4 混合求解 | `g_global` / `dsnr` | `p90_anomaly` / 判定模式 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `decimated_055_rigid` | `narrow_dent` | 0.03709 | +4.18% | +1.21% | **+0.51%** | 0.0217 / 3.62 | 0.0959 / `healthy_no_op` |
| `decimated_055_rigid` | `medium_dent` | 0.09484 | -2.22% | **-1.61%**（负迁移） | **+0.62%** | 0.0080 / 4.09 | 0.4786 / `zero_ref_fallback` |
| `decimated_055_rigid` | `wide_dent` | 0.14714 | +1.41% | **-0.52%**（负迁移） | **+1.75%** | 0.0001 / 5.39 | 0.9189 / `zero_ref_fallback` |
| `corrupted_025_noise004` | `narrow_dent` | 0.03709 | +4.18% | +0.66% | **+0.51%** | 0.0003 / 2.44 | 0.0959 / `healthy_no_op` |
| `corrupted_025_noise004` | `medium_dent` | 0.09484 | -2.22% | **-1.96%**（负迁移） | **+0.62%** | 0.0004 / 2.80 | 0.4786 / `zero_ref_fallback` |
| `corrupted_025_noise004` | `wide_dent` | 0.14714 | +1.41% | **-0.71%**（负迁移） | **+1.75%** | 1.3e-7 / 3.67 | 0.9189 / `zero_ref_fallback` |

**结果解析**：
- 供体信任批评器给出接近 0 的 `g_global`（`1.3e-7 ~ 0.0217`），精准截断了抽面与带噪供体的污染信号，并将中/大凹陷自动路由至 `zero_ref_fallback`，在 **6 组全部测试用例中彻底消除负迁移（全部 `≥ +0.51%`，硬保护漂移严格 `0.0`）**。

---

### 3.3 实验 M：FaceCap 跨表情保真对比（抽面中性面 → 激活 Squint 表情）

| 畸变尺度 | 修复前 RMS | Phase 1 零参考 | Phase 3 无条件迁移 | Phase 4 混合求解 | `g_global` | `mean / p90_anomaly` | 判定模式 / 硬保护 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `narrow_dent` | 0.007230 | -48.92% | **+18.69%** | -0.76% | 0.6790 | `0.0079 / 0.0074` | `healthy_no_op` / 0.0 |
| `medium_dent` | 0.020133 | +46.23% | **+45.08%** | +5.50% | 0.7494 | `0.0996 / 0.3811` | `cross_topology_hybrid` / 0.0 |
| `wide_dent` | 0.033926 | +46.22% | **+25.68%** | +12.84% | 0.6380 | `0.3525 / 0.6915` | `cross_topology_hybrid` / 0.0 |

> [!NOTE]
> **零真值保守门控 vs 已知先验振幅的真实权衡（诚实记录）**：
> - `Trust Critic` 在三档跨表情测试中均维持高信任度（`g_global = 0.638–0.749`），且在 `medium_dent` 与 `wide_dent` 上准确激活 `cross_topology_hybrid`（`p90_anomaly = 0.381 / 0.691`）。
> - 但对于 `narrow_dent`（`rms_before = 0.00723`），其局部位移与角变均小于宿主 Squint 激活表情自身的皮肤皱褶基底波动，因此零真值异常批评器保守判为健康区间（`-0.76%`）；同时，由于默认值 `keep_weight = 8.0` 对凹陷边缘（`1 - a_I` 较高区域）施加了较强的零干扰保持阻尼，中/宽凹陷的修复幅度（`+5.50% / +12.84%`）较 Phase 3 无条件迁移更保守——这是“完全禁止误伤健康表情区（实验 L1 `77.95%` 减漂）”下的结构性收益折中。

---

### 3.4 实验 N：Artec 524 面无历史参考 · 纯对侧镜像 Pareto 前沿扫描

完全不使用历史真值存档，评估默认 `keep_weight = 8.0` 与敏感度扫描 `keep_weight ∈ {2.0, 8.0, 24.0}`（`anomaly_critic: mean=0.1271, p90=0.6937`, `trust_critic: g_global=0.8857`, 全部 `hard_protected_moves = 0/0`, `adjacent_normals_reversed = 0`, `max_fold_increase_deg ≤ 7.999°`）：

| 方案与权重 | 524 面 RMS (mm) | RMS 降幅 | 超容差面积 (`before=59.70 mm²`) | 超容差面积扩张 | 干净许可区峰值漂移 (mm) | 总移动剂量 `dose_sum` (mm) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Phase 3 无条件对侧镜像** | **0.19526** | **+36.01%** | 82.75 mm² | -38.62% | 0.2637 | 98.05 |
| Phase 4 (`keep_weight = 2.0`) | 0.24510 | +19.68% | 63.47 mm² | -6.32% | 0.0448 | 21.13 |
| **Phase 4 默认 (`keep_weight = 8.0`)** | 0.24970 | **+18.17%** | **62.07 mm²** | **-3.97%** | **0.0275** | **17.39** |
| Phase 4 (`keep_weight = 24.0`) | 0.25688 | +15.82% | **61.47 mm²** | **-2.96%** | **0.0164**（低于 `0.021 mm` 容差） | 14.17 |

- **Pareto 突破意义**：Phase 4 在默认 `keep_weight = 8.0` 下仍稳健保持 **+18.17%** 的无历史参考 RMS 降幅（大幅超越 Baseline-078 使用历史真值时的 `9.28%`），同时将 Phase 3 因天然左右脸不对称引发的超容差面积扩张从 **-38.62% 锐减近 90% 至 -3.97%**、干净许可区峰值漂移压缩 **9.6 倍**（`0.2637 → 0.0275 mm`），`keep_weight = 24.0` 更可将其压低至 `0.021 mm` 重复精度容差线以下（`0.0164 mm`）。

---

### 3.5 实验 O：凤驰实操高模跨版本迁移 + 双层隔离 + 2D Zebra 光学闭环批评

`CURRENT_NATIVE (28,318v) <- ARCHIVE_NATIVE (27,560v)` 4 组对比（耗时 `225.82 ms`，`phase4_anomaly_critic: mean=0.1201, p90=0.4226`, `phase4_trust_critic: g_global=0.0769` 识别 `rms_r_hf=0.642 mm` 跨版本错配后转入 `zero_ref_fallback`）：

| 对照组 | `normal_div_median` / `>3°` 顶点数 | `Zebra` 结构张量 `coherency_mean` | `Zebra` 方向弯折能量 `kink_energy` | Zebra 光学放大 (`vs Arm0`) | 冷重开字节漂移 / Shape Key / 下游 `+1.0 mm` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `Arm0_Original` | 33.06° / 132 | 0.9210 | 0.0602 | — | — |
| `Arm1_Naive_Archive` | 32.92° / 132 | 0.9178 | 0.0634 | 46.46x（局部撕裂突变） | `0 byte / max_diff=0.0` / 可逆 (`0.1199 mm`) / `1.000008 mm` |
| `Arm2_Phase3_DualLayer` | **3.74° / 94** | 0.9093 | 0.0675 | 6.22x | `0 byte / max_diff=0.0` / 可逆 (`0.0767 mm`) / `1.000008 mm` |
| **`Arm3_Phase4_CriticGated_DualLayer`** | **4.40° / 94** | **0.9162**（优于 Arm2） | **0.0654**（优于 Arm2） | **6.224x** | `0 byte / max_diff=0.0` / 可逆 (`0.6621 mm`) / `1.000008 mm` |

- **关于 2D Zebra 结构张量物理局限的诚实记录**：从对比图 [fengchi_phase4_critic_zebra_ablation.png](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-004/artifacts/fengchi_phase4_critic_zebra_ablation.png) 与数值可见，`Arm3` 相比 `Arm2` 进一步提升了 `coherency_mean`（`0.9093 → 0.9162`）并降低了 `kink_energy`（`0.0675 → 0.0654`）；但 `Arm0_Original` 在全局 ROI 上呈现出更高相干度（`0.9210`）与更低弯折能量（`0.0602`），原因是未修复的**平直锐利三角面片在多边形面内呈常数法向，反而反射出笔直锐利的线性斑马条纹**，而经 $C^1$ 光顺曲面修复后的眼睑连续过渡区呈现平滑弯曲的椭圆等照度弧线，导致全局二阶方向场梯度统计值天然略高。因此，全局 2D 结构张量更适合同类光滑曲率等级间的相对对比（如 `Arm2 vs Arm3`），跨“平直面片 vs 光顺曲面”场景时仍需结合 3D 法向离散度（`33.06° → 3.74°~4.40°`）联合判别。

---

## 4. M6 第一～四阶段完整技术演进总览

| 阶段 | 核心算法资产 | 关键可验证指标收益 | 已探明并诚实记录的物理/数学边界 |
| :--- | :--- | :--- | :--- |
| **Phase 1** | 零参考极小/双调和混合流形 + Quad-Reflex 光学检查器 | Artec 零参考 RMS **+20.43%**；Zebra 放大微米级缺陷 **6.4x** | 12 万面级稠密组装慢；无非穿插硬约束 |
| **Phase 2** | 稀疏 CSR/PCG + PDAS 去穿插 + `INT16_2D` 双层隔离 | Artec RMS **+33.36%**、穿插归零；非可动区法向字节漂移 **0** | 局限于同拓扑供体 |
| **Phase 3** | 2-Ring Kabsch ICP + 双调和基面-细节解耦 | FaceCap 跨表情窄凹陷 **-48.92% → +18.69%**；Artec 纯对侧镜像 **+36.01%**（超越 078）；凤驰法向离散 **32.92° → 3.74°** | 强抽面缺细节供体发生切向漂移负迁移；无条件镜像放大健康非对称区面积 |
| **Phase 4** | 纯护城河双通道异常批评器 + DSNR 供体信任批评器 + Rayleigh 混合求解 + 2D Zebra 结构张量 | 健康漂移锐减 **77.95%~89.33%**；Lee 恶劣供体 **0 负迁移**；Artec 干净面积扩张削减近 **90%**（**-38.62% → -3.97%**）且 RMS 保持 **+18.17%**；凤驰双层 **0 字节漂移** 且 Zebra 连贯度优于 Phase 3 | 微小凹陷隐匿于强激活表情皱褶内会触发保守不干预；2D Zebra 结构张量在“锐利平直三角面片 vs 连续曲面弧线”间存在分段平直偏置，需结合 3D 法向离散联合评估 |
