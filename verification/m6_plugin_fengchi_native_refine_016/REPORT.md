# 016｜风持眼眶的原生精修

固定合同 `669ccb5261f99daedbe914f012ab2329f1be2b25`。这次检查模型能否看清标记眼眶、用真实 Blender 做出可检查的草稿，并交付可再次编辑的文件。默认观察和修改均通过本机普通 BlenderMCP。另一组在完全相同的四个原生工具之外，可以选择一次只读的同尺度多视图观察。保存、撤回、局部坐标与法线编辑均由模型通过原生工具决定。[冻结审计规则](audit_rules.md)

## 工程入口

真实源是风持 v22，28,318 个顶点，29,320 个多边形，109,688 个面角，保存自定义法线。源文件 SHA-256 以 `92070bdc4af299a0` 开头。用于两组的同一私有副本保留原顶点、拓扑、八层 UV、几何与自定义法线以及四张实际使用的内嵌纹理。副本清除了历史注释、废弃的设计参考图数据块和已内嵌纹理中的旧路径提示。独立重开后，固定 EEVEE 和 Workbench 各四张图的 RGB 与原件逐值一致。普通正视导览以橙框表示画面右侧目标，蓝框表示同一角色的左侧参考。[共同公开材料](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/PUBLIC.json)

实际连接使用本机缓存里已安装的 BlenderMCP 2.3.4，未经修改的服务端源码 SHA-256 为 `1a278f633c2ddcf9f1ce6f2eeb9a4f41cfe6799c0c765b2a625bf61b79401f08`。私有 Blender 5.2 add-on 以独立回环端口启动。两组启用相同的原版场景信息、状态、`look` 和 `execute_blender_code` 工具。透明转发保留原始请求与回包，镜像审计在每次原生执行旁记录实际活体状态，额外采集耗时单列并计入总窗。外部内容生成工具和外部资产搜索没有启用。

只读观察使用同一 GUI 的实际队列。默认用原材质和固定 EEVEE 灯光给正面定位及双眼的正面、相对斜侧等尺度局部。中性实色使用临时副本的自动法线。分层显示使用已加载网格的连通分量和当前窗口内的几何首次命中，依实测分开显示主体连通面及覆盖它的更近分离面。该结果保留材质透明度、左右解剖对应和绝对深度的未决边界。只读脚本在独立临时场景中生成图，结束后释放临时资源，原材质、实网格和视口保留。默认和中性比较在实机入口验证，独立后台开发检查另验证了分层分支。

首次预飞中，实际原生命令已经成功读取顶点与面角，验证器误将原版文字前缀当作 JSON 起点，另一次场景信息调用传入了无效字段。保留实际失败输出。修正实验解析及参数后，两臂同一真实入口都完成查看、非零坐标和自定义法线变化、编辑后新截图、保存、撤回和变角度重读。附加观察在实际修改后报告新几何版本，前后连续读取 native 数据、原视口及场景均一致。[失败预飞](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/preflight_001/RESULT.json) · [实机通过预飞](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/preflight_002/RESULT.json)

两臂的预飞保存件各用另一个 Blender PID 重开，样本顶点及面角法线与实际写入回执逐值一致。非零位移约 0.002500 源单位，样本角法线向量差约 0.168178。预飞的手工撤回把样本坐标恢复到完全相同，样本角法线仍有约 0.0000101 的向量差。全网格记录中仍有 23,131 个解析角法线、23,153 个自定义法线存储行和 2 条锐边标志变化。这个结果显示通过 Blender 的批量法线 API 回填原向量时，单点角法线复查不足以验证全局恢复。预飞依次耗时 12.718 和 19.392 秒。两次实机附加观察分别渲染三张和六张，实际发出的 12 个裁剪与源图逐值相同，共 1,321,920 个 RGB 分量。[预飞独立重开](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/private/preflight_reopen_002_r1/RESULT.json) · [全网格预飞审计](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/preflight_002/RESULT.json) · [附加观察发包与像素](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/preflight_002/OBSERVER_PIXELS.json)

