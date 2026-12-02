# M6-PLUGIN-REFINE-KEEP-CENTER-030

本批在隔离的普通 Blender 与 Human Eye 插件入口实现了保留当前中档稿的周边补笔。合同固定在 `237c1b61b75e7da4ab0b583c4217c520a868a669:docs/M6_PLUGIN_REFINE_KEEP_CENTER_030_TASK.md`。原插件为 `df9d757a2921e96e16d71efd45ce5bfb639f4435`，唯一工程候选为 `784c50220`。候选通过实际插件目录发布现有 `human_eye_local_refine` 下的周边量测、显式试笔和原看稿、核验、撤回、保存流程。角色与回执留本机。正式 006、M4、风持盲稿、训练、按量 API、正式部署和远端推送均未参与。

## 原生成品和独立读回

两份普通中档先保存并各自重开。Face 的几何、具名形态键及置零后的源状态与 025 的实际模型选稿逐位相同。雷彻是本批用原插件重做的工程中档。

| 从已选中档到周边稿 | Face | 雷彻 |
| --- | ---: | ---: |
| 仍超过 0.105 毫米的点 | 125 → 111 / 210 | 4 → 3 / 4 |
| 穿过两端 0.003 毫米余量的新增达标点 | 14 | 1 |
| 这些点的参考分摊面积 | 13.114 平方毫米 | 45.557 平方毫米 |
| 全区三维误差 RMS | 0.71602 → 0.71240 毫米 | 0.69608 → 0.55730 毫米 |
| 中心剩余凹陷，修改前后相同 | 1.76110 毫米 | 0.57618 毫米 |
| 最深剩余凹陷 | 1.77642 → 1.77642 毫米 | 0.83413 → 0.78002 毫米 |
| 原笔触和另许周边总位移 | 111.03439 + 3.51174 毫米 | 3.05400 + 0.82913 毫米 |
| 累计最高单点位移 / 最大边斜率 | 1.017999 毫米 / 0.54456 | 1.018000 毫米 / 0.20666 |
| 保持的完整原笔触 / 硬保护点数 | 147 / 1,226 | 3 / 772 |

总位移是逐顶点距离之和。两例原笔触、硬保护、原过渡边及授权以外的原生坐标逐位保持，未新增过冲、正常区超差误移、翻面或查得的新接触。两种安全检查分别从实际选中档和原始几何检验 60/368 个 Face 变动三角及 6/16 个雷彻变动三角。相对中档，固定位置上仍有 228/36 个三角角点的派生法线发生变化，最大角度 21.93°/4.90°。原生 authored 法线保持。雷彻的粗网格结果只支持一个新增达标点，参考分摊面积不能当作画面改善面积。

把总位移限制在中档实际用量并均匀缩放宽笔的**离线**对照，Face、雷彻的全区 RMS 分别为 0.73141、0.73580 毫米。Face 对照还有 108 点超差，全区 RMS 较已选中档升高。实际稿收益有单独追加许可，当前无同剂量质量优势结论。两份已有参照且许可域独立登记的开发用例没有检验跨资产泛化。没有整面参照、无新增额度、要求完整到位、许可冲突、外部改动和旧核验均未得到有效写入。一次实际撤回逐位回到中档。普通读回在 Face 下睑采到 56 个已知点，其中 24 个仍欠修，最深 0.812 毫米。另 10 个下睑点的对应未知。雷彻硬保护坐标逐点核对，无硬保护点落在该量测半径内。旧的正常、过冲、穿插和接触未知对照按源单列。修正后的控制索引将真正的过冲对照指向雷彻 s37。

- Face 工程稿 [可编辑 .blend](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/delivery/lift-regional-c799b764d61f6e948c34026f42f84ba7.blend) · [原尺寸局部前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/target_angle_before.png) · [原尺寸局部后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/target_angle_preview.png) · [全脸前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/portrait_before.png) · [全脸后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/face/COMPLETE/portrait_preview.png)
- 雷彻工程稿 [可编辑 .blend](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/delivery/lift-regional-a52dd2b7de1360d7678f6f48b25a0226.blend) · [原尺寸近景前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/CLOSEUP/closeup_before.png) · [原尺寸近景后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/CLOSEUP/closeup_preview.png) · [全脸前](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/COMPLETE/portrait_before.png) · [全脸后](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/richie/COMPLETE/portrait_preview.png)

Face 的同源斜侧标记移动 3.097 像素。雷彻相同角度移动 1.861 像素，保持原方向的独立光学近景实际移动 2.798 像素。两个状态的射线均打到同一原生三角，候选的标记从另一个 Blender 进程重开的数组复算。画面中变化较淡，尤其是 Face 的局部。测得的标记位移不能代替用户对自然度的判断。真实 App 预飞 Face 4、雷彻 5 次业务调用，收到 6/8 张 PNG，逐张匹配同稿工程原图。预飞撤回后两例都恢复中档，未保存成品，模型回合为零。

## 计时与保留的失败

