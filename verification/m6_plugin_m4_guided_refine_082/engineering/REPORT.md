# 082 普通插件工程联测

M6 固定 `aba88a2f`，M4 固定 `f0006b46`。同一个真实 Artec 当前稿上，普通 M6 可直接完成有据试笔；普通 M4 找到当前点以后，也可由 M6 从自己的原图重新确认同一原生面、对照同部位历史、另发试笔、看稿并撤回。本节的点由工程操作者指定，独立自然选点与双宿主 App 资格另计。[原始工程索引](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/ENGINEERING.json)

## 相机、点和保护

B 在同一个私有 Blender 中使用两套各自的生产 stdio。M4 正脸和斜视均取得真实 960² PNG，完整签名、视角、首层和线包实际字节逐项核验。M6 同时读出登记的 1440² 当前和历史原图。M4 实际相机与 M6 原图位置按世界点重投。斜视相机具有实际约半像素主点偏移，独立穷举包含这个偏移。M4 前脸对同一点实际换到斜侧再点，重新命中原生面 73258。四处都经独立首层和 M6 实读复认。[点与相机独立复算](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/ENGINEERING.json) · [实际世界点与 M6 地址](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/POINT_HANDBACK.json)

| 工程位置 | 实际 M4 像素中心 | M4 与 M6 复认原生面 | M6 对独立原生首层世界点误差 |
| --- | --- | ---: | ---: |
| 正脸原工程位置 | 668.5，375.5 | 73258 | 0.000011 mm |
| 正脸保护对照 | 346.5，356.5 | 88469 | 0.000001 mm |
| 新偏移位置 | 665.5，377.5 | 73253 | 0.000008 mm |
| 原工程位置实际斜视复点 | 480.5，480.5 | 73258 | 0.000011 mm |

正例的同材料横向截线两边各 15/15 站可读，当前凹深 0.849038 毫米、历史 0.069357 毫米，局部实测差 0.779681 毫米。保护对照亦可重识别，普通历史比较明确回报原保护或许可之外而没有试笔动作。新偏移测的是本轮新的实际当前面，保留实际所在三角及重心。其读回复查没有生成试稿。[同部位历史回包](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/PRIMARY_CURRENT_ON_HISTORY.json) · [保护对照回包](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/PROTECTED_CURRENT_ON_HISTORY.json)

首个组合尝试在 M4 正脸原图后恢复 1440、再回到相同 960 光学设置并试用旧帧号，M4 返回 `native_appearance_current_source_mismatch`。第二次在 M4 已登记帧的读采阶段保持真实 960 设置，并实际交错读取 M6 原图。整个点链完成后恢复场景光学，再做 M6 选择、准备及试笔。之后新发合法 M4 原图并先实读成功，各自改变真实帧和真实对象位置，都让 M4 原帧与 M6 执照原图同时拒绝。两项变化精确复原。换了外部状态的回执无法继续写入。[首个真实失败](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b01/B_artec/RESULT.json) · [实际换帧回包](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/M4_PRIOR_FRAME_AFTER_ACTUAL_FRAME.json) · [外改的 M6 拒绝](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/M6_ORIGINAL_REF_AFTER_ACTUAL_EXTERNAL_EDIT.json)

## 实际试笔、看稿与原生回滚

A 和 B 都由操作者明确选择同一物理部位的许可内中档。M6 准备实测零位移且仍剩一笔，操作者随后发出真实独立预览。B 实际移动 64 点，合计 7.840000 毫米，峰值 0.275576 毫米。冻结 524 张未标面的面积加权误差从 0.305150 降为 0.276368 毫米，超差面积从 59.698862 降为 59.455874 平方毫米。原正常点、下睑、另一眼及圈外零位移，外向超差面积为零，最大额外折角 5.802°，无超限折角或翻面，普通终态接触检查通过。两条路线移动点集合完全一样；因旧连续点与新渲染复点的小数差，25 个原生坐标不同，最大差 0.000000349 毫米。原始修前数组和面全部逐项相同。[A 原生评分](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/a01/A_artec/UNALTERED_524_FACES_SCORE.json) · [B 原生评分](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/UNALTERED_524_FACES_SCORE.json) · [B 普通保护、接触审核](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/ACTUAL_PROTECTION_AND_REVIEW.json)

两条路线分别实际收八张同一稿的 1440² 修前及试稿原图，包含近景、斜侧和整脸，四条普通交付链接在所属宿主退出后可再次打开。A、B 的实际撤回分别逐点恢复全部求值坐标、拓扑及形态键。工程保留测量和回滚证据，未执行另存。风持的独立只读控制仍能量两边局部，跨稿组织对应和恢复方向保持未知。[同稿原图和实际回滚汇总](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/ENGINEERING.json) · [风持原件](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/a01/A_wind/RESULT.json)

## 分段实测

| 普通业务 | B 工程独立实测 |
| --- | ---: |
| M4 正脸原图 | 6.672 s |
| M4 实际首点 | 0.243 s |
| M4 同点斜侧原图 | 10.133 s |
| M4 斜侧实际复点 | 0.243 s |
| M6 一次准备 | 20.589 s，3,670 字节正文，零 PNG |
| M6 真正试笔 | 22.728 s |
| M6 同稿图 | 10.785 s，八张 PNG 共 13,436,100 字节 |
| M6 普通审核 | 0.967 s |
| M6 实际撤回 | 0.529 s |

A Artec、风持和 B Artec 各工程整窗含启动及关闭分别为 66.332、8.048、100.840 秒，首个 B 失败另计 15.54 秒。B 成功整窗包含额外保护、偏移、真实换帧和外改对照，各格用例数不同。四个所属 Blender 及各自普通 stdio 均正常退出，端口回收。本节零模型调用。[原始逐次调用和关闭记录](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/ENGINEERING.json)
