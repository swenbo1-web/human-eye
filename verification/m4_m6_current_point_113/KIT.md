# Human Eye 117 · M4 看图选位与 M6 数值复量

本包用于独占 Blender 副本上的只读复查。宿主负责登记、原件、安装、进程和输出目录。程序最多返回一个主点，也可以明确返回未知。当前稿量测本身无法判定正常与否、修形量或修改许可。没有已登记来源时请先做登记。

## 隔离安装

1. 从交付记录独立核对 ZIP 的 SHA-256，确认后在新的私有目录解压。不要执行来历不明的脚本。确认已安装 Python 3.11 以上、pip、NumPy 2 以上和 Pillow 10 以上，且隔离解释器可以使用这些依赖。
2. 由宿主从交付记录取得 `KIT.json` 的摘要，令 `$newDirectory` 指向一个还不存在的绝对路径，父目录必须存在。在解压目录执行下列命令。保留标准输出中完整的安装凭据。

```powershell
python -IB setup_owner.py $kitSha256 $newDirectory
```

安装器只读包内的 wheel，断网安装到指定目录，核对运行源、附带文件和运行时身份。它不会注册桌面服务。安装后不要移动安装目录或删除解压目录中的 wheel。迁移到另一台机器时应重新安装并签发本机登记。不要复制旧会话引用。

## 选择量测方式

宿主决定量测方式。v1、v2 的外部输入只有区域框。v3、v4 在登记时固定框，允许查看原图后选择一条水平截线。模型不能指定策略、文件、坐标、角色或凭据。

- 想测框中央时，登记时使用 `focus_policy="horizontal_center"`。可信登记版本为 v2，程序只核正脸水平中线的五个位置。它们的横坐标是框中心加上框宽的 −2/13、−1/13、0、1/13、2/13，纵坐标为框中心。中心为主点。平坦表面同样可以测量。若主点或正脸连续性未证实，程序保留未知，不会移向邻位。
- 想查框内另一处起伏时，登记时省略 `focus_policy`，保持原 v1 的 13×13 采样和排序。一次请求只走一种方式。另开一次要另计用量。
- 想让助手看图选位时，登记时同时传入 `focus_policy="assisted_horizontal"` 和 `region_xyxy_px=box`。v3 选择区覆盖框内九处，中心的两个坐标分别位于相应边长的 9/26、13/26 或 17/26。左右各两站，站距为框宽的 1/13。边缘目标可能超出这些位置，允许选择 `skip`。

- 需要覆盖更靠近框边的位置时，登记 `focus_policy="assisted_grid"` 和 `region_xyxy_px=box`。v4 的行 A 到 E 自上而下、列 1 到 5 自左向右。两轴的可选中心依次为 5/26、9/26、13/26、17/26、21/26。五站间距与 v3 相同。最外侧的站点仍在框内。

每种方式中，M4 检查正脸连续截线与主点双视。M6 按实际请求独立复量主点或五个站点。五个站点的双视成立，仍不能推断整片区域在两图都没有遮挡。

## 来源和会话

- 登记必须是一个静态、可见、单用户、无修饰器、无动画的原生三角网格。上限为 16,384 个顶点、32,768 个三角形。工作场景保存为 Workbench，正脸相机激活。使用两台无移轴、无缩放的正交相机，原图为同尺寸的方形 PNG，边长至多 4,096 像素，每张至多 4 MiB。
- 双视拍摄前可调用 `commission_current.preflight_current_mesh(len(world), triangles)` 初筛当前求值后的数组。输入为原序、零起始的三角索引。它检查容量、面角索引、重复顶点和重复面，包括反向重复。拒绝时保留原件，不能删面后沿用旧登记。运行时仍会核对完整场景。
- 宿主通过 `commission_current.commission` 绑定登记源、独立采集收据、采集关闭收据及安装凭据。登记字段见该文件的 `FIELDS` 以及两视 `views.front` 和 `views.oblique`。来源和原生数组、照片、日志均按绝对路径、字节数和 SHA-256 核对。登记对象、帧、材质槽、相机、裁窗、单位和实际几何需与可信采集一致。仅凭一张截图无法建立登记。
- 以下为宿主的 Python 调用顺序。请使用新的 `python -IB` 进程，先把**已核验的解压目录**加入该进程的模块路径。占位变量来自本机独立登记。宿主自有的 Blender 必须在调用期间独占副本，禁用自动保存、文件脚本和外来写入。请只连接该进程已有的本机 Blender MCP 端口。调用器不替你接管其他 Blender 窗口。

