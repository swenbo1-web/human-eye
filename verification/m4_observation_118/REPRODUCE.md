# M4 118 复核方法

所有脚本位于 `verification/m4_observation_118`，从仓库根目录执行。实测环境为 Windows，Python 3.12，已安装 NumPy、Pillow 与 pip。先用空的绝对目录做隔离工作，保留原文件和当前安装。开发件由脚本创建，无须用户模型、外部模型服务或编辑授权。

## 不使用 Blender

便携测试入口涵盖本次测试。若只运行本次两个模块，可在 Python 能找到工作树模块时使用第二条指令。

```powershell
python -IB -X utf8 verification/run_portable_tests.py
python -B -X utf8 -m unittest verification.m4_observation_118.test_line verification.m4_observation_118.test_session
```

## 从运行提交重建安装包

令 `$runtime` 为运行提交 `02cfb9eb121ec0f9a9597b06a4261fc016d17f0b` 的干净独立工作树绝对路径。令 `$root` 为新建的私有目录，`$blender` 为已验证的 Blender 可执行文件绝对路径。需要当前验证脚本和原始运行提交。下面的构建命令在运行工作树中执行，验证命令在包含报告的工作树中执行。

```powershell
$ErrorActionPreference = 'Stop'
$release = Join-Path $root 'r2'
New-Item -ItemType Directory -Path $release | Out-Null
$commit = '02cfb9eb121ec0f9a9597b06a4261fc016d17f0b'
Push-Location -LiteralPath $runtime
try {
    python -IB -X utf8 verification/m4_m6_reference_observation_112/build.py $runtime "$release/build" $commit
    if ($LASTEXITCODE) { throw 'build failed' }
    python -IB -X utf8 verification/m4_m6_current_point_113/package_owner.py "$release/build/INSTALL.json" "$release/M4-118.zip" | Set-Content -Encoding ascii "$release/PACKAGE.json"
    if ($LASTEXITCODE) { throw 'package failed' }
} finally {
    Pop-Location
}
$manifest = Get-Content -Raw "$release/PACKAGE.json" | ConvertFrom-Json
if ((Get-FileHash -Algorithm SHA256 -LiteralPath "$release/M4-118.zip").Hash -ne $manifest.sha256) { throw 'wrong kit' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory("$release/M4-118.zip","$release/kit")
python -IB -X utf8 "$release/kit/setup_owner.py" $manifest.kit_sha256 "$release/installed" | Set-Content -Encoding ascii "$release/INSTALL_PIN.json"
if ($LASTEXITCODE) { throw 'install failed' }
python -IB -X utf8 verification/m4_prepared_intent_116/verify_package.py $release $commit
if ($LASTEXITCODE) { throw 'package mismatch' }
python -IB -X utf8 verification/m4_observation_118/stress.py "$release/installed/site-packages"
```

`stress.py` 使用种子 410391。按预先指定的深度和位置构造四个区间的正反控制，调用实装的生产选位及连续几何实现，再用独立行列式解法逐段重算。浮点误差和时长不要求跨机完全相等。

## 独立实机复现

下列脚本在同一套安装上运行，直接使用已有的 `review_brief` 消费者。每次只开自己的独立后台 Blender，生成素材时使用工厂初始场景。两条原有业务路径均为只读。脚本内的等待、监听和进程回收有时间上限。

```powershell
$tools = 'verification/m4_observation_118'
python -IB -X utf8 "$tools/make_controls.py" "$root/dev" $blender "$release/installed/INSTALL.json"
if ($LASTEXITCODE) { throw 'capture failed' }
$cases = "$root/dev/CASES.json"
$sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $cases).Hash.ToLowerInvariant()
$slots = "$root/r2_live"
New-Item -ItemType Directory -Path $slots | Out-Null
$matrix = @('control clear center','near near center','behind behind center','front front center',
            'skip clear decline','empty clear empty','offset near offset','plain clear center')
foreach ($item in $matrix) {
    $name, $asset, $choice = $item.Split(' ')
    python -IB -X utf8 "$tools/live.py" $release $cases $sha $asset $choice "$slots/$name"
    if ($LASTEXITCODE) { throw "failed slot $name" }
}
python -IB -X utf8 "$tools/check_live.py" $slots "$root/verified.json" --standalone
if ($LASTEXITCODE) { throw 'audit failed' }
python -IB -X utf8 "$tools/reopen.py" $release "$slots/plain/cold" "$root/reopen"
```

`control` 和 `plain` 都用清晰表面的中心位置，比较同输入的不同冷现场。在本轮已记录的兼容测试中，仅 `control` 使用直接调用。其余七项额外给 `live.py` 传 `--planner`，同时去掉 `check_live.py` 的 `--standalone`。该附加测试依赖已有的本地只读消费者源码对象 `35ffc83c037f88850d6af1bcec0a74698720f4cc`，本分支不分发该对象。没有该对象时运行以上独立方法，可以复核几何、调用计数、跳过和失效，不产生 28 个问答的兼容性成绩。两种方法都不调用语言模型。

## 已封存证据

- `replay.py ARCHIVE NEW_JSON --independent --installed SITE` 仅在已有私有 117 归档的机器上可运行，锁定 `LOCKED.json` 及逐件原文件。只读复算，不重开、不补点。调用者须保证原路径可用。
- `different_reference.py RELEASE OLD_DEV ROOT prepare` 从已有 117 已揭晓的开发来源创建两个额外登记，同一命令的最后一项改为 `neutral`、`first`、`second` 时分别启动新的私有开发对照。每项只在新目录执行一次。已发布数字的复核无需重新启动现场。
- `evidence.py PRIVATE_ROOT NEW_JSON` 复读本次两版安装、现场和汇总，有全套封存文件时使用。先独立检查逐站证据、同一资料重开与参照重投，再对账各类成本。公开的 `EVIDENCE.json` 是这次输出；不含工作路径、原照片、逐面几何和服务凭据。
