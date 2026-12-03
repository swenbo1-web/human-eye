# 052 风持眼下联合稿

**同一笔真实写后核验通过，已交可编辑副本。** 051 因原余额无法核完的 132 张作用面，本轮从 Blender 的新几何逐张查完。随后用普通插件复量、核接触与翻面、实际保存一次。另一个 Blender 进程重开，形态键权重从 1 切到 0 能恢复修前，从 0 切回 1 精确恢复已核稿。原资产保持不变。

[可编辑 Blender 稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend) · [眼下高清](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/closeup_comparison.png) · [鼻侧峰位](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/nasal_peak_comparison.png) · [斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/target_angle_comparison.png) · [全脸](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/portrait_comparison.png)

## 真实几何与保护

| 登记截线读数（毫米） | 修前 | 轻微档 | 轻档 | 联合稿 |
|---|---:|---:|---:|---:|
| 7 毫米主线，橙框中心比蓝框多凹 | 0.76510 | 0.55917 | 0.30742 | **0.30742** |
| 主线鼻侧最高点高于自身两端连线 | 0.04624 | 0.14070 | 0.25628 | **0.14066** |
| 主线下方 0.5 毫米的平行线，两侧中心差 | 0.53946 | 0.35761 | 0.13535 | **0.14258** |

主线两项联合目标均通过 0.008 毫米容差。中心同一材料点的外提量、两端深度和整条线谷底与轻档相同。主线谷底相对两端连线为 −0.231790 毫米，位于中心往外侧 0.565 毫米。新鼻侧最高点相对修前朝中心移动约 0.846 毫米，实际在距中心 1.120 毫米处。修前峰位所在皮肤的向外位移为 0.175070 毫米，该处高度现为 0.140608 毫米。平行线相对修前差值缩小 0.39688 毫米，较轻档多凹 0.00723 毫米。整片两侧共同有效采样仍为 251/377，保持未知。[普通同稿双眼](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/BALANCED_OPPOSITE_EYE.json) · [独立原生线及保护](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/INDEPENDENT_BEFORE_SAVE.json)

从修前算，最终稿只移动许可内 56 点、130 张面。写后从上一轻微稿切换时必须同时覆盖相对两态发生变化的 57 点、132 张面。总位移约 6.210 毫米，峰值 0.551 毫米，最大边位移梯度 0.351272，未超原轻档。208 对原生相邻面最大夹角变化 20.709°，未超原限。下睑、左眼、九锁点、圈外及原键不变。接触实检新增穿插、边接触和翻面均为零。125 个坐标不动的角点求值法线有变化，最大 12.353°，原始法线层保持。结果覆盖登记视向和当前姿态的实际端点。[保护与接触回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/BALANCED_PRODUCT_REVIEW.json) · [独立重开与实收六图核验](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/audit/INDEPENDENT_SAVED_AUDIT_001.json)

同机位 14 毫米近景逐一重渲四份真实文件。鼻侧裁图以真实原峰和新峰的投影定位，两个位置均经当前相机首层复查。橙、蓝短刻度分别标修前峰位与联合稿峰位的横坐标。近景可辨鼻侧原有明暗边带，四稿边带色调和宽度有局部变化。全脸图上变化很轻，单凭图不判整片平顺或美术取舍。图像只做原尺寸拼接和同框裁切。[渲染及原图索引](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/RESULT.json) · [鼻侧图与测点](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/NASAL_PEAK_VISUAL.json)

## 原额度与实际成本

四遍写前仍用 27,565,920 个包围盒行。写后原需 6,738,336 个，与仅余 2,434,080 不相容。新粗筛只保留与全部目标面封闭外框可能重叠的 298 面，以原对象和面号沿原路线判断。写后实际消耗 193,042 行，包含目标外框 264、场景比较 51,048、掩码索引 102,096、保留写入 298、逐目标比较 39,336。全次合计 27,758,962，余额 2,241,038。精算 1,828 对，裁剪 33,467，独立穷举的逐目标候选和顺序完全相同。写后 132/132 净可见，零未知、零已挡。保留数组和原生索引实际额外 16,688 字节，新增临时空间保守上界 408,416 字节。[实际写后](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/BALANCED_PREVIEW.json) · [同一端点穷举对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/INDEPENDENT_ACTUAL_OCCLUSION.json) · [封存三态与边界复验](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/audit/fixed_001/RESULT.json)

实际普通完整窗口 56.371 秒。联合计划 3.947 秒，联合试笔 1.184 秒，其中真实写后采集 0.024 秒、遮挡检查 0.525 秒。同稿双眼读取 1.485 秒，几何保护复核 0.853 秒，实收六图 5.270 秒／9,206,798 字节，存盘 0.450 秒，普通独立重开 1.911 秒，另一个冷 Blender 与开关验证 3.099 秒。照片四态的独立重渲及拼图另计 19.071 秒。同一写后端点带原生追踪的离线穷举和新路墙钟各 0.451 和 0.446 秒，另计，不作为实时耗时或提速结论。[逐段成本及原图到达](ORDINARY_ROUTE.md)

## 拒绝与回滚控制

最终候选在真实 Blender 遇到原窄前景时于写前拒绝，零试笔、零保存。将同一实际现场直接送新粗筛，与原穷举得到同一个挡片和全部四对外来候选。碰边、单浮点单位邻近、同网格和实例的对照保持原判，未采到的表面仍返回未知。余额不足的隔离强制控制使用最终候选和实际写入，由测试人工只留 100 次可用工作，保留原上限。写后新筛在进入全场扫描前返回未知，原坐标、法线、形态键与活动轻微稿逐值恢复。该控制不计入主例，零保存，整窗 25.617 秒。原窄前景整窗 10.206 秒；自有普通 Blender、后台渲染、stdio 和端口都已回收。正式桌面、模型、训练、远端均不在本轮范围。[最终产品真实前景](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/audit/INDEPENDENT_FOREGROUND_AUDIT_001.json) · [强制实际写后回滚](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/forced_rollback_001/RESULT.json)
