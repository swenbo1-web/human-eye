# 如何核验这项研究

[研究结论](REPORT.md) · [原始汇总与指纹](RESULTS.json) · [15 份冻结输入](LOCKS.json)

所有命令以仓库根目录为工作目录，使用 PowerShell。最小复算只用 Python 3.12 标准库，不连接 Blender、不修改文件、不访问网络。先运行这一档。

```powershell
$study = (Resolve-Path -LiteralPath 'verification/m6_surface_ambiguity').Path
python -ISB "$study/verify.py"
python -ISB "$study/pins.py"
python -ISB "$study/replay.py"
# 只看固定复查点周围的连续范围时，可单独运行下一行
python -ISB "$study/patch_check.py"
```

[verify.py](verify.py) 先按 [EVIDENCE.json](EVIDENCE.json) 核对本目录研究文件。它依赖当前 Git 提交的可信度，只检查清单内的文件。拥有此轮私有原件的操作者可以另用 `--raw` 指向保存 RAW_INVENTORY.json 的本轮根目录，重新核验所有归档文件。不会执行文件里的代码。未提供本机归档时 raw 输出为空。

pins.py 预期为 15 份锁、223 项源码校验、52 个不同受锁文件。其余研究脚本及说明以所在 Git 提交为准。锁是本地复现实验记录，没有第三方时间戳。

* [replay.py](replay.py) 检查单三角反例、原划分面积下界、细分原生端点读回、法线必要下界、一个滑杆边界、五站同值反例、连续范围、只读说明和 144 个网格的选择。它不会重跑优化器或签发任何票据。
* [profile.json](profile.json) 含匿名合成例的局部数组和主点、原连续点、舍入点的数字。[check_profile.py](check_profile.py) 只核局部。[visible_region.py](visible_region.py) 另重建三份完整网格，核实与原生采集相同的 3,591 点单精度位置和 6,944 面次序，再核闭方块的六个完整投影。不同平台若三角函数的舍入不一致会拒绝，不能跳过摘要检查。
* [patch_check.py](patch_check.py) 额外重算跨面界、细分不变性与完整投影，核 [EFFECT.json](EFFECT.json) 里 10 份说明的状态及同一例的数值。预计闭方形边长为 10 与 6 像素，6 个投影共检查 291,606 对。后面完整复验中的 [effect_check.py](effect_check.py) 才会从新收据通过宿主复验重新生成这些说明。
* [trials.json](trials.json) 只保存满量时各键相对同一个共同方案的逐点整数差和已计分列。每格为 2⁻²⁶ 米。原八次激活与回零通过后才提取。标准库检查重建坐标差、路由、双密度一致性和主问恢复数。RMS 与未列目标为存档列的计数，须在完整一档重建目标与重开键才可独立重算其来源。
* 没有实装环境时可直接看 [bound.json](bound.json)、[capture.json](capture.json) 与 [witness.json](witness.json)。保存的数值是受限分析输入。用户原件、原始私有会话、完整网格资产、程序依赖与中间存盘文件不随 Git 提交。

## 完整复验的环境

本机实测 CPython 3.12.16、NumPy 2.3.5、HiGHS 1.14.0、Pillow 13.0.0、Windows x64、Blender 5.2.1 LTS 9e2066aef7ef。用专用虚拟环境。PowerShell 变量 $blender 指向独立的可执行文件。以下脚本只用于新建研究目录。路径不可取现有项目目录、用户模型或旧收据。每个运行目录须尚不存在。存档路径、时间、压缩字节、随机会话身份和进程号没有跨机相等要求。不得关掉 Python 断言。新生成的私有 JSON 可能包含本机绝对路径。

```powershell
$study = (Resolve-Path -LiteralPath 'verification/m6_surface_ambiguity').Path
$scratch = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N')))).FullName
python -m venv "$scratch/env"
$py = "$scratch/env/Scripts/python.exe"
& $py -m pip install --no-cache-dir -r "$study/requirements.txt"
& $py -ISB "$study/pins.py" --out "$scratch/locks"
& $py -IB -m unittest discover -s $study -p 'test_*.py'
$blender = (Get-Command blender.exe -CommandType Application).Source
```

如环境未设置 blender.exe 搜索路径，请使用它的真实绝对路径。只做数值核验时无需这一步。原 113 至 116 回归各在新解释器中发现对应 M6 验证目录的 test*.py，共 26、37、19、11 项。新测试另列。各类数量不可作为同一个成功率。

## 最有用的两组复跑

### 五站与历史

```powershell
& $py -IB "$study/host_lab.py" $blender "$scratch/lab"
& $py -IB "$study/host_audit.py" "$scratch/lab"
& $py -IB "$study/off_axis.py" "$scratch/lab/deployment.json" "$scratch/off"
$record = & $py -IB "$study/contrast.py" "$scratch/off" "$scratch/probe" | ConvertFrom-Json
foreach ($case in 'current','target','low') {
    & $py -IB "$study/follow.py" $record.path $record.sha256 $case "$scratch/probe/$case"
    if ($LASTEXITCODE) { throw $case }
}
& $py -IB "$study/observed.py" "$scratch/off" "$scratch/probe" "$scratch/local-profile.json"
& $py -IB "$study/effect_check.py" "$scratch/lab" "$scratch/off" "$scratch/new-note.json"
```

