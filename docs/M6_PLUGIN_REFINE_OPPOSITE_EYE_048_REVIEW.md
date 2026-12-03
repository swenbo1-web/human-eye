# 048 复核　风持左眼下可以提供一条可量的参照

从三份独立重开的风持 V21 网格复算，用户指定的蓝框左侧，在同宽 7 毫米横截线的中心比自身两端连线凸出 0.250 毫米。橙框右侧修前和两份试稿的对应中心都低于各自两端。轻档使它向左侧的局部形状接近了约六成。结果只适用于这条登记横线及当前姿态。[截面图](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/BILATERAL_SECTION_7MM.png)

| 实际稿件 | 右侧中心凹入（毫米） | 右侧比左侧多凹（毫米） | 鼻侧同一处原有的凸起（毫米） |
| --- | ---: | ---: | ---: |
| 修前 | 0.515 | 0.765 | 0.046 |
| 轻微档 | 0.309 | 0.559 | 0.141 |
| 轻档 | 0.057 | 0.307 | 0.256 |

三稿的鼻侧读数都取在中心往鼻侧约 1.97 毫米处。轻档使中心凹深减少了 0.458 毫米，也使这一处已有凸起增高了 0.210 毫米。两侧皮肤天然可以不完全对称；0.307 毫米不能直接指定为下一笔的提拉量。按已测试的 25 个位置及 256 组眼角标点变动重算，轻档剩余差值为 0.182–0.608 毫米。这是这些变动下见到的范围。[三稿原数据](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/MEASUREMENT.json) · [标点变动](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/DETAIL.json)

规划复核从文件重开后的原生三角重新计算两边射线的第一层、横线端点与中心，并按平面切开三角求最凹及最凸的位置。核对了 47 面的皮肤连通路径、312 条原生 Blender 射线的对象和多边形、393 份封存原件及两档保护坐标。原报告用 7×3 毫米小片的 377 个采样，双方及行端点有效的只有 251 个（66.6%），未过冻结的 80%。因此整片是否修好仍未知。两稿各动原有 57 点，左侧整侧 12,882 点、下睑 518 点和许可带外顶点逐位保持。[独立复算](../verification/m6_opposite_eye_048_review/RESULTS.json) · [复算程序](../verification/m6_opposite_eye_048_review/review048.py) · [两眼同尺度原材质图](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/material_comparison.png)

**接入情况。** 048 使用的普通插件在三态都能返回右侧原有截面，也能观察左眼附近的粗定位面 16730。目前双侧差值由独立读取 Blender 三稿得到；原登记的精修测量拒绝跨到左侧。下轮让现有只读入口在可证部位直接返回双侧差值，继续用原编辑范围保护左侧。[实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_opposite_eye_048/REPORT.md) · [049 方案](M6_PLUGIN_REFINE_OPPOSITE_EYE_ENTRY_049_TASK.md)
