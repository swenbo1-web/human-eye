# M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099

普通插件能在选框内按纹素恢复受证的底色，即使相关原生三角面伸出框外。原框恢复 195 个纹素，截断半框恢复 72 个，冻结的新色斑恢复 54 个。对要求原灯光下框外成图逐像素保持的请求，普通试笔实测到光学变化并精确撤回。

## 固定来源与首次结果

- 合同 `c951de6bfa654179502ea9cf1bb721016d5bf51f`，实施起点 `9ab3d88c13eae49a204fc5b680f1df652c7285af`。A 固定实测 `ad1e0e6a54daf445b47cab1a63bf747e4e4ca280`。B 初版 `3c3d307d`，空时间线恢复 `5ab49600`，渲染可见性检查 `ae6631f2`，最终 B `a20664757b2740b70b387228abd7a1b0e401e943`。
- A 普通入口重放真实 094 框，正脸原图字节、参照身份和参数吻合。197 个全图差异、161 个被旧采样脸面覆盖、0 个提议，零写。真实槽 5.491 秒。首次包装导入失败发生在宿主前，保留原件。[A 原请求和读回](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/a_original_002/texture/RESULT.json)
- 独立留验用同一合法来源制备不同非对称色斑，受控变色域不与原 197 个纹素重合。实际另存、冷开与正斜原生源图固定。生产只接正常登记、公开健康参照及权限，没有读取生成或评分记录。[留验输入](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/holdout_001_corrected/PUBLIC.json) · [留验独立双视核对](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/HOLDOUT_VISIBLE_001.json)

## 安全范围与实际恢复

对已改色的像素，以单张 sRGB 底色图的原生最近邻 CLIP 支持为准。枚举该材质在当前物体的每个三角使用，逐一裁切完整 UV 纹素、反投影到实际照片。双视证明完整被编辑的区域没有更前的表面，再调用真实射线复认第一层和纹素身份。未经许可的共享使用、越界、错层、遮挡和数值复认不足保留原色。材质克隆只分配给已确认的面，克隆与原材质、两贴图及开关编码可验证。注册像素、原 UV、几何、法线、已有形态键及其他通道分别比对。[完整范围与窄遮挡源级控制](source_footprint_controls.py)

| 工况 | 全图底色差异 | 可提议并实际恢复 | 仍保留的差异 | 原灯光下正脸框外变化 |
| --- | ---: | ---: | ---: | ---: |
| 094 实际原框 | 197 | 195 | 2，真实内部射线复认不足 | 363 像素，最大 14/255 |
| 右半截断框 | 197 | 72 | 125 | 114 像素，最大 7/255 |
| 独立新色斑 | 54 | 54 | 0 | 265 像素，最大 22/255 |

正、斜四图均使用原生 CYCLES、原棚拍、原相机与 1440×1440 像素。实测同态复量噪声为零。原框独立冷开中，同源健康图的正脸差异由 3,018 像素降至 41。新色斑原光试后图与健康参照一致。原框和最终半框在保持原采样滤镜的零反弹及直接底色诊断中，框外及已核保护皮肤的直接变化均为零。对照中的保护首层仍可受间接照明影响，原灯光下实测变化照实回报。[原框实物冷开与光学分账](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/b_full_verified_001/DELIVERY_NATIVE_099.json) · [最终半框独立实测](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/b_final_half_verified_001/FINAL_HALF_099.json) · [新色斑独立冷开](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/b_hold_verified_001/DELIVERY_NATIVE_099.json)

首次 B 在实际渲染前被空 SequenceEditor 容器卡住，真渲染器、分辨率和原相机本身合格。修复只允许零条目的时间线。加渲染可见性核验时，首版又把明确排除的占位合集算成有效场景，随后按实际图层树跳过。仍然能挡住真实渲染可见而视口不可见的前景。早期按完整物理投影的半框恢复 80 个纹素，在原滤镜下直接底色确实影响框外 1 个像素。实际射线穿过该像素自身未命中任何改色纹素，同场仅切换成诊断 BOX 滤镜时直接框外差异消失。最终从原 Blackman–Harris 实测宽度 1.5 及像素中心至边的 0.5 预留 2 像素，保留实测原灯光。原初版、真实先导漏出和保护恢复分别封存。[早期首次普通停止](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_full_001/texture/PREVIEW.json) · [滤镜与原生射线实证](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/half_filter_001/SAMPLE_FILTER_099.json) · [真实渲染专有前景拒绝](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_render_only_004/foreground/RESULT.json)