[host_lab.py](host_lab.py) 用本仓库 [116 原构建器](../m6_evidence_brief_116/build_kit.py) 重建本地包。比对 ZIP 与 KIT 两项后才解包、独立安装并准备全新输入。只运行受控的后台 Blender。显式使用 116 所支持的 v3 中央选择，按规定当前稿和参照进入原始入口。该流程没有安装到正式工作区。两组各七场，线外附加三场，每场重新领凭据。observed.py 核真实收发、关闭状态、完整网格射线及重心。effect_check.py 读取两组原收据，在内存里交叉验证 10 组比较，不启动新的宿主。当场的比较锁须从本次 stdout 取得。文件摘要含当次运行的会话信息，只比较新的几何、位置、状态和数值。

### 选择与实际坐标

```powershell
& $py -IB "$study/recovery.py" $blender "$scratch/rev" --repeat "$scratch/locks/rev01.json"
& $py -ISB "$study/extract_trials.py" "$scratch/rev" "$scratch/readback.json"
Get-FileHash -Algorithm SHA256 -LiteralPath "$scratch/readback.json","$study/trials.json"
```

预期 144 条，零丢失。相同机器、求解器、依赖和输入下二次完整计算的六批重开数组与压缩账本逐字节相同。跨平台若不同，先对照各自的 PREPARED、VERIFIED、open 与 RESULT 数据，不能仅凭机器尾数给结论。

## 各项额外复验

以下各块按依赖顺序执行。重复计分不扩大实验分母。用于辅助运算的原料与预期负例分别见对应的同名说明。

```powershell
& $py -IB "$study/baseline.py"
& $py -IB "$study/sweep.py" 3386642410 "$scratch/sweep"
& $py -IB "$study/transfer.py" "$scratch/transfer" --repeat "$scratch/locks/transfer01.json"
& $py -IB "$study/secant_cases.py" "$scratch/transfer" "$scratch/secants"
& $py -IB "$study/make_bound.py" "$scratch/lab" "$scratch/generated-bound.json"
& $py -ISB "$study/certificate.py" "$scratch/generated-bound.json"
& $py -IB "$study/carrier.py" $blender "$scratch/carrier"
& $py -IB "$study/view_check.py" "$scratch/lab" "$scratch/carrier/CAPTURE.json"
```

[scan.py](scan.py) 的单独几何压力测试接受一个只含既有公开输入的目录。两项的下载源、原页面和字节摘要在 [sources.json](sources.json)。按 name 字段加 .glb 命名，代码仅解析网格。来源为 Smithsonian 3D 的 [Mauritia arabica](https://3d-api.si.edu/voyager/3d_package:002a4762-cc95-4bae-b129-fc75b71dc683) 与 [Barycypraea teulerei](https://3d-api.si.edu/voyager/3d_package:002b9110-8388-4820-80c9-6363030943ce)。不需要这些文件即可复算其他实验。

```powershell
& $py -IB "$study/answer_risk.py" "$scratch/risk" --repeat "$scratch/locks/answer01.json"
& $py -IB "$study/conditional_cases.py" "$scratch/c" --repeat "$scratch/locks/conditional01.json"
& $py -IB "$study/combined_cases.py" "$scratch/reanalyse" --source "$scratch/c" --repeat "$scratch/locks/bothDev01.json"
& $py -IB "$study/combined_cases.py" "$scratch/combined" --repeat "$scratch/locks/bothFresh01.json"
& $py -IB "$study/confirm.py" "$scratch/rescue" --failed "$scratch/combined" --repeat "$scratch/locks/bothRescue01.json"
& $py -IB "$study/confirm.py" "$scratch/confirm" --repeat "$scratch/locks/confirm01.json"
& $py -IB "$study/question_cases.py" "$scratch/ask" --repeat "$scratch/locks/ask01.json"
& $py -IB "$study/action_cases.py" $blender "$scratch/act" --repeat "$scratch/locks/act01.json"
```

combined 原批有 143/144 有效。单例重算仅针对首批失败行。若其他数值环境没有重现同一失败，不应伪造行使恢复命令成功。独立确认组使用新种子。

```powershell
& $py -IB "$study/native.py" $blender "$scratch/native"
& $py -IB "$study/materialize.py" "$scratch/n" $blender --repeat "$scratch/locks/nlab01.json"
& $py -IB "$study/reserves.py" "$scratch/reserve" $blender --repeat "$scratch/locks/reserveFresh01.json"
& $py -IB "$study/weight_audit.py" "$scratch/reserve" $blender
& $py -IB "$study/interval_cases.py" "$scratch/interval" --fresh $blender --repeat "$scratch/locks/bandFresh01.json"
& $py -IB "$study/event_cases.py" "$scratch/interval/files" "$scratch/events" $blender
& $py -IB "$study/edge_audit.py" "$scratch/interval/files" "$scratch/events" "$scratch/edges" $blender
```

程序只为分析新生成的数据设计。不要把持久票据、用户生产模型或任意外部 JSON 当作可信输入。头一次投影复算曾写错 y 方向偏置，完整数组哈希识别并纠正了该错误。首份直接编码、首个基底权重守卫、边界统计脚本旧相对路径和组合求解首次失败均保留在私有研究目录，详细说明见各阶段约定与汇总。本轮已保留失败、运行指纹与复核记录。删除临时件的操作受到自动审批限制，实际未删除文件。本机只做了可逆无损压缩，已复核文件摘要。