| 墙钟实测，秒 | Face | 雷彻 |
| --- | ---: | ---: |
| 建中档、保存及独立验证 | 21.992 | 25.164 |
| 工程正例完整运行窗口 | 43.646 | 53.502 |
| 周边量测 | 0.307 | 0.502 |
| 周边预览，包含当前中档取景和两次接触核验 | 5.403 | 9.386 |
| 第一份完整图经普通客户端 | 5.165 | 6.976 |
| 光学近景经普通客户端 | 未运行，原斜侧合格 | 9.300 |
| 同稿复用，实际无新渲染 | 0.607 | 0.664 |
| 已写盘成品的冷独立核验 | 2.025 | 1.979 |

分段包含原生渲染和生产连接传输，细项有嵌套，不能直接相加。两例原实验驱动把按钮提示也拿去比较持久化保存回执，错误地标为核验失败。原冷回执实际均已通过。补充核对只移除显示层附加的 `next_actions`，逐字段重算原冷证据、文件字节和进程身份，没有重跑成品、核验请求或替换原结果。Face 同一保存操作模拟回执丢失之后只有一份文件。同一组 100 项回归里，A/B 均为 99 项通过，唯一共同失败沿用旧测试期望的五工具清单，而两侧普通产品均已公开第六项。

## 两个正式模型回合

固定现有 Pro 的 Sol medium，两例各投一次，合计 2/2。开场真实普通插件重建并核对同一已选中档。两个模型各主动试一笔、取图、选择另存并调用独立重开。独立评分再开两份正式成品，其原生坐标、矩阵、拓扑和具名键摘要均逐位等同上表的工程稿。两次预飞通过后固定正式题面和发布名单。本轮没有为失败增加模型格，也没有同条件模型耗时对照。

| 实际模型行为 | Face | 雷彻 |
| --- | ---: | ---: |
| 首次成功周边量测，发题后 | 29.009 秒 | 24.796 秒 |
| 本笔的实际斜侧和全脸图到达模型 | 92.805 秒 | 67.649 秒 |
| 取舍时所需图片到齐 | 6/6，是 | 6/8，缺光学近景 |
| 模型明确发送保留 | 140.869 秒 | 108.587 秒 |
| 模型收到独立重开成功 | 155.401 秒 | 128.380 秒 |
| 完整终答显示 | 183.914 秒 | 147.422 秒 |
| 拥有宿主的实际完整窗口 | 202.896 秒 | 171.124 秒 |
| 业务调用，参数错误 | 11，2 | 10，2 |
| 输入 token，其中缓存 | 349,058，其中 287,360 | 297,129，其中 247,552 |
| 输出 token | 3,929 | 2,738 |

Face 能说明局部变顺、中心仍凹 1.761 毫米，以及灰模对比低。它写到支撑区外均未改，与实际新增 14 个许可点矛盾。其终答提到把键权重归零以恢复原稿，实际归零回到**未修源**，此轮已选中档有单独保存件。雷彻说明眼下外侧到面颊过渡仅有细微变化，量测仍有 3 点超差。它没报出 0.576 毫米的中心残差，也没取应看的 72 毫米真实近景。两张正常角度斜侧图确已到达雷彻回合，模型用的是约 1.86 像素的普通斜侧见证，现有结果只能支持它获得了基本前后对照。

此次发现一个可复查的入口缺口。提交建议会等所需图像齐全，实际保存接口接受直接发送的合法 review 和 commit。雷彻用自行构造的请求完成保存。两份**几何成品**通过，**完整看稿后再选**只有 1/2。本轮候选与失败原件一同保留。两格第一次只读尝试都把 `scope_ref` 多带给看稿，或把 `measurement_detail` 多带给周边量测，各回了两次参数错误，无写入。模型使用的已有订阅未提供货币计费记录，新增按量 API 调用为零。

- Face 模型成品 [可编辑 .blend](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/face/delivery/lift-regional-d5d503b9484389791d0663b4b8e826c5.blend) · [实际模型终答](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/face/turn_1/FINAL.txt)
- 雷彻模型成品 [可编辑 .blend](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/richie/delivery/lift-local-refine-030-richie-periphery-keep-001.blend) · [实际模型终答](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_001/richie/turn_1/FINAL.txt)

## 原件

- [工程总账及分段成本](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/ENGINEERING_RESULT_002.json) · [工程冻结卷](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/engineering/candidate_001/RESULT.json)
- [Face 独立评分](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/scoring/face_candidate/QUALITY.json) · [雷彻独立评分](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/scoring/richie_candidate/QUALITY.json)
- [Face 真实图片与重开原生面](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/scoring/face_candidate/ACTUAL_VISUAL_AUDIT.json) · [雷彻真实图片与重开原生面](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/scoring/richie_candidate/ACTUAL_VISUAL_AUDIT.json)
- [实际 App 零模型预飞](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/app_qualification_001/RESULT.json)
- [两次正式模型调用、图像和计时](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/MODEL_RESULT.json) · [协议审计](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/runtime/formal_audit_001/AUDIT.json) · [模型成品再重开](D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030/scoring/model_selected_001/READBACK.json)