```python
from commission_current import commission
from owner_session import stage_workspace, review

binding = commission(private_registration_dir, current,
                     capture=capture_pin, closed=closed_pin, installation=install_pin,
                     focus_policy="horizontal_center")
work = stage_workspace(binding, private_workspace)
# 宿主在独占 Blender 中打开 work["path"] 并取得该进程的端口。
answer = review(binding_pin=binding, workspace=private_workspace,
                host_port=port, region_xyxy_px=box, include_profile=True)
```

`box` 是左上原点的整数列表 `[x0, y0, x1, y1]`，右、下边界不含。复量点按连续像素传递。请以原值使用。每个工作目录只用一次。需要复核同一截线时，在本次调用开始前指定 `include_profile=True`。先核主点，再按原序检查四个邻站。不要把邻站的证据算给主点。

单点模式 M4 读取两次，有主点时 M6 再读取两次。五站模式的 M6 读取上限为十次。M4 未给主点时不创建 M6 服务、不替补。若已有独立运行的 M6 只读服务，可使用 `joint.review_current` 并传入受信的 `call_tool`，它须返回真实工具调用的完整 result。M4 图票不可用作 M6 图票。

复查结果和本次记录留在私有工作目录的 `PROFILE.json`、`M6.json`、`m4_actual/`。原件和凭据不要上传。若发生换文档、实景变化、遮挡、错票、超限或协议错误，请保留未知或失败并重新核查来源。调用结束后由宿主关闭自己拥有的 Blender。

## v3 选位

可信宿主绑定一个本地回调函数。回调接收本次原图的 PNG 字节和位置表。位置表的 `rows` 从上到下、从左到右排列，`columns_x_px` 和 `rows_y_px` 对应原图的连续坐标。每张图随机分配 A 至 I。先向助手给出图和表，再把本次回复原样交回。不能把上次的字母单独套到新的位置表上。回调上限 60 秒。

```python
import owner_session

def choose(menu, png_bytes):
    # ask_once 是宿主自己的交互。只向助手提供意图、原图和本次位置表。
    # 回复恰含 menu_id 和 choice。后者为一个字母或 "skip"。
    return ask_once(intent, png_bytes, menu)

owner = owner_session.assisted(choose)
answer = owner.review(binding_pin=binding, workspace=private_workspace,
                      host_port=port, region_xyxy_px=box, include_profile=True)
```

此处须使用上文的 v3 登记和新工作目录。助手没有端口、文件或服务凭据。宿主在交互结束后复核现场和图票，只测所选位置。拒选或无法确认时，不会自动回退到中线，也不会发起 M6 复量。选择记录在 `OBSERVATION.json` 的 `work.selection` 和 `LIVE.json` 的 `selection_receipt` 中。

## 用已有模型通道传递一张预览图

v3、v4 都可用以下方式生成上例的 `choose`。由宿主传入任务意图和已有的模型通道。只把消息和可选的输出结构送给模型。默认传完整视野，百分比相对所示图片。117 的 `photo_choice` 在给模型的 PNG 中去掉 Blender 文件名、文本和 EXIF，登记原图和本地领图核验仍使用原字节。百分比只帮助看图，宿主始终使用原始位置计算。工具和服务的校验依然独立执行。

```python
from human_eye_plugin.photo_choice import photo_choice

def ask(question):
    # host_vision 是应用已有的单次图文调用，返回当前请求的已解析对象。
    answer = host_vision(question.messages, question.output_schema)
    return question.answer(answer)

choose = photo_choice(ask, intent=intent, format="openai_responses")
```

格式可选 `openai_responses`、`openai_chat`、`anthropic`、`gemini`、`mcp`。MCP 可直接取 `question.content`。宿主按实际服务能力封装消息与结构，并自行关联请求和响应。结构化模式只接受一个字段 `choice`。无法约束输出结构时，用 `structured=False` 接收单一精确标签或 `skip`。不提取散文中的字母。宿主应拒绝重复 JSON 键、迟到、错路、无原图的答复。相同字母可出现在不同问题里，不能靠字母识别会话。每次复查新建选择器，回调需在 60 秒内返回。无图通道不可选位，可读已有测量，或按明确意图另用 v2。

## 单次取数

需要数字时，用下列调用替代上面的 `owner.review`。在独立解释器内先加载本次解压目录的 `owner_session` 和本次安装的 `human_eye_plugin`。安装路径见 `INSTALL.json` 的 `installation` 字段。宿主负责设置测量范围和参照，助手只接收 `numbers`。

