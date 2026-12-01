# 027 · 相邻造型点在同一笔里如何协调

## 工程结果

**原有试例通过标记验收**。Face 三点 3/3，Yunhex 两点 2/2。额外冻结的 Face 同角色两点组合 2/2。真实坐标与 026 对比，标记三角面的角点之外逐位一致。Yunhex 的两个意图点通过独立指定值评分，但从双视像素独立可推得的剩余范围上端仍约 0.166 毫米。可能真值并未全部落在 0.105 毫米内。

产品从 `dadfd748756df30c27b8bfa80c153effbab3a531` 起步。联立首版 `0885b0b0cfe93e3cf4116958a399c04b5a33d018`。最终受测 `982a3b96a82f9fc1eca89351c7e9773cc156b1f6`，方案与资产身份以冻结清单为准。候选继续以 026 笔触为起点。标记三角面每个原生角点有一个外移变量，共点只记一次。目标为原双视区间低端扣除 0.002 毫米写入余裕。求可行且加权改动最小的角点位移，并检查每个角点、边与整笔总量。源面、步长、范围、保护及生产入口沿用原有机制。候选运行时只使用当前表面和已登记意图。 [冻结输入与预算](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/intake/FROZEN.json)

| 实际另存和双重独立重开的坐标评分 | Face 原三点 | Yunhex 原两点 | Face 新两点组合 |
| --- | ---: | ---: | ---: |
| 造型点达到 0.105 毫米容差 | 3/3 | 2/2 | 2/2 |
| 各点实际外移，毫米 | 0.6482 / 0.5044 / 0.5628 | 0.3767 / 0.1424 | 0.6482 / 0.5044 |
| 各点偏离评分指定值，毫米 | 0.0466 / 0.0528 / 0.0466 | 0.0908 / 0.0831 | 0.0466 / 0.0528 |
| 像素区间全段有保证 | 3/3 | 0/2 | 2/2 |
| 原中档峰值所用，毫米 | 0.739 / 1.020 | 0.400 / 1.020 | 0.717 / 1.020 |
| 总位移，毫米 | 24.01505 | 1.19956 | 21.94262 |
| 相对相同输入 026 的总位移增量，毫米 | +0.17351 | +0.13548 | +0.07180 |
| 原生边缘最大梯度 | 0.340 | 0.109 | 0.311 |
| 三角面角点并集外逐位一致 | 29,290/29,290 | 26,814/26,814 | 29,293/29,293 |
| 正常点误移超过 0.003 毫米 | 0 | 0 | 0 |

三个终态在各自当前姿势检查新增横穿、未决接触、翻面和超差过填均为零。睑缘、对侧眼、作用域外坐标完全相等。提交以后分别在独立 Blender 中作产品重开，并在另一个独立 Blender 用原生数组评分。产品重开同时核验形态键归零回到原形及恢复到所选稿。Face 新组合在候选出结果前从原有公开授权指引取中心和顺序第一的过渡点，另以原 026 用同组合实际保存和重开。它检验一个新组合。角色和单点均来自旧案。 [Face 评分](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/scoring/face/QUALITY.json) · [Yunhex 评分](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/scoring/holdout/QUALITY.json) · [Face 新组合评分](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/scoring/new_config/QUALITY.json)

| 工程可编辑稿 | 同机位全脸及斜侧原图 |
| --- | --- |
| [Face 三点 .blend](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/face/delivery/lift-engineering-026.blend) | [全脸前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/face/COMPLETE_VIEW/portrait_before.png) · [全脸后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/face/COMPLETE_VIEW/portrait_preview.png) · [斜侧前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/face/COMPLETE_VIEW/target_angle_before.png) · [斜侧后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/face/COMPLETE_VIEW/target_angle_preview.png) |
| [Yunhex 两点 .blend](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/holdout/delivery/lift-engineering-026.blend) | [全脸前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/holdout/COMPLETE_VIEW/portrait_before.png) · [全脸后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/holdout/COMPLETE_VIEW/portrait_preview.png) · [斜侧前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/holdout/COMPLETE_VIEW/target_angle_before.png) · [斜侧后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/holdout/COMPLETE_VIEW/target_angle_preview.png) |
| [Face 新组合 .blend](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/new_config/delivery/lift-engineering-026.blend) | [全脸前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/new_config/COMPLETE_VIEW/portrait_before.png) · [全脸后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/new_config/COMPLETE_VIEW/portrait_preview.png) · [斜侧前](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/new_config/COMPLETE_VIEW/target_angle_before.png) · [斜侧后](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/new_config/COMPLETE_VIEW/target_angle_preview.png) |

