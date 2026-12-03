# 073 · 独立 Smile 几何真值与评分

从 018 已核本机作者档案固定第八份 Smile，保留真实表情的网格和有向面角。研究副本与对照共用同一普通场景、材质、相机和 Blender 原生平滑计算。公开表达式包仅包含另外八份作者扫描和各自拓扑，最后一个完整健康 Smile、造损参数和评分标签由独立测量持有。健康与只改灯的副本分别用于独立负控，其文件和精确健康数组均不供受损稿求解。模型空间换算沿用 018，每个作者坐标单位为 10 毫米。作者数据由 Robert W. Sumner 和 Jovan Popović 提供，面部扫描源自 Daniel Vlasic、Matt Brand、Hanspeter Pfister 和 Jovan Popović 的工作。[作者数据与原始署名](https://people.csail.mit.edu/sumner/research/deftransfer/data.html)

## 冻结条件和完整分母

从两个已登记的相机都能见到的画面左眼下做一处新的受控真实凹陷。事前固定宽范围、硬保护线、原生同层可见许可、4.55 毫米作用半径、5.40–8.30 毫米支持环、向外操作方向、最多 11.0 毫米的顶点位移绝对值总和、0.50 毫米单点上限。许可内 65 个点，环带在四扇区分别有 34、36、60、49 点。伤区 26 个实际受损点，其中 23 个超过 0.003 毫米，有 39 个许可内完全正常点用于误伤评分。三角脸面伤区共 73 面、50.933506 平方毫米。未标中央邻域后剩 63 面、42.702402 平方毫米。恰为首次射线命中的受损像素是正面 7,722、斜侧 7,004，画面右侧两视均为零。两视的实际 Blender 像素中分别有 4,953 和 4,635 个真损伤像素色差超过 2/255。三个独立 Blender 读回固定受损、健康和仅改灯三件。重复冷渲的两张 1440² 原图逐像素相等，仅改灯的两图最大差 42/255，原生读取全部几何及面角数组逐位相同。[当前粗输入](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/fixture_001/public/CURRENT.json) · [同像素原始分母](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/footprint_001/RESULT.json) · [重复和换灯控制](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/CONTROL_AND_REPEAT_AUDIT.json)

## 冻结后的独立几何评分

不动基准的未标真伤区深度 RMS 为 0.235323 毫米，超过 0.15 毫米的连续插值面积为 15.003422 平方毫米。四个中心相邻顶点平均凹陷 0.883664 毫米。首版几何环带整体目标的扇区留出误差 1.508 毫米，达不到 0.45 毫米要求。同源八个表情虽逐份核实 629 个所需原生三角的有向面角和邻接，只有一份表情达到 0.55 毫米留出误差限制。最不同的 `cry` 误差 3.033 毫米。缺有效局部形变基底，没有实际等剂量的表情臂。

单独的纯局部平滑是冻结向外点场，用实际基准数值积分后总位移 1.134272 毫米、最大点移 0.396702 毫米。未标 RMS 到 0.209505 毫米，超 0.15 毫米面积到 14.768937 平方毫米，四中心平均仍内凹 0.664290 毫米。正常许可点、硬保护与范围外为零位移，没有过界凸起。229 条受检边中有两条超过同时相对当前和健康的 +8° 预设门。两边健康／当前／提案夹角分别为 3.727°／0.512°／11.838° 和 4.446°／4.074°／16.078°。局部形状误差改善不能抵销新折角。这一行是固定输入的数值核查，普通产品可能从粗框确定另一个原生位置，须另依实际预览记录单列。[原始不动基准](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/scoring/unchanged_baseline/SCORED.json) · [数值局部平滑评分](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/scoring/A_numerical/SCORED.json)

原始 Smile 构建 5.409 秒，私有文件重新打开和实际固定相机重复渲染的分段时间随原件。几何对照不消耗模型会话。风持和 072 着色回归采用自己的作用域与原件，不从几何真值取得任何候选位置。原始资产全程只读。

## 真实普通定位、试笔和独立照片

原 071 规则从同一份当前网格及两眼粗范围出发，首部位为画面左原生三角 18339，真实遮挡与深度均由实际场景读取。独立真值命中 64/73 面、45.182647/50.933506 平方毫米，覆盖 6,916/7,722 正面、6,316/7,004 斜侧真损伤像素。另两处提名不与真值相交。这笔定位与按明确粗框进入普通编辑流程分别计，后者原生试笔锚点为三角 18641，位置实测约 `[398.73,725.83]`。[原生首检独立评分](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/LEGACY_COARSE_SCORE.json)

普通 A 实际 preview 通过原有拓扑、保护及写后安全检查，发送了同一当前稿的正脸、斜侧与近景。其 5 个实际点合计向外 0.807408 毫米，单点峰值 0.379194 毫米，硬保护、许可内原本健康皮肤和圈外零位移。中心仍平均内凹 0.718835 毫米。未标 RMS 只改善 0.011611 毫米，未达到预定 0.018；超过 0.15 毫米面积从 15.003422 降到 14.944529 平方毫米。原生表面无翻面、无过冲，但有 3 条边超过同时相对当前及健康的折角门。实际稿撤回，原生读回恢复，未保存可交付 `.blend`。普通整槽 33.08 秒。[真实普通试笔和撤回](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/ordinary_geometry/live_001/smile/local_geometry/RESULT.json) · [实际坐标独立评分](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/scoring/live_001_local_geometry_actual/SCORED.json)

1440² 原图机位与原普通读回逐项相同，修前照片和独立冷渲 RGB 无差。以实际 preview 的读取坐标在另一无保存进程重算首层，正面 7,722 和斜侧 7,004 个真伤处均未被遮去或替换到区外层；斜侧 121 个像素在同一真伤范围切换到相邻面。与只供评分的健康图固定对位，正面 1,298 像素、斜侧 1,323 像素朝健康减少了超过 2/255 的色差，反向超 2/255 为零，整图最大改变 15/255。可见局部明暗改善和几何折角失败同时成立，保留前后图为拒稿证据。[实际同机位照片与首层审核](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/ACTUAL_PREVIEW_IMAGE_AUDIT/RESULT.json) · [正面局部对照](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/ACTUAL_PREVIEW_IMAGE_AUDIT/front_before_left_rejected_right.png) · [斜侧局部对照](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/ACTUAL_PREVIEW_IMAGE_AUDIT/oblique_before_left_rejected_right.png)
