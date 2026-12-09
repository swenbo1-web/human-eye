# 095 · 雷彻袖片与裸臂的离散姿态接触

批次 `M6-PLUGIN-POSED-GARMENT-CONTACT-095`。原实施树从 `d0530fb903e36b5568096699a075e54d1be17d54` 接续，普通 A 固定 `5b425faa44f5cfffc8be9c81f475afe3c5b49cdd`。观察对象由制作归档的顶点对应复认到当前面序，共 696 张左袖面和 1,456 张裸臂面。两组不共享顶点。衣物厚度、实体穿入深度和修形量在此来源上都没有定义。本轮只核已登记部位、实际姿态和真实表面关系。[冻结任务](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_POSED_GARMENT_CONTACT_095_TASK.md) · [真实输入、相机和原图](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/release_001/PUBLIC.json)

## 原版与独立真值

原普通入口在真实受控文件的 49.5 帧能定位全部 696 张袖面，随后把它们拿去对同一个完整对象量测，实际返回 `surface_geometry_work_limit`。普通对象对入口切换到指定两物后，两个选择都解析为 `SKM_Richie.001`，因同一对象拒绝。现有观察可携带原始局部范围，缺口是同一原生对象内两组不同面及序列的接触见证。[普通 A 的真实 49.5 帧回执](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/a_001/midpose/A_POSE_04_LOCAL.json) · [同一原生对象的成对拒绝](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/a_001/midpose/A_POSE_04_PAIR.json)

两路普通 A 完整执行同一七姿范围。原动作总窗 105.683 秒，人为控制 104.416 秒。每路 7/7 都能定位袖面，实体对同对象均拒绝，没有可比较的最近面证据。另做一次真实 49.5 帧普通局部图片，返回 512×512 原图、422 张可见袖面及 274 张未看见的袖面，完整窗口 20.289 秒，已恢复原生状态。局部图能定位，不能替代袖面与裸臂的相交核对。[普通 A 的实际局部图与回执](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/a_visual_001/midpose/A_CURRENT_SOURCE_REGION_PICTURES.json)

独立 Blender 重新打开原动作与受控副本，实际求值共同冻结的 1、25、49、49.5、50、75、101 帧。原动作七次均无横穿。49、49.5、50 帧最近间隙独立计算为 4.843533、4.755113、4.684024 毫米，七次最近间隙范围约 2.505 到 5.695 毫米。受控副本仅在 49.5 帧有 7 对严格横穿，此前后采样与原动作一致。独立物理近接和相切样本在同单位下有精确正间隙和零距离。它们是工程保护对照。首次添加的窄前景实际落在原身体遮挡之后，保留失败；第二份独立前景文件的正面射线先中真实前景，实际接触对仍与原受控副本一致。[独立原生几何](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/oracle_001/ORACLE.json) · [新前景的真实首层](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/foreground_002/private/SCORE.json)

## 候选的普通只读入口

调用方提供时间范围，插件从信任配置内选实际评估点，不接受调用方提供接触面号或答案。每次求值后先核袖片及裸臂归档身份和原生网格，精确整数包围盒排除不可能相交或进入 1 毫米近接区的组合。采用现有精确三角相交和三角最近点算子。横穿要有两面内部及跨平面边的证据，边界接触和共面重合各自报告。每份见证带当前原生三角、所属多边形、顶点、世界坐标、面内重心及保留的精确坐标。返回的是每个独立姿态的事实，时间采样之间始终标为未观测。

用同一私有 Blender 评估冻结姿态，实际前台原来所在帧在只读查询后恢复并核对。相机原图由独立原生捕获校验，普通回包按全姿态指纹读取；第一层射线只说明相机先看见哪个对象或面，横穿结论来自网格几何。透过衣物看不到裸臂时，同一姿态的相关截图只用于定位。

## 生产全矩阵

| 输入 | 已完整核对的姿态 | 横穿、相切和间隙结论 | 全窗 |
| --- | ---: | --- | ---: |
| 原动作 | 7/7 | 0 横穿、0 边界接触，每个样本均可排除 1 毫米内的接触或近接；最近距离的独立复算另记 | [7.513 秒](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/original/RESULT.json) |
| 人为过程阳性 | 7/7 | 49 与 50 帧均 >1 毫米；49.5 帧 7 对横穿，其余样本无横穿 | [10.116 秒](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/midpose/RESULT.json) |
| 真实第一层前景 | 3/3 | 49.5 帧仍 7 对横穿，正面 7 个几何见证都在外来前景之后 | [5.398 秒](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/foreground/RESULT.json) |
| 独立相切控制 | 3/3 | 每帧 1 个边界点接触，零距离，0 横穿 | [3.810 秒](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/touch/RESULT.json) |
| 独立正间隙控制 | 3/3 | 每帧 0.244140625 毫米，0 横穿、0 相切 | [4.036 秒](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/gap/RESULT.json) |

独立冷开核了全部 23 个姿态、7 对阳性及 7 对同源加遮挡几何，双方原生三角与世界坐标、重心和跨面符号一致。以 49.5 帧为例，袖片三角 33195 与裸臂三角 13323 的交线见证约在世界坐标 (1.471627, 0.057446, 1.276053) 米。袖面对应边两端相对裸臂面处在 −2.154 和 +8.617 毫米两侧；它们是两端见证，开放布面的实体深度仍未知。短范围 3 次各核算 1,013,376 个表面对，严格包围盒排除后的精算数分别为 81、96、84。[短范围普通实际线包](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/midpose/ACTUAL_SHORT_POSE_CONTACT.json) · [独立重算人与布的面证据](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/INDEPENDENT_B_midpose.json) · [前景独立核对](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/INDEPENDENT_B_foreground.json)

