# M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031

本批实现按明确约定看完末笔再留，以及在一个可编辑 Blender 文件中开关末笔。合同在 `f5c53f179338a82c06c13604a47dd6e144ec53aa:docs/M6_PLUGIN_REFINE_LAST_STROKE_REVIEW_031_TASK.md`。普通对照为 030 产品 `784c5022045c01bf8bf8f71232b2505a5c08c992`，实际终验产品为 `b9b20406c77efedb226f24203eb4eded9ad67f54`，源摘要 `c52ac1b08a930af022495cf160313a247cf2babafe28e3a5da248221ee27d9fd`。本批全部操作在隔离副本。正式 006、M4、风持和用户源件保持。新增按量 API、训练、部署、远端推送均为零。

## 保存前真正交付哪些图

预览仍是 030 的同一笔，同一场景、相机、原生面、大小和颜色。Face 所需普通图为两种局部加整脸，共六张。雷彻的普通斜侧登记处只有 1.86 像素，另需一对 72 毫米的原生光学近景。插件在这两例明确授权的周边流程中独立核对当前稿、已选中档、会话、外观以及成功写出并刷新的实图回包。

普通直接保存即使已通过几何核查，图仍缺时也只给精确的取图请求并回答尚未保存。Face 尚无图时只需一次完整图请求。雷彻已有普通图时只需取近景，完整全脸无需重取。失败或拿上一稿图的尝试不会改变待取图。图片到齐也没有自动写，下一次明确选择才保存。真正外部改动后的提交和撤回后复用旧稿均被拒绝，普通旧提拉仍可通过原路径单键保存。

初版 Face 已通过三态，雷彻在另存阶段被外部改动保护拒绝，原件保留。正式投题前将同步另存置于既有自有改动检查范围内，恢复之后仍比对完整实时网格、键、资源、帧和外观。在简化回调检查中，保存自身的依赖图事件获准，实际外改依然拒绝。另一项边界修正保证编码器回退的报错不计为图片交付。真实 stdio 的正常写出记一次，关闭管道、编码回退和发布期超时均计零。最终源在相同两个开发输入上重新走普通入口。

## 另存文件的三个状态

在 Blender 选中网格对象，打开物体数据属性里的「形态键」。默认 `Human Eye · Local Lift` 和 `Human Eye · Last Stroke` 均为 1。将 **Last Stroke** 调到 **0** 即回到上一份已选中档，调回 **1** 即回到本次补后稿；两个键同时调到 0 会回到完全未修源。末笔相对中档键，保存中没有再次求解。写件返回两个层名和状态。写件完成后，工作会话中的原稿形态、键表和资源仍与选择前相同。

产品验证器在独立 Blender 进程读到了三态并恢复补后状态。额外独立重开核对了 Face 29,299、雷彻 25,768 个顶点的全部原生坐标、拓扑及矩阵。对保存件的每一端用相同原生机位重渲并另做图像比较。下睑和对侧保护、先前笔触和原过渡边均由三态原生坐标保持，030 的几何判定适用。Face 14 个新增达标点、雷彻 1 个，原中档中心分别仍凹 1.761 和 0.576 毫米。Face 的 111 个剩余超差点分为原笔触 91 个、固定过渡边 20 个；雷彻剩余 3 个均在原笔触。这里验证的是三个指定权重端点，滑杆中间状态没有另作物理验收。选稿还要由用户判断外观。

## 工程全程与往返

| 墙钟或已发字节 | Face | 雷彻 |
| --- | ---: | ---: |
| 普通格完整运行 | 28.253 秒 | 35.612 秒 |
| 实际缺图提交往返 | 0.216 秒 · 1,121 B | 0.214 秒 · 1,120 B |
| 普通完整图往返 | 3.890 秒 · 6,002,884 B | 4.619 秒 · 13,318,226 B |
| 光学近景往返 | 原斜侧已满足取样 | 6.846 秒 · 6,535,836 B |
| 重读同一批所需图 | 0.558 秒 · 零新渲染 | 0.598 秒 · 零新渲染 |
| 实际选择保存往返 | 1.121 秒 · 故意丢回应 | 1.174 秒 |
| 两层制作、三态和恢复子段 | 0.842 秒 | 0.861 秒 |
| 产品冷独立核验往返 | 1.830 秒 | 1.843 秒 |

Face 在新 stdio 客户端用同一个选择身份恢复已存回执，耗时 0.064 秒，文件内容、文件时间、目录中的文件数量以及 PNG 均保持。换图、回撤、合格普通单键保存及回收的原件已分别封存。各子段包含在完整窗口内，不重复计费。两件尺寸与相同机位比较按原 PNG 核对，无缩放替换。

