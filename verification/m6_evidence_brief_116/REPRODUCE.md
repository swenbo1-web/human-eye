# 第 116 轮 · 从公开数字复查到可信宿主接线

## 不依赖原始场景的核对

在仓库根目录执行。前两条仅用 Python 标准库，第三条和第四条需要项目的常规 Python 依赖。生成的页面自包含，可断网打开。请用一个尚不存在的输出文件。

```sh
python -IB verification/m6_evidence_brief_116/check_pages.py
python -IB verification/m6_evidence_brief_116/make_view.py review-116.html
python -IB verification/m6_evidence_brief_116/test_brief.py -v
python -IB verification/run_portable_tests.py
```

[独立核账](check_pages.py) 将站点、参照和限制按原字段合并，核对 [CHECKED.json](CHECKED.json) 里的原数字摘要、权限、预算、每页字节和 19 个不同场景。公开合计含两条原版对照、18 个本地简报和 7 个联合简报。共同场景在 [EXAMPLES.json](EXAMPLES.json) 只保留一份。所有公开内容均来自回执。实际 Blender 重新求交需要另行生成或持有私有原件。

## 宿主调用

仅在受信宿主内使用。先按 [原入口说明](../m4_m6_current_point_113/KIT.md) 建立独占只读副本、相机、安装身份和当前登记。用户只选择原图允许的位置或跳过。下例的 `provider` 为原有的 `owner_session` 或单次 `owner_session.assisted(choose)`。宿主在执行前独立给出可靠来源、语义目标、范围、固定点与预算，缺任一条件可直接传 `paired=None`。

```python
from human_eye_plugin.reference_brief import review_brief

brief = review_brief(
    owner_session=provider, binding_pin=binding, workspace=private_workspace,
    host_port=owner_port, region_xyxy_px=registered_box, session_id=session,
    include_profile=True, paired=trusted_pair_or_none,
)
public_message = brief.summary()
# Only when requested within this review.
stations = brief.detail("stations")
reference = brief.detail("reference")
limits = brief.detail("limits")
```

只向助手提供所需的公开返回值。不要把函数参数、私有文件、安装清单、内部对象或选择回调暴露成模型工具。追问由宿主绑定原会话的同一 `brief`。不接受任意文件名、摘要、目标、坐标或新动作。切换文档、视图、选区、目标或范围后，先重新测量。快照仅说明过去读取的事实。任何真实试修都需要 M6 在新鲜现场独立复认、审批与执行。

- `summary()` 保留原主站。五站时主站为 2，单点为 0。区域依据另见 `reference.anchor_index`。缺主站时不代填。
- `detail("stations")` 给原始当前稿信息。正面左上角为原点，连续像素，深度单位毫米，沿照相机朝向为正。主站减端点弦只描述现状。
- `detail("reference")` 给同一站序的当前减目标、数学投影和余差。历史差值虽可观察，整片验证或预算仍可能失败。空值与 0 不同。
- `detail("limits")` 给出候选的区域汇总、范围、固定条件、计算上限、必要下界和剩余。完整数字需求可直接走原 [review_region](../../human_eye_plugin/reference_owner.py) 并由宿主传 `include_numbers=True`。一次会话在两种入口间择一。
- M4 的联合 v4 由宿主登记 `focus_policy="assisted_grid"` 和原框，并在每次观察时创建新的 `photo_choice`。参见 [live.py](live.py) 的工程回调。固定 C3、C5、skip 仅用于核对接线。模型只需回答一个标签，票、位置和摘要均在宿主内绑定。

## 新场景验证

工程版基于 [115 联合提交](https://github.com/swenbo1-web/human-eye/tree/28a29e4cbdac58fbd70eb5ecc66dbabf991e9bc5)。有 Python 3.12、NumPy、Pillow 和 Git 的工作树可执行 `python -IB verification/m6_evidence_brief_116/build_kit.py` 重建并比对 269 文件开发包。附加新文件名可导出 ZIP。沿用基线的版本字符串，只按完整来源摘要识别。联合包另有 270 个运行文件，完整 SHA 见 [证据索引](EVIDENCE.json)。

实测环境为 Windows、Blender 5.2.1、Python 3.12.16、NumPy 2.3.5、Pillow 13.0.0。以下是原件所有者使用的顺序。操作均在全新私有根下，使用自建合成输入，未读取任何早期实验场景。脚本对输入身份严格校验，生成的登记绑定本机绝对路径和本次进程。

1. 核对 ZIP 和 `KIT.json`，从解压目录执行 `python -IB setup_owner.py KIT_SHA NEW_INSTALL`。用标准输出凭据记录本机部署 JSON，字段为 `kit` 绝对目录、`kit_sha256`、`installation` 和 `package`。后两者均为原文件凭据 `{path,bytes,sha256}`。
2. 在 `sources_001` 写入 `BUILD_PLAN.json`，至少包含上述 `installation`。运行 `blender --background --factory-startup --disable-autoexec --python-exit-code 17 --python generate.py -- SOURCES PLAN_SHA`。检查正常返回及 `Blender quit`，把退出进程号 `pid`、`binary` 凭据、`returncode` 和 `log` 凭据写入同目录 `CLOSED.json`。生成器复用原捕获器，生成九个全新场景。
3. 按组选择 `live_001` 或 `live_joint_001`，分别执行 `python -IB prepare.py SOURCES DEPLOYMENT NEW_PLANS v3` 或末参 `v4`。令 `NEW_PLANS` 等于该组新的 `plans` 目录。锁定 `LOCK.json` 及脚本摘要。原独立组驱动来自 `dc5f05c718470d21552f9216282a161226a55bb6`，随后只在验证器增加 v4 选择回调。
4. 依锁中 `order` 顺序给每个用例单独启动 `python -IB live.py PLAN PLAN_SHA NEW_SLOT`。`NEW_SLOT` 是该组 `slots` 下的用例名。不要将宿主凭据交给助手。每件启动独立 Blender、实装 M4 读进程和 M6 进程内 MCP 服务。归还原副本并验证关闭后才核账。
5. 每组执行 `python -IB check_live.py GROUP LOCK_SHA NEW_AUDIT_GROUP`。独立审核重组原包，用每个视图的原生三角首交及原投影区域核对。两个审核目录放在同一审核根目录，使用与原组相同的子目录名，审核根的 `LOCK.json` 中 `batches` 按顺序记录两组的目录名及各自计划 SHA 的二元数组。再执行 `python -IB check_pages.py PRIVATE_ROOT AUDIT_ROOT NEW_OUTPUT` 导出本次计分。旧记录的时间和随机签名不用于新组。
6. 可选的 `python -IB challenge.py PRIVATE_ROOT` 只读取本轮原件，要求与同目录公开计分的数字摘要一致。它模拟返回值和归档错配。运行 `reopen.py` 用同样的后台 Blender 参数，分隔符后给 `PRIVATE_ROOT NEW_RECEIPT`，核对新生成源和测量副本。用 `make_view.py NEW_HTML PRIVATE_ROOT` 可将已核对的本机 116 登记正斜视嵌入离线页面。含原照的回放留在本机。
