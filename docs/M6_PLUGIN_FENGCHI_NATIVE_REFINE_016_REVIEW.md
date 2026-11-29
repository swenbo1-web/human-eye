# 016 复核｜风持右眼精修在哪一步停下

原计划四个模型会话，实际只投了第一格普通 BlenderMCP。模型还在找眼周，实验操作者在发题后 **96.673 秒**将它中止。没有草稿、交付文件或完整 A/B 对照。这格能诊断实际取景和参数使用，无法评判模型的雕刻水平或插件的精修收益。[固定合同](M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_TASK.md) · [独立复算](../verification/m6_plugin_fengchi_native_refine_016_review/RESULTS.json)

## 模型实际收到了什么

| 从发题起 | 实际动作和回包 |
| --- | --- |
| 22.60 秒 | 场景信息查询返回字段错误。工具说明把位置和内容分组列为 `placement`、`contents`，模型把这两个标题当成了字段。实际可传的是 `location`、`size`、`materials` 等。客户端将这条文本错误记为正常完成的工具调用。 |
| 33.41 秒 | 改用合法字段后取得场景信息。随后视口图返回一张 **396×332** 的头肩像，两眼可以定位，眼睑和邻近皮肤层难以区分。从启动该次取图到图片实际到达客户端约 0.09 秒。 |
| 56.71 秒 | 原生 Python 成功读取合并网格、材质分布和坐标范围。模型还在定位，没有写几何。 |
| 73.49 秒 | 选择原场景相机，收到 **1000×562** 的远处全身。工具注明按相机拍到了一个完整对象；这次调用约 0.21 秒。提高输出分辨率没有让眼部占画面更大比例。 |

独立解码了原生服务和实际客户端中的六份工具回包，逐项核对模型回合、工具、参数、图片字节与单调时钟。两张图都是有效的图像输出。客户端报告两端协议版本 7/16；源码显示上述字段拒绝发生在 MCP 服务联系 Blender **之前**，场景相机也确实完成了它收到的请求。这个样本没显示网络传图或 Blender 执行速度是主要耗时。[第一次视口图](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/formal_001_s01/observed_images/frame04_01.png) · [第二次场景相机图](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/formal_001_s01/observed_images/frame06_01.png)

中止的直接原因是副本另存时 Blender 把四张内嵌贴图的备用路径重写回了旧项目目录。真实工具回包还显示了带“眼部对称”和“眼眶皮肤接缝处理”的旧材质名。六个请求和回包中没有打开旧项目、v23 成品或修复脚本的记录。会话首末 11 份原生数组逐字节相同。模型没有得到此格剩余操作时间，所以该格作为操作者中止保留。[正式阶段原件](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/formal_001/OPERATOR_RECHECK_001.json)

## 插件已经做到哪一步

两组在独立 Blender 中均能实际取图、编辑、另存并由另一进程重开。只读观察提供了同尺度的目标眼与参考眼正面和斜侧图，预飞中两次返回的 12 个裁剪、1,321,920 个 RGB 分量逐值匹配，修改后观察使用了新版本。正式模型还没有用到这个入口。[只读观察实际首图](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/preflight_002/B/observer/7552/001/EYE_SHEET.png)

预飞也留下了一个容易误判的细节。将改过的法线通过 Blender 批量 API 手工填回后，所有顶点坐标已恢复，仍有 23,131 条解码后的角法线数值变化。两组独立重算，最大夹角只有 **0.0273°**，超过 0.01° 的只有 40 条；另有 2 条锐边标志改变。这些是确切的存储差异，不足以判作两万多处可见面部损伤。正式修形时要同时看实际幅度、部位和同光照画面。预飞另存件的坐标、面角法线和存储法线与另一进程的重开结果一致。[预飞原始数据](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/preflight_002/RESULT.json)

## 剩余三格的可比性

复核了 871 件原件，共 354,181,639 字节，清单 SHA-256 为 `103aae6478a89b88db31d9756c898292c4dcb258169fc7e03c1130b8d7ac90d2`。实施提交 `75086223f8312c129772fe7cd8ccbbdf59bce019`。修正副本 003 与真实 v22 的 21 份网格、法线、UV 等原生数组一致，八张同机位图的 RGB 逐值一致。它保留四张在用的内嵌纹理、相对路径和材质图，普通离线回读里的两处历史材质名已消失。功能性 UV 通道和着色器节点仍有名称，允许模型检查当前资产的构成。这个副本需要在正式所用的真实客户端和同样的槽内目录上完成一次最小复读。[修正副本](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/PUBLIC_003.json) · [复算程序](../verification/m6_plugin_fengchi_native_refine_016_review/recompute.py)

首格和它的原始输入继续封存。三个尚未投题的位置可在 003 上依次运行 B、B、A。其中后两格是同一输入、同一条件下完整的一对；第一份 B 只单独报告。用户可以盲评所有实际交付的匿名成品。时间和艺术质量都按真实可比分母报告。[续测范围](M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_R1_TASK.md)
