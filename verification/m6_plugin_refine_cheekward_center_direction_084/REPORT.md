# M6 084 · 颊向中心恢复与远端条件

颊向坡度定义为 `(远端高度 − 中心高度) / 3.5 mm`。沿登记向外轴，中心回到同姿态历史位置的有符号量等于 `远端应移量 + 3.5 × (当前坡度 − 历史坡度)`。普通精确点比较分别复认当前及历史两视的材料角点，输出中心差、远端差、坡差项及两种中心量的闭合误差。端点证据不足、中心在 0.021 mm 复量界内、或远端仍需独立修复时，保留当前中心。原有保护、明确档位、可撤回试笔、使用者看稿和保存权限分别生效。[固定方案](D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_REFINE_CHEEKWARD_CENTER_DIRECTION_084_TASK.md)

## 旧版实测与数值边界

| 冻结对照 | 083 普通入口实回 | 独立原生复量 |
| --- | --- | --- |
| 面 73260，远端固定 | −0.907719 mm，准备拒绝 | 中心 +0.907712 mm，远端三原角坐标逐位相同 |
| 面 73295，两端都偏 | +0.051737 mm，给出可检查试笔 | 中心 +0.154645 mm，远端 +0.206380 mm，固定远端时的坡差项 −0.051735 mm |
| 面 73263，横向原对照 | +0.853218 mm | 独立横向起伏差 +0.853253 mm |
| 只有远端受损 | 本轮实机须重新登记 | 冻结受控网格仅 13 点动，中心三角不变、远端 +0.196932 mm |

旧版受保护的写入路径、缺原图与参数形状拒绝另计。数值注入的九项复算覆盖中心内外、只动远端、同移、零变化、判别阈值和两测量不闭合。首版加载在 Blender 隔离模块中先执行了依赖方，真入口报模块不存在，保留原始回执。调整包内加载顺序后重新固定 A 和 B。[旧版实收及独立复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/STOCK_ACTUAL_OPPOSITE_DIRECTION.json) · [原生复放](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/DETACHED_SOURCE_REPLAY.json) · [数值控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/CHEEKWARD_NUMERIC_CONTROLS.json)

A 固定 `26849696b5f7ae34010952e3e2a0ffa0ff5827d3`。B 固定 `d71f4fc3e023654ee33040899c4d673c82eff17a`，片段求解和原生保护与 A 同源。B 只给已经明示的精确点对返回可实际发送的缺图读取、原样重试和允许档位的准备入口。错误地把选框塞进粗查或接缝观察时保留拒绝，说明如何回到所选位置，历史位置和档位仍由调用者选。首版 B 的其中一条历史错参还附有完整保护名单，实机仍返回原来的纯错误。最终 B 兼容该确切错误形状，同样保持零写入。[B 版本与源字节](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/product_084_b_final/PRODUCT.json) · [完整保护名单的首次错误回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/b03/B_save/REAL_083_OBSERVATION_ERROR_5.json)

## 修正版实机

面 73260 的 A 普通比较和绑前／绑后复量均支持向外 +0.907719 mm，远端实测为零。原求解器实际收到该有符号限额，试笔只让中心外移约 +0.272982 mm，剩余约 0.634737 mm；远端保持原位。原许可内预览、看稿、审核并撤回成功。面 73295 的新版实际读到中心 +0.154629 mm、远端 +0.206366 mm、固定远端坡差项 −0.051737 mm，正确拒绝该中心的外提准备。实际前景只挡远端时，端点有依据的配对从八站减为七站，方向保留未知且未准备。原横向回包保持 +0.853218 mm。[A 普通实机原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/a02/A_main/RESULT.json) · [实际剂量与逐站复量](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/a02/A_main/ACTUAL_PREVIEW_NATIVE_STATIONS.json)

独立原生复量用同一材料点与固定像素复采，结果一致。近中心 2.0 mm 的五站均改善超过 0.021 mm，其余三站保持原位。预先锁定的 524 个未标面 RMS 由 0.305150 降至 0.276071 mm，超差面积由 59.698862 降至 59.460889 mm²。共移动 64 个点，总量 7.840 mm，最大单点 0.275493 mm。原正常、保护及圈外点坐标不变，未出现新增翻面或超限折边。204 个坐标保持的面角仍有派生法线变化，最大 3.085°。撤回后全原生几何逐位一致。[独立逐站与评分域复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/A_MAIN_NATIVE_ENGINEERING.json)

