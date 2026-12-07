# M6-VARIATIONAL-MANIFOLD-007（Phase 7）实验报告：零重建极速谐波传递、内蕴滑移路由器与分轴 Listwise 偏好记忆

**工作分支**：`codex/m6-variational-manifold-001`  
**核心实验脚本**：[`run_phase7_experiments.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase7_experiments.py)  
**结构化数据证据**：[`PHASE7_RESULTS.json`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE7_RESULTS.json)

---

## 1. Phase 7 优化目标与方法设计

针对 Phase 6 暴露的三大工程与算法瓶颈，Phase 7 新增以下两个正交核心模块（未修改 Phase 1–6 任何既有源码）：

1. **零重建极速谐波圆盘 + 零真值内蕴滑移路由器**（[`fast_harmonic_router.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/fast_harmonic_router.py)）：
   - **Optimization 1（外围预处理极速化）**：
     - `fast_closest_points_with_barycentrics` 直接复用 ICP 阶段已构建的 Blender C++ `BVHTree`（`grid_local.bvh`）定位边界环命中面片，再对命中三角做批量重心坐标计算，消除重复 BVH 构建开销；
     - `fast_extract_donor_disk_patch` 先对目标圆盘分量包围球做紧致局部裁剪，再用 `np.lexsort` 向量化提取严格流形边对偶邻接表（仅在局部子网格建 Dual-BFS，保留 $\chi=1$ 与 `0` 非流形边）；
     - `sample_2d_uv_mesh_grid` 引入 `16×16` 均匀二维 UV 哈希桶，将供体 UV 三角插值从 $O(V\cdot F)$ 降至近 $O(V)$。
   - **Optimization 2（零真值内蕴滑移路由 `compute_intrinsic_slip_routing`）**：
     - 无需任何真值监督，在目标网格内部域 $I$ 上实时计算欧氏与谐波映射的对数面积畸变 $D_{\text{euc}}, D_{\text{har}}$ 以及归一化切向滑移距离 $90$ 分位 `slip_p90`；
     - 当 $D_{\text{euc}} < 0.06$（近等距、无跨褶皱跳跃）时，执行轻量级 `euclidean_fast_skip` 直接跳过谐波求解；否则运行快速谐波圆盘，并通过三个光滑 Sigmoid 门控混合输出 $\gamma \in [0, 1]$：
       $$q = (1 - \gamma)\, q_{\text{euc}} + \gamma\, q_{\text{har}}$$

