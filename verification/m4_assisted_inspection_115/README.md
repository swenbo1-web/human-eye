# 联合 115 的复核入口

[报告](REPORT.md)给出范围、结论和限制。[使用手册](../m4_m6_current_point_113/KIT.md)说明宿主如何为同一个登记框提供原图、接收一次选择并调用 M6 取数。宿主自己管理 Blender、隔离安装、权限和进程。以下命令从联合分支仓库根目录运行。公开汇总无须访问 Blender。

## 复算公开数字

使用 Python 3.11 或更高版本。在可信提交上执行下列命令。若已有联合 ZIP，可把它的路径附在命令后，按同一份 [DELIVERY.json](DELIVERY.json) 核对整个归档和各成员。

```powershell
python -IB verification/m4_assisted_inspection_115/check_report.py
```

脚本从 [RESULT.json](RESULT.json) 的实际顶点峰值和各站有符号差重新计算命中，按 [NUMBERS.json](NUMBERS.json) 复算主点、站距与弦差，核对相邻站的面号、读数边界、参照试算和费用分母。无需 NumPy。公开文件仅含开发件数值和摘要，不能借此还原来源、取得会话票或证明几何首交。

## 从联合源码重建

要求源码树干净且完整，Python 隔离模式可导入 NumPy 2 和 Pillow 10 或更高版本，已装 pip。使用 PowerShell 7。下例的 `$home115` 为新建目录，归档和安装凭据只写入该目录。运行前确认当前目录是物理工作树根，避免把链接路径写进凭据。每个程序成功才进行下一步。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$repo = (python -IB -c 'from pathlib import Path; print(Path.cwd().resolve())')
$home115 = Join-Path ([IO.Path]::GetTempPath()) ("human-eye-115-" + [guid]::NewGuid().ToString('N'))
$p = Join-Path $home115 'joint-r1'
New-Item -Path $p -ItemType Directory | Out-Null
$v = 'verification/m4_assisted_inspection_115'
$kit = 'verification/m4_m6_current_point_113'
$pub = Get-Content -LiteralPath "$v/DELIVERY.json" -Raw | ConvertFrom-Json
$zip = Join-Path $p $pub.bundle.archive
$commit = git rev-parse HEAD
python -IB verification/m4_m6_reference_observation_112/build.py $repo "$p/build" $commit
python -IB "$kit/package_owner.py" "$p/build/INSTALL.json" $zip | Set-Content "$p/PACKAGE.json" -Encoding utf8
python -IB "$v/check_report.py" $zip
Expand-Archive -LiteralPath $zip -DestinationPath "$p/kit"
python -IB "$p/kit/setup_owner.py" $pub.bundle.kit_sha256 "$p/installed" | Set-Content "$p/INSTALL_PIN.json" -Encoding utf8
```

本次归档在 `5fb5f6f099ede37d61d4e6801d9e928afd1be3c0` 生成，后续联合提交只增加测试和报告。原构建使用 Windows、Python 3.12。若压缩库或本地源文件字节不同，原 SHA 校验应中止，单独审查新构建。不要沿用历史安装票。构建临时目录与交付安装独立。

## 在新开发件上走同一程序

可选步骤需要隔离 Blender。本轮使用 Blender 5.2。新输入由系统随机源产生，分数应独立计数。下例接续前一段，令 `$blender` 为本机 Blender 可执行文件的绝对路径。每一件仅使用当前稿。不给选位者提供生成参数、未改底面或任何其他文件。

```powershell
python -IB "$v/make_cases.py" "$home115/inputs" $blender "$p/installed/INSTALL.json"
$method = python -IB "$v/score.py" $home115 freeze | ConvertFrom-Json
$ix = Join-Path $home115 'inputs/CASES.json'
$cases = (Get-FileHash -LiteralPath $ix -Algorithm SHA256).Hash.ToLowerInvariant()
```

先按 V1 至 V8 顺序令 `$arm` 为 `live`，再独立按相同次序令其为 `v2`。下列命令每次处理一件，`$name` 为当前编号。每窗材料须独立复核。若运行或复核出错，保留原件和失败，勿覆盖、自动换题或用中心替答。

```powershell
$out = Join-Path $home115 "trials/$name-$arm"
python -IB "$v/run_one.py" $p $ix $cases $name $arm $out --numbers
python -IB "$kit/check_kit_run.py" "$out/cold" profile | Set-Content "$out/AUDIT.json" -Encoding utf8
```

`live` 下操作端应提前接好交互。等待 `interaction/PROMPT.json` 出现后，把其中的意图、位置表及同目录原图 `FRONT.png` 交给助手。限 53 秒内在同目录原子写入 `ANSWER.json`，UTF-8 无 BOM，只能是 `{"menu_id":"本次菜单摘要","choice":"本次所选字母"}` 或同样结构的 `"skip"`。实际摘要和选项应来自本次菜单。这个文件交互仅供本地验收，产品使用受信的 `owner_session.assisted(choose)` 回调。超时应停止处理，宿主还须给自己的等待逻辑设限。

在全部 `live` 结果写完、任何 `v2` 开始前执行第一行。全部 `v2` 完成后再执行其余行。保留原始输出的三个摘要用于后续复算。

```powershell
$choice = python -IB "$v/score.py" $home115 seal live $method.sha256 | ConvertFrom-Json
$center = python -IB "$v/score.py" $home115 seal v2 $method.sha256 | ConvertFrom-Json
python -IB "$v/score.py" $home115 $method.sha256 $choice.sha256 $center.sha256
python -IB "$v/score.py" $home115 verify $method.sha256 $choice.sha256 $center.sha256
$score = (Get-FileHash -LiteralPath "$home115/trials/SCORE.json").Hash.ToLowerInvariant()
python -IB "$v/opportunity.py" $home115 $score
```

`score.py verify` 只读核对封存回复、同场身份、首层、截线、原生复量和有符号差。原试验的锁在宿主交互中生成，新增 `freeze` 入口按同一字段整理，已用原锁时间验证逐字段一致。机会枚举在封存后进行，只计正面几何。`reference_readback.py` 仅可用于 M6 管理员另行签发的同批数字文件，公开复核可直接使用 [M6_NUMERIC_AUDIT.json](M6_NUMERIC_AUDIT.json)。
