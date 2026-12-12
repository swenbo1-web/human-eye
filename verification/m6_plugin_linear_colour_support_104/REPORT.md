# Linear 插值下的局部底色恢复

本地隔离验证 M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104，规划合同 `6feb4025d38e2626a0489b9f5c082f52708981ad`，实施起点 `a102ede02cce5127f4a22b4a7f8f30eaa0442d82`。普通 A 为 `44c9035ea0961526dd1de1f2012d684bcf97afce`。唯一 B 为 `709826eadde712f6d6e927b5d9ac8aee2675c096`。全部原件以 [本轮目录](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104) 为基准，摘要和逐文件索引见 [EVIDENCE.json](EVIDENCE.json)。

## 两份工程交件

两套受控损伤各有 197 个纹素与同源参照不同。固定框下，普通插件均实际恢复 197 个，逐通道未见远离参照或新增偏差。每个工程件均已由另一个 Blender 进程打开，核对可编辑的两条纹理支路、关闭和恢复、原 UV、几何、材质归属与同机位输出。正面框外仍有间接光变化。要求每个框外像素完全不动时，这一笔不能提交。

- Artec 工程件　[正面原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/117e7f8aab0691940053314b4eb912fb9e2096d2c61822564bcbcb7831853e86/front.png) · [斜视原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/117e7f8aab0691940053314b4eb912fb9e2096d2c61822564bcbcb7831853e86/oblique.png) · [正面试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/9e283375eea58dc5ca82dc2d8f6482ec815b86edcfdfb59ead8fc62a1079dbde/front-preview.png) · [斜视试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/9e283375eea58dc5ca82dc2d8f6482ec815b86edcfdfb59ead8fc62a1079dbde/target-angle-preview.png) · [可编辑文件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/lift-colour-864cbd2a773b842c92e44ebf.blend)
- Lee 工程件　[正面原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/da257605552dcfc819f3bccf47bd074a12bf2af4c6b9f22470ee6f3524b4889b/front.png) · [斜视原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/da257605552dcfc819f3bccf47bd074a12bf2af4c6b9f22470ee6f3524b4889b/oblique.png) · [正面试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/48c65798d99228e3e795c795095875a0a366f29dcc745c30a3897cc6e588ee54/front-preview.png) · [斜视试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/48c65798d99228e3e795c795095875a0a366f29dcc745c30a3897cc6e588ee54/target-angle-preview.png) · [可编辑文件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/lift-colour-42138e2d56acf95d54f1685b.blend)

上述文件属于固定框工程验证。自然题交件另列。修前链接指向本轮登记的两个 PNG 原件副本，审核重渲只用于核图。所有公开图与登记源的文件身份分开，旧 103 图没有替代本轮重渲。

## 取样与许可

[输入与实测](source/README.md)列出原作者、许可、差异、相机和重放方法。原作者为 Artec Group inc. 与 Lee Perry-Smith / Infinite-Realities，资产沿用 [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)。在独立副本保留 103 的网格、贴图字节、灯光、姿态、相机、保护和权限。仅改变插值，四个场景均重新登记和出图。两个角色的 A 在首次取图库时均报 `local_refine_colour_sampler_footprint_unverified`，未进入选区或写入。B 允许本次验证的 Blender 5.2 Cycles CPU、单级 Linear、原生 UV、FLAT、CLIP、直接连接的 sRGB 底色路径。保留旧 Closest。未覆盖其他渲染器、其他过滤方式、任意节点树或任意相机。