## 正式批次中止

固定计划为同题、同 Sol medium、同 540 秒／30 次工具启动上限，共四格 AB／BA。第一格已实际投题并取得服务确认。随后发现 Blender 保存时重写了四张内嵌贴图的备用路径，重新留下原项目目录线索，违反正式输入的隔离条件。原生工具回包的复核还看到两个保留的历史处理材质标签实际到达客户端。观测到的六次模型工具请求及回包没有读取这些备用路径、旧成品或旧脚本。控制器自己的配置回执含原项目字符串，保留其范围；供应商内部上下文不可见。

操作者结束的只有本格专用 App，实际发送后 **96.673 秒**中止。App 退出码、已空进程组及读线程结束单列，Blender 正常退出，专用端口已释放。首格 **1/4 投题、0/4 完整**，后三格未投。原资产 SHA 重新校验相同，正式 006 配置与 Hook 核对保持。两份先后备好的修正输入留档，已投格按原输入字节保留。[实际中止和清理](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/formal_001/OPERATOR_RECHECK_001.json) · [实际投题分母](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/runtime/formal_001/RESULT.json) · [源路径专项复核](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/private/PATH_HINT_AUDIT.json)

## 首格实际看到的困难

- 原版场景信息的第一次请求传入了不受支持的字段，返回业务错误，随后模型用另一组字段取得场景信息。模型确认眼周在整件约 2.9 万面的合并角色网格中，开始按材质和范围寻找局部。该判断来自真实场景，未进一步核实眼周哪一层挡在前面。
- 发题后 **33.407 秒**收到宽 396 像素的原生视口图，可以定位眼睛，眼周局部过渡和分层未达到审计标准。发题后 **73.495 秒**切到现有相机，收到 1000×562 的远距离整身图，目标局部更小。两张图都从真实工具线包逐字节核对。该格的六次工具完成包含一次只读 Blender Python 检查，真实起点与末次活体检查的 11 份原生数组完全相同。[普通视口](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/formal_001_s01/observed_images/frame04_01.png) · [原场景相机](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/formal_001_s01/observed_images/frame06_01.png)
- 首格完整拥有窗口 **105.760 秒**。中止前最后一条用量通知累计 61,439 输入，其中 54,144 缓存、7,295 未缓存，输出 2,108；该数没有终态用量背书。两张实际工具图共 455,664 字节。App 进程组、Blender GUI、父控制器 CPU 各为 1.625、4.250、0.234 秒。实际工具回包后的原生快照额外用时 0.153 秒。未发追加模型请求或付费 API。[首格逐调用与时点](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/engineering/audit/formal_001_s01/FINAL.json)

正式阶段首个可辨层的近景、第一份有据分层判断、非零草稿、文件和终答均未达到。匿名成品 0，外观保留待评。现有实证足以把工具字段、取景和网格定位这几步单列，正式数据没有测到模型会如何精修，也没有形成观察入口的 A/B 比较。[交付清点](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/presentation/private/RESULT.json)

路径备用值用另一个私有副本修正。第三份离线备选进一步中性化了五个材质名、网格名和四个贴图数据块名。用本机原版 add-on 的场景、世界和对象处理函数以及首格实际只读原生命令离线复核，已清除受检回包里的历史材质名。原生数组、纹理字节、着色器连接及八张图逐值保持。功能性 UV 名和部分着色器节点标签仍可经任意原生 Python 读取，因此其资格限于已查到的常规回包和路径修正。离线准备耗时 15.766 秒，未新增真实客户端或模型测试。两份备用输入各自封存，既有正式首格的固定输入不变。[路径修正](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/PUBLIC_002.json) · [中性素材备选](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/PUBLIC_003.json) · [离线显示名验证](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016/fixtures/private/NEUTRAL_003.json)