| 真实普通对照 | 当前到历史的中心／远端 | 几何判断 |
| --- | --- | --- |
| 只有远端发生变化，按新源登记 | 0／+0.196904 mm | 8/8 可复认，中心应保持，准备拒绝。旧图引用另有独立拒绝 |
| 健康同稿 | 0／0 mm | 中心在复量界内，准备拒绝 |
| 整段同移 | −0.100000／−0.100015 mm | 局部形状差低于复量界，准备拒绝 |
| 只有中心较高 | −0.224650／0 mm | 所需方向为向内，准备拒绝 |
| 风持两已登记区域 | 同组织 0/81 | 跨稿方向未知，分开保留单稿量测，准备拒绝 |

另在真实试稿审核后外移工作副本 0.300 mm，旧复查和保存都拒绝，前一份具名稿及外部变更均保留，没有写出文件。移回外部变更后，普通撤回移除对应形态键并逐位复原。该控制用时 52.872 秒。[外部改动原回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/d01/A_external/RESULT.json)

A 工程全窗 69.485 秒，含恢复下一次读取。最终 B 保存全窗 71.670 秒，包含另存和两次独立读回。单一控制窗 6.905–9.557 秒，含私有宿主和普通服务起停。B 最终完成三条原始粗查／接缝错参复放，按确切缺图请求获得两张真实原图，随后以原明确力度准备、预览、看稿、审核、保存及重开。上述工程窗口的动作和工作量不同，时间仅用于成本记账。[真实普通正负例](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/REAL_ORDINARY_CONTROLS.json) · [最终 B 保存全链](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/b04/B_save/RESULT.json)

| 普通工程阶段 | A 墙钟 | 最终 B 墙钟 |
| --- | ---: | ---: |
| 点对、取范围、绑定、绑后比较及评估的整次准备 | 20.275 秒 | 20.392 秒 |
| 发起一次实际预览 | 21.353 秒 | 21.847 秒 |
| 同一试稿看图，八个 1440 × 1440 PNG | 10.159 秒 | 10.240 秒 |
| 当前试稿保护复查 | 0.964 秒 | 0.968 秒 |
| 选择并保存 | — | 0.894 秒 |
| 普通独立重开核验 | — | 2.907 秒 |

两臂用相同点和同一档，有效网格和面表逐位相同；原预览图的八块内容逐字节相同。保护复查遍历全场求值的所有改动面候选，无接触未知或新增穿插。独立 Blender 冷开后关闭和重新启用具名形态键，逐位复现修前及试稿。实物近景有 17,730 像素色差达到 4/255，最高 14/255。全脸达到 4/255 的有 1,907 像素，最高 12/255，外观留给现场看图。[工程联合账本和源绑定](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/ENGINEERING_FINAL.json) · [四张同机位原图](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/B04_FOUR_OPENABLE_ENGINEERING_PNGS.json) · [可继续编辑的工程稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/b04/B_save/delivery/lift-prepared-selection-081.blend)

## 真实普通 App 资格

A、B 各在一个真实普通 App 线程完成只读阶段、同一线程第二阶段的明确工程授权、实际 M4 同点复看、复量、准备、试笔、四张签名同稿图、审核、另存和普通独立冷开。两臂各 17 次真实场景业务，均为 14 次外部业务和 3 次实际 M4 内部业务。A、B 全窗为 99.812、100.668 秒，冷开分别由 7924、27688 号独立 Blender 完成，网格几何和四图的实收字节配对相同。工程没有投递模型回合。A 首次 App 路径在真实试笔后因测试驱动读取不存在的签名字段而中断，已保存失败回执并在新工程目录修正；正式分母从冻结后的实际投递计算。[App 联合资格](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/app_gate_002/SUMMARY.json) · [首次 App 工程中断](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/qualification_a_001/artec_A/RESULT.json)

真客户端已验证 B 的续办动作与 A 不等价。B 在原拒绝的同一回包中保留了调用者的确切点或框，在选择缺少原图时给出可发送的两图读取和原样重试；证实两张原图到达后，显式选已许可档位才使用实际准备动作。A 仍可分步或按工具声明组织同一准备，二者沿用同一预算和原生求解。[实际请求及回包差异](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/FINAL_AB_ORDINARY_GUIDANCE_REPLAY.json)