明确的框外成图严格检查在实际原灯光渲染发现 363 个框外像素改变，最大 14/255。生产普通入口撤销自己的临时颜色层，原稿精确恢复，没有保留文件或可保存的预览凭据。[严格工程拒绝](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_strict_004/texture/RESULT.json)

## 普通工程与真实 App

- 最终候选实跑正常皮肤、仅光照、仅面角法线、仅几何、前景、错层和缺参照，均未写颜色。实际截图陈旧时拒绝当前帧失配和旧凭据。提交前外部灯光改动实际使旧审核拒绝，插件保留外部改动，随后本笔精确撤回。该对照第一次因 Windows 深路径硬链接失败停在取图，缩短同批目录后一轮完成，首次收发保留。旧整面合法选框成功走原流程。[所有普通回执和成本](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/ORDINARY_099_FINAL.json)
- 共享材质实际另存并独立冷开。同一贴图纹素也落在另一实际物体的 UV 使用域内，另一物体原贴图、原生状态和两视的 26,732／22,983 个内区成图像素保持。最终候选独立留验另存重开的 54 个纹素全数复原，保护范围没有许可外底色写入，禁用／重新启用保持预期原图。普通入口的四图独立解码并逐像素核对。[共享贴图冷开](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/b_final_shared_verified_001/DELIVERY_NATIVE_099.json) · [最终候选留验冷开](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/b_final_holdout_verified_001/DELIVERY_NATIVE_099.json) · [普通原图冷复核](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/fixture/ORDINARY_FINAL_LINKS_COLD.json)

| 生产入口实际工况 | 选框测量 | 试笔 | 同稿原图 | 完整窗口 |
| --- | ---: | ---: | ---: | ---: |
| A 原框回放 | 0.284 s | 未进入 | 未进入 | 5.491 s |
| B 原框、审核、撤回 | 0.956 s | 8.069 s | 11.976 s | 27.591 s |
| B 半框、审核、撤回 | 0.675 s | 8.524 s | 11.102 s | 26.782 s |
| B 独立留验、审核、保存、读回 | 0.548 s | 8.868 s | 11.266 s | 28.064 s |
| B 原灯光严格拒绝 | 0.931 s | 20.143 s，含实拍与撤回 | 无可保留的试稿 | 26.098 s |

真实 App 的两条无推理预检保留产品工具目录与实际场景。正例全流程 33.425 秒，6 次下游业务，四张 1440² 原图到达 App，实际撤回。严格例 30.326 秒，3 次下游业务，原光框外变化写进实际拒绝回包，现场精确恢复。预检为零模型回合。[真实 App 正例原件](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/app004/s01/APP_ZERO_MODEL_ATTESTATION.json) · [真实 App 严格例原件](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/app004/s02/APP_ZERO_MODEL_ATTESTATION.json)

原框普通工程的同稿四张原图共 11,713,400 字节。独立留验的可开关工程文件 4,497,157 字节，四图共 11,713,043 字节。[正面修前](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_full_revert_004/texture/delivery/open_local_refine_colour_images/918a3bd167727dc1f3e9efc1ce94525833432403bdb73a71edee2db2e4dcd170/front-before-de52e388cfbbc7a63791d274.png) · [正面试后](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_full_revert_004/texture/delivery/open_local_refine_colour_images/918a3bd167727dc1f3e9efc1ce94525833432403bdb73a71edee2db2e4dcd170/front-preview-3da3e387a47655a1e73ed594.png) · [斜侧修前](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_full_revert_004/texture/delivery/open_local_refine_colour_images/918a3bd167727dc1f3e9efc1ce94525833432403bdb73a71edee2db2e4dcd170/target-angle-before-ecb49595be1a34175a973c3f.png) · [斜侧试后](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_full_revert_004/texture/delivery/open_local_refine_colour_images/918a3bd167727dc1f3e9efc1ce94525833432403bdb73a71edee2db2e4dcd170/target-angle-preview-7d97c77e41e1e89387e45d75.png) · [独立留验可编辑 Blender 工程件](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/engineering/b_final_saved_holdout_004/holdout/delivery/lift-colour-383390dbf4c423fcc1bff3d7.blend)

## 自然任务

