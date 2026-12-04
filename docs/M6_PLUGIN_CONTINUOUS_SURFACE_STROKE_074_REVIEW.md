# 074 独立复核 · 笑脸的提拉能接顺，原有曲面的高度仍需验证

独立复算实施交付 `695e2d65a726b989a35881204abe7d990b24c507` 的 3,944 份原件，共 974,556,835 字节，清单 SHA-256 为 `243cf64b97a86efa3ebc532e3b8db60240443fb60ab642010cf46db401ebb83d`。核对固定索引的 22 项实现/报告、32 项主要证据，以及实际测试的三个源目录，每个目录有摘要的 203 个产品源逐一与对应 Git 对象相符。 [独立复核](../verification/m6_continuous_surface_074_review/REVIEW.json) · [审计入口](../verification/m6_continuous_surface_074_review/audit.py) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_continuous_surface_stroke_074/REPORT.md)

## 笑脸的实际几何和两种取舍

独立启动 Blender 5.2.1，读入修前、两份 074 工程件和模型自己选择的成品。在内存中逐字对照 29,299 点及 57,836 个三角。每个保存件的形态键关掉都回到修前，再打开都与实际普通预览完全相符。这是 073 已揭晓的开发角色。旧笔的几何取自其真实预览及撤回记录。下表用独立留存的同一健康网格，按未标记受损三角的面积积分，并对所有受动面与两侧邻面重算共享边。 [逐稿独立重开](../verification/m6_continuous_surface_074_review/NATIVE_REOPEN.json) · [原生复算入口](../verification/m6_continuous_surface_074_review/reopen.py)

| 真实稿件 | 总位移／峰值，毫米 | 中心剩余内凹，毫米 | 未标区 RMS，毫米 | 新增超过 8° 的折边 | 原本健康的点移动超过 0.003 毫米 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 修前 | 0／0 | 0.884 | 0.23532 | — | — |
| 073 五点提拉 | 0.807／0.379 | 0.719 | 0.22371 | 5 | 0 |
| 074 同总量，模型保留 | 0.807／0.151 | 0.791 | 0.21509 | 0 | 1，最大 0.00360 |
| 074 同峰值 | 2.021／0.379 | 0.651 | 0.18528 | 0 | 4，最大 0.00902 |

旧笔相对当前姿态新增的五条超限折边中，三条也超过健康参考门。模型所选稿最大折角增加 2.634°，硬保护及圈外原生坐标保持。相同总量下中心少提约 0.072 毫米，整片误差相对修前降低 0.02023 毫米，越过该开发例原定的 0.018 毫米改善门。另一份用了约 2.50 倍总位移。两稿均还欠填，实施侧还测到每稿 87 个坐标固定的面角发生求值法线变化。模型说“无新增折面”超出了实测范围。 [模型选出的可编辑稿](D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074/consumer/geometry/app_formal_001/s01/delivery/lift-ordinary-b934b99a4eeaf587dd54cfbac4fb003d.blend)

## 谁看到了图，以及在哪一步停手

从两格真实生产收发取出本稿图片，解码 App 同一回合的实际输入，从原终答重取链接、打开文件并核实另存与重开操作。着色格有 9 次业务，同稿所需四张 1440² 图于 75.464 秒收齐，180.316 秒终答。几何格有 11 次业务，四图于 139.115 秒收齐，239.443 秒终答。两次均先看稿再选择并另存，终答共两个 Blender 文件、十张可打开的 PNG。真实交付流程 2/2。着色保留半量只证明模型作了有据选择，半量没有通过原先的完整外观指标。 [同稿图来源与时间](../verification/m6_continuous_surface_074_review/REVIEW.json)

衣身凹陷和正常衣褶各两条截线，在两个视角上均能认回 15/15 个衣料位置。真实前景使两线都变为 0/15。135 个登记面之内只有 7 个暂定可写点，周圈实际能用于求解的有 14 点，原方法至少需要 24。保留衣物测量和正确停手，跨衣物修复、保存与模型选稿均未实测。常规回归旧版和候选同为 41/43，两项共同旧断言失败。正式桌面继续使用 006。 [衣身原件](D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074/garment/post_freeze_replay_001/RING_RESULT.json)

## 接下来验证原形是否可推断

当前开发例已有能独立重开的连续笔触。缺口是落笔前能否说出应达到的高度、皮肤接入脸颊的坡度和可接受的误差。此前在同一人十种表情、两个眼周区域的隐藏深度上，周边二次拟合与加同角色表情的中位误差分别为 0.563 和 0.292 毫米。075 将新增一项有独立真值的对侧参照试验。规划侧已实际下载、校验并读取两份独立发布的头部原生几何，Artec Face 为 150,002 个点、300,000 个三角，Lee Perry-Smith 版本为 9,279 个顶点记录、17,684 个三角。只核来源、拓扑与原始尺度，未对两份眼周中央作预测或评分。源文件留在本机，Git 只记录出处、摘要和复现实验入口。 [先导及目标方案](M6_SURFACE_TARGET_REFERENCE_PLAN.md) · [两套来源的实际记录](../verification/m6_continuous_surface_074_review/HOLDOUT_SOURCES.json) · [Artec 3D 发布页](https://www.artec3d.com/3d-models/face) · [Lee Perry-Smith 模型与署名](https://github.com/mrdoob/three.js/tree/r169/examples/models/gltf/LeePerrySmith)
