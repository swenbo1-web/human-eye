# Human Eye 114 · M4 与 M6 联合只读量测

用户指出登记正脸图上的区域。宿主可以选择测量框中心，或沿用已有的起伏选点策略。M4 核查主点的两视可见性与正脸连续截线。M6 另领当前登记图、按同一连续像素复量，再从原始表面取邻域证据。没有可信历史时，修复方向、范围和移动量保持未知。

**适用范围**　一个已独立登记的静态三角网格、已保存的正脸和斜视正交原图以及独占副本。最多 16,384 个顶点和 32,768 个三角面。此版本用于隔离宿主，不更改默认工具目录、桌面配置或主线。M4 的点、来源票或上下文判断都不传递写入权限。

- [选择依据及风险](REPORT.md) · [正式三组实验](https://github.com/swenbo1-web/human-eye/blob/83ebafbd63ed89eb9e1b58b5b553a6c112c9c489/verification/m4_m6_reference_value_114/REPORT.md) · [揭晓后的距离分层](ALIGNMENT.json)
- [部署与登记字段](../m4_m6_current_point_113/KIT.md) · [同场调用器](../m4_m6_current_point_113/owner_session.py) · [M6 只读入口](../../human_eye_plugin/reference_owner.py)
- [组合包逐窗指标与摘要](DELIVERY.json) · [原件复核器](verify_delivery.py)

## 怎样选择

已圈定要测的位置时，宿主登记时选择 `horizontal_center`。量测覆盖框中心和左右各两站，站距为框宽的 1/13。需要验证邻近证据时，应在发起前选定五站。只核一个点时可以省去四组下游领图和复量。没有明确的中心意图时保留原自动选点。失败后不移向附近，不挪用旧票。

正式比较使用 8 个扫描和 64 个受控改件。相邻两站都落在足量变化上的次数为原方法 8 次、固定中心 18 次。两种密度都命中的配对为 2/32 和 8/32。事后分析发现，固定中心的 18 次命中均来自靠近中线的 24 份。外围 40 份固定中心没有相邻命中，原方法仍有 6 次。两组采样点的事后并集需两次机会。试验未证明自主识别或未知模型泛化的提升。

## 联合包使用

本分支取 [M4 的 R2](https://github.com/swenbo1-web/human-eye/commit/46a22cb5d3581eb0aa249260681d6ee011a9fefc) 和 [M6 的 114](https://github.com/swenbo1-web/human-eye/commit/f46609395caf8e109714419f397b07eeeb02b940)。两个分支都从同一 113 组合版出发。合并仅需选择组合版本串。M6 六个新模块的内容和M4 两个运行模块都保持各自原样。

组合运行提交为 `0ca05f8939f0db7398388c2370059b04f678bcb9`，版本为 `9.7.2+m4m6joint114.r1`。从本目录的 [DELIVERY.json](DELIVERY.json) 独立取得联合包 `joint.zip_sha256` 和 `joint.kit_sha256`。校验并解压后按 [安装说明](../m4_m6_current_point_113/KIT.md) 离线建立全新目录。保留安装收据和原解压目录。需要自行构建时，在干净检出根目录、Python 3.11 以上、独立空目标下执行下列命令。请使用 Git 检出的真实路径，避免 Windows 目录别名。

```powershell
$checkout = python -IB -c "from pathlib import Path; print(Path.cwd().resolve())"
$commit = git rev-parse HEAD
python -IB verification/m4_m6_reference_observation_112/build.py $checkout $newBuildDir $commit
python -IB verification/m4_m6_current_point_113/package_owner.py (Join-Path $newBuildDir INSTALL.json) $newZip
```

以下接线适用于已经核验的组合包。使用独立 `python -IB` 进程。路径、登记、服务端口、当前文件和是否复量邻站都由宿主掌握。外部仅提供 `box`，使用左上原点的整数半开区域。不要向模型暴露任意路径或可执行参数。

```python
import sys
sys.path.insert(0, str(verified_kit_directory))
from commission_current import commission
import owner_session

binding = commission(private_registration, current, capture=capture_pin,
                     closed=closed_pin, installation=install_pin,
                     focus_policy="horizontal_center")
work = owner_session.stage_workspace(binding, private_workspace)
# 在独占 Blender 中打开 work["path"]，由宿主取得该进程的回环端口。
# 在导入组合包前，从可信安装凭据核对 wheel、源码与实装目录。
sys.path.insert(0, str(verified_site_packages))
from human_eye_plugin.reference_owner import review_region

summary = review_region(owner_session=owner_session, binding_pin=binding,
                        workspace=private_workspace, host_port=port,
                        region_xyxy_px=box, include_profile=True, paired=None)
```

`review_region` 自行调用一次 `owner_session.review`。同一次提交不要再调用后者。每个工作目录只用一次，结束后由宿主关闭自己的 Blender。未选出可证点时 M6 业务量为零。当前复量与上下文判断分别见私有目录的 `PROFILE.json` 和 `CONTEXT.json`，紧凑结果见 `REGION.json`。上下文可能不确定，即使几何量测成功也不能判为健康。另有明确登记的历史、意图和可核范围时，才由可信侧按 [M6 受限试算说明](../m6_reference_surface_114/PAIRED.md) 另行研究。

## 联装验收

以下是交付包在已见开发件上的独立新进程验收，未计入正式 80 份输入。新工作副本只读，M4 使用独立解释器，M6 使用同一安装的进程内 MCP，双方连接同一隔离 Blender。无付费模型、历史读取或实际编辑。五窗分别正常关闭。

| 用途 | M4 调用 | M6 调用 | 两视首层复算 | 关闭全窗 |
|---|---:|---:|---:|---:|
| 中心五站 | 2 | 10 | 10 | 5.518 s |
| 中心单点 | 2 | 2 | 2 | 4.495 s |
| 旧策略五站 | 2 | 10 | 10 | 4.879 s |
| 平面中心量测 | 2 | 10 | 10 | 3.860 s |
| 同一平面旧策略未知 | 2 | 0 | 0 | 3.120 s |

三个对应控制与独立包的主点和量值逐字段一致，每个窗口的实景绑定独立签发。平面中心得到两项零弦高，邻域因独立面不足保留未知，原选点则未提名。五窗均未生成修改建议。时长为开发诊断，不能据此推算通用速度。

**独立下游对照**　在 M6 自有解析件上，三个不同会话由同一当前表面得出五个相同的点。无参照时判断不确定。指定两份相反的构造参照，主点当前减参照分别约为 +0.7747045 和 −0.7747045 mm。两种受限估计只能部分接近，按登记轴向差的 12/64 做只读试算，均未写入。此处只引用 M6 独立封存的单文件复核结果，摘要载于指标文件。这一对照用于说明为何需要指定参照，不能拿来证明真实修复能力。

## 回归与封存

便携测试原始记录均保留。M4 独立包有一次临时日志清理的共享占用错误，处理及范围见 [报告](REPORT.md)。组合包有一次测试在绑定模拟器时先耗尽 10 毫秒。已将绑定过期、进入模拟调用后过期拆开，后者仍由真实计时器和 30 毫秒阻塞验证。两个情形均禁止返回迟到结果。未修改产品超时或交付 wheel。联合包最终跑了 3,612 项，3,594 项通过、18 项跳过。独立包跑了 3,574 项，3,556 项通过、18 项跳过。逐项摘要见 [DELIVERY.json](DELIVERY.json)。

仅提交代码、数字和摘要。两次构建的临时安装已清除，正式验收使用的独立安装和交付 ZIP 保留。受控副本按关闭后的相同内容去重，全部原路径、原文件摘要以及独立登记原件均保留。外部无法仅凭仓库重建本次私有输入。