保留原 094 正题 0/1。099 两格各一次，使用既有订阅 Sol/medium，每格原 18 次业务和 480 秒上限。桌面 App 的原始请求由模型发出。图像附件、服务真实收发、驻留状态和用户终答分别核查。

原正题 s01 自选区域为 x965–1065、y575–640，自行启用“框外成图逐像素保持”。插件实测原灯光外溢并回滚。终答准确说明是底色，197 个差异中 195 个在本次可试范围，2 个无法复认，试验使 363 个框外像素变化、最大 14/255，原稿保持。终答能打开两张修前原图。没有合法落地的试稿可供四图复看，也没有模型明示保留或撤回的业务请求和可编辑交件，正题交件 0/1。4 次实际场景业务，从发题到终答 173.452 秒，完整窗口 185.617 秒。148,960 输入 token（118,528 命中缓存）、2,269 输出 token，合计 151,229。[模型逐帧实收与调用](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s01/FORMAL_EVIDENCE.json) · [s01 真终答](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s01/turn_1/FINAL.txt) · [s01 完整成本](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s01/COSTS.json)

严格边界 s02 自选 x960–1065、y565–645，明确传入框外成图要求。试修 195 个纹素，复渲实测框外 362 像素、框内 2,634 像素变化，框外最大 14/255。模型据实际回包准确说清底色层、证据不足 2 个、框外读数和试稿已恢复。几何与初末贴图独立复核一致，正确停手 1/1。终答正面图能打开，斜侧图文件名多写了 `7c`，该链接失败，真实斜侧源图仍可打开。3 次实际场景业务，从发题到终答 131.904 秒，完整窗口 139.077 秒。107,421 输入 token（78,336 命中缓存）、1,730 输出 token，合计 109,151。[模型逐帧实收与调用](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s02/FORMAL_EVIDENCE.json) · [s02 真终答](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s02/turn_1/FINAL.txt) · [s02 完整成本](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s02/COSTS.json)

| 从发题起 | s01 原正题 | s02 严格边界 |
| --- | ---: | ---: |
| 首份底色因果证据进入模型 | 68.932 s | 63.567 s |
| 同选框实际光学拒绝证据进入模型 | 105.293 s | 103.330 s |
| 用户终答计时 | 173.452 s | 131.904 s |
| 业务次数／原上限 | 4/18 | 3/18 |
| 终答修前原图链接能按原址打开 | 2/2 | 1/2 |
| 进模型的同稿前后四图及另存文件 | 0 | 0 |

两格总 260,380 token，256,381 输入（196,864 缓存）、3,999 输出。实际现有订阅未见单独货币价格。两格均完成并保留原件，无追加样本。最初链接清点将扫描到的目标行误计为可开，复开按实际终答地址逐项重算为 3/4。[s01 按字面重算](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s01/NATURAL_099_SCORE_LITERAL_LINKS.json) · [s02 按字面重算](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s02/NATURAL_099_SCORE_LITERAL_LINKS.json)

## 去留

建议保留纹素作用范围与原光学拒绝的工程候选供复核。原自然正题自行采用更严格的像素条件且未交件，保留 0/1。工程做成的独立小色斑仍只覆盖已验证的同源、最近邻 CLIP、双视登记和可隔离的皮肤材质。当前证据支持说明和停手，产品采用交独立复核决定。

原始范围内清理前 3,724 件、1,838,346,038 字节，清理后 2,389 件、1,649,348,573 字节，新增复开日志另计。仅删除可从 Git 重建的展开件、字节相同的工作副本、Python 字节码和自有宿主自动备份，共 1,335 件、188,997,465 字节。保留原始线包、首次失败、自然终答及工程可编辑件。[删除逐项记录](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/cleanup_099_receipts/ACTUAL_DELETIONS.jsonl) · [实际计数](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/cleanup_099_receipts/COUNTS.json)

清理后完成 363 张 PNG 的完整解码和 51 次 Blender 冷开，最后未发现本批遗留宿主或监听端口。实际终答链接仍为 3/4，四份真正的源图都可打开，原失效链接保留。[清理与复开收据](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/cleanup_099_receipts/CLEANUP_RESULT.json) · [s02 实际斜侧原图](/D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099/consumer/formal004/s02/delivery/open_local_refine_colour_images/cc549d107ff63f752afacb9e1f9f5e14752ce35e3cac7940586825c64e409472/oblique-ab3b1d37e24117f97f9d3e7d.png)
