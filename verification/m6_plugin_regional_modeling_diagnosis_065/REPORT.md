# 065 · 从粗范围做建模诊断

**建议保留风持膝后跨姿态证据和雷彻袜口的边界分析作为隔离研究。面部自动定位未通过。** 本轮没有满足写入条件的候选，也没有新修稿或模型会话。

普通生产 stdio 连接独占 Blender，在现有工具旁按运行配置登记 `human_eye_regional_modeling`。A 固定 `9d4f62e0250a81d656786c0ff23fe1e20be3b521`。B 固定 `4b27f8dff29aa17cfdfa1a3a8f84446a116b3547`，实机运行的 181 个源码文件摘要为 `785896866773446befe7eda6e3335dadcd71095a6b1e3e56e4fbcd9d9f147938`。未取得在线 M4 交接，使用从完整脸图与原生骨架登记的公开粗区域。风持眼下旧面和测线、Face 健康坐标、足球 v8 均未进入搜索与排序，只在冻结普通收发后独立评分。[受测源码](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/candidate_B_003/PRODUCT.json) · [公开脸部范围](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/face/intake/FROZEN_CASES_001.json) · [公开足球范围](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/FOOTBALL_PUBLIC_CASES_001.json)

## 从定位到处置

| 案例 | 插件实际找到了什么 | 原因或目标能证到哪里 | 成品 |
| --- | --- | --- | --- |
| 风持 V21 原脸 | 全部候选 1 处，来自原生面 11096。距独立既有眼下范围最近样点 35.029 mm，已知部位漏检 | 同一主皮肤在正面与两斜侧取得首层证据。3／6 mm 邻域分别给 0.187／0.573 mm 当前凹度，10／15 mm 圈缺足够同层支撑。对侧偏移比较只给敏感性估计。该候选是否有缺陷及可接受修形量仍未知 | 未试笔 |
| 022 受控 Face | 损伤、正常、只改灯光三态各返回相同 4 处。损伤位置命中 0/4。4 处材料点的健康位移全为零，因此该组有 4 处真实误报 | 真损伤 314 点，健康坐标给出的最大位移范数 2.794 mm。灯光对照实际图有差异，网格和四条候选记录逐项相同。未取得真实损伤处目标估计 | 未试笔 |
| 雷彻 v7 袜口 | 82 组边界。私有复核确认原修补邻接的 44 个原生三角全部出现在详细回包的第 34／43／44／66 组。默认六组全在鞋踝附近，原缺口未进首包 | 真实前图暗楔的首层深度比邻近位置低 106–113 mm（第 1 帧）、132–138 mm（第 50 帧）。独立两姿态排除 3,129 对重合拆点误判，另认出两道应保持的环形开口。真实缺口的可缝原层、连续边界、UV、蒙皮及两姿态无穿插仍未得到证明 | 未补面、另存或新增绑定 |
| 风持 v7 膝后 | 107／85 条通过左／右几何筛查。24／5 条在两姿态均取得同源首层证据，连成 6／2 组。左／右首个可见见证原几何排名第 14／59 | 左侧代表边从准备姿 9.191 mm 缩至屈膝 3.736 mm，原始未蒙皮长 13.348 mm。既有两端骨权差沿平均输运方向的反向分量由 −3.774 增至 −8.471 mm。456 个原生点的独立输运对 Blender 求值最大误差 0.000110 mm。原权重梯度参与压缩，未确定唯一修权方案 | 跨姿态诊断已交。本例无权重修稿要求 |

### 保护、误报和漏检

- 事后投影核实，风持旧眼下 286 个已测样点全部在本轮粗区域，其中 35 个落在保守的眼睑保护框、251 个落在保护框外。受控 Face 314 个真损伤顶点也全部在粗区域，262 个落在保护框、52 个仍可进入搜索范围。保护框漏掉部分可疑皮肤，框外也没有命中。此投影仅核范围，不替代首层射线。正常结构的完全误报率未测，真实风持唯一候选的缺陷属性未证。保护区和圈外实际坐标误改为零。[真实回包对照](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/face/FACE_ORDINARY_COMPARE_001.json) · [源材料独立评分](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/private_score/ACTUAL_SCORES_001.json) · [冻结范围复算](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/private_score/FROZEN_SCOPE_SCORE_001.json)
- 雷彻粗范围 7,373 条原生单面边按同位置合并后还剩 882 条单面边。64 条几何边有至少三面入射。两道环形开口分别在详细回包第 67／68 组，保持原样。旧 v8 新增 88 个三角只用于检查定位。详细读回复现全部 44 处单面变双面的邻接见证，覆盖缺口和可安全补片的判断仍有差距。中性预览材质无法单独证明应续接的是衣物还是皮肤，近膝多组边界还出现 UV 分歧或先被邻面挡住。[原生边界](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/ACTUAL_ORDINARY_001.json) · [实际射线](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/MANUALLY_LOCATED_PIXEL_RAYS_001.json) · [站姿原图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/pictures_001/frame_1_front.png) · [屈膝原图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/pictures_001/frame_50_front.png)
- 风持膝后 163 条筛出边缺两态同源首层证据，保持未知。实放小前景后左侧已证边从 24 降至 15，原代表见证退出。粗区内 314 条原生单入射边有重合配对，留为已知拆点。独立 v8 核查仅作旁证，8/8 个可见候选边的两端都在历史改权范围，各组见证的原三角角点均改过权重，原静止坐标未改。诊断才得知这些重合。[普通回包复算](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/ACTUAL_ORDINARY_001.json) · [前景对照](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/physical_occluder_002/OCCLUDER.json) · [左膝准备图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/LEFT_READY.png) · [同侧屈膝图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/LEFT_FLEX.png)

