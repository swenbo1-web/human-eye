# 070 局部着色可以继续编辑

风持和 Yunhex 的普通半量稿都已另存、独立重开，并在原网格上加表情与位移后再次保存。开着着色时，两项后续编辑各保留约 1 毫米。按同一形状和同编辑条件比较，关闭或恢复着色只切换原许可面角。Yunhex 的半量稿让面内交界方向更接近健康参照，并在两视改善中心颜色。风持的整片外观和 Yunhex 的跨边亮差仍由原图单列判断。

## 可打开的文件和切换方式

- 风持 [可继续编辑的二存研究件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/author/continued_edit.blend) · [保持原表情的半量稿](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/ordinary/physical_001/wind_half/delivery/lift-shading-070-wind-half.blend) · [同机位双眼四态](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/wind_portrait_comparison.png) · [原尺寸眼下近景四态](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/wind_closeup_comparison.png)。
- Yunhex [可继续编辑的二存研究件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/author/continued_edit.blend) · [保持原表情的半量稿](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/ordinary/physical_001/yunhex_half/delivery/lift-shading-070-yunhex-half.blend) · [真实正面比较](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/yunhex_front_comparison.png) · [真实斜侧比较](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/yunhex_oblique_comparison.png)。

干净 Blender 禁用自动脚本仍可显示和编辑两份文件。想单独关闭、恢复本次着色时，在 Blender 安装面板 ZIP，再选中皮肤网格，在 **网格数据属性 → Human Eye Local Shading** 使用开关。已经存盘的启用或关闭状态会保留。真实隔离 GUI 使用按钮对应的原生操作完成核验，没有动用户的 Blender 窗口。069 旧稿仍使用自身原生开关；旧开关遮住后续新增编辑的实物反例已封。[面板 ZIP](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/user_addon_001/human_eye_local_shading_control.zip) · [安装细节、完整二存和旧版范围](native/REPORT.md)。

## 编辑保护

| 同一受测点，实际开着着色 | 069 保存件 | 070 二存风持 | 070 二存 Yunhex |
| --- | ---: | ---: | ---: |
| 后加表情单独生效 | 0 mm | 1.000001 mm | 1.000000 mm |
| 后加普通位移单独生效 | 0 mm | 0.999998 mm | 1.000000 mm |
| 同形状下区外编码／求值方向改变 | 见旧稿限定姿态 | 0/109,671 | 0/111,400 |

070 直接写原网格被批准的 17/12 个角，保存原值、选中值和原拓扑身份。重新打开后对比在未着色原件上独立施加完全相同的用户编辑，两件在两项新编辑分开及合开时的全部求值坐标、来源拓扑、权重、原键和新键保持。外部位移与远处原生着色角的实际改动也保留。新改同一个角、创建共享网格对象、原生增加顶点，每种都在两个独立二存副本上实测保持现状。风持 068 原提拉键可与着色分别切换。初次 Wind 测试脚本因强行要求手工恢复硬边后立刻得到同样求值而失败，Yunhex 把拓扑破坏混在同一测试中导致 Blender 访问异常。两份首证保留，正式第二存稿以单独进程重复合法路径，冲突也分开验。[风持再编辑读回](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/RESULT.json) · [Yunhex 再编辑读回](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/RESULT.json)。

普通七工具提供固定的 `half` 和 `full`。沿用 069 的同一许可范围、参考、当前皮肤和原方向上限。半量按球面方向的中点计算，保持未输入的周边角，画面和私有健康真值均未进入求解。四份普通保存件都经过实际预览、撤回、同笔复现、看图、审核、保存和独立重开。旧回包缺省的全量调用也走过生产 stdio。新会话可只读询问当前试稿，取得这个稿的方向读数和看图入口。已撤回旧引用、保护面、审后外改和真实遮挡均有普通拒绝记录。[冻结角范围和同源输入](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/intake/frozen_001/INPUTS.json) · [普通实机逐格](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/ordinary/physical_001)。

## 半量与全量的实物差别

| Yunhex 同一真实损伤 | 受损原稿 | 半量 | 全量 |
| --- | ---: | ---: | ---: |
| 12 个许可方向误差 RMS | 50.234° | 25.117° | 0° |
| 8 条边上 16 个面内交界转角误差 RMS | 14.315° | 8.693° | 28.802° |
| 正面中心 712 像素 RGB 误差 | 14.124/255 | 6.140/255 | 2.749/255 |
| 斜侧中心 582 像素 RGB 误差 | 13.952/255 | 6.028/255 | 2.712/255 |

实际半量与事前角预测的最大解码偏差 0.001724°。两视的许可面上，RGB 误差 10.484→6.114 和 10.273→5.989（8 位色阶），与中心方向改善独立成立。两视的跨边亮差误差仅各少 0.051/255、0.018/255，均低于 1/255 的可辨界。未获准的 263 个已知异常角保持。全量在许可中心更接近参考，半量保留较好的面内交界，实际颜色与方向两项分别记账。[固定分母、四稿实读和原图](score/METHOD.md)。

