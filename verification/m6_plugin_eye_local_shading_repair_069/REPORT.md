# 069 眼下局部着色试稿

普通插件可以对已登记、获准的皮肤分别量粗略凹深和着色方向，生成独立于几何的试稿。两份实物经普通入口另存并独立重开。风持眼下许可区的光照外观有变化，**接缝更顺仍未证实**。Yunhex 的许可皮肤在两视均更接近同姿态参考，测得的是限定区域的着色恢复。两份文件均作为隔离研究件。

## 打开实物

- 风持 [可编辑着色稿](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/delivery/lift-shading-069-wind.blend) · [正脸无标记](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/selected/portrait_preview.png) · [同机位斜侧](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/selected/target_angle_preview.png) · [原形、068 几何与 069 着色三态近景](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/closeup_local_pair.png)。
- Yunhex [可编辑着色稿](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/delivery/lift-shading-069-yunhex_normal_only.blend) · [正脸无标记](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/portrait_preview.png) · [同机位斜侧](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/target_angle_preview.png) · [原尺寸近景修前](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/closeup_before.png) · [原尺寸近景试稿](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/closeup_preview.png)。

在 Blender 选中脸部网格，打开修改器面板，切换 `Human Eye · Local Shading` 内的 `Local Shading`。这个复选框同时控制视口与渲染。风持原 `Human Eye · Local Lift` 形态键另有开关，已独立实查两者交叉组合。参考方向只针对当前登记形态和姿态。

## 风持的两个位置

**许可皮肤 50570。** 以 068 保存件的活动几何为基底，用 V22 同角色、同原生角的设计方向只试 17 个角。普通插件从配置取得窄权限，验证正面、斜侧第一层及所有获准角所影响的三角面，固定下睑、对侧与所有区外。实际最大方向差 20.406° 降至 0.0032°，17 个角实际变化，其他 109,671 个角的原生编码和实际方向逐位保持。材质、UV、法线原稿、坐标、拓扑和原形态键未改。独立重开后关掉着色层逐位还原，再启用恢复选稿。插件粗量 7 毫米两端连线的中心凹深 0.02365 毫米，仍欠目标参照。独立走原 068 横线和对侧量测，251/377 有效、中心相对对侧 0.273587 毫米，所有已核材料点和视角归属逐项相同。[普通收发及开关](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/RESULT.json) · [原横线独立重测](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/shape/reopened_001/RESULTS.json)。

风持许可区的去坡平均跨边亮差，正面 0.730→0.857、斜侧 0.947→1.023、近景 1.735→1.736，以 8 位亮度为单位。近景强阶差对数 129→117，另外两视没有整体改善。两处近景的六点边测试在原生首层归属上不一致，按冻结规则排除。普通和独立渲染方案在固定评分孔径的 A、B 像素一致，孔径外仍有差异。天然褶边和整眼外观交由用户看真实图片判断。[风持全部三态、分母、异常与画面误差](appearance/APPEARANCE.md)。

**下睑保护面 49682。** 普通插件实际认回同一可见下睑，量到历史参照的方向差，回包没有发放试笔，直接尝试和在已有合法稿上尝试均被拒，合法试稿的实际摘要保持。另做一次性背景渲染。第一份拟动 11 个角导致 3 个区外角的求值方向变化，守卫拒绝并恢复。严格对照只换其中 5 个原生受保护面角，区外编码和实际方向逐位保持，取图后精确恢复，无普通试稿或保存件。正面 508/2,051 像素变化至少 3/255，去坡后平均跨边亮差 1.237→1.285，强阶差保持 8 对。斜侧 1.456→1.454，强阶差保持 13 对。说明该处随方向变亮，未证棱线变顺。整条眼睑和其他层另留未知。[受保护位置图与特写](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/portrait_locations.png) · [只读原图并排](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/closeup_local_pair.png) · [实际普通拒绝](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/PROTECTED_WRITE_REFUSED.json)。

## Yunhex 的独立对照

035 已存角色的四态为正常、纯局部法线异常、只换光和真实前景。操作者只发布 12 个已核验同皮肤面角的参考方向，另外 263 个异常方向和完整健康场景留给评分。两方向的全三角首层资格均在真实 Blender 及独立投影交叉验证。普通插件实际另存后，用两独立渲染视角和原光照评分。12 个角的最大方向误差从 55.308° 降至机器精度，区外 111,400 个角保持。263 个留出角保持原有异常，其方向 RMS 14.169°。[冻结来源、全域首层、角与照片独立评分](yunhex/YUNHEX.md)。

| 已核许可皮肤相对参考 | 正面 | 斜侧 |
| --- | ---: | ---: |
| RGB 均方根误差 | 10.484→4.258 | 10.273→4.198 |
| 去亮度坡度后误差 | 4.287→2.877 | 4.714→2.819 |
| 实际跨边差门 | 变化低于可辨界 | 变化低于可辨界 |