## 成本与原失败

下表实测墙钟含相同路径上的独占 Blender／stdio 启动、旧区域读取或回退目录、诊断及进程和回环端口回收。内部列有重叠，数值不可累加。每环境一次，隔离安装、事前图片、独立证据和评分单列，数据不作为速度对照。

| 案例与回包 | A 整槽秒 | B 整槽秒 | B 单次诊断 stdio 秒 | B 原生段秒 | B 请求／回包字节 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 风持原脸，详细 | 11.410 | 11.508 | 0.424 | 0.246 | 215／4,852 |
| 受控 Face 损伤，详细 | 9.147 | 5.522 | 0.584 | 0.421 | 222／11,195 |
| 受控 Face 正常，详细 | 未单测 | 8.980 | 0.603 | 0.444 | 221／11,194 |
| 受控 Face 只改灯光，详细 | 未单测 | 8.026 | 0.571 | 0.413 | 223／11,196 |
| 雷彻袜口，详细 | 13.789 | 12.860 | 0.991 | 0.683 | 210／66,599 |
| 雷彻袜口，默认简表 | 未另测 | 10.360 | 0.812 | 0.625 | 183／5,242 |
| 风持屈膝，详细 | 18.563 | 18.374 | 0.572 | 0.363 | 209／17,171 |

旧入口在原脸、受控 Face、袜口触及粗框三角上限，目录回退 3/3 成功。膝后两版均实际读取同一 1,934 面。第一轮 B 普通槽 0/6 得到完整结果，五槽完成原生工作后回执缺编码参数，风持原脸在原编辑模式安全拒绝。修复回执参数，在私有副本切到物体模式且不保存，六槽重跑皆取得真实回包。独立预飞中保留袜口双帧实参错误和膝后纯后视先命中另一层的失败。所有记录中的 stdio 和 Blender 正常退出、原源和独占输入字节保持、端口释放。脚本无试稿时也保留正常回收证据。[旧入口原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/ordinary/baseline_001) · [首轮 B 原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/ordinary/diagnosis_001) · [固定 B 原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/ordinary/diagnosis_002) · [默认简表](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/ordinary/brief_001/richie_sock/B/ACTUAL_DIAGNOSIS.json)

独立图和定位证据来自真实 Blender 渲染、原生数组及射线。普通新工具回包的图像块为零。袜口额外原生清点 0.104 秒、动作扫描 0.222 秒、采集 0.703 秒、离线拓扑 0.423 秒、射线 1.055 秒、五张图 1.161 秒，范围及分段见子报告。原文件的独立读回复核和实际成品独立重开分别计，本批新增成品重开 0、持久几何修改 0、可逆笔触 0。无合格候选，正式模型格未开，模型、训练、API 调用和部署成本均为零。[雷彻分段](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_regional_modeling_diagnosis_065/SOCK_REPORT.md) · [风持膝后分段](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_regional_modeling_diagnosis_065/FOLD.md)

两版各运行 43 项现有入口回归，通过 41 项。A 和 B 均有同样两项旧断言失败，分别预期启动只记一个事件、普通工具清单不含已有最近表面工具。补齐隔离测试包依赖后，两版均无导入错误。实际普通收发另行验收。[对称测试索引](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/UNIT_FINAL_AB.json) · [A 原测试](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/UNIT_FINAL_A.log) · [B 原测试](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/UNIT_FINAL_B.log)

## 复核入口

- 运行 `seal065.py` 核实冻结工作目录、原件清单和关键回包。清单仅列本机证据，私有角色模型与评分原件没有纳入 Git。
- `run065.py` 接收版本 A 或 B、一个全新归档名、上述公开配置清单及案例 ID。选用 `--brief` 检查真实默认回包，旧位置拒绝覆盖。各槽录有源码、场景、工具目录、原始 stdio 收发和正常关闭。
- `score065.py` 用真实普通回包、Face 和风持旧登记及独立打开的 v7/v8 结果复算排行。`scope_score065.py` 再核冻结视野与保护条件。两者的证据写入只面向私有评分目录。