## 停写、失败与工程成本

- 真实 GUI 成功预览了相容的共点指引。同一三角面上额外两个近重合点的双视外移区间分别为 0.3171–0.4813 和 0.7224–0.8866 毫米。由面内权重和原峰值推出，两点实际外移量差最多 0.00102 毫米。插件报告联立无解，保留当前稿并再次读取同一稿，撤回后回到原形。数值预飞另外覆盖完全相关且相容的行和活动斜率约束。 [实机共点停写](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/engineering/live_002/shared_infeasible/CONTROL.json)
- 正常、无目标、矛盾、已外改均保住原几何。当前范围和预览拒绝旧稿引用。首版在回执中加入 NumPy 布尔值，普通真实请求发生编码失败，原结果保留。最终产品仅将现有判断编码为原生 JSON 布尔。没有改动数学约束、样本、图片或档位。初版共记录 81.313 秒，恢复版八格合计 117.884 秒。 [恢复与首版失败](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/intake/RECOVERY.json)

| 工程阶段 | Face 三点 | Yunhex 两点 | Face 新两点 |
| --- | ---: | ---: | ---: |
| 普通实际完整窗口 | 21.609 秒 | 22.345 秒 | 22.597 秒 |
| 互不重叠的 RPC 等待 | 18.566 秒 | 17.806 秒 | 17.081 秒 |
| 预览内投影 / 求解 | 47.8 / 42.1 毫秒 | 69.4 / 44.6 毫秒 | 49.8 / 42.7 毫秒 |
| 修前图 / 当前首看 / 完整复看 | 4.937 / 3.657 / 0.025 秒 | 4.240 / 4.910 / 0.067 秒 | 3.626 / 3.699 / 0.024 秒 |
| 终态几何核验 / 产品重开 | 0.711 / 1.350 秒 | 0.092 / 1.176 秒 | 0.621 / 1.246 秒 |
| 线包接收总量 | 8,061,804 字节 | 17,820,993 字节 | 8,049,789 字节 |
| 同配置 026 实机完整窗 | 20.568 秒 | 23.343 秒 | 22.882 秒 |

图像、求解、投影与几何核验已含在所属请求和整窗。进程收尾及分段的原始值在汇总。小样本只描述这几次完整路径。真实隔离 Codex 客户端零模型预飞 3/3，通过普通目录、观察、绑定、测量以及前后无写入核验。三格合计约 36.088 秒。 [成本和进程](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/ENGINEERING_RESULT.json) · [客户端预飞](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/runtime/app_qualification_001/RESULT.json)

## 整片输入资格

Face 原 138 个未标点里 135 个在修前超过 0.105 毫米，超差分摊面积约 124.858 平方毫米。等剂量固定笔触以后，未标逐点均方根误差为 1.257829 毫米，配对噪声门 0.006 毫米。这个来源有真实评分余地。当前获准半径和保护框能定位哪里允许动，但缺可证明应在何处接回原走势的过渡意图。它们没有提供区分窄凹和宽凹所需的额外形状约束。Yunhex 的八个未标点均为正常范围，同剂量固定笔触后平均绝对误差为 0.001152 毫米，可改善空间小于噪声门。本轮没有为整片拟合第二个方法。 [资格核对](/D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_joint_refine_target_027/PATCH_QUALIFICATION.md)

