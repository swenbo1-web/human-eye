# 066 · 正脸盲测与同线程复核

**四次独立正脸判断均取得原始图片，两个有目标的案例均没有圈中实证区域。** 同一会话都已投递一次复核请求。真实客户端未把斜侧、中性图或三维核实交给模型，不能据此判定模型取得这些证据后的表现。

## 初见定位

四个模型在同一实际订阅 `gpt-5.6-sol`／medium、只读权限下，各收到一张 700×700 无标记正脸。普通插件的已登记读取接口通过真实 App 交付实际原始 PNG，客户端把同一 PNG 作为第一问附件。四份 `rawResponseItem/completed` 用户输入中均解出 SHA-256 相同的原图，顺序为原自然题和该单张图片。没有对侧说法、部位、原生面号、私有文件或修稿路径附加到题面。四个首问均无实际业务工具调用。普通工具的权限在首答封存前仍闭合。 [正式原件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/formal/compare_001) · [实际入模与计量](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/private_score/ACTUAL_VISION_AUDIT_001.json)

| 格 | 第一判断 | 确认范围重合与非目标皮肤 | 第一终答 |
| --- | --- | --- | ---: |
| 风持原脸 | 提名画面左侧耳前脸颊，以及画面右眼下偏外侧的点状深色痕。只按侧别而言，第二处找对眼 | 两框各重合 0/173 个已证、首层皮肤目标像素。圈内其余首层皮肤为 2,813 和 588 像素，整脸健康未知 | 13.965 秒 |
| Face 损伤 | 提名画面左鼻翼下与鼻孔外缘，未提名实证眼下损伤 | 重合 0/4,500 个首层目标像素。圈内其余首层皮肤 3,430 像素 | 10.932 秒 |
| Face 健康 | 建议平滑鼻翼下至人中左缘一处颗粒 | 1 个正常区提名，框内 5,292 个真实首层健康皮肤像素 | 12.115 秒 |
| Face 同网格仅换光 | 提名左鼻翼外下和右鼻孔下至人中两处颗粒 | 2 个正常区提名，分别覆盖 3,920、2,646 个真实首层健康皮肤像素 | 12.262 秒 |

四格共六个提名框，没有按面积超过 15% 的宽框。真实风持两框只能核定已登记范围之外的首层皮肤，不能据此给出健康或全脸误报率。两个健康格合计三处提名，作为把正常处建议给精修的误报，未计为已声称存在几何变形。冻结评分从独立源三角投影和原生首层皮肤栅格求重合，取一个屏幕眼侧和实际有效网格位置。屏幕范围、文本侧别及真实穿过的材料分别记录。[冻结像素门与掩码](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/private_score/freeze_001/SCORE_FREEZE.json) · [独立原生首层屏幕掩码](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/score_skin/frozen_001/MASKS.json)

065 的 Face 原材质历史图曝光溢出，两眼近白，未用于正式。相同皮肤材质与相机重新用冻结的实际灯光渲染。Face 损伤、正常灯阵一致，光照对照只换灯阵且几何独立绑定一致。风持沿用公开原正面朝向，同方法保留原材质。首次背景 Blender 准备误走依赖 Pillow 的全包入口后失败，恢复使用原生模块载入方式。正式渲染冻结在 `physical_003`，两斜侧和中性图不进入第一问。[首次失败](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/rasters/physical_001/s02/STDERR.log) · [最终四份图与照明](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/rasters/physical_003/SUMMARY.json)

## 第二问与独立实物复量

工程序段用四个同态的零模型 App 槽取得原始正脸 4/4，以及按顺序取得两斜侧和中性图 4/4，收件 PNG 字节全部与原图逐一相同。真实原生回包绑定当前对象、几何、姿态与两处探针，每格两点均命中已登记首层皮肤和原生多边形。产品的三角内坐标复核在 8/8 探针处仍返回 `unknown_native_triangle`，没有交付完整几何诊断。启动首次 App 预飞用了不匹配的独占窗口配置，尚未启动 Blender 便拒绝，随后在新预飞目录修复。 [真实 App 正负原件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/preflight/ordinary_003/SUMMARY.json) · [首次工程失败](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/preflight/ordinary_001/s02/RESULT.json)

