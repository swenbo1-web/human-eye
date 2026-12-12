# 102 普通插件工程验收

本目录复用 094 的隔离 Blender GUI 与插件 stdio、099 的旧客户端、100 的中性读回和 101 的保护选择。App 和自然会话另计。约定参见规划提交 `a2fcc65b8cd81d639a759a651850b043c786b65e`。工程原件根为 [M6-PLUGIN-DENSE-SKIN-COLOUR-102](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102)，下文的路径均相对此根。

- 对照 A 使用 `144c8cc57dbdebe6d6ad38fcdd9634f6c7308291`，候选 B 使用 `d7d28cba91a62028533f7d145571360552fa2724`。各自的 `product_A/PRODUCT.json` 和 `product_B/PRODUCT.json` 登记普通产品源。B 从第一份试笔到最后一项控制没有切换。
- [逐项收据](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/ORDINARY_102.json) SHA-256 为 `7ce951d40c9f541703e37041ed33e6658fba3201c54c36bb2682d4b21bcaa7dc`。每窗在 `engineering/<代号>/<场景>/` 留存 ARMED、RESULT、按阶段命名的原请求和回包、`production/TX.jsonl`、`production/RX.jsonl`、`production/CLOSED.json` 和 `native/GUI_CLOSED.json`。读屏、写入、图片链接、独立进程重开及接收字节分别有据。
- [保存件](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/b_save_001/texture/delivery/lift-colour-8af37f4c92985919edbcfa7c.blend) 为 55,460,384 字节，SHA-256 为 `603e48b1b198cbb5b809d951022fd1416eb0d096cdcd479ea663c6802839dd3c`。同一稿可打开 [正脸修前](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/5548c8c89af921c79e17be1bd7a6889936a646cdabfa66a838d644a7ffb6388c/front-before.png)、[正脸试后](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/5548c8c89af921c79e17be1bd7a6889936a646cdabfa66a838d644a7ffb6388c/front-preview.png)、[斜侧修前](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/5548c8c89af921c79e17be1bd7a6889936a646cdabfa66a838d644a7ffb6388c/target-angle-before.png)、[斜侧试后](/D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/5548c8c89af921c79e17be1bd7a6889936a646cdabfa66a838d644a7ffb6388c/target-angle-preview.png)。

## 真实断点与恢复

首个本地驱动在打开 GUI 之前读取不到旧 094 所需的斜侧粗框。首次写入驱动错误收据时目录尚未建立，两项均记在 `engineering/BOOTSTRAP_001.json`。将粗框设为两张照片各自的完整 1440 × 1440，许可与业务选区保持分离。A 普通入口使用的真实 175 面中有 15 个编号至少为 100000，最大编号 219259。生产服务在读取登记时直接以 `local_refine_colour_trusted_scope_required` 退出，见 `a_002/texture/production/STDERR.txt`。退出码 2，启动后无业务请求。旧驱动要求所有退出码均为零，故 RESULT 的最后一条异常来自关闭断言。GUI 与 stdio 均已回收。A 没有实际审阅或写入数据。

B 使用原两机位正脸框 [970,538,1032,601)，同组使用相同损伤和同源登记。主体共 300,000 张面，4096² 图，局部授权 175 面。两份独立试笔在中性比较后各显式选择 `material_and_improvement`。预测与实稿的两张试后 PNG 字节分别相同，审阅使用同一试稿的四张原图。撤回前由独立核对程序保存当前副本，仅作检验。产品撤回后原生读取与笔前完全相同，没有另存文件。

## 工程结果

下表标识均在 `engineering` 下。除斜体说明的场景外，子目录均为 `texture`。各项成本包含服务启动、核验与回收，按真实并发环境给出。

|代号|动作和场景|真实结论|业务数|整窗秒|
|---|---|---|---:|---:|
|a_002|A 入口|拒绝配置|0|4.262|
|b_save_001|save|194 纹素，另存、重开、复读同一件|8|121.570|
|b_revert_001|revert|194 纹素，精确撤回|7|130.563|
|b_strict_001|strict|严格条件写前拒绝，额度保留|4|79.233|
|b_lock_001|protection|选严格后旧票、缺省、显式假、换框和换照片均不可绕过|12|109.455|
|b_ticket_001|ticket|旧客户端及旧比较票、无选择、伪造、错源、错会话全部拒绝，新比较可再次选择|14|123.663|
|b_legacy_001|legacy|旧客户端单独进入，194 纹素，实稿四图与撤回|6|88.855|
|b_stale_001|stale|真实改灯后旧选框与旧票均拒，外改保持，操作员复位后与原态相同|4|98.665|
|b_healthy_001|guard *healthy*|健康、无合格提议|2|14.593|
|b_missing_001|guard，missing|未登记源，旧入口和新入口均停|3|16.568|
|b_uv_001|guard *wrong_uv*|对应面 UV 次序已改变，拒绝|2|14.236|
|b_width_001|guard，oversized|隔离 4097 × 1 图片，无法核定像素格式，原生零写|2|14.183|
|b_fore_read_001|read *foreground*|读到中心纹素局部遮挡，保留 4 处，重复查询未写|3|84.391|
|b_foreground_001|save *foreground*|193 纹素，其余 4 处不动，另存和重开|8|164.658|
|b_shared_001|save *shared*|194 纹素，其他对象仍使用原图，另存和重开|8|166.777|
|b_lee_001|revert，lee|195 纹素，真实试笔与撤回，和 101 固定框逐项一致|7|76.530|