## 两问自然使用

A 自选横向起伏。用户原图的 `(1012.5, 570)` 回到原生面 73358，15/15 站正斜复认。首个有据比较在首问开始后 124.422 秒到达模型。第二问使用同一点显式绑定、复比、评估和实际试笔。四张本稿原图在 361.803 秒同步到达，模型在 417.139 秒明确选存，普通落盘回包在 418.065 秒收到。模型使用原 18 次额度内的普通核验，终答给出可打开的文件和图。自然两问实际完成，含起停全窗 490.967 秒，共享自然窗口 471.521 秒。该笔走横向原路径。[A 原客户端结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/RESULT.json) · [真实收发复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/FORMAL_A_CLOSED_NO_QA_BLENDER_YET.json) · [模型选存件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/delivery/lift-ordinary-9234436c3be5f46c2219ffe6c3421b0f.blend)

A 的模型选稿已在另一新进程复开。实际中心外移 0.128229 mm，距历史仍差 0.713900 mm，15 站中 10 站改善且无变差。实际 64 个点，总位移 3.920 mm，最大 0.137406 mm。固定 524 个未标面 RMS 为 0.305150→0.289206 mm，超差面积为 59.6989→59.5942 mm²。原正常、睑缘、对侧和圈外坐标均保持，形态键从启用切到零再启用可逐位复现。[真实入模、原生评分和独立冷开复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/AUDITED.json)

B 首问自选 `(1005, 560)` 和 `(455, 520)`，两处 M4 新斜视原图在 96.106 秒进入模型。第二问在 210.938 秒说明同一处改定 `(1007.5, 568.75)`，仍用横向起伏。首次精确比较误带 `include_originals`，后续在 254.835 秒实际收到 +0.873387 mm 的证据及 B 的 `prepare_with_confirmed_strength`。模型继续走分步定位和源区域查询。额度内最后一条绑定抵达产品并返回错误，随后两条绑定因已用满 18 次被客户端拦截。未准备或试笔，模型在 409.522 秒告知保留原形，场景前后网格一致。交出的照片属于当前修前状态。含起停全窗 431.102 秒，共享自然窗口 416.043 秒。[B 原客户端结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_B/RESULT.json) · [模型收件与逐步决策](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/AUDITED.json)

| 自然使用成本 | A | B |
| --- | ---: | ---: |
| 实际模型回合 | 2 | 2 |
| 模型归属场景业务 | 18 M6 | 12 M6，另 6 次 M4 下游 |
| 首问终止，自共享窗起 | 150.713 秒 | 196.002 秒 |
| 第二问终止，自共享窗起 | 471.521 秒 | 416.043 秒 |
| 可见输入 token | 1,360,617 | 858,129 |
| 其中缓存输入 token | 1,234,304 | 780,416 |
| 可见输出 token | 7,449 | 7,321 |
| 试笔、同稿四图入模及选存 | 通过 | 额度用尽，原形保持 |

模型实际投递 4/4，自然任务交件 1/2。两组均采用横向特征，颊向修正由普通工程验证支持。B 的可执行续办通过工程和模型收件验证，实际没有采用。自然两格的交付与使用路径不同，完整任务提速仍未证。用量来自既有订阅的实际通知，费用未以 API 价格估算，无新增付费 API。无新模型探针和正式格重投。[正式分母及顺序](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/SUMMARY.json) · [真实分段开销及用量](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/COSTS.json)

## 清理与交付边界

本批私有目录从 3,371 个文件、1,607,118,698 字节收至 2,120 个文件、1,092,827,326 字节，清理收据单计。删去 1,251 个有逐条恢复依据的临时文件，共 514,291,372 字节。再次冷开 5 份实际 Blender 文件，解码本批 35 张和先前只读 16 张 PNG。24 个私有端口已释放，最终普查无本批拥有的进程或监听。原始失败、普通及实际 App 收发、模型终答和被引用的图均保留。正式部署及下一轮未运行。[清理清单和复开原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/cleanup_084_receipts/CLEANUP_RESULT.json) · [交付清单](DELIVERABLES.json) · [交接和实物](HANDOFF.md)
