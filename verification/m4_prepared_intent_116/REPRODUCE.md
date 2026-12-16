# 复算与重新实验

## 无需原始网格的公开核算

在本仓库根目录使用 Python 3.11 或更新版本。以下首条命令使用标准库，核每件已发布的带符号位移、峰值、三种条件、工作量与配对增减。不同来源的覆盖分列。第二条是原便携回归，需要已安装项目测试依赖的解释器。

```powershell
$study = 'verification/m4_prepared_intent_116'
python -IB "$study/summarize.py" "$study/SCORE.json" "$study/SUMMARY.json"
python -IB verification/run_portable_tests.py
```

公开表不能复原未分发的源照片、现场进程或全网格首交。`SCORE.json` 是原始评分对象的缩进副本。`BOUNDARY.json` 和 `SCOPE.json` 分别是拒绝件和开发接线的派生核验。实验路径绑定到各自原始机器。完整原件留在本地，不能用摘要替换原收发，也不把模板对话当作助手表现。

## 单独构建与验证

运行字节来自 `c846298222affc7c499b67d480fd5590790437ab`。本批使用 `9.7.2+m4m6prepared116.r1`，组件源摘要 `39469d2d8fb417d36737641e5ca91ff1a97f9ecc92d6a0aae69df4d4757d26fa`。wheel 摘要 `4f011d686e6c8f5e173c53b95f6c414d19c6efd601f549cbdecebd93852ba1a9`，KIT.json 摘要 `0e60e51292ac135158140ad11915903c4f7378612d2e2c341284295208b322d9`。按[原包说明](../m4_m6_current_point_113/KIT.md)使用隔离副本。不要覆盖已有安装、正式登记或用户文件。

`verify_package.py` 读取一个独立构建目录，含 `build/INSTALL.json`、`PACKAGE.json`、唯一压缩包、解压到 `kit` 的内容和 `installed/INSTALL.json`。它从 Git 对象库取出该版本所有运行与宿主文件，逐项与 wheel、ZIP 和两个安装目录复核。需要完整本地仓库及上述文件。

```powershell
python -IB "$study/verify_package.py" "$root/package" c846298222affc7c499b67d480fd5590790437ab
```

## 原保管侧复核

`$root` 是本批已封存的私有根目录。选择研究的原预注册文件和实测分别绑定以下摘要。只运行比对，不启动 Blender。

| 记录 | SHA-256 |
| --- | --- |
| PROTOCOL | 42404fc13b398daffbbf83d59595f5c6a1475a23574fa012009e59a5e4e87306 |
| FROZEN | e778fde706670f3a27058c5192118697f4ae94856c9258f624fac6ff86781ed9 |
| AGENT_LOCK | d004784f8bd2af8a78400a8f4f0584b875e205b24814b8b80e1fa1bc4bbbfdc6 |
| V2_LOCK | 56fab2d62ebf781908de74bd5044a4fc45c93962d04bc622a1066f576e60d08e |
| DESIGNATED_LOCK | dfcaf76887b889f4992995ff04e9ef415ad84af7a665f9885153cb78cb0fd154 |
| SCORED | 01360033aa0ec2b60eb980381e76c71382297459d173062278576b3aecfc77d7 |

```powershell
python -IB "$study/profile_boundary.py" $root "$study/BOUNDARY.json"
python -IB "$study/scope_audit.py" $root "$study/SCOPE.json"
```

完整 `audit.study(root, frozen_sha, final_lock_sha)` 会核对所有原版本依赖，比较已存在的独核结果。运行于生成回执时的绝对路径，测试脚本版本为 `f151e6e3d6f4f5fb0762d0c2f4e648682099a916`。只调用该函数并比较返回对象，不要向已封存目录重写 `SCORED.json`。上一批复算另按 `4df1749fbcf62aaf9c6d692b2840ca4f11602425` 及其保留的早期实验文件版本。两次方法的同名脚本不应混用。

## 新的隔离实验

如有自有研究网格、可信 Blender 和授权，可在全新私有目录另做，所有摘要由新注册产生。不要复开前述原件。

1. `trial.py ROOT lock` 在新的目录锁定方案、安装、依赖与字节。`make_pairs.py ROOT/study SCANS BLENDER INSTALL study` 从 114 的目录结构校验八份来源输入。需要以 `83ebafbd63ed89eb9e1b58b5b553a6c112c9c489` 的登记代码为基础，并有实验使用的 28,000 面缩减版本、来源摘要和准入信息。每次都重新随机生成，不能按旧成绩挑位置。已见过的来源不叫未见模型。
2. `trial.py ROOT freeze PROTOCOL_SHA` 锁定所有新输入。`trial.py ROOT agent FROZEN_SHA` 运行第一组。由受信宿主按每件 `interaction/QUESTION.json` 交付原问题和已登记 PNG，外部回答只可来自该次询问。约束对象按 JSON 保存，单条纯文本在示例通道包装为 JSON 字符串。原子写入 `ANSWER.json`。该文件通道只用于本地试验。
3. 在前组结束且已核验后，依次以 `v2`、`designated` 替换 `agent`。`audit.py ROOT FROZEN_SHA DESIGNATED_LOCK_SHA` 首次独立评分。新输入的统计摘要只能解释该批。这里收到的 `format` 字段表示适配器，不能当作外部模型身份。
4. 独立开发对照只使用 `scope_inputs.py ROOT/scope BLENDER INSTALL` 生成的新解析面，不需要任何研究扫描。`INSTALL` 为隔离安装的 `installed/INSTALL.json`。`scope_control.py ROOT NAME KIT_SHA CASES_SHA DESIGNATIONS_SHA` 中的 NAME 依次取 `locate`、`toward`、`away`、`relocated`、`limited`、`bad_digest`、`skip`。对每个条件开新只读实例，保留全部退出。最后用 `scope_audit.py ROOT NEW_REPORT` 检查场景、原图、双视站点及试算范围。测试限额只适用于这些新建曲面。
5. 所有以上 Python 命令使用 `python -IB`。构建工具、原始宿主和复算脚本各有不同职责。不要把文件、哈希、端口、限额或测试回执作为工具参数交给通用模型。