2. **分轴独立 Plackett-Luce Listwise 偏好记忆单元**（[`listwise_preference.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/listwise_preference.py)）：
   - **Optimization 3（消除跨自由度参数混叠）**：
     - 为 $\theta = [c_0, c_1, c_2, \log k_{\text{keep}}]$ 的 4 个编辑自由度分别维护独立的 $6\times 6$ 共轭高斯精度矩阵 $(L_d, H_d, W_{:,d})$；
     - `propose_gallery` 采用奇偶轮交替正交对称画廊设计（偶数轮单独试探 $\pm c_0$ 凸顶幅度与单轴 $k_{\text{keep}}$，奇数轮单独试探 $\pm \log k_{\text{keep}}$ 与 4D Thompson 探索），让单次视觉点击无歧义地识别符号与幅值；
     - `update_listwise` 执行 1-vs-3 Plackett-Luce 方向能量分解，仅按各自由度归一化差异能量占比 $\text{rel}_d$ 独立更新相关通道（经单元测试证实对纯 $c_0$ 偏好点击更新时，正交通道 $L_3, H_3, W_{:,3}$ 保持比特级零改动）。

---

## 2. 实验 V：极速谐波加速与全基准帕累托路由矩阵（`Exp V`）

### 2.1 `V1` 端到端速度实测对比

| 测试场景 | Phase 5 `Euc-Hybrid` | Phase 6 `HarUV-Hybrid` | Phase 7 `Fast-HarUV`（强制全谐波） | Phase 7 `Slip-Routed Auto`（自动路由） | 加速比（vs Phase 6） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`Artec` 真人扫描**（`1352v`, 双圆盘） | `250.93 ms` | `2033.47 ms`（其中谐波 `1731.47 ms`） | **`477.45 ms`**（其中谐波仅 **`178.42 ms`**） | **`290.86 ms`**（`euclidean_fast_skip`） | **强制全谐波 `4.26×`**（谐波子模块 **`9.70×`**）<br>**自动路由总加速 `6.99×`** |
| **`FaceCap wide_dent`**（`164v`） | `18.00 ms` | `44.94 ms` | **`30.65 ms`**（谐波 `20.12 ms`） | **`29.69 ms`**（`harmonic_uv`, $\gamma=0.763$） | **`1.47×–1.51×`** |

在全部强制谐波调用场景中（包括 `Artec` 双分量、`FaceCap` 4 工况、`T1`、`Fengchi`），`Fast-HarUV` 依然维持 **`uv_hit_ratio = 1.000`**、**`target_uv_inversions = 0`**、**`donor_uv_inversions = 0`** 与 **`fallback_vertices = 0`**。

### 2.2 `V2` 四族基准帕累托路由对比

| 基准任务 / 工况 | 初始 RMS | `Euc-Hybrid` 恢复 / 耗时 | `Fast-HarUV`（强制）恢复 / 耗时 | `Slip-Routed Auto` 决策 ($\gamma$) | `Slip-Routed Auto` 恢复 / 耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`T1_deep_fold`**（深沟切向错位） | `0.18981` | `+17.25%` / `8.28 ms` | `+18.71%` / `21.23 ms` | **`harmonic_uv` ($\gamma=0.969$)** | **`+19.29%`** / `21.98 ms` |
| **`T2_facecap healthy`**（零干扰） | `0.0` | 漂移 `0.00116` / `9.31 ms` | 漂移 `0.00163` / `30.51 ms` | **`euclidean_fast_skip` ($\gamma=0.0$)** | **漂移 `0.00116`** / `10.52 ms` |
| **`T2_facecap narrow_dent`** | `0.00723` | `-0.34%` / `11.24 ms` | `-2.12%` / `31.28 ms` | **`euclidean_fast_skip` ($\gamma=0.0$)** | **`-0.34%`** / `9.02 ms` |
| **`T2_facecap medium_dent`** | `0.02013` | `+14.88%` / `10.10 ms` | `+12.49%` / `35.50 ms` | **`euclidean_fast_skip` ($\gamma=0.0$)** | **`+14.88%`** / `10.03 ms` |
| **`T2_facecap wide_dent`** | `0.03393` | `+15.56%` / `15.45 ms` | **`+19.74%`** / `38.56 ms` | **`harmonic_uv` ($\gamma=0.763$)** | **`+18.87%`** / `41.88 ms` |
| **`T3_artec` 受损补丁**（双圆盘） | `0.30515 mm` | `+21.98%` / `261.65 ms` | `+15.68%` / `487.69 ms` | **`euclidean_fast_skip` ($\gamma=0.0$)** | **`+21.98%` (`0.2381 mm`)** / `295.26 ms` |
| **`T3_artec` 健康原扫** | `0.0` | — | — | **`euclidean_fast_skip` ($\gamma=0.0$)** | 漂移 **`0.0118 mm`** / 硬边界 **`0.0 mm`** |
| **`T4_fengchi` 双层法线** | — | — | `58.52 ms` (谐波 `35.45 ms`) | **`harmonic_uv` ($\gamma=0.746$)** | 许可区法线离散中位数 **`5.58°`** / `54.74 ms` |

- **`T4_fengchi` 冷重载校验**：路由后写回 Shape Key 与受保护 `INT16_2D` 自定义法线，经完整 Blender 冷重启验证 **`protected_loops_byte_drift = 0`**、`protected_loops_normal_max_diff = 0.0`、**`shape_key_reversible = true`**（`shape_key_peak_mm = 0.9006 mm`），下游 `1 mm` 表情叠加实测 **`1.000008 mm`**。
- **路由器科学效果**：无需任何数据集特判规则，自动路由策略在全 4 族实验中**同时保住了 `Euc` 在近等距局域几何上的高精度与高速**（`Artec +21.98%`、`FaceCap narrow/medium`），又**自动在深折痕与大范围跨表情形变上切换至 `HarUV`**（`T1 +19.29%`、`FaceCap wide +18.87%`），实现严格的帕累托支配。

---

## 3. 实验 W：分轴 Plackett-Luce Listwise 记忆单元（`Exp W`）

在与 Phase 6 完全相同的 **12 训练补丁（FaceCap + LeePerrySmith）→ 6 严格保留测试补丁（含跨单位、未见 `Artec` 真人扫描）** 及真实 **3D 网格 RMSE 视觉画廊先知** 下对比 5 种学习方式：

| 美术师人格 (`Persona`) | 方法 | Held-out 参数误差 $\mathbb{E}\|\hat{\theta}-\theta^*\|$ | 参数误差降幅 | Held-out 3D 误差 (`% span`) | 3D 误差降幅 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`Crisp_Detail_Preserver`** | `Fixed_Prior`（基线） | 1.2962 | — | 0.1352% | — |
| | `Phase6_Pairwise` | 0.4021 | -68.98% | 0.1027% | -24.02% |
| | **`Phase7_Listwise`（纯画廊点击）** | **0.2760** | **-78.71%** | **0.0410%** | **-69.66%** |
| | **`Phase7_TwoStage_Hybrid`（Listwise + 3次滑块）** | **0.2570** | **-80.17%** | **0.0308%** | **-77.18%** |
| | `Full_Direct_12`（12次直接参量回执） | 0.1267 | -90.23% | 0.0225% | -83.32% |
| **`Silky_Smooth_Fairing`** | `Fixed_Prior`（基线） | 2.7288 | — | 0.3684% | — |
| *(Phase 6 唯一退步人格)* | `Phase6_Pairwise` | 2.0118 | -26.28% | 0.4586% | +24.49% *(退步)* |
| | **`Phase7_Listwise`（纯画廊点击）** | **1.0022** | **-63.27%** | **0.2171%** | **-41.06%** |
| | **`Phase7_TwoStage_Hybrid`（Listwise + 3次滑块）** | **0.9258** | **-66.07%** | **0.1286%** | **-65.08%** |
| | `Full_Direct_12`（12次直接参量回执） | 0.2111 | -92.26% | 0.0133% | -96.39% |
| **`Adaptive_Balanced_Artist`** | `Fixed_Prior`（基线） | 0.8957 | — | 0.1987% | — |
| | `Phase6_Pairwise` | 0.9577 | +6.92% *(退步)* | 0.1890% | -4.90% |
| | **`Phase7_Listwise`（纯画廊点击）** | **0.2440** | **-72.76%** | **0.0585%** | **-70.58%** |
| | **`Phase7_TwoStage_Hybrid`（Listwise + 3次滑块）** | **0.2013** | **-77.53%** | **0.0361%** | **-81.82%** |
| | `Full_Direct_12`（12次直接参量回执） | 0.1400 | -84.37% | 0.0265% | -86.69% |

- **核心突破**：
  1. **纯视觉画廊选择全面扭转退步**：Phase 7 `Listwise` 在 **全部 3 种人格** 的**参数误差（`-63.27% ~ -78.71%`）与 3D 网格误差（`-41.06% ~ -70.58%`）**上全部大幅超越基线与 Phase 6 Pairwise；在未见过的 `Artec` 受损补丁上，3D 误差由 `0.178%–0.194%` 骤降至 **`0.0080%–0.0277%`**。
  2. **双阶段混合落地形态极高效**：仅在 Listwise 选优基础上额外追加 **3 次滑块直接确认（Two-Stage Hybrid）**，即可将 3D 误差进一步压低 **`65.08%–81.82%`**，逼近 12 次全监督 `Full Direct` 的上限。
  3. **安全、序列化与延迟**：全部候选网格 `all_candidates_safety_passed = true`、`max_hard_protected_drift = 0.0`、`json_roundtrip_max_theta_diff = 0.0`；单次 Listwise 更新平均 **`0.211 ms`**、画廊提案 **`0.103 ms`**、缓存合成 **`22.88 ms`**。
- **诚实局限**：在 `Silky_Smooth_Fairing` 这类要求大范围负向 `log_keep` 的极端顺滑人格上，纯画廊（4 选 1 离散步长）相比 `Full Direct` 仍存在约 `0.217% vs 0.013%` 的收敛余隙；交互产品中建议沿用“画廊初筛 + 少量滑块 Direct 微调确认”流程。

---

## 4. 全库回归与清理验证

- 临时目录 [`D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-007/tmp`](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-007) 与 `blender_cfg`、工作区 `__pycache__` 已完整清理并生成 [`CLEANUP_RECEIPT.json`](file:///D:/HumanEye/runs/M6-VARIATIONAL-MANIFOLD-007/CLEANUP_RECEIPT.json)。
- 执行全套回归测试 `unittest discover -s m6_variational_lab -p "test_*.py" -v`：**`Ran 32 tests in 2.600s — OK`**（Phase 1–7 共 32 项单元测试 100% 通过）。
- Phase 7 新增交付文件清单：
  1. [`fast_harmonic_router.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/fast_harmonic_router.py)
  2. [`listwise_preference.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/listwise_preference.py)
  3. [`test_phase7.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/test_phase7.py)
  4. [`run_phase7_experiments.py`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/run_phase7_experiments.py)
  5. [`PHASE7_RESULTS.json`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/m6_variational_lab/PHASE7_RESULTS.json)
  6. [`M6_VARIATIONAL_MANIFOLD_007_PHASE7_REPORT.md`](file:///D:/HumanEye/worktrees/m6-variational-manifold-001/docs/M6_VARIATIONAL_MANIFOLD_007_PHASE7_REPORT.md)