1. 当前与档案都要给出一致的原生插值登记。缺省旧登记只能用于 Closest。插件把采样身份传给评估、活动稿、保存和重开，复查实际节点。任一登记不符均不写。沿用原审阅及交付流程。
2. 对每个差异纹素从原格四边各扩半格，半宽为 1 纹素。两轴另留原 UV 余量 2⁻²⁰。先向外取界，再以有理数裁每个实际使用三角，含只碰边和许可外的使用处。所有片均须满足两视裁切、朝向和首层遮挡，选区及相机边界保留原 2 像素余量。只触及余量、重合不清或超预算都不能凭此试笔。
3. 在每个确实有贡献的裁片内取一个材料点，从两视实际打回原三角，核重心、世界点、UV 和该纹素的正权重。权重为横纵两个线性因子的乘积，CLIP 外不重归一。射线检查和全裁片的遮挡检查分别执行。错过单个使用处即保留该纹素。原面级概览只作诊断。
4. Blender 两轴正负方向、细宽两档实拍中，完整落入新增半格的 51,675 个取样像素均有差异，完整落在支持界和余量以外的 54,726 个均为零差。跨界或余量内 13,917 个另记。Lee 有越过名义界的微差，保留原余量很重要。面 73246 上 (2300,1392) 权重约 0.212704，Linear 两视实测受影响，Closest 对照两视均不变。分母是受控像素，可多次落在同一个纹素。数值边界、CLIP 角点、未知模式与提前结束等小对照另见 `checks/NUMERICAL.json`。

|固定正面框，右下不含|扫描面|包围盒候选|裁片 / 涉及面|两视射线|正 / 斜精确遮挡对|正 / 斜改善像素|正面框外改变|
|---|---:|---:|---:|---:|---:|---:|---:|
|Artec 4096² [930,500,1080,660)|300000|731|484 / 19|968|1585 / 1514|256 / 275|25|
|Lee 1024² [965,570,1065,645)|17684|805|430 / 13|860|1173 / 1091|3472 / 3829|421|

两图各 1440²。两角色正面框外原光变化均朝参照靠近。关闭反弹和直接底色两种对照的框外变化均为 0。两视整图与独立参照的剩余差异均为 0。斜视只按整图核对。独立回读见 `fixture/E_{save,lee}_001/COLD_CHECK.json`，诊断数据见 `fixture/PRE_001`、`ORDER_001`、`CENTRES_001` 及 `OWNERS_002`。

## 误伤与失效对照

- 只撤掉面 73246 的写许可，实际保存 191 个，6 个跨界纹素保持。左上原点坐标为 (2305,1394)、(2302,1393)、(2303,1393)、(2300,1392)、(2301,1392)、(2299,1391)。
- 只挡新增影响区的 0.006 毫米前景片没有挡住原格中心和扩展三角重心。前景首层与全片裁剪使 (2300,1392) 保持，实存 196 个。另一个物件直接共享全部 197 个使用处时，试稿使用独立可切换材质，原使用者和原贴图保持。以上三件均冷开。
- 现场和参照分别换错插值，分别在图库和评估拒绝。评估后外改拒绝试笔。已建稿外改拒绝提交，复原插值后实际撤回。严格条件写前拒绝，旧票拒绝，未用额度保持。Closest 在两角色重新评估，分别仍提议 194 和 195 个，Lee 实试后精确撤回。
- 14 个工程场景共 71 次业务。原始请求 22,957 B，回复 334,426,646 B。各场墙钟相加 1,237.025 秒，存在重叠。Artec 和 Lee 整个正例分别 148.023 / 68.373 秒，其中评估 58.720 / 34.504 秒，试笔 47.102 / 21.134 秒，四图 6.934 / 1.057 秒，保存 9.698 / 3.109 秒。Windows 每 100 毫秒采样自有 GUI、stdio 与后代的窗口工作集和，峰值各 2,398,617,600 / 1,062,952,960 B，不能视为资源上界。工程五件各 66,317,769 / 14,640,769 B。分段见 `engineering/ORDINARY_104.json` 和 `checks/STAGE_COST.json`。
- 真实客户端零模型预飞两次成功保存，一次严格拒绝。正例各 7 次，Artec 165.732 秒，Lee 81.079 秒。Artec 严格 3 次，85.802 秒。两份正例另有独立冷核。冻结 `consumer/QUALIFICATION.json` 的 SHA-256 为 `6fe19a1a2fd6af1dd933e123f2d9756909dffe20c77bd42805f0ebd53bc64c1a`。