```python
from human_eye_plugin.reference_owner import review_region

result = review_region(owner_session=owner_session.assisted(choose),
                       binding_pin=binding, workspace=private_workspace,
                       host_port=port, region_xyxy_px=box, include_profile=True,
                       include_numbers=True, paired=None)
numbers = result["numbers"]
```

按 `status` 区分 `measured` 和 `unknown`。五站的 `primary_index` 为 2。深度沿正脸相机向远处增加，长度用毫米。各站 `minus_chord_mm` 是相对两端连线的深度差，正值更远。不要把它当作修形量。读数间的一致性与测量精度是两个概念。

无指定参照时 `reference` 和 `estimate` 都为空。若宿主另行提供经核实的配对来源、意图和许可范围，M6 可再核对当前减目标的差异以及约束下的估计。站位估计的空值表示没有该站的有效估计。所有结果均只读。试笔、结果检查、撤回与保存须交给独立获准的 M6 操作流程。

## 联合包的摘要与追问

需要按需展示结果时，用下列调用替代前面的量测。宿主保存 `brief`，仅发送本次所需页。

```python
from human_eye_plugin.reference_brief import review_brief

brief = review_brief(owner_session=owner_session.assisted(choose),
                     binding_pin=binding, workspace=private_workspace,
                     host_port=port, region_xyxy_px=box, include_profile=True,
                     paired=None)
summary = brief.summary()
stations = brief.detail("stations")
```

`detail` 仅接受 `stations`、`reference`、`limits`。这些读取均返回同一时刻记录的副本，场景变化后只能用作历史记录。要检查新的当前稿，需在新工作目录重新登记和复量。站点索引 2 是本次五站测量的主站，区域试算的依据站可能不同。两者不能交换。主站缺少试算时保留空值。

## 先决定要看哪里，再打开现场

仅 v4 支持下列方式。宿主先核验安装，按上节用绝对路径导入同一份安装和本包的 owner_session。把登记、目标描述和范围保留在可信侧。ask 沿用上面的单次图文回调。它在打开 Blender 之前运行，模型可选一格或跳过。回调超时仍由调用方管理。

```python
from human_eye_plugin.prepared_review import prepare_review

target = dict(binding_pin=binding, region_xyxy_px=box, intent=intent)
pending = prepare_review(owner_session=owner_session, ask=ask, **target)
# 此时还没有现场凭据。宿主在这里按前文准备副本并启动私有 Blender。
# 实测时从当前任务重取 target，并在原 Python 进程内立即使用。
brief = pending.review_brief(workspace=private_workspace, host_port=port, **target)
print(pending.summary())
```

用户已指定同姿态、同拓扑参照时，可在 target 中加 `designated=dict(registration=pair_registration, intent=reference_intent)`。其中 registration 为可信侧签发的 m4.reference_registration.v1 文件凭据。ReferenceIntent 以 PAIR 原文件的 SHA-256、当前对象名和 same_index_from_owned_copy 构造。两端须在同一正交图表中逐顶点重合，两个视角均核原面。每个格子只比较中心处现深减参照深。回调只会额外拿到一个建议标签，可以覆盖或跳过。仅当宿主明确选择比较任务时，才可用 `strategy="largest_registered_change"` 取代 ask 参数。该策略在无可比点、绝对值未超过 0.008 mm 或最高值并列时跳过。跳过不表示表面正常。

比较位置和 M6 的区域试算相互独立。上例无区域试算。若另有可信范围，调用 pending.review_brief 时才可附 `paired=dict(**target["designated"], scope=scope, scope_sha256=scope_digest)`。scope 的 pair_sha256 等于 PAIR 文件摘要，scope_digest 为范围本身的规范摘要。两者不能互换。M6 会另核完整范围和条件。

预选默认 900 秒内有效，含模型等待、宿主启动及领图时间，第一次尝试即消耗。摘要相同的照片不允许跨登记复用。现场须取新菜单并核同一照片、原框、原目标及同一布局。换稿、换目标、超时或异常需重新预选。私有 INTENT.json 记录预选和查询成本，REVIEWED.json 绑定本次确认。两者均不能作为输入凭据。只给助手发送脱离宿主的摘要和需要的详情。

### 让助手分清为何停下

从 `9.7.2+m4m6prepared116.r2` 开始，上例的 `pending.summary()` 在原 `brief.summary()` 之外附一个 `focus` 对象。两个接口都从同次内存快照读取。旧程序可继续只用后者的原字段。原三页仍从 `brief.detail(...)` 按需领取。没有额外现场请求。提前调用、复核未完成或原收据不一致时不给摘要。

