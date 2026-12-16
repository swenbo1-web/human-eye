# 在可信宿主中使用 M6 复量数字

[结果和适用范围](REPORT.md) · [无需打开 Blender 的数字样本](EXAMPLES.json) · [复算程序](verify_records.py)

## 调用约定

以下代码放在可信宿主内。使用本次安装的 `human_eye_plugin` 和匹配的 `owner_session`。宿主负责登记、实例、端口、会话和私有工作区。使用新工作区，不能把这些参数直接绑定到外部模型请求。先完成常规的当前稿登记和工作副本初始化。

```python
from human_eye_plugin.reference_owner import review_region

result = review_region(
    owner_session=owner_session,
    binding_pin=binding,
    workspace=private_workspace,
    host_port=port,
    region_xyxy_px=box,
    session_id=session_id,
    include_profile=True,
    include_numbers=True,
    paired=None,
)
agent_snapshot = result["numbers"]
```

只交给助手 `agent_snapshot`。它是只读快照，不含可重放的图票、授权或写入参数。默认关掉数字选项时，原调用保持不变。只需要一个点时，显式设置 `include_profile=False`。v1 保留既有默认。固定水平五站由宿主在登记时指定 `focus_policy="horizontal_center"`。

新联合包 v3 另支持 `focus_policy="assisted_horizontal"` 和 `region_xyxy_px=box`。把上面首个参数的值换为 `owner_session.assisted(choose)`。回调 `choose(menu, png_bytes)` 只能交回同一菜单的 `menu_id` 和 `choice`，选择本次随机标号之一或 `"skip"`。回调看到当前登记图和位置表，无历史、授权或试算目标。细节见[联合包说明](https://github.com/swenbo1-web/human-eye/blob/28a29e4cbdac58fbd70eb5ecc66dbabf991e9bc5/verification/m4_m6_current_point_113/KIT.md)。

需要指定参照时，由宿主独立创建 `paired` 并在同一次调用传入。必须同时具备登记摘要、同源证据、已确认的语义目标和材料范围，含独立的固定点、边界与剂量限制。私有对象使用原有的四项字段。

```python
paired = {
    "registration": registration_pin,
    "intent": confirmed_reference_intent,
    "scope": verified_material_scope,
    "scope_sha256": original_scope_digest,
}
```

[受控配对示例](plans.py)只用于新生成的解析网格。[调用示例](live_numbers.py)展示如何还原既有的 `ReferenceIntent` 与 `Scope`。不能用当前外观、镜像猜测、M4 令牌或模型自行生成的历史路径代替可信登记。缺项时使用无参照模式。

## 读数

1. 先检查 `status`。若为 `unknown`，没有经复认的当前主点。禁止补点、从相邻点套用数据或根据空值判断健康。`measured` 只说明当前测量成立。
2. `current.stations` 从零编号，沿图像 x 向右或 y 向下。像素以左上角为原点，保留连续坐标。三角编号从零开始。位置差、距离和深度以毫米计。主点序号取 `primary_index`，五站时为 2，单点时为 0。单点不提供截线弦差。
3. `depth_mm` 沿正面相机朝向增大。`minus_chord_mm` 为实测深度减去两端点连线的对应深度。正值表示比连线更远。`primary_fit` 是局部拟合诊断。`native_gap_mm` 是正斜两视原生复点偏差的较大值。`absolute_uncertainty_mm` 为空时，不能给出绝对精度。五站都可复量，仍需另核整片可见性。
4. `reference.stations[i].current_minus_target_mm` 为同材料点的当前深度减指定目标深度。正值表示当前更深。未取得比较依据时保留空值。只有 `estimate` 存在时才可讨论条件下的预计变化。`reference.anchor_index` 可以不同于主点，改变实际下笔位置需要重新选择、复核。
5. `estimate.station_depth_change_mm[i]` 为预计之后减当前，负号对应朝正面镜头移动。`station_remaining_mm[i]` 为当前减目标加上预计变化。受影响面之外返回空，不把它当成 0。实际结果仍以新一轮试笔后的复量为准。
6. `limits` 是本次限额。`necessary_minimum` 仅给出进入参照容差所必要的剂量下界。`fixed_boundary_vertices`、`fixed_control_points` 分开计。`before_rms_mm`、`after_rms_mm` 和超差面积只对受影响面有效。`reason` 和 `reference.stage` 解释停止位置。
7. 无论估计是否存在，`geometry_edit_authorized` 和 `trial_authorized` 都为假。任何真实修复都要由 M6 在新鲜现场中核实目标、材料、范围、保护、用户意图和权限，另走准入、预览、复核、保留或撤回流程。

建议表达为“主点比指定参照深约 0.805 毫米。按当前限制试算，可朝镜头移动约 0.377 毫米，仍差约 0.428 毫米。没有修改文件。”缺少参照时只描述实测形状，不能把弦差作为抬高量。

## 离线复现

在本分支的干净检出中使用 Git、项目既有的 Python 3.11 以上环境、NumPy、Pillow 及完整测试依赖。原测为 Windows、Blender 5.2.1 LTS。指定绝对路径的本机 Blender 可执行程序和一个不存在的私有输出目录，父目录须存在，位置在仓库外。程序仅启动自有后台 Blender，创建新的合成测试输入，执行真实只读工具请求，保留详细收发。不连接现有桌面，不调用额外模型。

```powershell
$tests = "verification/m6_surface_numbers_115"
python -IB "$tests/test_numbers.py" -v
python -IB "$tests/reproduce.py" --blender $BlenderExe --out $NewPrivateDirectory
```

额外的五个 v3 对照只在传入 115 联合 r1 包时运行。文件摘要须为 `7a81603a04fd2630f9fc7df59c7c4f415e28904b0e92587ba8c4a661adaa9551`。每次运行必须另建输出目录。联合包可按[管理员的复现步骤](https://github.com/swenbo1-web/human-eye/blob/28a29e4cbdac58fbd70eb5ecc66dbabf991e9bc5/verification/m4_assisted_inspection_115/README.md)重建。

```powershell
python -IB "$tests/reproduce.py" --blender $BlenderExe --out $AnotherNewDirectory --joint $JointArchive
```

输出目录里可打开 `VIEW.html` 核对正斜图及逐站读数，`audit/SUMMARY.json` 和 `audit/CHECKED.json` 保存独立核验。未启用数字选项的默认对照不列入图表。使用本地已安装的 Playwright 和浏览器可另行执行 `node verify_view.cjs <页面绝对路径> <新截图目录绝对路径> <浏览器程序绝对路径>`。如仅复算已有的原位记录，使用 `verify_records.py`，参数顺序见该文件末尾。取图及原始收发保留私有绝对路径，不能将私有目录交给模型或提交到仓库。
