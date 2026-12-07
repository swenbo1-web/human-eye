# M6 089 · 重编号与面内细分后的局部材料对应

本轮在普通 `human_eye_local_refine` 中验证有来源的同人、同姿态材料对应，以及能否将已核实的一个点交给既有试修。A 固定 `569f81357e1c92fd18b3001d179c3bf8389e43af`，候选起点 `c75c88cc2fa9d0aeb70c2d6a9d3dc42deae0958d`。088 的文字候选仍留旧证，本轮的普通展示从 A 接续。M4 与正式环境沿原设置。[冻结合同](D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_LOCAL_SURFACE_CORRESPONDENCE_089_TASK.md)

## 方法与边界

同编号材料继续走既有路径。跨编号仅适用登记了原面保持条件、同一材料、单位、姿态、对象及归档摘要的来源。两边唯一重合的角点作为锚，未知角点只在已核邻接的邻居集合两边都唯一时传播。每个待比较的原面另外核其三条有向外边在旧稿有唯一合格覆盖。支持一张完整同材料面，或共用一个严格内部共面角点的三张同材料子面。随后在实际网格投影出配对点，以两端各自的双视首层重新命中和世界误差判定。回包分开显示有向外侧分量、切向量及总位移。缺凭据、不保边或命中非登记层时保留未知。

区域结果不授予写权限。只有显式选择经核实的单点与参照，且原本许可、力度、保护和读回通过，才可准备原可撤回的外向试笔。候选不读原编号表、建样父子表或独立评分。试修使用实际已登记旧稿的原生子面复核可见性，沿用原有剂量和保护。切向差保留为残余。

## 输入与隔离

Artec 开发数据用实际 Blender 保存受损当前稿及两份旧稿，旧稿实测一份重编号，另一份重编号并细分 264 个三角形，图像从各自新稿真实重渲。用原生场景独立封存留验 h01，改变侧移方向、用非均一面内插点并再次重排，使用两个原框各 64 个格间探针。公开只供真实几何、机位、来源和许可，独立原顶点／子面真值和探针结果留评分侧。B 的首个实现于读取留验分数前冻结。[开发原件索引](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/gallery/dev_002/PAIR_INDEX.json) · [留验公开来源](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/holdout_public/h01/PUBLIC.json)

合成索引测试核对完整面、一个真实三面扇、反向复认，并拒绝错材质、反向绕序和重叠面。开发原生数组离线自检的两种旧稿均由 149,778 个唯一锚开始，16 轮后原角无剩余未匹配。普通真实射线证据和留验另计。[索引数值控制](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/NUMERIC_INDEX.json)

## A 的真实边界与工程恢复

生产式 stdio 的同编号对照仍可双向读到原材料点。按双向 9×9 的现稿和旧稿分母，116/116 显著变化点、162/162 左框正常点和右框其余 46/46 均能配对。重编号和重编号后细分两个对照均能用合法新来源查询，原 A 在有序面条件拒绝配对，三个组的计数分别为 0/116、0/162、0/46，无确定误配。真实 App 的三种输入结论同样成立。[A 独立原生和普通收发](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_A_DEVELOPMENT_089.json)

首次 App 工程未能绑定新照片，是旧测试驱动固定了 077 图片摘要。改由本轮真实渲染原图的已核摘要绑定，随后的实际 App 读到新照片与原生证据。B 首次实际普通宿主在载入几何前失败，新增模块未进入 Blender resident 包。提交 `4f43289e6c5f8857ce336810498f405643462ff3` 补入真实传输清单，没有改匹配规则、阈值或试笔。首份失败保留，独立留验在恢复前未评分。

## B 的独立留验

三个开发输入的独立双向复算均通过。重编号和细分两组各有 116/116 个显著变化点、162/162 个左框正常点和 46/46 个右框复量界内点正确，无确定误配。同编号仍走原路径。风持的 935 张登记皮肤三角与 28,071 个保留原面所覆盖的三角交集为零。原框实际读到现稿 37/81 个合规双视点，另 44 个首层不是登记皮肤；旧框 81/81 能看到旧表面，但旧材料槽未登记。A/B 都没有已证跨稿点或恢复方向。4 毫米光滑面保留同一组公开实物和图像，两种潜在材料过程的中心相差 0.32 毫米。A/B 都可读出外形，未给内点对应或修形依据。[B 开发复算](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_B_DEVELOPMENT_089.json) · [风持原面和材料复算](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_WIND_089.json) · [光滑面反例](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_AMBIGUOUS_PLANE_B_089.json)

留验 128 个位置全部经历实际普通点查询。右框 48/48 显著变化点及 16/16 个复量界内点正确。左框 64/64 正常点正确。确定误配为 0。现稿和历史稿端点最大误差分别为 0.00002035、0.00001994 毫米，均低于 0.008 毫米。右框 64 个位置在真实新旧稿子面配对中全部落在实际三子面之一，左框保留完整原面。即使两端都看得见，直接对同一正脸像素在右框有 47/64 超过 0.021 毫米。留验与开发是同一 Artec 身份的两种建样，结论仅覆盖可信原面保持、重编号和面内细分。[独立留验与逐点原件](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_HOLDOUT_089.json)

