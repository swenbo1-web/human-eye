# 受信宿主如何接 M6 第 114 轮

本目录交付的是只读研究入口。照片、磁盘路径、端口、采集收据、参照来源及范围由经核验的本机宿主掌握。普通外部输入限当前登记正脸上的左上原点半开矩形 `[x0,y0,x1,y1)`，四项为整数。模型可以描述意图及挑选已获准的参照，不能把模型返回的任意字段直接转成文件或授权。

本分支 [运行版 f46609395](https://github.com/swenbo1-web/human-eye/tree/f46609395caf8e109714419f397b07eeeb02b940) 含 R3 原版 M4。显式中心线还需 [联合版交付与安装说明](https://github.com/swenbo1-web/human-eye/tree/f2267130aec8b3aa8be95e8781e8c355291451e4/verification/m4_m6_directed_measurement_114)。两版 M6 六个新增运行文件相同。安装包与照片不随此目录上传。安装版本及摘要见 [EVIDENCE.json](EVIDENCE.json)。

## 环境与登记

1. 用独立路径核对已批准的 ZIP、解压后的 `KIT.json` 以及包内文件。用新的离线私有目录执行 `python -IB setup_owner.py KIT_SHA256 NEW_PRIVATE_INSTALL_DIR`，保留标准输出给出的安装文件标识。安装目录及解压目录都要保留。请勿覆盖正在使用的桌面安装。
2. 包内当前稿登记脚本需要原生数组、原图、两台正交相机、物体身份、帧、单位、材质、采集与关闭回执。测试配置为静态单一三角网格、单用户、无修改器或动画、Workbench、正脸相机激活，不超过 16,384 顶点、32,768 三角。两张同尺寸方图，边长至多 4,096 像素、每张至多 4 MiB。联合包可在拍摄前调用 `commission_current.preflight_current_mesh(len(world), triangles)` 排除重复面等问题。网格一经改变必须重新登记。
3. 在新的隔离 Python 进程内装入同一份安装及调用器。用宿主拥有的 Blender 打开临时工作区副本，禁用文件脚本与自动保存。端口、会话和工作区限当前副本，独占期间不得改场景。每次重新登记和运行均使用新的目录。短票不跨会话、不跨坐标。这里的实机记录来自独立的宿主和普通在进程内 MCP 调用。
4. 已有旧稿时单独核验双端登记、谱系、朝向和许可。操作者明确指定旧稿为此处希望接近的表面。批准的登记来源应独立于待评估算法。未指定时传 `paired=None`。

## 入口

下面的变量是受信宿主提供的对象。安装及当前登记的文件标识为 `{path,bytes,sha256}`，路径必须是本机可校验的绝对路径。示例中的 `owner_open` 表示拥有者的独占会话管理器，真实可执行接线见 [live_review.py](live_review.py) 与 [live_center.py](live_center.py)。开发夹具内的模板限本轮验证，非通用 Blender 代理。

```python
import sys
sys.path[:0] = [str(verified_kit), str(verified_site_packages)]
import commission_current
import owner_session
from human_eye_plugin.reference_owner import review_region

options = {}
if use_joint_kit and operator_requested_horizontal_center:
    options["focus_policy"] = "horizontal_center"
binding = commission_current.commission(
    registration_dir, current, capture=capture_pin, closed=closed_pin,
    installation=install_pin, **options,
)
work = owner_session.stage_workspace(binding, workspace)
with owner_open(work["path"]) as port:
    summary = review_region(
        owner_session=owner_session, binding_pin=binding,
        workspace=workspace, host_port=port, session_id=private_session,
        region_xyxy_px=box, include_profile=True, paired=approved_pair_or_none,
    )
```

R3 默认 v1 从框内 13 × 13 个位置挑选有证据的当前主点。联合包 v2 由宿主显式选择水平中心线，横向偏移为框宽乘以 −2/13、−1/13、0、1/13、2/13。两者都不会自动改走另一条路径。主点模式的常规完整调用为 M4 两次、M6 两次，五站为 M4 两次、M6 十次。M4 若无主点，M6 不下发点查。中途失败以实际收据为准，不补点。

## 指定参照

受信端自己构造 `paired` 的四个字段。请勿把此接口暴露给模型或将配置从模型自由文本反序列化。

| 字段 | 含义 |
|---|---|
| `registration` | 独立登记的 `m4.reference_registration.v1` 文件标识，含本次当前稿和同侧同姿态旧稿、独立采集与关闭收据。 |
| `intent` | `surface_reference.ReferenceIntent`，由操作者以原 PAIR 内容摘要、目标对象名、`same_index_from_owned_copy` 指定。 |
| `scope` | `reference_footprint.Scope`，含 PAIR 及两端文件摘要、当前框、许可顶点、至少三个非共线固定点、半径、峰值、总量、复量界和范围规则。坐标及索引序列为元组。 |
| `scope_sha256` | 由受信端事先锁定的 `reference_snapshot.digest(asdict(scope))`。摘要提供完整性，不能自行证明审批。 |

默认 `inside_box` 要求每个受影响三角的完整正面投影都在框内。仅在独立给定材料范围时选择 `registered_material`，并向使用者披露框外影响。已见对照的构造见 [paired_plan.py](paired_plan.py)。其中的网格尺寸、角点和数值只适用于该合成夹具。当前工具仅处理同角序、无侧移的轴向差。相同编号、相同截图或长得接近都不能单独建立材料谱系。

## 返回如何用于下一步

- `current` 给出当前形状、站位与证据充分程度。即使为 `review_shape`，也只提示复看。其健康结论未知，目标、位移、修复方向和边界为空。没有可信旧稿时保留这种状态。
- `reference` 为空表示未作历史试算。若为 `unknown`，从 `report.stage` 及 `reason` 读到具体受阻阶段。若为 `bounded_estimate`，只是在指定参照和限制下取得条件试算。读 `candidate.reference_residual`，核对 `necessary_minimum`、`shortfall`、`remaining_excess_mm2`。最低值只是必要条件，不能据此自动放宽限制。
- 只将 `REGION.json` 的摘要用于说明。原始点、现场身份、数组索引与完整范围在私有 `PROFILE.json`、`CONTEXT.json`、有参照时的 `STUDY.json` 和宿主原始收发中。保留摘要内的未知和范围限定。该结果描述取得证据的那次快照，不具备重用到下一次操作的编辑权。

## 复查

在仓库根目录运行以下命令。便携套件采用仓库现有 Python 依赖。后两条只需要本仓库的验证脚本和 NumPy，未读取私有登记件。第三条的输出目录必须是新目录。

```powershell
python -IB verification/run_portable_tests.py
python -IB verification/m6_reference_surface_114/test_transitions.py -v
python -IB verification/m6_reference_surface_114/edge_control.py . .\fresh-math-check graphs
```

[核对脚本](verify_release.py) 在仓库根目录可核公开汇总。若有原持有者的本机清单，可将已授权的运行根作为唯一参数，逐文件验完整性。私有实机与盲测原件不随仓库发布。核摘要不等于重做实机验证。