`focus.selected_by` 为 `callback` 时位置由回调选择（可能是助手或测试程序），为 `registered_comparison` 时由明确指定的自动比较选择。`choice` 仅用于解释本次决策，不可作为下一次调用的凭据。可选的 `focus.comparison` 只报告定位时可比中心数、总数和原因。若回调覆盖了建议，以实际的 `choice` 和 `outcome` 为准。

| focus.outcome | 可向用户说明的事实 |
| --- | --- |
| choice_skipped | 选择回调跳过本次测量 |
| within_recheck_resolution | 有据的格心差异都没超过复量界，格间及被遮区域仍未知 |
| no_correspondence 或 tied_peak | 缺可比格心，或最高值并列，本次未自动选位 |
| no_eligible_front 或 no_supported_profile | 未取得可用首层或完整测线 |
| profile_occlusion | 连续截线遇到遮挡，不能用两端点补证 |
| no_verified_two_view_profile | 双视或测线核验未完成 |
| recheck_unconfirmed | M4 已给点，M6 还未复认 |
| measured | 本次位置已复量。目标、区域试算和剩余量另看 M6 事实字段 |

上层 `status`、`reason` 和 `estimate` 延用 M6 原值。比如 `focus.outcome=measured` 与 `reason=no_designated_reference` 可以同时成立。该参照可以仅供定位，没有交给 M6 作区域试算。任何结果都不证明表面正常，不授予编辑或试笔权限。

## 117 的模型输入

明确只需看框内细节时，宿主设置 `preview="region"`。框内使用原图的 8 位 RGB 或 RGBA 像素，位置提示以预览的左、上边为起点。涉及轮廓、部位身份或周围遮挡时保留默认 `"full"`。不要把“相对整幅原图”的旧提示词传给局部预览。预览没有独立的取证资格。输入损坏、方向不明或含不支持的颜色配置时，拒绝发送。不要把本地菜单、原文件或读票作为模型输入。

```python
# 先取本次原图的无损局部预览。ask 和上文相同。
target = dict(binding_pin=binding, region_xyxy_px=box, intent="在图内选一处复查或跳过")
pending = prepare_review(owner_session=owner_session, ask=ask, preview="region",
                         format="openai_responses", max_bytes=300_000,
                         max_pixels=352*352, **target)
# 宿主打开本次独占副本后再测量。
brief = pending.review_brief(host_port=port, workspace=private_workspace, **target)
first = pending.model_input()
# 仅在需要五站时调用。宿主用此输入替换上一个插件结果，保留用户任务。
line = pending.model_input("stations", max_bytes=4096)
```

每次只发送一份 `messages`，MCP 可直接发 `content`。应用层组装新请求时仅带必要的用户目标和本次插件结果，勿再附带上一轮选位图片、旧插件消息、工具目录或工作目录。若使用自动保留历史的会话，宿主须单独控制哪些旧消息仍进入模型上下文。此库不修改会话记录。

无参数时取主点、状态及可用页。需要时组合传入 `"stations"`、`"reference"` 和 `"limits"`。重复的主题只给一份，缺页时仍保留未知原因。站点按列给出，`stations.index[i]` 与同列号的所有数值对应同一站。主站按 `primary.index` 或 `current.primary_index` 识别。区域试算的 `anchor_index` 可以是邻站，不能据此改动主站。没有预选的宿主可用 `human_eye_plugin.review_input.model_report(brief, ...)` 读取原摘要对象的量测，不含选位来源。详情全在同次内存中，不增加现场请求。

`input_bytes` 计紧凑 UTF-8 JSON 的消息数组和非空输出结构的字节总和，含图像的 Base64。可选 `max_bytes` 限制本次交给通道的这部分字节，超限时抛出 `model_input_too_large`，不截断、不自动换图。该值不含应用外壳和对话历史，无法直接换算模型账单。预选时的上限只应用于问图。量测消息若需要上限，须按次指定。

可另设 `max_pixels` 限制本次展示的图片像素总数。整图按原宽高，局部图按框的宽高计算，解码前超限会抛出 `model_preview_too_many_pixels`，不会自动裁剪、缩放或选中其他位置。问图对象的 `image_pixels` 供宿主记账，文本结果为零。两个上限都由宿主按通道指定，示例数字仅适用于该尺寸的框。

## 118　按需取一次证并检查站间遮挡

使用新的 `pending`。以下入口和上面的 `pending.review_brief` 二选一。同一预选无论成功、拒绝还是被放弃，只能交给一个入口。预选仍在开场前完成。首次有效读取才访问场景。入口供持有私有登记、工作区和会话的宿主使用。

