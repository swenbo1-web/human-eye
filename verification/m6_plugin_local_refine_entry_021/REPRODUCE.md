# 021 复现

本轮使用固定主线 `a566bb5b3b023cc4cea5188fc498f74fb6e04258`。先校验已有工件，原件入口见 `HANDOFF.json`。

在原 M6 工作树执行以下命令。重新展开使用新的空目录。现用受测源码及登记目录下的原件都可保持只读。

```powershell
$v = Resolve-Path 'verification/m6_plugin_local_refine_entry_021'
$raw = 'D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021'
$candidate = 'D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-rebuilt'
New-Item -ItemType Directory $candidate
tar -xf "$raw/candidate/base.tar" -C $candidate
Push-Location $candidate
git -c core.autocrlf=false -c core.whitespace=cr-at-eol apply --whitespace=nowarn "$v/PRODUCT.patch"
Pop-Location
python -B "$v/seal021.py"
```

原始归档的 Git 路径、实际源码摘要、Blender、add-on 与隔离启动命令均有收据。仓库自身也能重新产生 `base.tar`。在固定主线用 `git archive --format=tar` 取 `human_eye_plugin`、`human_eye_module1_operators`、`README.md`、`pyproject.toml` 及 `runtime_identity.py` 中的七个根 Python 模块。应用补丁后，文件摘要应等于 `candidate/PATCH_REPRODUCTION.json`。也可在这份隔离候选中按 `pyproject.toml` 打包。当前实际验收的是源码运行副本。

`run021.py` 驱动实际 `python -m human_eye_plugin.production_server --config ...` 的 stdio，并以标准 add-on 私有端口连接普通 Blender。以整个已封存运行根的可用副本为环境，用新 generation 跑 `python -B run021.py primary_NNN`。输出与源分别由候选主动配置到独占工程目录。控制用 `--case fail` 或 `--case unknown`，对应 `--fixture-code` 指向 `contact_controls/owned_fail_fixture.py` 或 `owned_unknown_fixture.py`。这两个文件仅设置物理障碍，提交与撤回均由正常工具执行。

`fixture_reopen.py delivery` 用原生后台 Blender 重开选稿，要传新的 `--label`、同一实际提交回包及普通 GUI 的 PID。单独读取标准成品时，也可以在 Blender 打开 `lift-keep-001.blend`，在数据属性的 Shape Keys 中查看 `Human Eye · Local Lift` 权重。生产 `review` 输出数据核验。普通 `human_eye_scene_observe` 对相同已登记原面带图读取当前生效版。正式前后固定相机图位于独立重开的工件目录。