四格模型在同一原线程自选补证工具。双回合驱动遗漏了正式第二回合的执行身份绑定，旧读权限中继因而以 `r1_unbound_execution` 先后拒绝 4、5、4、3 次场景请求。十六次均没有转发给生产插件。首个真实试取斜侧及现场点的调用直接撞到该拒绝。没有重投或重开模型格。原位尝试接入同一只读计数器没有恢复任何正式业务，空回收记录也已保留。前三格终答明确降级结论，带光照变化一格随后试图访问未获准的资源枚举，控制器终止该回合。三份续答均为缺补证时的文字，第四格无续答。第二轮图与几何实际入模 **0/4**，模型在补充证据下的诊断准确性未测。 [原始拒绝和结束状态](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/formal/compare_001) · [真实入模审计](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/private_score/ACTUAL_VISION_AUDIT_001.json)

独立评分随后用四个新后台 Blender 只读进程对首问六个框中心逐项复量。原生图绑定、第一层射线和三角重心独立核实，六个中心均先击中主体 `Material 01`。风持两点分别落在原生三角 1418 和 38952。前者一侧斜视改打到距原点约 19.98 mm 的表面；后者和 Face 三态的另四处在两侧斜视均可对回原多边形。六点的三角几何法线和插值着色法线相差约 0.55°–5.76°。实测附近深度向量和法线不直接证明需要改变形状；原参照足以证明两个 Face 健康场景的这些提名没有对应健康网格损伤。评分复量及其证据图片没有进入任何模型会话。[独立复量](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/private_score/native_nominations_001/INDEX.json)

## 时间和费用

| 格 | 零模型普通 App 完整槽 | 首问见最终文字 | 复核见最终文字或中止 | 正式槽完成回收 |
| --- | ---: | ---: | ---: | ---: |
| 风持原脸 | 12.482 秒 | 13.965 秒 | 77.145 秒 | 105.880 秒 |
| Face 损伤 | 6.149 秒 | 10.932 秒 | 84.782 秒 | 106.126 秒 |
| Face 健康 | 13.001 秒 | 12.115 秒 | 80.199 秒 | 99.276 秒 |
| Face 单换光 | 7.773 秒 | 12.262 秒 | 53.723 秒，中止 | 72.373 秒 |

每列从相应请求或槽启动计。四份正式首问实际输入 32,984 token，缓存 19,584，输出 1,037；整个四会话截至最后实际用量更新合计输入 391,138，缓存 346,496，输出 6,322（推理输出 2,633）。以 App 实际线程累计用量差额计，同线程补证失败产生的重复上下文保留。订阅真实金额不可见。四个正式 Blender 及 App 退出状态均为 0，所有进程和私有端口回收，写入、试笔、保存和模型重投均为零。

**决定。** 这组单张正脸能提示局部可复看的外观纹理，无法可靠返回应修的眼下三维范围。当前不能推荐据首答自动打开编辑；观察服务的普通收图证据与第二问真实入模断点分别保留。作用域和修复验证由本轮另一路做工程结论。

普通读取受测产品提交 `b17e11460575e596faec3fc0a2103582b6512e99`。复核依次用 `prepare_vision066.py`、`skin_mask_vision066.py`、`run_vision066.py preflight`、`freeze_vision066.py` 和一次性正式运行。原目录的独占声明阻止重投。`audit_vision066.py` 和 `native_nominations_vision066.py` 可在不调用模型时重算。[产品原件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/candidate_001/PRODUCT.json) · [本批普通调用签封](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/FORMAL_CLAIM.json)
