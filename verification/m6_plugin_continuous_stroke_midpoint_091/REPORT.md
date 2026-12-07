# M6 091 · 连续笔触的单次中点检查

受测 A 为 `45a3a8bd1fc725d0ea8596d63a901b40e913ba63`，B 为 `aaa07d3dc734b15d62c7b54e36535ebbd838224f`，实施起点 `110a9bb389f791da8a42cea369ed27647ef82457`。固定两处选点和四条真实视线的来源在事前封存，评估沿用原 524 张未标面。原模型选点 73362 的 A 沿用 090 实存结果，第二处 73214 的 A 和 B 均为这轮的实机。[任务书](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_CONTINUOUS_STROKE_MIDPOINT_091_TASK.md) · [事前冻结的两份输入](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/engineering_inputs/FROZEN_ORDINARY_SOURCES.json)

原求解得到同一个位移场。找到首个通过的较低比例后，仅当上一级同作用面有确定折角数值且超过保留余量时，B 多核算一次两级的算术中点。首档已过、缺面、没有通过下界或上一失败是翻面时走原流程。中点仍查实际两侧面法线。中点不通过则使用已通过的低档。额外检查仍前后使用原期限，不增加采集、渲染或落笔。原 8° 门槛、0.005° 舍入余量、单点与总量、坡度和写后回滚均留在普通入口。最终几何由真实形态键、接触和保护回执复核。

## 两处实际试修

| 同源位置 | 修前轴向 RMS | A 试后 | B 试后 | B 相对修前改善 | B 比 A 多改善 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原模型选点 73362 | 0.305150 mm | 0.289153 mm | 0.281855 mm | **0.023295 mm** | 0.007298 mm |
| 事前留验 73214 | 0.305150 mm | 0.290519 mm | 0.283820 mm | **0.021330 mm** | 0.006699 mm |

两处都从原中档的 1、1/2 降到通过的 1/4。B 新检查的 3/8 在真实几何中通过，最终 Blender 新增折角 6.50727°／6.80679°。第二处只高于 0.021 毫米门槛 0.000330 毫米。两份 B 均动 64 点，实际总位移约 5.880 毫米，峰值 0.207403／0.213710 毫米。两份 A 原为约 3.920 毫米总量。结果反映同一许可额度内多用了部分位移。两处来自同一角色同一姿态。

| 评估量 | 73362 实际 A→B | 73214 实际 A→B |
| --- | ---: | ---: |
| 凹侧超差面积，修前共 59.698862 mm² | 59.597769→59.535859 mm² | 59.598610→59.537909 mm² |
| 圈内最深残差，修前约 0.957541 mm | 0.942722→0.942722 mm | 0.942722→0.942722 mm |
| 所选材料点凹差，修前约 0.874629／0.740776 mm | 0.742525→0.676473 mm | 0.607943→0.541526 mm |
| 整片切向 RMS | 0.152575→0.152575 mm | 0.152575→0.152575 mm |

两份 B 的正常点、下睑、对侧、圈外坐标零误移。向外超差面积为零，接触、穿插、翻面和应查未知均通过。原写保护并不冻结所有求值法线，两份 204 个坐标固定的面角上，显示法线分别最多转 2.374°／2.641°，原自定义角法线保持。所选点尚有约 0.437／0.370 毫米切向差，本笔只按原权限向外。[主例实际 A/B 复算](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/main_A_B_091.json) · [留验实际 A/B 复算](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/second_A_B_091.json)

两份普通收件各有同机位局部和全脸前后四张 1440 原图。实图局部仍能看见原凹处轮廓，原版与中间稿极接近。两处在同一相机下，A/B 修后最大通道差都为 3/255。主例局部／全脸实际 37,177／4,234 个像素有微弱变化，第二处为 37,660／3,874。现有照片不足以确认明显美术改善。两份 B 都已普通另存并独立重开，原生形态键关闭和恢复逐点一致。同期第二处 A 确实撤回，修前坐标精确恢复且额度不返。[主例普通收发与四图](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/engineering/b01/B_main/RESULT.json) · [留验普通收发与四图](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/engineering/b01/B_second/RESULT.json) · [留验 A 普通撤回](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/engineering/a02/A_second/RESULT.json)