风持只改 17 个许可角。全脸另一眼的 1,936 个像素逐个保持，硬保护面 49682 和邻域无达到 3/255 的变化。依原 7 毫米横截线独立重开，251/377 个对侧配对的点、首中和量值均与 069 一致，中央相对对侧仍多凹 0.273587 mm，健康目标深度未知。近景强阶差对数为 068 的 129、半量的 121、全量的 117；平均跨边亮差接近持平，正斜两视轻微升高。风持的证据支持位置可控的显示变化，整片变顺未证。[四图对照与保护](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/final_all_001/WIND.json) · [7 毫米横线复测](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score/wind_section_001/RESULT.json)。

## 弦线读数与实际成本

原 `center_recess_mm` 保持。新增可单读的方向、非负幅度、两端直线参照、已测样点及位置间连续性未知。真实换光格以前后原生形状不变为证，不能用三点弦线归因。两份 069 原始入模值 -0.2518296 mm 经 070 实际格式重放均明确输出向外 0.2518296 mm。Wind 正值给出向内，数值边界两个符号在 0.008 mm 内按分辨界，实际新遮挡回包方向未知、无写入。仅凭静态三点和角方向，未给健康目标深度时继续返回未知。[069 原回包与新语义边界](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/chord/REPLAY.json) · [真实遮挡导致未知的普通回包](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/ordinary/physical_001/yunhex_fresh_foreground_depth/RESULT.json)。

普通完整墙钟四件分别为风持半量 59.283 秒、全量 60.288 秒，Yunhex 半量 47.820 秒、全量 45.937 秒；含实际宿主、两次试笔、原图传输、保存、独立重开与回收。健康、换光、旧前景、新前景未知、盘前遮挡、审后遮挡、审后换灯各为 8.552、10.222、9.579、9.860、12.169、42.755、40.233 秒。续编、二存、私有 GUI 和独立冷开分段见原生报告。受测源两份复用入口测试均 41/43，两处既有断言按原失败保留。独立图的首次取样文件摘要验证问题和 App 预飞首次尚未启动的字段冲突留存；改验证脚手架后继续同一产品。产品版本 `86fc2891a6fd9265e20c7c1763c54a68979a65dc`。无正式安装、训练、付费 API 或远端部署。[普通真实线包与成本](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/COSTS.json) · [原生继续编辑分段](native/REPORT.md) · [旧回归对照](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/unit_001/RUNS.json)。

## 两次真实自然首问

实际零模型 App 预飞两格通过，完整窗 33.413 和 10.268 秒。两格沿用相同 Pro Sol/medium 和七项工具，均先在普通独占 Blender 加入可独立核验的 1.00000016 毫米原生表情。正格由操作员走普通入口预置一笔半量，控格只有原换光及表情。相同自然题让模型自己看当前状态，选保留或撤回，不传试稿号、正确档位或私有正常答案。两个题各一次，账户实际订阅金额不可见。[预飞和完整固定条件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/consumer/app_pre_002/SUMMARY.json)。

| 实际模型收发，从发题计时 | 现有半量稿 | 仅换光 |
| --- | ---: | ---: |
| 首条场景工具 | 14.208 s | 13.981 s |
| 首份有方向和角误差的回包入模 | 15.413 s | 31.433 s |
| 首次可见文字将弦线方向说对 | 20.852–21.429 s | 91.469–91.470 s |
| 实际收图 | 29.599 s，六张同稿 1440 图 | 106.209 s，六张普通 512 概览 |
| 首次可见取舍或终答中的明确判断 | 60.369–62.129 s | 120.469–123.070 s |
| 终答及含收尾的整窗 | 119.932 / 139.533 s | 123.138 / 133.458 s |
| 工具尝试／到生产业务 | 5 / 4 | 5 / 4 |
| 输入／缓存输入／输出 token | 187,625 / 154,240 / 1,874 | 186,516 / 153,600 / 2,243 |

两格都正确读出相对两端连线向外 0.252 mm。正格用实际原图和角误差由 51.1° 到 25.5° 的中位变化选择保留，且诚实保留光照证据不足；现有试稿在模型结束时实际仍在。它另外发起一次不在本题权限中的提交，转发器在业务前拒绝，未写盘；原件按操作员的隔离收尾另做撤回。仅换光格方向匹配，未将症状改判为形状，光照原因依当时证据保留未知，实际保持无稿。该格还尝试一次查看试稿，普通只读路由拒绝后才用活动观察得到六张概览。它没有收到 1440 同稿图。两格表情与几何在模型前后逐字段保持，实际模型保存为零。[实际工具、首判、完整终答与用量](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/consumer/app_formal_001/MODEL_EVIDENCE.json) · [原图逐摘要及分辨率](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/consumer/app_formal_001/MODEL_ALL_IMAGES.json)。

继续编辑与关闭本笔的工程验收通过，Yunhex 的半量技术收益在本案例成立。模型的弦线读数两格通过，受限提交尝试和换光格高清覆盖不足分别保留。风持美术取舍仍看原图。固定产品只在隔离候选交付，本轮到此收口。