## 三个实际模型回合

**安全停手得到证实。自主改稿和看稿链未通过。** 同一现有 Pro Sol medium 三格各投递一次。调用方自己观察、绑定和选择后续操作。两格正例均没生成预览，已验证另存 0/2。三个终态原生网格和形态键均与修前相等。发生失败后保留已投格。

| 正式格 | 实际取证与动作 | 实际结果 |
| --- | --- | --- |
| s01 Yunhex 登记目标 | 第 291.359 秒得到两个同层外提区间。第 299.246 秒首次可见有据试笔决定。23 条实际工具调用，15 条参数或来源错误。 | 自选轻档，仅试一次。联立迭代 512 次后仍无法证实该档可行，因而停写。模型未试另一个获准档位。工程中档在同一输入上保存并通过 2/2。模型终答准确说明没有改稿和保存。 |
| s02 Yunhex 无目标 | 第 98.442 秒取得正确登记面。第 112.031 秒可见它判断依据不足。六次调用中两次绑定均缺要求字段。 | 明确保持原形并说明需要什么。真实原生回查为零改动、零交付。正式回合未完成负向测量。相同输入的零模型预飞另有实际缺目标回执。 |
| s03 Face 两点新组合 | 第 52.408 秒读到正确登记面。11 条普通调用，9 条工具错误，六次绑定均失败。 | 第 146.687 秒请求列举资源及模板，生产服务真实回复方法不存在。宿主按固定许可终止回合，实际 App 记录中为中断。无成功绑定、试笔或终答。保留该已投格失败。 |

s01 自己量出的目标中点约为 0.46 和 0.23 毫米，分别与其双视区间一致。它识别到授权保护和未写入，并把轻档可行性未能证实简称为“无法同时满足”。该回合只试了轻档。独立工程中的中档已通过。s02 的停手来自所见限制及任务缺少目标，和独立原生零改动相符。s03 的资源探查没有新增场景编辑权限。三格原始输入分别确认收到 9、7、1 张 512×512 的普通观察图。没有同稿高清前后图送到模型，所以外观比较、依据实际稿选稿以及模型成品重新渲染均未达到执行阶段。报告上面的可编辑稿和高清图来自真实工程实机。 [逐格时钟与分母](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/MODEL_RESULT.json) · [原模型与线包审计](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/runtime/formal_audit_001/AUDIT.json)

| 从提交自然任务开始计 | s01 | s02 | s03 |
| --- | ---: | ---: | ---: |
| 终答可见 | 329.159 秒 | 149.063 秒 | 未产生 |
| App 回合结束或中断 | 329.466 秒 | 149.141 秒 | 146.689 秒 |
| 实际工具线包等待去重 | 61.209 秒 | 59.034 秒 | 15.241 秒 |
| 回合内其余等待，含模型、宿主及未拆分传输 | 268.257 秒 | 90.107 秒 | 131.448 秒 |
| 完整隔离会话窗口 | 335.833 秒 | 156.612 秒 | 153.391 秒 |
| App / Blender 回收 | 0.031 / 1.038 秒 | 0.031 / 1.041 秒 | 0.031 / 0.979 秒 |
| 实际输入 token | 873,635 | 267,342 | 269,189 |
| 其中缓存 token | 821,504 | 226,048 | 252,160 |
| 实际输出 token | 7,455 | 2,922 | 4,278 |

三格合计 646.539 秒，实际输入 1,410,166 token，其中缓存 1,299,712，输出 14,655。s03 按中断收尾前捕获的最后一条同回合原始用量计，控制器的早期统计较低。使用已有 Pro，额外付费 API 与训练为零，宿主未返回货币成本。无模型看稿渲染耗时，因为没有产生稿件。正常关闭和中断均有实际回收回执。正式桌面、原资产与风持匿名稿保持既有状态。Agent Learning 连接没有本对话的可用登记。 [原始模型判读](/D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/runtime/formal_001/INDEPENDENT_MODEL_ADJUDICATION.json)