## 原生求解和普通入口成本

| 实际步骤 | 73362 B | 73214 A | 73214 B |
| --- | ---: | ---: | ---: |
| 取登记图库并读取初框 | 3.062 s | 3.054 s | 3.395 s |
| 精确同材料比较 | 0.774 s | 0.821 s | 0.788 s |
| 普通准备，零落笔 | 20.487 s | 19.979 s | 20.451 s |
| 普通显式预览 | 20.333 s | 19.579 s | 19.796 s |
| 其中原生连续求解 | 1.376 s | 1.054 s | 1.396 s |
| 其中额外折角检查 | 0.337 s | 0 次 | 0.346 s |
| 同稿取图／审阅 | 8.141／1.140 s | 7.587／0.878 s | 8.021／0.907 s |
| 普通另存及独立验证或撤回 | 3.570 s | 1.534 s 撤回 | 3.557 s |
| 全窗口 | 67.269 s | 60.576 s | 66.617 s |

实际每次额外检查仍使用这笔的 158 张受影响面和 253 条相邻边。明确预览的折角候选从三次增到四次。准备是独立的零写调用，原回包记录估算剂量、原生 `assess` 阶段和耗时，摘要中没有逐次折角计时。两程序阶段分别记账，准备的逐候选耗时留未测。三格的原 stdio 响应日志为 23,003,399／22,985,558／23,013,728 字节，包含封装与照片。主例 A 来自上轮，第二处 A 撤回、B 保存，完整窗口的终态有差异，未据此判断净提速。

## 保持与拒绝对照

- 原位置 73260 的额外 3/4 档实际算到 9.823947°，拦在原 8° 门。最终半档与 090 已验证笔触的坐标和拓扑逐点相同，实际撤回。该次额外算角用时 0.338 秒。原生最大折角出现在边 36308–36317。[半档的实际前后、比较和撤回](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/fallback_A_B_091.json)
- 当前前置薄片真实回包为 `before_write`，`wrote_shape_key=false`，`transiently_written=false`，修前坐标保持。历史同对象近前片和异层等深处都让受挡顶点位移为零，另外 63 点可试且已精确撤回。两份后置稿与清楚稿逐点相同。风持和平面仍为 0/81 的同材料覆盖。陈旧、外改、错会话和硬保护控制均未取得写权。[逐格普通回执、实际几何和收尾](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/ENGINEERING_091.json)
- Smile 074 的原 `continuous_total` 在普通 Blender／生产 stdio 真实试笔，全量首试一次即过，核 87 张面和 144 条边，没有中点。当前检查 0.076 秒，新增折角 2.634244°，全部实际坐标与归档 074 逐点相同，随即从普通入口撤回。宿主合计 24.333 秒。此格按预设只试不保存，沿用的旧驱动把撤回的终态名记为 `actual_trial_rejected`，实测全量检查、真实预览和精确复原均已通过。[实际全量初档控制](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/ordinary_geometry/strength_001/smile/continuous_total/QUALIFICATION_091.json)
- 主例独立档案用两个新 Blender 分别读修前和实际保存件，在原相机重渲，四张 PNG 与普通收件的字节和像素均一致，原生进程 2.091／3.162 秒。[原生冷重渲](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/cold_render/main/RERENDER_AUDIT.json)

首个留验 A 在业务前因为私有登记路径不在新批自有范围而被拒。原回执和退出留档，恢复时仅按字节复制并核对同一登记文件，两份几何、像素和材料身份均未变化。真实留验仍按冻结点计。[首个驱动失败](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/engineering/a01/A_second/RESULT.json) · [正式前的物理资格](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/NATIVE_QUALIFICATION.json)

## 真实 App 零模型资格

两格共 8 次实际场景业务，零模型提问。主例取得和保存件相同的中点序列、剂量、舍入后折角与求值几何；普通 App 收齐同稿四张原图，审阅并实际撤回，恢复原几何且额度不返。其宿主窗口 74.736 秒，准备／预览／看图／审阅／撤回为 20.424／20.259／7.832／0.919／1.583 秒。光滑平面在 9.301 秒宿主窗口中取得 0/81 的对应覆盖，保留修形方向未知。首次两格因为 090 的登记地址仍在旧范围而停在服务启动；用与原文件逐字节相同的本轮私有路径恢复。原拒绝、输入和关闭回执保留。[App 逐格回执](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/APP_FINAL.json) · [第一次错误与恢复记录](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/inputs/WORKSPACE_MANIFEST_RECOVERY.json) · [一次自然题的固定资格](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/gate_001/SUMMARY.json)

