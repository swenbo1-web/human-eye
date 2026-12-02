# 030 独立复核　这一笔补到了哪里

插件和模型在 Face、雷彻两次普通 Blender 会话里都完成了周边试笔、另存和独立重开。Face 看齐了本稿规定的前后图才选稿。雷彻保存前漏了决定细节能否辨认的一对近景。按原约定，几何两例通过，完整看稿流程一例通过。[原约定](M6_PLUGIN_REFINE_KEEP_CENTER_030_TASK.md) · [实际交付](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_keep_center_030/HANDOFF.md)

## 哪里修到了，哪里仍然凹

| 与此前选好的中等强度稿比较 | Face | 雷彻 |
| --- | ---: | ---: |
| 仍比同姿态参照低超过 0.105 毫米的点 | 125 → 111 / 210 | 4 → 3 / 4 |
| 新进入容差且跨过两端量测误差带的点 | 14 | 1 |
| 本笔移动最大的点 | 0.483 毫米 | 0.829 毫米 |
| 中心仍低于参照，两稿相同 | 1.761 毫米 | 0.576 毫米 |
| 整个可比较区的三维均方根误差 | 0.7160 → 0.7124 毫米 | 0.6961 → 0.5573 毫米 |

Face 的中档几何和 025 的模型选稿相同，雷彻的中档是本轮用原插件生成并核对的工程基准。用两份模型保存件的原生顶点、023 的登记面与公开参照重新分区，Face 剩下的 111 点中，91 点属于用户要保留的原笔触，20 点属于固定过渡边；雷彻剩下 3 点全在原笔触中。在本次许可范围内，能补且原先超差的周边点已全部进入容差。重复同一笔不能解决这些剩余点。这组数据只支持有可信整面参照、能够对应到同一层皮肤的两份样本。[独立复算与逐点结果](../verification/m6_refine_keep_center_030_review/RESULTS.json) · [复算程序](../verification/m6_refine_keep_center_030_review/check.py)

Face 原笔触 147 点、硬保护 1,226 点，雷彻分别为 3 和 772 点，保存前后原生坐标逐位相同。原审查的几何端点没有新增翻面、横穿或未决接触。位置固定的三角角点仍能因邻面改变而出现明暗变化，两例分别有 228 和 36 个角点的派生法线改变。Face 全区均方根仅降约 0.0036 毫米，低于此前 0.006 毫米的配对量测误差量级。雷彻仅有 4 个可评分点。整片皮肤看起来是否更自然，留给用户看稿判断。[Face 实机核查](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/REGIONAL_PHYSICAL_REVIEW.json) · [雷彻实机核查](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/REGIONAL_PHYSICAL_REVIEW.json)

## 模型在保存前真正看到了什么

规划侧按同一次会话，逐条比对普通插件返回的 PNG 与模型客户端实际收到的图像字节、尺寸、稿件及送达时刻。两例的图都以已选中档为起点。Face 在保存前收到 6/6 张，普通斜侧原图能把登记变化投影到 3.10 像素。雷彻收到 6/8 张，普通斜侧只有 1.86 像素；工程近景虽已证明可显示到 2.80 像素，模型从未收到那两张图。插件在雷彻的核查回包里建议取近景，同时普通保存入口仍接受了模型自己填的有效参数。渲染完成、回包带有取图建议、模型真正收到照片，是三件可分别核对的事。[Face 普通斜侧修前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/target_angle_before.png) · [补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/target_angle_preview.png) · [雷彻工程近景修前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/CLOSEUP/closeup_before.png) · [补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/CLOSEUP/closeup_preview.png)

Face 的模型既准确报了中心 1.761 毫米和 14 个变化点，又把原笔触以外概括为均未移动；实际移动的正是原笔触以外、另获许可的 14 点。它还说把形态键调到零能恢复“原稿”。在这两份模型实存文件中，唯一修形键把整段修复放在一起，归零都会退回完全未修的源模型。雷彻说明保留中心，漏报中心剩余数值。两份终答分别用了 183.91 和 147.42 秒，完整格分别为 202.90 和 171.12 秒，整个正式批次 376.87 秒。两次研究会话可见输入共 646,187 个 token，输出 6,667，未提供金额。本轮没有等质速度对照。[模型实收与各段成本](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/MODEL_RESULT.json) · [Face 的真实选稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/face/delivery/lift-regional-d5d503b9484389791d0663b4b8e826c5.blend) · [雷彻的真实选稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/richie/delivery/lift-local-refine-030-richie-periphery-keep-001.blend)

## 可直接放大看的两个副本

规划复核在两份模型选稿的独立副本中，把此前选稿与本次周边补笔分别存为 Blender 的形态键。选择网格对象，在“物体数据属性 → 形态键”保留原提拉权重为 1，只调 **周边补笔（0 上一稿，1 补后）**。四个独立启动的 Blender 5.2.1 进程完成制作和重开。每个角色在 0、1 两端逐点核对了整个网格，Face 的 29,299 个顶点、雷彻的 25,768 个顶点分别与真正的两份历史稿完全相同；两键同时调零也准确回到未修源。这两个文件只供比稿，逐点检验覆盖当前姿态的端点，未对滑动过程的其他权重另作碰撞验收。[Face 切换稿](D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW/face-last-stroke.blend) · [雷彻切换稿](D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW/richie-last-stroke.blend) · [Face 重开证明](D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW/face-reopen.json) · [雷彻重开证明](D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW/richie-reopen.json) · [制备与核验程序](../verification/m6_refine_keep_center_030_review/last_stroke.py)

实施交付固定为 `78f9765357ebb9ccfbdef5d561d0a1b3117c15cb`，实测插件为 `784c5022045c01bf8bf8f71232b2505a5c08c992`。原件 1,943 份、931,176,548 字节，逐件复验。独立计算另核了两份插件与 Git 的源码对应。两次初版重开评分读取了现场展示用的建议字段，已有冷回执的原生结果有效；原、新回归均为 99/100，同一项仍预期旧五工具目录。下一轮把最后一笔的看稿与单独开关接到插件正常入口，沿用上述真实成品作逐点对照。[原件清单](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/RAW_INVENTORY.json) · [031 实施约定](M6_PLUGIN_REFINE_LAST_STROKE_REVIEW_031_TASK.md)