零模型真实安全控制包含临时窄前景导致首层失败、实际保护面拒绝准备、非本稿图号和外部对象位姿改动。读回复原后几何保持。第一份安全脚本把普通拒绝原因的校验顺序写死，已保留原请求和拒绝，复跑工程控制后按真实顺序通过。[普通安全边界](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/engineering/n02/B_retessellated/RESULT.json)

## 对应成立后的试修

主试验采用 B 区域回复所选的变化点，现稿面 73270 与旧稿实际子面 32311。同一材料点的外向差为 −0.934675 毫米，切向差幅度 0.467332 毫米。实际准备完成选点比较、定位、源范围、绑定及绑定后复比，原中档在评估时报 `native_continuous_fold_cap_unverified`。原回执没有区分邻边超限和折边证据未知两种情况。该请求零位移、零写，试笔余额仍为一。[首笔普通拒绝](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/engineering/r01/B_retessellated/RESULT.json)

另用 087／088 已固定的旧锚点 73260 作兼容对照。把该材料点投到本轮实际侧移现稿，在同一权限和中档下真正生成可撤回试稿，完成局部和全脸前后四张同稿原图，审查接触及保护。实际移动 63 点，峰值 0.051066 毫米，位移总和 1.397079 毫米。原睑缘、对侧、圈外及许可区已知正常点零误动，最大折边增量 7.894666°，无翻面、无新增超限折边。普通撤回精确恢复原几何和形态键。[固定旧锚点实机、同稿图及撤回](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/engineering/r02/B_retessellated/RESULT.json)

| 524 个原未标面 | 试前 | 试稿 |
| --- | ---: | ---: |
| 轴向 RMS | 0.305150 毫米 | 0.299202 毫米 |
| 切向 RMS | 0.152575 毫米 | 0.152575 毫米 |
| 三维 RMS | 0.341168 毫米 | 0.335859 毫米 |
| 向内超差面积 | 59.698862 平方毫米 | 59.665210 平方毫米 |
| 向外超差面积 | 0 | 0 |

轴向改善 0.005948 毫米，低于预设 0.021 毫米收益门。保留四份工程试稿图片，两次资格均无新保存件，故无新的另存重开。正式两格未投，模型回合、推理用量及新增付费调用均为零。普通 App 的可读性继续独立验收。[原生面积评分](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/engineering/r02/B_retessellated/ACTUAL_FIXED_524_FACE_SCORE.json)

## 成本

生产 stdio 上，B 的重编号和细分索引首次构建分别用时 0.462 和 0.536 秒，实际索引触达含当前身份检查分别为 0.570 和 0.646 秒。随后正常框的复用触达为 0.106／0.107 秒，检查了 600,000／600,528 行原生面。历史 BVH 在本次已绑定来源下可重用，原回包的历史树计数字段保持原值，不能据它统计实际重建次数。现稿首层与归档位置每次重新核对。细分例宽框有图详查的普通调用为 0.954→2.656 秒，正文 13,624→283,121 字节，含两份原图的总线包约 4.65→4.94 MB，无新增渲染。逐点详表的全部实际到达仅经普通客户端核验。留验完整宿主窗含 128 次业务为 83.538 秒。[分段计时、原收发和索引成本](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/ENGINEERING_FINAL.json)

独立计时中，留验 128 次实际比较合计 75.084 秒，中位 0.584 秒。全部复用宿主材料索引，复用触达中位 0.106 秒，双视核验中位 0.250 毫秒。实际普通 App 的九个合格宿主共 16 次只读比较，18 个照片块按实际来源重开核对。B 的重编号、细分和独立留验场景实际首建索引为 0.538、0.500 和 0.626 秒，第二次正常框均复用。App 的 9×9 原框是客户端资格，独立 8×8 点的得分另计。第一次离线合并误读了风持摘要的来源字段，按实际回包结构重新合并，未补业务或模型回合。[独立计时及试修代价](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_TRIAL_AND_COST_089.json) · [九格实际 App 资格和图片](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/consumer/APP_FINAL.json)

对应资格在本轮受限构造内通过。原许可中档的修形收益门未过，实验候选随证据封存。风持仍没有已证材料点供恢复。

## 清理与复开

只删除本轮目录中的可重建副本、自动保存及缓存。实际删除 793 件，释放 630,233,150 字节。从 3,279 降到 2,486 件，1,217,947,267 降到 587,714,117 字节。实际解码 42 张本轮原图，七个本轮 Blender 输入用独立出厂后台进程实际冷开，两份留验源均按原摘要读回。另核对 19 个历史只读链接。候选代码、首次失败、原始收发、图像及独立评分全部保留。最终自有进程和端口为零。[实际清理收据](D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/cleanup_089_receipts/CLEANUP_RESULT.json) · [原图、输入和普通原件索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_local_surface_correspondence_089/DELIVERABLES.json)
