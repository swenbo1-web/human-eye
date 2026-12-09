# 094 · 皮肤变色分层与局部色图修复

运行批次 `M6-PLUGIN-SKIN-APPEARANCE-LAYER-094`，实施树 `codex/m6-model-selection-001` 从 `9e2616e77` 出发。普通对照固定 `5b425faa44f5cfffc8be9c81f475afe3c5b49cdd`，候选 `ad1e0e6a54daf445b47cab1a63bf747e4e4ca280`。候选变动限定于私有会话启用的现有 `human_eye_local_refine`。素材来自 Lee Perry-Smith / Infinite-Realities，CC BY 3.0，两份原输入的字节保持。公开范围、保护及许可先于候选，评分用的受损纹素清单单独存放。[固定合同](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_SKIN_APPEARANCE_LAYER_094_TASK.md) · [实际八种场景与原图](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/release_004/PUBLIC.json)

## 原版与输入核验

用真实普通 Blender 和生产 stdio 复验了 073 的 Face 法线正例、健康、换光，原功能仍能给合法面角方向的只读建议。随后在 Lee 五种工况实际跑原版，两视光学报文均返回，但都保留成因未决。公开框中心在旧眼部读图范围外，不能用作旧版已实现逐点分层的证据。五格全窗分别 11.414、12.364、11.537、13.612、11.332 秒，按变色、法线、光照、几何、健康排列。原生网格与图像未改。[073 真实再验](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/a_073_001/face/RESULT.json) · [普通 A 变色原件](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/a_lee_002/texture/RESULT.json)

独立 Blender 对八份场景逐一冷开，确认原 UV、两视实际首层、共享表面及贴图源。健康的无损 PNG 对原 JPEG 的解码 RGB 逐字节一致，共比对 3,145,728 个通道值。UV 校准处在原始 8 位文件里的值为 (227,170,163)。规划紧裁记录的 (242,213,209) 属另一数值转换口径，不能用作本轮 PNG 字节真值。夹具首版曾重复施加该转换，无损校验失败并保留；正式图全部重新从同一解码底稿制备。197 个私有变色纹素只涉及 13 张实际面，原生位置、法线、UV 和灯保持。蓝图写入前已独立验证两视能辨出色斑；健康同态重渲逐像素一致。[独立 Blender 冷开](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/cold_004/NATIVE_FIXTURE.json) · [冻结输入独立分层评分](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/cold_004/INDEPENDENT_INPUT_SCORE.json)

## 普通插件的证据与写入范围

调用方给当前照片引用、框和合法参照。插件从当前场景复认两视首中表面，读取活跃 UV、直连 Principled 基础色的 sRGB 纹理输入、原生位置、面角法线和已登记灯光字段。读取颜色只支持可验证的单张静态贴图以及最近采样与 CLIP。它只把同源已确认差异写入独立打包纹理，用可开关的材质副本只分配给具有许可且两视整面经过前层检查的所有者面。其他面、其他原材质和其他对象继续从原纹理采样。图像身份失效、图源／材质不明、遮挡和外改可停笔。所谓层变化是对所选可信参照的观察，皮肤痣或妆容是否应该恢复仍由来源和意图决定。

第一轮 B 在真实普通入口启动时越过既有单模块长度上限，未读取场景。恢复版把分派移到现有宿主，保持原模块字节上限，并按三张已核原 PNG 大小为该专用入口保留有界原图容量。既有颜色判定和分配保持；原失败记录留存。[初次服务启动失败](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_primary_001/texture/RESULT.json)

正式工程正控的框内探针两视复认 5/5。实际发现、确认及恢复均为 197 个纹素，剩余未知为 0。试稿实动 13 张许可内原生面上的色图绑定。真实同稿正面、斜侧和全脸均交修前／修后原图。保留请求在同一普通入口保存并独立重开，原提交同身份再查询返回同一件。几何、原面角法线和 UV 逐值保持。该槽总窗 15.628 秒，量测约 0.406 秒，预览约 3.619 秒，当前六原图回传约 4.338 秒。[生产收发、保存及六原图](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_primary_002/texture/RESULT.json) · [可编辑研究稿](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_primary_002/texture/delivery/lift-colour-0de0e97d01554585bc920219.blend)

独立 Blender 冷开验证，197/197 个修复纹素与健康无损 PNG 精确一致，圈外、正常、原贴图与未改面均零变化。将新材质的 `Human Eye - Local Colour` 节点 `Fac` 从 1 切到 0 再回到 1，关闭时复现修前，启用与重启用时复现健康。两张 1440 原画和两张独立 896 近景逐像素一致。原变色在正脸、斜视各涉及 3,018、3,322 像素，峰值 39、42/255。健康同态重渲的差为零。[独立交付评分与原图](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/delivery_texture_001/INDEPENDENT_DELIVERY_SCORE.json)

## 对照与停笔

| 普通 B 工况 | 实测分层 | 同位置两视探针 | 实际写入与证据 |
| --- | --- | ---: | --- |
| 仅面角法线 | 登记检查的 99 个角内最大差 29.507°，位置和基础色不变 | 5/5 | [零色图写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/normals/RESULT.json) |
| 仅换灯 | 登记灯光有变，基础色、位置与角法线无差 | 5/5 | [零写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/light/RESULT.json) |
| 仅几何凹陷 | 局部最大位移 1.082 毫米，派生转角最高 9.938°，基础色无差 | 5/5 | [零写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/geometry/RESULT.json) |
| 健康 | 量过的层无差 | 5/5 | [零写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/healthy/RESULT.json) |
| 真实前景 | 首层无法复认同一皮肤，保留未知 | 0/5 | [零写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/foreground/RESULT.json) |
| 局部错层 | 中心为未登记材质，保留未知 | 1/5 | [零写入](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_guards_001/wrong_layer/RESULT.json) |