B 在 197 个差异纹素上识别 24 张包围面、605 对、333 个裁片，索引及精算顺序摘要见 FORECAST 的 `footprint.dense_scan`。两视各检查 5,100,000 行包围盒，精确候选分别 822、778，裁剪工作 10,198、9,678。仍按每视 30,000,000 行、12,000 精确候选、200,000 裁剪单位。首层同面但落在邻纹素的 (2311,1385)、(2311,1386)、(2312,1386) 均保留。窄前景另保留 (2305,1386)，普通回包记录前景三角、实际深度和来源面。详见 `fixture/ORDER_001/TRUTH.json` 的独立射线比对，以及 `fixture/E_{save,revert,legacy,shared,foreground,lee}_001/COLD_CHECK.json` 的六份实物重开。

原光下，主正脸变化 220 像素，框内 191、框外 29，框外最大通道差 12/255，斜侧整图变化 241。两视所有变化都靠近同状态参照，原先吻合处新增偏差为零。两视各剩 5 像素不同。严格条件看的是正脸框外每个成图像素，故须停手。Lee 正脸框外改变 363 像素，B 的 `footprint` 和两视 `surround_reference.views` 都与 101 的 `b_pf_001/texture/FORECAST.json` 逐字段一致。

## 真实成本和边界

B 的 90 条业务在原 stdio 上合计发送 30,656 字节、接收 464,584,333 字节，含换行，不含初始化和目录。16 个独立宿主窗口合计 1308.200 秒，存在并发，不代表用户等待。原配置中的单次请求 110 秒、连接 105 秒保持。三个另存过程各有插件启动的独立重开进程，后续复取已验证结果。保存过程和独立 QA 的费用分开。

|主保存槽阶段|业务耗时秒|发送字节|接收字节|
|---|---:|---:|---:|
|图库|3.016|201|7,306,171|
|首次比较|45.909|427|12,189,055|
|同态复读|6.839|427|12,189,047|
|显式试笔|36.533|365|15,663|
|取同稿四图|3.510|294|14,608,629|
|审阅|3.076|264|915|
|保存及核验|8.177|428|9,208|
|复取结果|0.138|246|6,388|

首次比较原生 45.409 秒。其中双图解码 0.649 秒，完整图差和使用者列表 0.133 秒，索引与记账 0.092 秒，精确裁剪投影 0.233 秒，两视可见 0.735 秒，纹素地址检查 0.018 秒，渲染快照 0.290 秒、六图进程 31.338 秒。原生以外差额 0.500 秒包括宿主、序列化和传输，未单独测网络。复读重算真实面和纹素归属，复用六图，新增渲染为零。试笔前图渲染进程 8.341 秒。保存中含核验 4.569 秒，其中新进程运行 4.405 秒。以上子项嵌套在原始业务中。

首次比较及复读分别按约 100 毫秒采样 GUI、服务及其子进程的 Windows 工作集，实测组峰值 2,533,281,792 和 1,351,114,752 字节。全业务另有独立采样，起始相位不同会错开瞬时峰值。A 未进入业务，不报告 A 比较成本或迁移提速。

## 复核与重放

从原工作树以 `python -B` 运行本目录脚本。先核输入和产品清单，复算可执行 `audit102.py --output D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/engineering/ORDINARY_LOCAL_REPLAY.json`，需目标文件不存在且保留源图片和原始记录。实际启动脚本禁止复用旧槽，须另取未存在的代号。

- `stock102.py <新代号>` 复现 A，依赖 `source/primary_001/PUBLIC.json`。
- `stage102.py` 从两个 102 输入与 101 的工程登记绑定 Lee 回归及超限图片。输入文件身份见 `engineering/inputs/PUBLIC.json`。
- `ordinary102.py <新代号> <动作> --commit d7d28cba91a62028533f7d145571360552fa2724 --product product_B` 用上表 B 动作，另以 `--branch` 指定 healthy、wrong_uv、missing、oversized、foreground、shared 或 lee，其余默认 texture。若已清除可再生的运行源码，须先从相同固化产品重建相同入口。
- 日志内主试笔、反例和 Lee 都是操作者的普通请求。模型是否自行选框、收到图、打开和交付以独立自然记录为准。