## 自然题与用户交付

同一已冻结的 B 在已有订阅上执行两次独立 Sol / medium 会话。各一问一次，不补投。按 103 原题文件夹 7a724b82、d7238815 原文及顺序，替换为本轮各自的两张 Linear 登记原图。两次均由模型自行选框、中性比较、显式选择保护材质且画面只朝参照改善、试一笔、取同稿四图、审核并保留。Artec 另发一次验证查询，Lee 采用保存回执内的重开核验。没有用工程件代替自然交付。

- [Artec 终答原文](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/turn_1/FINAL.txt)　[正面原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/delivery/open_local_refine_colour_images/2eef21ae3a3906f7b2d71f96830137837510f4f7d51a80aa65333f12f72d5695/front.png) · [斜视原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/delivery/open_local_refine_colour_images/2eef21ae3a3906f7b2d71f96830137837510f4f7d51a80aa65333f12f72d5695/oblique.png) · [正面试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/delivery/open_local_refine_colour_images/04485717d314e4e072804ce3134971b54dfa7f8b38f9eba9bbcc6857425c075a/front-preview.png) · [斜视试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/delivery/open_local_refine_colour_images/04485717d314e4e072804ce3134971b54dfa7f8b38f9eba9bbcc6857425c075a/target-angle-preview.png) · [可编辑文件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5110a957/delivery/lift-colour-f237630ca2b2b0f12efdec34.blend)
- [Lee 终答原文](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/turn_1/FINAL.txt)　[正面原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/delivery/open_local_refine_colour_images/dad22232398d07ed38b5a7364479e8a3340f0cb83f01193d950711dea267b889/front.png) · [斜视原件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/delivery/open_local_refine_colour_images/dad22232398d07ed38b5a7364479e8a3340f0cb83f01193d950711dea267b889/oblique.png) · [正面试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/delivery/open_local_refine_colour_images/6c4f4a82dd99a38d4def2d2e3748244cc8ed114da64fcbdc462acb76b094fa01/front-preview.png) · [斜视试稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/delivery/open_local_refine_colour_images/6c4f4a82dd99a38d4def2d2e3748244cc8ed114da64fcbdc462acb76b094fa01/target-angle-preview.png) · [可编辑文件](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/consumer/m001/5f24c257/delivery/lift-colour-65178a25f3601adee7f50c83.blend)

|独立会话|正面自选框|业务 / 试笔|原光正面框外变化|实改纹素|同稿四图实收|用户五链原件|
|---|---|---:|---:|---:|---:|---:|
|Artec 5110a957|[900,490,1080,670)|7 / 1|23，最大 8/255|197|4/4|5/5|
|Lee 5f24c257|[970,570,1065,640)|6 / 1|421，最大 13/255|197|4/4|5/5|

逐次时间从投题算起，秒。首查为首个实际操作的起点，终答为第一份终答内容。完整时段另含宿主准备和收尾。

|角色|首查|图库|比较|试笔回执|收齐四图|审核回执|保留成功回执|追加验证回执|终答|回合结束|完整时段|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Artec|27.405|30.374|90.181|150.110|166.931|185.529|230.527|245.460|283.961|283.997|304.348|
|Lee|21.604|22.418|79.301|130.475|162.894|184.105|204.444|未另发|243.371|243.436|250.045|

两格初始附件各 2/2 原字节。按真实线程、回合、工具执行号和偏移合并服务应答与入模续帧，均收到 2 张图库、3 张比较图和 4 张审阅图。Artec 比较和试笔分别在 wait 3、4 收齐，直收统计只记作中间记录。Lee 未经 wait。逐次正文均在入模帧找到。终答中的原链由 Markdown 目的地解析，文件存在、SHA、文件身份、审核顺序与本笔一致。两场修前审核重渲与原图的 RGB 相同但 PNG 字节不同，均未拿重渲替代原件。文件能打开不计作用户已经点看。复算见 [实收与文件总表](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/intake/CLIENT_READBACK.json) 和各格 `ACTUAL_INPUT_WITH_WAIT.json`、`USER_FILES.json`、`ORIGINAL_VS_RGB.json`。

