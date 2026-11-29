# 007 定向与既有回归

在固定启动器检查安装源码身份后，A 使用隔离安装的 006，B 使用本批的隔离候选。两臂各运行 31 项，其中 12 项是本批定向检查，另 19 项沿原测试文件执行。

定向检查复用现有假 RNA 三角夹具，调用该版本实际的 BlenderSceneHost、LiveSpatialService 和普通 stdio 编码。在同一 stdio 服务中按候选错误的参数发出两种名称查询，验证引号、反斜杠和 Unicode 名称、原显式会话、任务关联、任务指示、展示偏好，以及短入口独立使用默认会话。原失败只有一次已有对象枚举并且没有求值或扩网。重复 ID、歧义名称、未命中、候选不足、范围不合法、换场景与全场扫描各走实际失败分支。合法 ID 在另一个对象恰以该值作名称时仍选原 ID。内存传送的 TCP 固定信封由生产代码实际创建和解析，另外验证错误类型、会话场景、值不匹配或不确定状态限制。真实 Blender 和宿主进程的证据由独立运行提供。

两臂定向各通过 12/12。22 份普通错误回包的原字段一致，三份已确认的为候选增加 correction。三份成功回包的业务和几何字段一致。19 个既有断言中两臂同过 17 项，两个原有失败分别是五工具目录旧断言和只读测试试开未创建的 action state。首次归并将随机临时目录后缀当成变化，原结果保留。按相同调用就地比对，仅对这一条已知旧错误归一该后缀，没有重跑测试。

使用现有私有依赖 Python，以 -I -B -X utf8 顺序执行 `run.py A`、`run.py B --pins <候选 PINS.json>`、`run.py compare` 和 `requalify.py`，如需新归档可给四条同一个未占用 `--dest`。原件在本机 `D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit/attempt_001/`。最终 [同原件复验](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit/attempt_001/REQUALIFIED.json)。
