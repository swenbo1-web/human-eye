# Artec 上的 M4 与 M6 同点联测

M4 候选 `f0006b46` 在两次独立的正脸取点后，各换到 45° 斜视复点。M6 候选 `aba88a2f` 从同一份 Artec 当前稿的独占副本启动 Blender，经普通插件接口领取当前稿和历史稿的两张 1440 × 1440 正脸原图，保留小数像素复查。两处的原生面、面角顺序及世界位置均匹配。主线 `e0597dda` 在完整网格上的原测试为 0/1，受取景配置和几何限额阻断。 [主线原记录](M4_MAINLINE_GATE.json) · [候选逐点核验](M6_RECEIVER.json)

| M4 交来的点 | M6 当前对当前 | 独立复算的世界点差 | M6 当前对旧稿 |
|---|---|---:|---|
| 主点，面 73258，顶点 36324、36359、36325 | 请求 5，同点零差 | 0.000004643 mm | 请求 7，两稿同一材料点，横向截线各 15/15 可读。当前凹深 0.849061 mm，旧稿 0.069343 mm。读回的 0.779718 mm 可供定位与后续试修评估。 |
| 保护对照，面 88469，顶点 47676、47715、47608 | 请求 6，同点零差 | 0.000014356 mm | 请求 8，两稿截线相同。该点在原许可框外，三个面角都没有编辑许可。插件返回保留当前形状。 |

M4 管理员用 M6 的完整发送和接收记录独立复算了请求 5–8。规划侧随后复核联合索引中的 41 份原件，并逐笔对上图像坐标、原生面、三角顶点顺序、重心、世界位置和插件决定。双方确认，在这一份完整 Artec 网格上，两个预选点均可跨视角、跨模块复认。082 的 18 次自然任务额度仍完整保留。 [双方验收报告](D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/review_admin/REPORT.md) · [联合原件索引](D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/review_admin/ORIGINALS.json)

旧稿位置由同序顶点和重心重建，再投回旧稿自己的照片。两份网格的 300,000 个三角形、面角和材质槽逐项一致。再用原生正脸与斜侧相机，在两个文件上分别核对最前层。四次比较的写入数均为零。两个点由工程输入指定，082 自然任务尚未投递。M4 原图在标点附近的明暗变化小，正式选点仍需检验模型在原图上自然找到的部位。 [M4 图像局部对照](D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/review_admin/LOCAL_RGB_COMPARISON.json) · [原始发送](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/ordinary002/stdio/TX.jsonl) · [原始接收](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/ordinary002/stdio/RX.jsonl) · [实际 Blender 面角](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/ordinary002/SOURCE_ORDER_RAW.json)

成功会话含启动及关闭共 9.480 秒。其中两笔当前点自比合计 0.945 秒，两笔旧稿比较合计 1.441 秒，两张原图返回用时 0.644 秒。首次尝试沿用了独占 Blender 的默认自动保存设置，插件在发点之前拒绝，耗时另计 6.999 秒。两次会话与端口均已关闭。清理了本轮 224 个可再生文件及退出恢复副本，共 39,650,199 字节。清理后从保留的原始收发、原网格与照片重新复算通过。 [首次回执](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/ordinary001/GALLERY.json) · [成功会话与关闭回执](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/ordinary002/RESULT.json) · [清理记录](D:/HumanEye/runs/M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001/CLEANUP.json)
