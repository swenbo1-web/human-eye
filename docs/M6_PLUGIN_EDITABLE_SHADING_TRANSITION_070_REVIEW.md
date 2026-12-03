# 070 独立复核 · 局部着色可以带入后续建模

2026-12-04。实施提交 `9c3b0ddfa68bd2a9d595b1eb1156541b98665c1c`，实测产品 `86fc2891a6fd9265e20c7c1763c54a68979a65dc`。规划侧逐件重算 2,517 份原件，共 1,509,232,537 字节。实际加载清单的 191 项源文件与该 Git 产品一致。下列数字取自重新打开的文件、编码及求值角、原图、原始客户端事件。[独立复算](../verification/m6_editable_shading_070_review/RESULTS.json) · [复算程序](../verification/m6_editable_shading_070_review/review.py) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_editable_shading_transition_070/REPORT.md)

## 修过的文件还能继续使用

在两个新的 Blender 进程中禁用自动脚本，分别打开风持和 Yunhex 已经加过用户表情、位移并再次保存的稿。没有加载本批插件时两稿都能显示固定着色，两种后加编辑各自仍约 1 毫米。随后仅在这两个进程注册经核对的配套控件，实际关闭和恢复本笔。风持 17 个面角、Yunhex 12 个面角产生获准的着色改变。另 109,671 和 111,400 个角的编码与求值方向逐位相同，新形变在开关两态均保住。重新开关精确恢复。日常显示和继续编辑只需 Blender；单独撤回或恢复这笔着色需要配套控件。069 的整网格替代曾在这两个文件里把用户的新形变藏掉，这个问题已解决。原本已有的两条回归断言仍失败，两版均为 41/43。[重开程序](../verification/m6_editable_shading_070_review/reopen.py) · [风持带后续编辑的文件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/author/continued_edit.blend) · [Yunhex 带后续编辑的文件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/author/continued_edit.blend)

## 中心、交界和整片皮肤给出不同结果

| Yunhex 同一部位，数值越小越好 | 修前 | 半量 | 全量 |
| --- | ---: | ---: | ---: |
| 12 个许可角与健康方向的均方根差 | 50.23° | 25.12° | 接近 0° |
| 8 条交界边、16 个面内转角与健康过渡的均方根差 | 14.31° | 8.69° | 28.80° |
| 中心正面真实像素的均方根差，0–255 色阶 | 14.12 | 6.14 | 2.75 |
| 中心斜侧真实像素的均方根差，0–255 色阶 | 13.95 | 6.03 | 2.71 |

半量在这个部位同时改善中心和邻面衔接。跨边真实图像改善只有约 0.05／0.02 个色阶，低于 1 个色阶判断界；另有 263 个异常角在许可外。风持的四张对照近景仍可见片状明暗，单独改 17 个着色角未证实整片眼下变顺。7 毫米截线中心对侧差仍为 0.273587 毫米，和 068 在共同可比的 251/377 个位置逐项一致。用户可看同一稿的双眼和放大图，亦可直接在成品里转动观察。[风持四态近景](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/wind_closeup_comparison.png) · [风持双眼全脸](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/wind_portrait_comparison.png) · [风持半量可编辑稿](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/ordinary/physical_001/wind_half/delivery/lift-shading-070-wind-half.blend)

两次真实模型会话都读对了“相对局部两端连线向外 0.252 毫米”。第一格在提问前已经有半量草稿，模型收到同稿六张 1440 原图，选择保留。第二格只换光，收到六张 512 概览，选择保持。两格各有一次权限拒绝。模型实际写盘为零，第一格在封存时仍保留试稿。由此可以验收到读数和根据图片审稿，独立发现损伤、制作这份稿或确认风持的理想外观都还缺实证。[模型原始入模图与逐项复算](../verification/m6_editable_shading_070_review/RESULTS.json)

## 从用户能指出的大致部位开始

规划侧另用 Yunhex 的存档做了一次只读开发试算。入口只取每眼两个眼角、已有正面相机、皮肤材质和当前网格。按眼宽确定粗范围，在本体正面首层对 166 个原生顶点计算“用于着色的方向偏离周围几何方向有多少”。只取相距至少 0.20 眼宽的前三个位置。三个状态各自完成排序后，才用私有修前数组核对。[试算结果](../verification/m6_editable_shading_070_review/ROUGH_EYE.json) · [可重复的试算](../verification/m6_editable_shading_070_review/rough_eye.py)

- 纯着色损伤的 69 个受影响顶点中，46 个落入当前可测范围。首位命中，约 55.93°；前三位置有两处实际受损。该例能从粗部位找出值得放大的位置。
- 健康眼周的前三仍达 34.74°、34.31°、30.47°。健康和同网格只换光给出完全相同的排序。此项只看本体正面的几何，不能消除场景外部遮挡，也无法解释哪个灯或材质造成了画面变化。圈外 23 个受损顶点照记漏覆盖。
- 这是已研究角色的回顾性试算，未测试曲面凹陷或独立角色。早期任务感知研究的 25% 面积预算下，学习排序召回 37.17%，几何规则 41.73%；前者正常误报 2/8，后者 4/8。066 的小型形状预测在一名整角色留出上四种条件均未过门。两组结果支持把“如何找到疑点”与“怎样恢复缺失曲面”各作独立判断。[任务感知复核](M6_TASK_PERCEPTION_001_REVIEW.md) · [066 形状先验](M6_PLUGIN_EYE_SURFACE_RECONSTRUCTION_066_REVIEW.md)

工程可编辑性和指定局部的过渡修正收口。071 转向双眼粗范围内的疑点与原因定位，用相同证据比较几何规则和本地小模型，检查有无足够周边支持估计应有曲面。规划对广义精修模块沿用约 30%（25%–35%）的阶段估计。估计所覆盖的目标还包括衣物、关节姿态及它们的交互；已知眼周局部的成功不能折算为这些问题的成功率。[071 试验任务](M6_PLUGIN_COARSE_EYE_CAUSE_071_TASK.md)