附加独立三态与重渲分别耗时 12.225 秒和 14.572 秒。Face 六张、雷彻八张重开 PNG 与当时产品实际发出的原图逐字节一致。斜侧和光学近景的真实登记点移动 3.097、2.798 像素。两个场景核到的外部文件引用清单为空，已核对本例内的资源指纹和着色；其他带链接资源和复杂键关系的场景未计入。

实际 App 资格共两次。第一轮两例的待图保存都正确返回尚未写盘，随后读原操作身份收到预期的 `saved:false` 与 `isError:true`，旧预飞调度将这个合法负回执当成后续流程错误，因而停在取图前。修正资格脚本的精确负例计数后，第二轮以同一产品各完成 7/8 个业务调用。Face 实收 6 张、雷彻 8 张，同时核验图片与工程同稿原图逐字节一致。两例随后实际撤回、几何回到中档，零已存文件，零模型投递。

原 030 的实际横穿和接触未知拒绝保留在冻结输入索引中。031 的两个最终摘要采样均以原独立算法判定的同一已选稿作为修前起点。

## 可直接打开的工程件

| 角色 | 三态可编辑工程件 | 同机位原图 |
| --- | --- | --- |
| Face | [Blender 文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/face/delivery/lift-regional-face-positive-031.blend) | [斜侧上一稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/face/COMPLETE/target_angle_before.png) · [斜侧补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/face/COMPLETE/target_angle_preview.png) · [全脸上一稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/face/COMPLETE/portrait_before.png) · [全脸补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/face/COMPLETE/portrait_preview.png) |
| 雷彻 | [Blender 文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/richie/delivery/lift-regional-richie-positive-031.blend) | [近景上一稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/richie/CLOSEUP/closeup_before.png) · [近景补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/richie/CLOSEUP/closeup_preview.png) · [全脸上一稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/richie/COMPLETE/portrait_before.png) · [全脸补后](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/engineering/candidate_002/richie/COMPLETE/portrait_preview.png) |

工程总账绑定真实工具回包、落盘核验、分段和冻结来源。已封存每一次实际进程、原生图像和输入。 [工程总账](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/ENGINEERING_RESULT.json) · [Face 三态和原图复验](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/scoring/face_final_views/RESULT.json) · [雷彻三态和原图复验](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/scoring/richie_final_views/RESULT.json) · [App 资格原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/runtime/app_qualification_002/RESULT.json)

## 正式模型判断与费用

Sol medium 实际投 2 次，每例一次。两位模型都在收到规定的同一稿原图后判断，均说明局部差异不足以可靠判断外观收益，并实测撤回到原中档，两个自然槽均没有另存。回合结束后的实际原生状态与开场中档完全相同。工程另存件 2/2 可切换，正式看图后作出有据决定 2/2，正式保存分母为 0。工程文件与图可供用户自行放大比较，模型的审美结果按原样保留。

| 从实际发题开始 | Face | 雷彻 |
| --- | ---: | ---: |
| 首次成功周边量测 | 22.638 秒 | 22.629 秒 |
| 规定照片齐全到达模型 | 50.508 秒 | 77.928 秒 |
| 客户端开始撤回请求 | 84.794 秒 | 113.612 秒 |
| 撤回返回，原中档精确恢复 | 85.147 秒 | 113.931 秒 |
| 终答 | 102.015 秒 | 140.656 秒 |
| 包含准备和关闭的完整槽 | 118.419 秒 | 160.632 秒 |
| 业务调用，参数错误 | 7，1 | 9，1 |
| 业务等待区间并集 | 10.781 秒 | 18.751 秒 |
| 模型实际输入 PNG 字节 | 4,579,163 | 15,136,899 |
| 输入 token，已缓存 | 217,172，174,976 | 264,892，168,960 |
| 输出 token | 2,203 | 2,814 |

Face 终答明确说了末笔仅动眼周 14 点、最大 0.483 毫米，中心相对参照仍差 1.761 毫米。雷彻说清眼下外侧向面颊过渡的一点移动 0.829 毫米、中心仍差 0.576 毫米，也明确区分了近景采样位移与肉眼能否看出造型改善。两格均将 `measurement_detail` 误附在第一次周边量测，第二次按原参数成功。复算确认实际到达模型的 14 张规定原图与对应工程件的冷重渲逐字节相同。两个模型都撤回，所以模型是否能对其**已保存**文件准确解释双键开关未测。现有订阅只返回用量，实际无金额记录。正式批次总时长 279.866 秒。 [Face 模型终答](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/runtime/formal_001/face/turn_1/FINAL.txt) · [雷彻模型终答](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/runtime/formal_001/richie/turn_1/FINAL.txt) · [模型原始收发与分段用量](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/MODEL_RESULT.json) · [撤回与实收图复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031/scoring/model_reopened_views_002/MODEL_READBACK.json)