健康与换光两格保持。普通插件能证明方向已匹配，单张活稿仍不足以唯一归因灯光；只换光的真实身份由独立输入核验。预存遮挡源的原生映射失配出现普通拒绝，单独的前景像素检查确认源面被挡。实时前景另完成两项控制，一项在评估后拒绝预览，另一项在取图审核后拒绝保存。审核后只改灯亦拒绝保存，撤回清理自己的着色层，原生网格保持，外改要求重新观察。许可外图色变化与法线实际写入分开记录。[普通实机八格](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002)。

## 普通实现与成本

普通七工具中的 `human_eye_local_refine` 仅在私有授权配置开放 `assess_shading` 和 `preview_shading`。配置之外只读取。对同一稿用 `view_preview`、`review`、`revert`、`commit` 和 `verify_delivery`。试笔限制为登记角、同层同材质、真实首层及最多 60° 的显式参考方向，未授权方向保持。普通输出以实际角方向误差和截线几何并列，截线的三个采样点不判断理想凹深。生产式提交验证同稿斜侧和近景确实已发送，保存回包和独立重开分列。同操作号的再次提交回同一份文件。原生方案用 Blender 原有修饰器及私有数据实现，复开无需 Python。直接用原生全网格重编码以及精确存储类型在原生节点不可直接写的失败均保留。[实现与两份原生预飞](native/REPORT.md)。

| 普通入口实测秒数 | 风持 | Yunhex 法线异常 |
| --- | ---: | ---: |
| 全程含宿主、两次试笔与独立重开 | 48.971 | 40.372 |
| 许可区普通评估，含真实覆盖 | 1.553 | 1.247 |
| 两次预览，含原态出图、实际层与写后保护 | 15.818 | 13.354 |
| 选稿三视与近景发回客户端 | 11.021 | 10.088 |
| 实际另存 | 1.326 | 0.991 |
| 普通独立验证内窗 | 4.398 | 2.844 |

健康、换光、旧遮挡、评估后前景、审阅后前景、审阅后灯改各 8.506、11.511、8.841、11.500、36.316、36.199 秒。首轮八个配置初始化都被未关闭的旧引导入口拒绝，尚未开始普通收发，保留原回执。修正互斥路由后同一原生算法通过。旧产品入口回归两臂均 41/43，同一对已有断言失败。所有渲染和复量阶段见分报告，逻辑段与上层窗不相加。未做整脸形状重建或跨角色默认使用判断。[逐操作成本与字节](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/COSTS.json) · [首次配置拒绝](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_001) · [入口回归旧失败](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/unit_001/RUNS.json)。

## 两次真实自然首问

两格零模型普通 App 预飞分别用 32.039 与 11.254 秒。真实七项工具均可见，正格实收八张同稿原尺寸图并完成原态撤回。正式复用同一候选和普通服务，两个独立既有 Pro Sol/medium 同题各投一次。自然问题授权试一笔可撤回的着色，明确保持几何并且不另存。各时刻从实际发题计算。[实际 App 目录和零模型预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/consumer/app_pre_001/SUMMARY.json)。

| 实际模型收发 | 法线异常 | 仅换光 |
| --- | ---: | ---: |
| 首个普通场景工具 | 13.656 s | 13.889 s |
| 两项实测实际入模 | 36.904 s | 32.484 s |
| 首次可见的分层判断成段 | 42.735–43.517 s | 38.629–39.256 s |
| 同稿原尺寸图入模 | 64.046 s，六张 1440 图 | 未取同稿原图，92.741 s 收到六张 512 场景概览 |
| 用户可见终答 / 全窗含回收 | 132.172 / 139.621 s | 104.781 / 112.589 s |
| 实际普通业务调用 | 7 | 4 |
| 输入 / 缓存输入 / 输出 token | 237,763 / 198,912 / 1,864 | 132,536 / 101,376 / 1,354 |

两格都读到了原生深度与方向测量。法线异常格正确选了着色层，只试一笔，审览正斜三组原图后认为高光折痕更突兀，自行撤回。普通插件逐位核了回到原状态。独立评分显示许可区域更接近参考，同时没有可辨的跨边改善；模型的外观取舍照实保留。仅换光格没有试笔，维持原形，但把症状错归给几何。两格都把同一份带符号的弦线量测 `center_recess_mm = -0.25183` 读成内凹，加大了误判风险。该数值实际表示中心相对弦线向外 0.25183 mm，三点本身也不能说明灯光或整片形状。正例未主动请求近场光学重渲，控格实收的是普通场景概览。两格均无另存、训练、新付费 API 或正式配置变更，订阅金额不可见。[流式文字、实际入模、时钟及用量](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/consumer/app_formal_001/MODEL_EVIDENCE.json) · [按服务字节摘要复核所有模型收图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/consumer/app_formal_001/MODEL_ALL_IMAGES.json)。

保留受许可、可逆的局部着色工程及两份独立可重开的研究文件。Wind 美术有效性和模型完整分层仍未通过，Yunhex 证明局部着色可还原，控格证明工具会守住不该动的皮肤。待上游独立复核。实际受测源为 `0c474b1e6998a6faf0f21193706a19c806147b0d`。