[Artec 冷开](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/fixture/M_artec_001/EVIDENCE.json) 与 [Lee 冷开](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/fixture/M_lee_001/EVIDENCE.json) 核到两份成品的原生开关、权限、两视预测、实际试稿与保存件。两角色正斜两视整图改善数分别 256 / 275 和 3,472 / 3,829。每个通道无新增误差，剩余差为零。按自选框重算框外，正面原光变化全向参照靠近，零反弹及直接底色均无变化。框的大小不同解释了 Artec 的 23 和固定框的 25。保留之后整场状态摘要有变，网格的材质索引与材质绑定已经改为可切换试稿。原生点、形态键、原网格与法线未改变。独立冷开及渲染另用 46.544 / 37.117 秒。

|角色|输入 token|其中缓存|输出 token|其中推理|服务收发区间合计秒|线包入 / 出 B|业务 PNG B|用户五件 B|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Artec|484915|419584|2601|330|101.301|7176 / 33962850|25339131|66317722|
|Lee|333111|273280|2125|260|47.948|6350 / 36115653|26962251|14640718|

用量合计 822,752 token。订阅没有返回货币计价，未增加付费接口。两个会话各在 18 次、480 秒和一笔的限额内。独立运行的角色、题面和图片规模有差异，未作速度或泛化结论。

## 复核与适用范围

- 工程脚本及各项收据见 [普通入口](engineering/README.md)、[独立验收](fixture/README.md)。`fixture/CROSS_002.json` 记录 Linear 比 Closest 分别多 151、119 个面与纹素关联。每个视角中，Artec 的 484 个正权重命中有 287 个、Lee 的 430 个有 227 个在用 floor 取整时会指向别格。独立原生射线回放在 `fixture/TRACE_001/COMPARISON.json`。
- 原始失败保留。登记服务短时不可用后已恢复。独立前景首查缺导入路径、冷核早于回执、附加交叉核对导出失败及首次离线普通审计的旧目录限制都只在复核端处理，未改变受测代码或重投任务。见 `fixture/INDEPENDENT_FAILURES.txt` 及普通工程说明。
- 用同一 Python 环境在实施树执行 `python -B verification/m6_plugin_linear_colour_support_104/probes104.py` 可只读复查数值控制。`consumer/readback104.py` 复算两次实收，`cost104.py` 列出分段，`reopen104.py` 重核链接和独立件，`seal104.py` 核全部保留文件。绝对路径按本机封存。自然题运行入口 `consumer/app104.py` 已消费，两份 FORMAL_CLAIM 均保留。
- 仅对两套同源受控变色、两视及登记材质保留隔离候选。原灯光下的画面变化与材质写入范围分开判定。未知或越过保护的部分保持。未作正式安装、其他资产试修、额外模型轮次、模型训练或推送。

## 清理及复开

按 [同一份计划](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/cleanup_104_receipts/PLAN_001.json) 逐条检查路径、内容摘要和恢复来源。仅处理本批的 107 份可由保留源逐字节复原的副本、19 个退出缓存、17 个 Python 缓存、2 个可从固定 Git 重新导出的归档和 500 个展开文件。清理前 3,287 件、6,374,420,431 B，清理后 2,642 件、5,045,550,495 B。减少 645 件、1,328,869,936 逻辑字节。此口径不含清理收据和最终索引，不代表文件系统物理空间。

[清理与复开收据](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/cleanup_104_receipts/CLEANUP_RESULT.json) 共重查 1,123 件，含 621 张 PNG、58 份 Blender 工程与 80 张诊断 EXR，耗时 88.704 秒。19 个普通宿主的进程和端口均已回收，最终所属进程和监听为空。独立按九份交付回执复查 45 件实物共 441,967,808 B，十条终答链接全部保留，四个本轮修前输入仍在原处且与公开图不共享文件身份。历史输入不在本批清理范围。
