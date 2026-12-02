# 037　没有标准脸时，核对实际局部形状

隔离插件的已有复核工具支持按需读取局部截面。风持的横向轮廓确实改变了。已保存轻微档的中心前移 **0.243 mm**，各稿相对自己两端连线，在 **3.5 mm** 和 **7 mm** 横线上分别变浅 **0.095 mm** 和 **0.202 mm**。两条纵线进入未确认材质，保留未知。旧轻档另列，普通入口实际复现中心前移 0.540 mm、两横线变浅 0.211/0.450 mm。[同尺度剖面图](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/independent_capture_001/LOCAL_PROFILE_COMPARISON.png)

| 真实试稿 | 截面全宽 | 修前中心相对两端凹深 | 试稿中心相对两端凹深 | 变浅量 |
| --- | ---: | ---: | ---: | ---: |
| 风持保存轻微档，横向 | 3.5 mm | 0.426366 mm | 0.331322 mm | 0.095044 mm |
| 风持保存轻微档，横向 | 7 mm | 0.514912 mm | 0.312485 mm | 0.202428 mm |
| 风持保存轻微档，纵向 | 3.5/7 mm | 未知 | 未知 | 未知 |
| Face 已保存试稿，横向 | 4.25 mm | 0.233615 mm | 0.061656 mm | 0.171959 mm |
| Face 已保存试稿，横向 | 8.5 mm | 0.684586 mm | 0.110235 mm | 0.574350 mm |
| Face 已保存试稿，纵向 | 4.25 mm | 0.271216 mm | −0.221935 mm | 0.493151 mm |
| Face 已保存试稿，纵向 | 8.5 mm | 0.642031 mm | −0.716466 mm | 1.358497 mm |

负号表示中心高于该稿自己的端点连线。Face 私有同姿态正常对照在同一纵向也呈现负值，跨线不足以判断解剖上过度修复。对照与产品输入严格分离。新增回包始终保留理想参照深度未知。最低点相对高度、位置偏移和原生三角随每条可测截面给出。[独立截面原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/independent_capture_001/ANALYTIC_SECTIONS.json) · [普通请求判定](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/scoring/FINAL.json)

## 连续性、保护和实际客户端

按各自原登记正视计算横纵两个切向，各取原半径的 1/4、1/2 作为半宽。精确剖分所有原生三角与截线的相交区段，逐段核实最前层、原生共享边和材质，比较同一视线两端的原生材料位置。目标面、硬保护、绝对位置误差及材料横移限制保持原冻结条件。分别计算修前与试稿自己的端点连线。真实独立剖面和产品各点在冻结的 0.005 mm 对照误差内。独立 Blender 用 **318/318** 条公开射线确认来源，最大位置差 **0.000793 mm**。另有 16 个解析对照，覆盖倾斜、刚性同移、自然凹形、只改着色、端点和中心不同移动、边界以及重复层。[解析对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/numeric_product_001/RESULT.json) · [独立 Blender 射线](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/independent_rays_001/RESULT.json)

实际普通 Blender 对照的一片固定前景宽约 **0.040 mm**，位于横向中心外侧约 **0.87 mm**。两端和中心仍能命中登记皮肤，两条横截线的中途先命中前景。完整连续性判断在两个宽度均返回未知。普通客户端复验覆盖风持无前景、风持窄遮挡、风持历史轻微档和独立 Face 历史试稿。过期试稿不能重新取到剖面，归档试稿使用只读保存件身份。现有有可信参照的 Face 普通测量实测仍与 036 逐点一致。两份历史成品保留原网格和形态键，读操作零新写、零新试笔。普通历史调用保持原看稿行为，显式选择截面才触发纯几何复核。[实机窄遮挡](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json) · [可信参照回归](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/ordinary_profile/approved_reference/RESULT.json)

## 成本与失败保留

| 实际普通请求 | 首读 / 重复读 | 新增回包 | 首次截面计算 |
| --- | ---: | ---: | ---: |
| 风持当前轻档 | 0.966 / 0.932 s | 3,575 B | 240.7 ms |
| 风持当前轻档，窄遮挡 | 0.976 / 0.907 s | 3,099 B | 214.1 ms |
| 风持历史轻微档 | 0.744 / 0.719 s | 3,653 B | 235.5 ms |
| Face 历史试稿 | 0.648 / 0.691 s | 4,179 B | 234.0 ms |

同一真实风持轻档，旧的两次普通复核为 0.558/0.561 s，新选项分别增加 0.408/0.371 s。均满足 5120 B、半秒截面计算及真实首读、重读增量门。现有现场复核复用前后接触检查的网格快照，同时再核当前身份。历史稿核对两份独立原生记录与实际打开的当前几何。截面计算使用三角区段检查，新增实际离散 Blender 射线为零。成功的风持两横线每端核了 40 个区段，独立 Face 四条每端为 71。重读复验，无缓存加速主张。

原先的配对基线捕获了完整业务和恢复，核验脚本把已有普通预览生成的图计到后来复核。已用原图片和业务回执的实际时序校正，无需重投基线。首次产品普通 Face 回包增加 5,724 B 超过门，完整保留。一次仅去除冗余展示后用相同四格复验，坐标、值、权限、遮挡结果均相同。模型、训练、额外付费及部署为零。原应用候选继续在隔离环境审阅。[基线恢复依据](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/ordinary_profile/baseline_001/BASELINE_RECOVERY.json) · [首份字节门失败](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/ordinary_profile/WIRE_GATE_001.json)

- [风持已保存轻微稿](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/runtime/primary_002/delivery/lift-r1-keep-001.blend) · [Face 可编辑对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/face_open/delivery/lift-face-open-034.blend)
- 实施起点 eaa71a0bd，旧插件 4b9beb74d，最终受测插件 587f2c8a834b3124ec07922286b167f545c9079c。[原始清单](D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037/RAW_INVENTORY.json)