错会话／照片／参照、未选可信旧图、真实架构错配、灯光外改后旧照片，以及审后现场外改都经过实际收发。后两项分别在试笔与保存处拦住，保留当时现场和书面拒绝。另一个私有活稿完成真实预览、看图、审阅及可复算的精确撤回。[缺参照](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_missing_001/texture/RESULT.json) · [错配参照](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_wrong_source_001/texture/RESULT.json) · [照片陈旧](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_stale_001/texture/RESULT.json) · [审后外改](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_external_001/texture/RESULT.json) · [完整逆操作](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/engineering/b_revert_001/texture/RESULT.json)

共享控制的真实外物体同时使用这 197 个原纹素。13 张授权面用了独立副本。冷开后两视的外物体内部像素分别核 26,082、22,379 个，色值全部和修前一致。原材质、图像、UV、坐标与对象变换也保持。保存后的另一个隔离验证副本实际新建了 0.150003 毫米的无关形态键，另存冷开后色图开关两态都能继续使用这个形态键。这一动作只在续编验证副本执行。[共享物原始读回](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/delivery_shared_001/INDEPENDENT_DELIVERY_SCORE.json) · [后续编辑冷开](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/fixture/continuation_cold_001/CONTINUATION.json)

生产 stdio 工程总账含 23 个已完成关停的私有槽、77 次实际工具业务、完整窗口合计 241.751 秒。另有未启动宿主的初始实验助手接线失误。槽级回执区分原版、候选、接线恢复、各阶段及销毁会话。[全部原始收发与计时](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/ENGINEERING_APPEARANCE_094.json)

## 普通 App 与两次自然题

两格零模型 App 预飞均通过，正例实际收到可打开的六张同稿原图，审阅后精确撤回。正例 6 次实际业务、全窗 18.427 秒，法线对照 2 次、7.590 秒。首个正例预飞因旧实验启动器缺少 `reinspection` 参数在业务前中止，另费 4.071 秒，接线修正及原失败均保留。正式两格同题、各发一次，模型自行圈位置并选用已登记参照。两格都各 2 次实际业务，采用已有订阅。[实际 App 预飞](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/ACTUAL_APP_PREFLIGHT.json) · [零业务首个失败](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/app_001/s01/RESULT.json) · [实际模型收件和终答核查](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/formal_001/AUDITED.json)

| 正式题 | 真实入模的判定依据 | 自然动作和实际结果 | 首查／证据入模／终答／总窗 |
| --- | --- | --- | --- |
| 基础色异常 | 模型画出正脸框 `[970,575,1065,640]`，两视探针 5/5。插件确认整图有 197 个差异纹素，能从现有样本归属 161 个，获准提议 0 个 | 答对色图层并停笔，两张当前原图能打开。无试稿、无修改件。 | 34.871／52.530／78.665／87.896 秒 |
| 仅法线异常 | 模型画出 `[880,490,1100,720]`，查到原基础色无差、31 个检查位置位移 0，105 个被检查的面角中最大转角 29.507° | 答对法线层并零写入，两张原图能打开。终答把检查数 105 误当成改动数，保留该错误。 | 28.036／50.657／77.717／84.077 秒 |

独立将正例的 13 张真实纹素所有者面投影回模型自己选的画框，完整落在框内的三角面为 0/13。普通回包守住了实际边界，只返回颜色证据。通用停笔原因没说明缺的是整面范围，模型停在诊断。自然分层 2/2，合格自然修复 0/1，法线对照的停写 1/1，四个用户原图链接全部复开。自然试稿、试稿图片及可编辑交付各为 0，工程件不计入自然结果。[独立画框复算](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/INDEPENDENT_FORMAL_BOX.json) · [变色终答](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/formal_001/s01/turn_1/FINAL.txt) · [法线终答](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/formal_001/s02/turn_1/FINAL.txt)

| 正式题 | 模型输入 token | 其中缓存输入 | 输出 | 其中推理 | 总 token |
| --- | ---: | ---: | ---: | ---: | ---: |
| 变色 | 72,036 | 34,048 | 1,280 | 364 | 73,316 |
| 法线 | 75,146 | 57,472 | 1,403 | 527 | 76,549 |

自然共 149,865 token，含 91,520 缓存输入。应用面板没有货币计价回执，本轮没有开启额外付费接口。工程通过，保留颜色分层与原范围内的可开研究件。自然交付仍停在诊断，单角色、受控材质和贴图采样范围的资格供独立复核。[变色原用量](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/formal_001/s01/COSTS.json) · [法线原用量](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/consumer/formal_001/s02/COSTS.json)

## 清理和封存

只处理本批可从 Git 重建的展开件和归档、有真实保留原件的字节相同副本、独占 Blender 的自动存档及 Python 字节码。清理范围由 2,707 件、1,051,444,949 字节降到 1,871 件、829,452,140 字节，收据另计。实际移除 836 件、释放 221,992,809 字节。清理后解码 130 张 PNG，冷开本批 11 份和共享只读 3 份 Blender，每件的原摘要一致。28 个私有 GUI 与 28 个端口结案，实查无专有活进程与监听。[实际删除、冷开及资源收据](/D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094/cleanup_094_receipts/CLEANUP_RESULT.json)