同一令牌重取找回六张 1024×1024 图，真实帧／半帧、原相机和文件摘要保持。另做改帧、对象位移、解绑动作、旧令牌和跨会话，均不发旧见证。请求范围 [49.25,50] 实际只覆盖冻结的 49.5、50 两个时刻，49.25 端点单列未查；两采样之间依旧未知。普通查询前后独立回读了原生网格、形态键、骨架、绑定动作、当前帧和源文件。[原图重取](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/midpose/ACTUAL_PHOTO_REOPEN.json) · [未覆盖端点](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/midpose/ACTUAL_UNCOVERED_ENDPOINTS.json) · [换动作后的旧引用拒绝](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_003/midpose/REJECT_OBSERVATION_AFTER_ACTION_CHANGE.json)

主正例普通短序列请求 1.363 秒，重取同稿六图 0.561 秒，七姿完整读 1.696 秒，其中原生 1.618 秒。普通总账 10 个专有槽、53 次实际工具调用（含保留失败）、累计完整窗口 270.450 秒。两臂执行的业务不同，计时只记录各自真实代价。[普通原件、分段与关闭总账](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/ENGINEERING_POSED_CONTACT_095.json)

初次候选的宿主少载入现有距离模块的 `telemetry` 依赖，真实请求未执行。补齐后接触读回先通过，原图重取发现返回令牌前缀与公开解析约束不一致。两处修复及首次失败均保留。完整生产矩阵固定在 `0c59a0c383a80994ba8fbb2b88fd750be810c178`。实际短回包超 33,000 字符，最初的原图链接和未知项出现在约 25,000 字符之后。App 验收候选 `9782fa79d5a3cd7dc0db444c02661bbc0e1d6caa` 把结论、限制、两面编号和原图链接提前，同时保留普通回包里的完整几何。没有调整近接阈值、冻结采样或接触判定。[首个宿主失败](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_001/midpose/ACTUAL_SHORT_POSE_CONTACT.json) · [首次无效原图重取](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/engineering/b_002/midpose/ACTUAL_PHOTO_REOPEN.json)

## 普通 App

首个 App 驱动误在同一目录重复写入证明文件，首次 App 预飞没有场景业务，代价 3.794 秒。第二个 App 的一次真实生产检查已返回完整几何和六张图，图片校验助手因摘要元数据格式不符停止，代价 12.127 秒。驱动修正后，第三个 App 在 8.850 秒完整窗口用两个真实请求完成正例与原图重取，12 个图片块分别匹配同一组六张可打开的原件。恢复原生现场逐项核验通过。实测首包约 35,400 字符，覆盖、未知限制、精简见证与原始图链均于前 4,300 字符出现。独立核对最终 App 的两次实际结果和完整生产矩阵的源几何字段逐项相同。[首个 App 驱动失败](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/app_001/s01/RESULT.json) · [第二个 App 审计失败](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/app_002/s01/RESULT.json) · [通过的普通 App 原件](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/ACTUAL_APP_PREFLIGHT.json) · [独立逐字段验证](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/INDEPENDENT_FINAL_APP.json)

## 自然题

正式人为过程题投递一次。两张未标记的第 49 帧原图在首次场景业务前真实入模。模型自行发出一次普通检查，取得 49、49.5、50 帧的同机位六图、覆盖范围、两源几何见证和未知项。它成功指出 49.5 帧 7 对横穿、两端净距大于 1 毫米，并核对袖片 33198 与裸臂 13323 的世界点及边两端相对面的符号。终答区分了遮挡图像与实际网格交线，也明确两段采样间隔、首次接触时刻、布厚和实体穿入深度均未知。六个终答图链接全部实际打开。真实源、现场姿态、网格、骨架与动作前后精确一致，零 `.blend` 写入。[自然实际收件与答题](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/formal_001/AUDITED.json) · [终答与六张用户原图](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/formal_001/s01/turn_1/FINAL.txt)

首个真实业务 +31.082 秒，服务回包 +32.499 秒，充分依据与六图进入模型 +32.542 秒，终答 +83.483 秒，回合结束 +83.634 秒，完整窗口 94.594 秒。模型总用量 58,585 token，其中输入 56,588（缓存 12,928）、输出 1,997（推理 474）。采用已有订阅，货币计价未在面板可见。[实际时钟与用量](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/formal_001/s01/COSTS.json)

冻结的正常近接题未投。原动作短范围的独立最小值约 4.684 毫米，落在本轮固定的 1 毫米近接门外。独立的 0.244140625 毫米工程控制仍保留，没有拿它替换真实雷彻自然题。自然结果分母为过程阳性 1/1 实投通过，原正常近接 0/1 实投。[近接格未运行原件](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/consumer/S02_NOT_RUN.json)

## 收尾

本批只清理范围内可用 Git 重建的产品展开件／归档、有字节相同保留原件的私有输入副本、已结束的私有 Blender 自动存档。移除 1,208 文件，释放 451,425,738 字节。原件目录从 2,378 件、824,479,405 字节降至 1,170 件、373,053,667 字节，清理收据另计。六份保留 `.blend` 实际冷开，141 张保留 PNG 逐张解码，摘要保持。14 个私有 GUI／端口、39 个已登记进程代次复核关闭，最后现场普查无专有进程和监听。[清理与实际复开收据](/D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/cleanup_095_receipts/CLEANUP_RESULT.json)
