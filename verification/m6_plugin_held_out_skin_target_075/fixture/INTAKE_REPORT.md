# 075 两个独立角色的夹具与原生资格

Artec Group inc. 的 Face 使用出版方 ZIP 内的 PLY。Lee Perry-Smith／Infinite-Realities 的 Infinite 头模使用 three.js r169 的 GLB。两份原件与规划登记摘要相同，Blender 只读打开后输出私有纯几何派生文件。使用文件随附的 CC BY 3.0 署名。Artec 原件有 150,002 点和 300,000 张三角，无原生 UV 层。Lee 有 9,279 点和 17,684 张三角，原件有一层 UV、扫描材质及自定义角法线，Lee 双眼本来闭合。纯几何副本保留原点序和三角行，重建单一中性材质并重算实时法线，清除原纹理、UV 和编码法线。附近保护以可见睑缘、鼻侧和同层证据登记。 [两份原件与署名](D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/SOURCES.json)

两网格均无可核实的物理定标。采用各角色双外眼角三维距作为 1 U，Artec 原生距 104.95559，Lee 原生距 1.79145。普通 Blender 副本用 0.06 场景长度单位表示 1 U，服务的世界单位是工程换算，结果继续以 U 报告。逐点坐标以冻结下睑中心为原点，+u 向眼外侧、+v 向脸颊、深度 +Z 向正机位。独立手工标志是双眼内外角、下睑中心与颊侧，先由原生正面实际射线定位，之后以双眼角估头部正面，正面及两侧各 30° 留原 PNG 和完整相机。自然睑缘、近鼻侧与非目标区域固定。 [Artec 公开登记](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/build_003/artec/wide/REGISTRATION.json) · [Lee 公开登记](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/build_003/lee_perry_smith/wide/REGISTRATION.json)

| 身份和现场状态 | 目标相同原生面两视点 | 已证独立三角行 | 拟合环两视 | 留出环两视 | 横／纵／平行截线 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Artec 窄／宽 | 各 285/285 | 280 | 303/313 | 134/137 | 21/21、17/17、17/17 |
| Artec 真前景 | 269/285 | 266 | 299/313 | 134/137 | 19/21、17/17、17/17 |
| Lee 窄／宽 | 各 285/285 | 68 | 304/313 | 137/137 | 21/21、17/17、17/17 |
| Lee 真前景 | 265/285 | 66 | 302/313 | 137/137 | 18/21、17/17、17/17 |

Lee 纵线和平行线各只有 10 个独立原生三角行。当前目标三角边长的中位数 Artec 为 0.01150 U，Lee 为 0.04285 U。两个来源采用同一 0.0125 U 射线间距，较密射线重复命中 Lee 的少量面，不能增加原生分辨率。对照真实当前几何的留出环，正向目标侧减名义对侧的中位深度差分别为 −0.06689 U、−0.03449 U，包含天然差异与登记误差。对侧在五种固定标志扰动下，留出环典型深度跨度分别为 0.01815 U、0.02614 U。这些读数不构成严格镜像或完整健康目标。两视需实际命中同一原生面，重投误差不高于 0.00035 U。表格中的未知保留在原分母。 [公开原包与真实镜头](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/build_003)

六份窄凹陷、宽凹陷与实物前景的独立 Blender 重开全通过。实际基础和求值坐标、原生三角行与各自当前数据逐位相同。Artec 最大重心坐标复原误差 0.000001024 U，Lee 最大 0.000000874 U。每份文件没有历史形态键、原纹理或备用健康网格，前景控制中多一个真实可见原生物体。两个健康与仅换光控制先单独封存，待受损三格预测字节冻结后公开给各自运行。隐藏原面仅由独立评分器在全部预测固定后读取。发布器核对当前文件、真值侧记录与预测输入摘要，后续改动受损预测将拒绝评分。 [六份重开](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/reopened_original_copies/build_003)

两个素材的 Blender 导入与六机位采集首轮完成。制造脚本首版因 Blender 启动目录缺 Python 模块路径退出，次版因未创建独立父目录退出，原件留存。第三次原参数完成，Artec 8.962 秒、Lee 6.055 秒，含创建、采样、渲染、写入私有夹具与退出。这两个恢复仅修脚手架。未启动用户原场景，原 PLY、GLB 不变。 [准备、首份失败与退出](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/private_operator)
