# 069 · 风持下睑局部明暗复量

模型指出的下睑棱线 B/49682 只参加一次性后台显示对照。068 实存形态键保持 1。本次只读对照清楚改变了附近亮度，跨真实共边的统计没有显示可靠减弱。A/50570 的可编辑写入由隔离普通插件另行核对。

## 固定的读数和原图

从 068 已交付的风持 01.blend 重新取得正面双眼 1440、斜侧 896×784、局部正面 408×360 和真近景 1440。原材质、形态键、相机和工作室灯沿已出图的 068 普通相机回执。在工厂启动的新 Blender 中核验实际首层；四视 A/B 均命中登记多边形，最大闭合误差 0.000426 毫米。后台控制与 068 归档图和同态重渲像素逐位相同。原始受保护下睑 B 和许可试验 A 分别标出。[无标记正脸原图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/baseline/portrait.png) · [A/B 正脸标点](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/portrait_locations.png) · [斜侧原图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/baseline/target_angle.png)

在见到干预图之前固定两点原生源面关联的、半径 2 毫米以内同材质皮肤像素，以及 2～4 毫米同层邻域控制。锐边统计要求相邻像素确实横跨同物体的流形共边，同材质、边两侧各三个连续像素都仍归属各自原生面。把各三点按亮度线性拟合到同一跨边中点，排序和取绝对差后再做成对比较。这样可消除局部线性照度坡度。单独报未去坡的原始 RGB 跨像素阶差和区域平均亮度；两者不作为“更光顺”的替代分。可辨门固定为颜色变化至少 3/255、且大于重复最大值，跨边残差判变超过同态最大残差再加 0.5/255。天然高光、阴影和真实纹理仍会进入原图；几何射线所见与透明合成不能无条件等同。[冻结原生像素对、噪声和输入](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/FROZEN.json)

## B 下睑的严格局部只读因素

持久编辑范围不给 B 写权限。为证明真实法线变化会影响显眼局部，在独占后台副本中用同角色 V22 的对应角场，仅尝试在 B 三个原生顶点上替换全部属于硬保护且同材质的面角。开始前实查旧稿角序、面归属与材质一致。第一次运行在守卫的报错文字中出现验证脚本错误，未渲染。从新未修改副本复核，11 行原始存储虽局部，实际求值的三个同顶点外部角却变化，最大 55.69°。该尝试恢复原始存储并关闭。按原生扇区只收窄，排除导致外部传播的两个顶点。最终只在 27784 的五个硬保护角施加历史方向，五个角均实际改变，与对应 V22 的最大方向差由 8.338° 降到 0°。其余 109,683 角的编码与实际求值方向逐位相同。全部坐标、材质、UV、硬边、形态键内容与权重保持。渲染结束恢复全部存储和求值原值，零次保存，旧稿、可编辑清单均无 B 因素。[真实守卫反例](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_raw_guard/REFUSAL.json) · [生效与准确恢复](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/ACTUAL.json)

| 视图 | 有证 B 像素中变化 ≥3 | B 平均亮度变化 | 共边有效像素对 | 去坡后的平均亮差 | 至少 4 的去坡亮差数 | 明确减弱／增强 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 正面 | 508／2,051 | +1.355 | 189 | 1.237→1.285 | 8→8 | 15／29 |
| 斜侧 | 335／1,653 | +1.178 | 164 | 1.456→1.454 | 13→13 | 21／22 |
| 正脸全图 | 113／465 | +1.372 | 76 | 2.647→2.521 | 13→14 | 16／10 |
| 真近景 | 9,758／47,487 | +1.194 | 1,032 | 0.639→0.660 | 0→0 | 88／104 |

单位为 8 位像素的亮度编码。原始 RGB 相邻点最大通道差至少 4 的计数正面 43→45、斜侧 44→42、全脸 31→29、近景 43→37。去掉亮度坡度后，近景两态的跨边残差都没有达到 4。真近景残差反而略高，数值和图都提示局部明暗敏感，棱线仍在。A 与 B 之外的预先固定邻域未见达阈值差异。整条眼睑或透明边界的材料成因未证。[首层映射和定量评分](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/SCORED.json) · [近景原像素并排](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/closeup_local_pair.png) · [两眼及硬边位置](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/portrait_locations.png) · [斜侧并排](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/protected_strict/target_angle_local_pair.png)

基准和同态渲染各 6.292、4.659 秒。两个未出图尝试各 1.743、1.748 秒，合格局部因素全过程 6.484 秒，均含独立进程启动、检查和实际退出。其余分段见各自的 `ACTUAL.json` 和 `CLOSED.json`。无模型、原资产变更或正式宿主操作。

