# 069 局部面角着色的 Blender 原生预飞

在 Blender 5.2.1 中保存并独立打开风持 068 活动形态和 Yunhex 035 真实法线损伤的私有样本。保存件使用修改器 **Human Eye · Local Shading** 的单一复选框 **Local Shading**。关闭后直接经原对象几何通路显示，开启后取编辑层的几何输出。原始对象继续拥有原网格与原形态键。修改器内引用的网格副本不在任何场景或集合，不能成为可见前景。它用 Blender 内建驱动同步原几何形态键的值与静音状态。开启的角方向精度绑定到登记的姿态和形态；独立几何关开检查证明仍能切回旧坐标，其他形态的外观未评级。

| 真实保存件 | 许可内实际变化面角 | 区外编码与求值方向完全相同 | 目标角度最大误差（修前→本笔） |
|---|---:|---:|---:|
| 风持活动 068 | 17／17 | 109,671／109,671 | 20.40555°→0.003159° |
| Yunhex 已有法线损伤 | 12／12 | 111,400／111,400 | 55.30781°→浮点零 |

两次开件均用独立进程及 `--disable-autoexec`，开启的签名与实际保存前一致。关闭逐位还原原网格、角编码、求值方向和形态键，再开启逐位恢复。风持还把原几何形态键分别置 0 和 1，在两种形态各独立切换着色开关。硬边、材质分配、UV、点和原生三角/角映射逐项执行校验。把原登记三角改列硬保护的负控正确拒绝。撤除后对象、网格和节点树清单精确还原。编辑层不需要自定义脚本开关，程序调用也用同一复选框。[风持写入及撤回](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/product_003/WRITE_RESULT.json) · [风持独立重开](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/product_003/READ_RESULT.json) · [Yunhex 写入及撤回](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/product_yunhex_001/WRITE_RESULT.json) · [Yunhex 独立重开](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/product_yunhex_001/READ_RESULT.json)

生产助手对当前实际求值网格的脱离场景副本进行原生角法线编码，最多采用 256 个已登记且允许的光滑同材质角方向，单角变化上限 60°。实际写入只采用这几行 Blender 原生编码，区外角存储和实际方向须逐位相同。登记要求同源三角角点不在硬保护。插件普通会话另外校验真实首层、来源和期限。原生预飞仅核实算法、可编辑开关、保存与重开，实际普通授权和光学验收看此批主报告。

原生 EEVEE 另以同一 640 像素工程机位读取已保存的风持样本。关闭两次的 PNG 逐像素相同。只开着色层改变 1,461 个像素，其中 10 个通道差达到 3/255，最大为 3/255。这组照片核实原生开关能改变实际渲染，规定机位的棱线质量另按固定剖面评分。[实际开关出图和像素核验](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/render_001/PIXELS.json)

保留第一轮 linked 和第二轮 unlinked 引用假设的几何/法线记录。Blender 5.2 的通用属性写节点不能设置 INT16_2D 角值，尽管 RNA 通用枚举列有此类型。该限制促成了此处的原生网格数据输出方式。在补单一复选框的首轮，旧版修改器 IDProperty 写法因 Blender 5.2 接口调整失败，随后改用原生 modifier.properties.inputs 验证通过。原始风持、Yunhex 和 068 保存件均为只读输入。[第一版原生预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/pilot_001/FORECAST.json) · [不进场景的引用预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/pilot_002/FORECAST.json) · [原生属性接口失败原件](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/native/product_002_write.log)
