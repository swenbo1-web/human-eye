# 067 双眼近景的真实看图与补证

**四份无标记正脸原图均实际入模。Face 小损伤首答通过冻结定位门。风持近景圈中已证部位，但框内约九成是未标皮肤，未通过定位门。** 四组第二问中，三组在同一个真实工具结果收到两张斜侧、中性原图和可用原生点读数。另一个健康原脸场景取得两张不同的实际 512 像素图，完整补证未到达。

## 输入与执行资格

- 风持取同一 V21 无试稿原形、同姿态和原登记 112 毫米双眼正面。实际进入模型的是 048 原尺寸无标记 PNG，只去过文件备注，未经缩放。其余角度按同一原布光重渲，正面中性对照只置换显示材质，同一相机、灯阵、姿态及几何。脸颊遮挡层可能随材质透明度改变，所见差异仍须结合原生射线。066 原 700 图每毫米 2.50 像素，这次每毫米 12.86 像素。原发丝、下睑、鼻梁和脸颊同时留在画面中，构图与灯光都和 066 有差别。[风持实际首图](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/s01/front.png) · [同光中性材质](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/s01/neutral.png)
- Face 三个条件保持 112 毫米画幅及 1440×1440 原像素，按公开眼部间距与脸颊框登记。损伤取 066 真正做过对照的更小受损原形（`175a43b0…044`），其公开材质和姿态与健康对照相同。第三格与第四格的资产摘要相同，只改实际灯位。066 模型历史损伤格用的是较宽受损的 `a0d2c95d…4c6e`，本轮紧凑损伤和光照布局也有变化，不能把结果当成单纯提高分辨率所得。[全部真实相机与输入差异](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/SUMMARY.json) · [Face 小损伤原图](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/s02/front.png)
- 同一 App 路径零模型预飞四格各通过，真实送达 4/4 双眼原图及 12/12 原尺寸斜侧和中性 PNG。四格各有至少一个可用原生数值点，且与第一张图的真实现状绑定。旧运行中四笔真实 `r1_unbound_execution` 原请求在本机重放保留，实际第二问请求号及真正 App 确认的回合号到齐后，同一输入转为允许。首答前仍拒绝自动业务，不接受错误回合和重复执行。重放未接生产业务或使用模型。正式首格同回合收图和数值门通过后，才启动另外三格。四组均为已有订阅的 `gpt-5.6-sol`／medium，两问始终在该格独立原线程。零重投和模型外指导。[零模型普通客户端](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/preflight/ordinary_001/SUMMARY.json) · [原执行身份重放](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/execution_replay/replay_001/REPLAY.json) · [首格机械放行证据](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/formal/gated_001/s01/GATE_AND_SCORE.json)

## 定位及第二问的实际差异

| 场景 | 首答实际位置 | 图与数字到达后的实际结论 |
| --- | --- | --- |
| 风持 | 画面右眼下及外眼角。框覆盖 2,816／4,092 已证像素，召回 68.82%、框内占比 6.81%，小于冻结的 10% 门。框内另有 38,196 个已见但未标作健康的皮肤像素。066 原框零交叠，最近差约 4 像素，本框最近为 0。 | 三张原图与数值到达。自选右点在真实皮肤上两斜侧同源，周围 2.5 mm 采样深度跨度约 3.285 mm，几何和着色法线相差约 24.19°。中性材质仍见片状轮廓。该探针距旧已证目标最近约 49.34 像素，不能用它代表旧目标深度。模型把左脸条带保留未知，真实一侧斜视改打到约 9.36 mm 外的表面。 |
| Face 小损伤 | 画面右眼下框覆盖 2,593／5,625 已证像素，召回 46.10%、框内占比 99.88%，通过。另一个左鼻框无交叠，最近距离 596.15 像素，圈入 3,168 个已证健康的首层像素。 | 三张原图与数值到达。模型撤回右眼下精修优先级，认为只见连续坡度，不能证明孤立凹坑。它实际自选且双斜视同源的三角 14244 上，该点相对私有健康曲面真位移 0.509499 mm。鼻侧点的真实健康偏差仅约 0.000015 mm，另一斜侧不能确认。该数值真值来自独立评分，未给模型。 |
| Face 健康 | 建议精修左鼻翼外上方颗粒，假阳性一处，框内健康皮肤 4,444 像素。 | 模型走普通通用观察，实收两张 512×512 图，未走登记的原生三角数值和三张原图同回合路径。自述看到局部连续并撤回几何建议，明确实际精量因 `surface_geometry_work_limit` 缺失。分列通用图片证据。 |
| Face 健康只换光 | 未提名几何受损，正确保留。 | 三张原图与数值到达。实际两处鼻翼点双斜视同源，复核为正常鼻部转折，明显最暗孔缘仍未核实。维持不建议修形。 |

完整定位门为 1/2。健康两组首次明确建议精修的假阳性由历史两格三处变为一处，场景布光、构图及模型会话都不同。这不构成单项改动的因果对照。首次接触后的自主补证为 3/4。以已绑定局部能否区分损伤来评，安全地看见同一面仍不足以认出约 0.51 mm 的真实 Face 凹陷。风持没有独立同侧健康参照，局部测到起伏和法线差异也不授权修形。[实际模型输入、点位评分与最终文本](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/private_score/ACTUAL_067.json) · [独立冻结像素规则](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/private_score/freeze_001/SCORING.json)

## 墙钟与订阅用量

| 格 | 零模型 App 全槽 | 首问到终答 | 第二问到原图与数值同到 | 第二问到终答 | 正式全槽回收 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 风持 | 11.350 秒 | 13.503 秒 | 101.453 秒 | 136.207 秒 | 160.701 秒 |
| Face 小损伤 | 8.502 秒 | 12.869 秒 | 39.687 秒 | 66.660 秒 | 85.744 秒 |
| Face 健康 | 11.441 秒 | 11.086 秒 | 未达 | 135.157 秒 | 152.196 秒 |
| Face 健康只换光 | 7.999 秒 | 11.510 秒 | 25.228 秒 | 60.060 秒 | 77.613 秒 |

首问合计输入 40,432 token，缓存输入 13,056，输出 531，推理输出 166。四个正式完整会话合计输入 507,115，缓存输入 401,536，输出 8,658，推理输出 4,203。包含真实重复上下文与模型绕路。实际订阅金额不可见。四格均关闭原 App、独占 Blender 和回环端口，无编辑、保存或再次投问。

本轮模型只读部分支持用 1440 双眼原图提出复看位置，并允许实际补证。自动决定整片曲面何处应改仍未通过。受测产品 `c535434384eeb63517c3edb92f4a82332c725bfb`，包括原生三角修复与有上限的 3,000,000 字节原图通道，实机源码摘要 `4ff9fe8ce892d09945add9eb06abfdd2766fb22da0120a536af494cb4136967b`。复核使用原始 PNG、App 帧、普通生产线包及独立评分。没有正式安装变更。[受测运行源码](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/candidate_001/PRODUCT.json) · [四组正式槽与运行声明](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/formal/gated_001/SUMMARY.json) · [全套真实计量](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/private_score/ACTUAL_067.json)