## 独立重开 50570 着色稿的复量入口

从受测普通保存件进入 `run_wind069.py wind_001 candidate --candidate <保存件> --label <新记录名>`。候选的 068 活动形态必须精确匹配，独立再次取得实际 Blender 首层和原尺寸 PNG。一个可独立关闭的 Blender 修饰器若存在，以真实求值的临时网格渲染，不保存诊断副本。该临时表示须逐位复现坐标及角方向，否则不取图。评分使用也采用临时表示的同态控制。逐像素比较普通原态、同态临时表示和关闭后读回的候选的首层。几何不变但重建 BVH 使视线恰好在面边时的归属可能变化。若其中一个六点样本归属不一致，按原冻结分母记缺，禁止进入跨边对比。归属检查最初用逐浮点相同的错误假设，候选演练已保留这次核验脚本失败和全部原图。逐项报告 A 有效范围、同一原生角与历史设计参考方向的差、B 和邻域的外观、前后亮度与去坡阶差。候选报告还用原修前、068、实存 069 三张同机位原像素图并排展示形态和着色贡献。B 的只读因素与可编辑件无资产写入或引用关系。

## 50570 普通插件保存件

实际交付文件在新进程打开，068 形态开启下全部原生点、原面和变换与留存基准一致。A 的 17 个明确许可角全部生效，另外 109,671 个角的实际求值方向逐位保持。17 个角到历史 V22 方向的最大差从 20.4056° 降为 0.00316°。普通审阅横线的中心相对端点连线凹深在前后同为 0.02365 毫米，目标深度和整条连续截线保留未知。此数值来自三个当前材料点，与 068 另测的两侧凹深差 0.27359 毫米口径不同。普通保存独立验收还核对了原编码、全部形态键、材质和硬保护，并验证着色和几何各自可关闭再准确恢复。[实际普通回执](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/RESULT.json) · [风持可编辑着色稿](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/delivery/lift-shading-069-wind.blend)

选中人物，在 Blender 修改器 `Human Eye · Local Shading` 内勾选或取消 `Local Shading`，可比较单独这笔着色。原 `Human Eye · Local Lift` 形态键用 0 或 1 单独查看几何提拉，本批的外观评分和建议仅针对原形态键为 1。

| 视图 | A 同源像素变化至少 3/255 | 去坡跨边像素对 | 平均去坡亮差，前→后 | 强去坡阶差对数 | 明确减弱／增强 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 正面 | 376／552 | 74 | 0.730→0.857 | 1→2 | 9／17 |
| 斜侧 | 358／527 | 72 | 0.947→1.023 | 3→3 | 7／14 |
| 正脸全图 | 85／126 | 2 | 0.006→0.325 | 0→0 | 0／1 |
| 真近景 | 10,229／15,191 | 856 | 1.7352→1.7358 | 129→117 | 135／125 |

近景的确少了 12 组强阶差，整体亮差近乎持平，正面和斜侧平均值略升。结论限于有形状参照时可靠改动着色场和少量近景外观变化。跨视图变顺未得到支持。另有 1 个 A 近景像素和 2 对跨边样本在重建的 BVH 上归属未达一致，留未知。固定的两处同材质 2～4 毫米邻域用于观察原边界和自然褶皱。普通回包里 B 和两个邻域的变化均未达 3/255，其中近景 B 与其邻域像素逐位相同。[真实保存件量测](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/SCORED.json) · [普通回包实际对照](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/ORDINARY_DELTA.json) · [三态高清近景](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/closeup_local_pair.png)

普通的四张修前图独立重渲与回包逐像素相同。着色稿四张图的 A、B 两个计算样区也一致。独立求值副本渲染在计算样区外出现差异，正面、斜侧、全脸、近景各有 14、147、61、2,397 个像素不同，最大差分别为 2、5、5、9/255。近景 B 邻域在两路径之间有 112 个像素不同，普通回包自身前后该区像素完全相同。因此只对可核的局部引用独立图像，不给整个视野的渲染等价承诺。最终独立开件、原尺寸出图和实际首层回读用 7.332 秒，进程正常退出。另有 6.037 秒同态临时表示控制。[八张实际普通回包逐像素比较](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/ORDINARY_PIXELS.json) · [普通全脸原图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/selected/portrait_preview.png) · [普通斜侧原图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/selected/target_angle_preview.png) · [普通真近景原图](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/selected/closeup_preview.png)
