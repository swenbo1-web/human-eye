# r2 实装验证，分清主动跳过、比较弃选和遮挡

原 M6 摘要会在没有可复查主站时给出 `no_confirmed_primary`。本次沿用它的全部事实。若调用者还需说明在哪一步停止，宿主可读取 `pending.summary()`，其中多一项 `focus`。它来自本次预选、本次登记照片和经过完整性检查的原始观察，不能传入一段历史对话或票号替代。所有数值来自 M6。

```python
from human_eye_plugin.prepared_review import prepare_review

# binding、box 和 intent 均由可信宿主预先核对。
target = dict(binding_pin=binding, region_xyxy_px=box, intent=intent)
pending = prepare_review(owner_session=owner_session, ask=ask, **target)
# 在这里为私有副本打开新会话。需与预选同进程。
brief = pending.review_brief(workspace=workspace, host_port=port, **target)
header = pending.summary()
# 仅在需要逐站数值时取这一页。
stations = brief.detail("stations")
```

[宿主接线、适配与字段表](../m4_m6_current_point_113/KIT.md) · [实测数据](OUTCOMES.json) · [原 40 件对照](REPORT.md)

## 怎么解释同一个未确认结果

| 实际条件 | focus.selected_by | focus.choice | focus.outcome | M4 / M6 |
| --- | --- | --- | --- | ---: |
| 明确跳过 | callback | skip | choice_skipped | 2 / 0 |
| 指定参照，中心差均在复量界内 | registered_comparison | skip | within_recheck_resolution | 2 / 0 |
| 主动选择 C3，测站之间有遮挡 | callback | C3 | profile_occlusion | 2 / 0 |
| 选择相同位置，移除测试前挡的独立对照 | callback | C3 | measured | 2 / 10 |
| B2 有复量，范围不含对应三角 | registered_comparison | B2 | measured | 2 / 10 |

前 3 行的 M6 主站均为空，禁止据此判正常。最后一行有真实数值，M6 仍给出 `no_supported_anchor`，没有试算。比较用于选位和独立的范围试算分别核验。`callback` 也可以是固定程序选择，不代表一定有真实模型。

## 实机与回放分母

- 10 个独立的后台 Blender 现场。20 次 M4，70 次 M6，零编辑。原 7 组同图条件在 r2 新安装再开独立副本。各组 M6 数字与原摘要、三页均逐字段一致，主站、方向、上限、缺失项和拒绝全保留。
- 新增清晰、细前挡、主动跳过 3 个现场。后两次都没有把点传给 M6。在正面相邻两站之间加入单片、宽约 8 微米的三角前挡。按世界射线独立复算，截线上的实际宽度 0.051199644 像素。五个离散位置在两视均能命中自己，但沿截线 37.786% 与 37.833% 处各有一次约 9.012 mm 深度跳变。真实 M4 拒绝整条线。不能据此声称助手从图片肉眼辨认了遮挡，证据来自登记几何。
- 另对已封存的 r1 两个 v4 组做纯格式复读，不重选或开现场。当前图对应 34 次复量、6 次主动跳过。指定参照对应 29 次复量、10 次低于复量界和 1 次连续遮挡。两组增加的 UTF-8 字节分别为 2,848 与 7,279，只有要求解释来源时才需要这部分。原 `brief.summary()` 不增加字段。固定中心组沿用原接口。
- 10 个 r2 现场为固定开发控制，没有新外部模型运行。原 120 窗的发现成绩仅属于 r1。另有一次新前挡制备和一次误调用旧开发制备。后者生成 5 个额外曲面，未用于测试或替补。没有修改原始输入和默认部署。
- r2 共 206 项定向回归通过。全部便携套件 3,699 项，3,681 通过、18 跳过。原始观察被改写、未完成复查、跨进程和重复使用均不发新摘要或新证据。

## 版本与核对

| 项目 | 值 |
| --- | --- |
| 运行提交 | `8ae05de95ed9fc1c2cd55087e35c2ed947f51394` |
| 版本 | `9.7.2+m4m6prepared116.r2` |
| 272 个 Python 源的摘要 | `5069c915c4b5b7c1adf5721372ae2a6b26a30c258bcaadd1d15eef02c281e862` |
| wheel SHA-256 | `be3c2231a372451e661c2e6ab4f7c8b0c2050a0f754dc4201649890b2330b48d` |
| KIT.json SHA-256 | `7a1a9f0445783aab66b83a6a2b8e683ba38243e7a04e8166318a1a70327f9b26` |
| ZIP SHA-256 | `374cd087d5f03665524b5d6073063bc6fc09eb3523632a76b59b5c59de2ad6e7` |

`verify_package.py` 按版本核对 281 个 Git 文件和隔离安装。随附脚本 `outcome_check.py ROOT REPORT` 由原件保管方以 `python -IB` 调用，核对原始回包、实际提交顺序、范围、关闭、测点、摘要及原 r1 记录。脚本只读原件，往新路径写核验报告，已有报告时只比对。`ROOT` 是 r1 的封存目录，r2 的数据在 `ROOT/release2`。公开表不含私有原图。

新建复验时，`between_points.py ROOT/release2/between BLENDER INSTALL` 仅生成清晰表面和遮挡表面。再依次运行 `outcome_run.py ROOT/release2 CONDITION CASES_SHA`，CONDITION 取 clear、blocked、decline，CASES_SHA 是新生成的 CASES.json 摘要。另七个条件沿用[开发对照](REPRODUCE.md)的受信输入索引、同源参照与新鲜副本。测试保留固定选位，拒绝后不另找一个点。不同条件的旧票、测量或试算均不可跨场复用。