## 一次自然题的真实结果

实际只投一次原问，用同一既有订阅和真实工具目录。模型依据实测自己选了 73242→116360 的材料点，区别于两处工程固定点。它发了两次无效参数后取得足够证据，随后显式试中档、看同稿并选择保留。该处原半档已通过，B 的新增 3/4 检查实测 9.366106° 被拒，仍按 1/2 落笔。自然任务成功产出实物，本次成品没有使用中点。

| 从实际发题开始 | 实际时间 |
| --- | ---: |
| 首份足够的同材料依据入模 | 66.766 s |
| 同稿四张原图入模 | 179.004 s |
| 模型发出保留动作 | 199.396 s |
| 真实冷开成功回执入模 | 203.357 s |
| 用户完整终答 | 234.607 s |
| 宿主总窗口 | 249.982 s |

普通现场真实共 8 次，含两次参数拒绝，M4 实际业务 0。总输入 299,880 token，其中缓存 230,656，输出 2,945，其中推理 638。货币账单未在宿主显示。模型终答的五张原图和 .blend 六个链接均实际复开，模型看齐局部与全脸修前修后。[原模型终答和原图链接](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/formal_001/s01/turn_1/FINAL.txt) · [实际收件、选择和原始收发](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/formal_001/AUDITED.json) · [逐阶段业务与完整成本](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/formal_001/COSTS.json)

独立 Blender 冷开该存稿，真实 524 面轴向 RMS 0.305150→0.277150 毫米，改善 **0.028000419 毫米**。模型所选点实际凹差约 0.818→0.551 毫米，水平切向差约 0.409 毫米保留。64 点实际总位移约 7.840 毫米，峰值约 0.284 毫米。正常点、保护和圈外零误移，形态键关闭和恢复精确。终答里「没有新增折边」应读作没有新增超限边，实际最大折角增量为 **5.941129°**。自然题只有这一格，未测同点自然 A，不能从本稿归因中点的额外改善或用户等待变化。[模型自选的可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/formal_001/s01/delivery/lift-decision-423d75ae0785b573181fa23c5b5d9999.blend) · [模型成品独立读回与评分](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/ACTUAL_MODEL_EFFECT_091.json)

本笔实际审查 158 个变化面和 47,387,439 个接触候选对，发现零新增接触、穿插、翻面或应查未知。当前面角计算在 253 条边上执行三次，耗时 0.337／0.341／0.338 秒，最后一次是被拒的中点。204 个坐标固定的角有求值法线变化，最大 3.404°，原存角法线未改。[普通实际保留审阅及实收](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/consumer/formal_001/AUDITED.json)

## 清理与结论

封存原失败、实际收发、三份可编辑稿和所交原图。只清本轮自有范围中 607 个可重建文件，共 468,923,528 字节。可对账的范围从 2,701 个文件／1,708,151,381 字节减为 2,094 个／1,239,227,853 字节，清理收据另计。删除后实际解码 58 张本轮 PNG，冷开三份本轮可编辑稿。旧的 36 张原图逐张解码，八份旧 .blend 用独立 Blender 读回并复核源摘要。自有进程和监听端口已回收。[清理收据与重开记录](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/cleanup_091_receipts/CLEANUP_RESULT.json) · [原图、文件及跨轮引用的固定清单](/D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091/scoring/RETAINED_SOURCES.json)

隔离候选在两个固定点都有实测整片收益，且超限中点、遮挡、无对应、全量直通及真实撤回均保住原语义。唯一自然成品达到质量门，实际采用原可用半档。跨角色效果、自然同点 A/B 和正式安装未运行。建议保留这一受限的几何候选供独立复核。正式插件 006 和 M4 沿用原设置。[复现与原件封存索引](EVIDENCE.json)