```python
from human_eye_plugin.observation_session import open_observation
from human_eye_plugin.reference_brief import review_brief

# owner.generation() 在同一有效期内返回同一枚 object()。
with open_observation(pending, generation=owner.generation, **target,
                      workspace=private_workspace, host_port=port,
                      session_id=session, include_profile=True) as obs:
    brief = review_brief(**obs.owner_args())
    choice = obs.facts()
    # 仅当问题确实涉及站间连续性时再请求。
    note = obs.model_input(check_line=True, format="mcp", max_bytes=1024)
```

若宿主已有按问题延迟调用 `review_brief` 的消费者，把 `obs.owner_args()` 只交给该消费者一次，使用 `obs.generation` 同步结果有效期。首个有效问题完成前不能读 `facts()`。不允许把 `owner_args()`、工作路径或凭据传给模型。模型可取本次 `note.content`，无需重发图、网格或完整历史。复量数值和约束仍从原消费者获取。

宿主必须在文档重开、来源、图像、场景、对象实例、框、问题、会话、权限、参照或保护条件变化时替换代际对象并关闭失效的会话。离线复读不会监测 Blender 的实时改动。无法保证独占或无法辨认换代时，应结束这次观察。之前导出的文字副本只能说明当时的读数。

`verified_stations` 为实测复认的 0、1 或 5 个位置。跳过保留 `choice_skipped`，没有实证时按需查询的 `line` 为空。只读追问 `obs.facts(check_line=True)` 验本次原数组，将正面截线按原站位切成四段，沿相同的材料点在斜视逐面查遮挡。在单点模式，四段检验只利用 M4 的原截线，不增加独立复认的站数。各段 `visible` 表示整段已验，`occluded` 表示其中至少一处有更近前景，`unknown` 表示无法确认。超出光学工作限额保留未知。首次检查后同代复用，无新场景请求。结果不覆盖线外面积，不推断损伤、目标、修复方向或操作许可。

私有工作区的 `M4_OBSERVED.json` 绑定原意图、现场、测量和封存收据。按需生成的 `M4_LINE.json` 绑定前者的摘要，另列每段的依据、工作量和耗时。两者均不作为下次调用的输入。

斜视出现遮挡时，`proof.witnesses` 为每个受挡区间最多保留一项诊断。区间 `gap=2` 指站 2 到站 3。仅 `two_distinct_hits` 有正面截线点和斜视前挡点的独立像素、原面、重心与深度。两者是不同的点。深度差沿斜视相机轴，以米计。重叠宽度只对应一个竞争面在这一小段上的投影，不代表整段受挡范围。前景并列等情况保留 `unconfirmed_witness`，不会指认具体前挡首层。诊断和原坐标只留在受信侧。

## 119　按原位置换向复查

先按 118 的方法完成五站测量。在同一个 `with` 内，受信宿主可显式追加至多一笔原生射线复核。普通 `facts()` 和 `model_input()` 均不会派发这笔请求。

```python
    base = obs.facts(check_line=True)
    extra = obs.reobserve()
    reply = obs.model_input(check_line=True, include_recheck=True,
                            format="mcp", max_bytes=1024)
```

补看仅用于有唯一遮挡点且四段原判齐全的情况。保持正面截线和主站，在原斜视倾角上按方位偏移 +45、−45、+90、−90、+135、−135、180 度依次检查。原斜视倾角须在 20 至 75 度范围内，两个侧向观察方向至少相差 10 度。只选第一个整条截线都通过的方向。候选方向为几何射线，无新照片，不移动相机。

要求原受信安装的 Blender 读取器仍在原进程和端口，使用原登记网格、同一磁盘副本和相同文档代际。复核前后各读一次场景身份。新方向下复核原五站，每个受挡区间再独立复核原正面点、旧斜视的前挡点、新方向的原正面点。原面、角序、材质及当前世界点均须吻合，世界点容差 0.008 mm。单批最多 17 条射线。传输失败、代际或绑定错误会使本次观察失效。不要在旧观察上重试。

返回 `not_needed` 表示原截线已证可见，`unknown` 保留原因，`alternate_visible` 只证明当前登记网格在另一个方向下的该条截线。原 `line` 保留旧斜视的实际遮挡。`original_gap_indices` 为从零开始的受挡区间编号。公开回复没有点坐标，原射线和诊断在工作区 `M4_REOBSERVED.json`。补看不说明周边面积、外观、损伤、恢复量或写入许可。
