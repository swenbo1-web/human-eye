# M4 119 复核方法

所有脚本位于 `verification/m4_reobserve_119`，从仓库根目录执行。实测环境为 Windows，Python 3.12，已安装 NumPy、Pillow 与 pip。先用空的绝对目录做隔离工作，保留原文件和当前安装。开发件由脚本创建，无须用户模型、外部模型服务或编辑授权。

## 不使用 Blender

便携测试入口涵盖本次测试。若只运行本次模块，可在 Python 能找到工作树模块时使用第二条指令。

```powershell
python -IB -X utf8 verification/run_portable_tests.py
python -B -X utf8 -m unittest verification.m4_reobserve_119.test_reobserve
```

## 从运行提交重建安装包

令 `$runtime` 为运行提交 `18d2780955881b83aea16255bf4ef32542cbb64d` 的干净独立工作树绝对路径。令 `$root` 为新建的私有目录，`$blender` 为已验证的 Blender 可执行文件绝对路径。需要当前验证脚本和原始运行提交。下面的构建命令在运行工作树中执行，验证命令在包含报告的工作树中执行。

```powershell
$ErrorActionPreference = 'Stop'
$release = Join-Path $root 'r1'
New-Item -ItemType Directory -Path $release | Out-Null
$commit = '18d2780955881b83aea16255bf4ef32542cbb64d'
Push-Location -LiteralPath $runtime
try {
    python -IB -X utf8 verification/m4_m6_reference_observation_112/build.py $runtime "$release/build" $commit
    if ($LASTEXITCODE) { throw 'build failed' }
    python -IB -X utf8 verification/m4_m6_current_point_113/package_owner.py "$release/build/INSTALL.json" "$release/M4-119.zip" | Set-Content -Encoding ascii "$release/PACKAGE.json"
    if ($LASTEXITCODE) { throw 'package failed' }
} finally {
    Pop-Location
}
$manifest = Get-Content -Raw "$release/PACKAGE.json" | ConvertFrom-Json
if ((Get-FileHash -Algorithm SHA256 -LiteralPath "$release/M4-119.zip").Hash -ne $manifest.sha256) { throw 'wrong kit' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory("$release/M4-119.zip","$release/kit")
python -IB -X utf8 "$release/kit/setup_owner.py" $manifest.kit_sha256 "$release/installed" | Set-Content -Encoding ascii "$release/INSTALL_PIN.json"
if ($LASTEXITCODE) { throw 'install failed' }
python -IB -X utf8 verification/m4_prepared_intent_116/verify_package.py $release $commit | Set-Content -Encoding ascii "$release/VERIFIED.json"
if ($LASTEXITCODE) { throw 'package mismatch' }
$tools = 'verification/m4_reobserve_119'
python -IB -X utf8 "$tools/angles.py" "$release/installed/site-packages" "$root/ANGLED.json"
if ($LASTEXITCODE) { throw 'angle verification failed' }
```

[角度对照](angles.py)从初始种子 119647、119648 生成网格、机位和挡片。第一组逐一构造七向可见与受挡的全部组合。第二组仍特意遮住原斜视的一个或多个站间区间，另按连续方位、半径和大小采样 4–28 个新障碍。两组均改变模型姿态、原斜视方位、倾角与相机滚转。前提未通过的输入保留原因，全部合格输入都用世界坐标行列式逐段复核七向。检查每个固定方向、首个通过方向及每次中途拒绝。计时和不同数值库的浮点末位允许不同。

## 隔离 Blender 开发验证

初版在 Windows 上使用 Blender 5.2.1 LTS。制备与每个观察进程均为测试脚本独占，直接使用预装包中固定的受信入口。需要操作系统允许本机回环。不要连接用户的 Blender。所有输出目录应为新目录，首次资格、预定 12 个对照和四段补充单列。

```powershell
python -IB -X utf8 "$tools/make_controls.py" "$root/dev" $blender "$release/installed/INSTALL.json"
if ($LASTEXITCODE) { throw 'source preparation failed' }
$src = "$root/dev/CASES.json"
$sha = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()
python -IB -X utf8 "$tools/live.py" $release $src $sha narrow C3 "$root/qualification"
if ($LASTEXITCODE) { throw 'qualification failed' }
python -IB -X utf8 "$tools/matrix.py" $release $src $sha "$root/live"
if ($LASTEXITCODE) { throw 'matrix failed' }
python -IB -X utf8 "$tools/supplement.py" "$root/additional" $blender "$release/installed/INSTALL.json"
if ($LASTEXITCODE) { throw 'additional fixture failed' }
$extra = "$root/additional/CASES.json"
$sha2 = (Get-FileHash -LiteralPath $extra -Algorithm SHA256).Hash.ToLowerInvariant()
python -IB -X utf8 "$tools/live.py" $release $extra $sha2 four C3 "$root/four"
if ($LASTEXITCODE) { throw 'additional control failed' }
python -IB -X utf8 "$tools/audit_live.py" $root "$root/FINAL_AUDIT.json"
if ($LASTEXITCODE) { throw 'independent check failed' }
```

矩阵退出成功表示执行及回收正常。另看 `scheduled_outcomes` 与每一项的 `met`。原四挡片对照预期正面清晰，实际正面被挡，按原预期记未达标。补充只改原斜视对应的挡片距离。要单独检查复现件，可在关闭后为 `audit_live.py` 指定新的结果文件，无须重跑现场。原件中的本机路径与摘要需继续对应。

[独立复算](audit_live.py)按本机原始请求和返回重建两级来源、五站和光学证据。原截线与试过的每个机位由 [118 行列式核验](../m4_observation_118/independent.py) 复算。另按每个实际公开像素求交，查原面角序和世界位置误差。结果先后次序、失效拒绝和消息字节再按原始文件核对。该检查不导入产品实现，不执行收发中的程序文本。

## 既有样本

117 的回放只适用于已有该批私人原件和摘要的机器，运行方式见 [118 复验](../m4_observation_118/replay.py)。用本次安装的 site-packages，带 --independent 执行，逐件只去掉 seconds 与 118 R2 比较。新生成的两组角度检查和 14 个冷窗口均不依赖 117 原件。
