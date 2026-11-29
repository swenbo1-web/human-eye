# 风持右眼精修｜两份实存稿的独立复核

模型用 Blender 原生工具精修足球项目的风持右眼。实验比较普通 BlenderMCP，以及在同样的原生工具上增加只读眼周观察。原计划四次会话均已投题。首格由操作者中止，后来三格在修正过路径的同一资产副本上完成了观察。取得两份可以打开、确实改变了形状的文件。四格都缺完整终答，同时拿到两种工具路线完整交付的可比对数为零。[本轮复算](../verification/m6_plugin_fengchi_native_refine_016_r1_review/RESULTS.json)

## 从取景到决定改哪里

| 在后续三个会话中实际到达的步骤 | 次数 |
| --- | ---: |
| 收到可以检查目标眼周的正面图 | 3/3 |
| 收到可以检查目标眼周的斜侧图 | 2/3 |
| 结合场景证据指出眼周的问题区域 | 3/3 |
| 结合场景证据解释局部表面的分层关系及仍有的疑点 | 0/3 |

放大取景解决了找部位的一部分困难。模型都能说出右眼的哪一带需要查看，但当几片表面在同一视线重叠，三个会话的公开说明都没有用证据交代应当动哪一层。这个差别值得作为插件的下一个研究问题。把眼周近照和照片中点到的实际网格表面对在一起，再看模型能否选中正确改动部位，比继续提高截图分辨率更直接。仅凭这些过程记录，还无法给 BlenderMCP、模型的雕刻技巧与插件分别分摊成品质量。[逐项复核](../verification/m6_plugin_fengchi_native_refine_016_r1_review/recompute.py)

续测累计 26 分 52.5 秒。两个会话到达回复时限。另一个会话在工具已经开始执行第 31 次请求时被控制器叫停，超过原定 30 次。独立核对原生回包后把这次调用列为超限。续测实际启动 72 次工具调用，应用记录了 71 次完成。上述限制和首格的人工中止都计入这次实验的分母。[复算数据](../verification/m6_plugin_fengchi_native_refine_016_r1_review/RESULTS.json)

## 匿名看稿

我在三个独立的 Blender 进程中打开了修前文件和两个编号文件。两份现有稿的实际生效顶点坐标都与修前有差别，也都与模型原始保存件的读回相符。四张内嵌贴图的内容一致。按原机位、光照和材质重渲的 12 张全图与封存图逐像素一致。在公开对照图中，3 张全脸、12 张双眼局部也分别通过像素核对。美术评价留给用户。[同机位全脸](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/presentation_002/review/01.png) · [双眼局部](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/presentation_002/review/02.png)

两图从左到右都是修前、1、2。局部图上两行为目标右眼的正面、斜侧，下两行为参照左眼的相同视角。请对每份分别记录相对修前的改善、相当或更差，以及是否愿意保留。两项判断分别记录后，再揭晓制作过程。[打开 1.blend](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/presentation_002/review/1.blend) · [打开 2.blend](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/presentation_002/review/2.blend)
