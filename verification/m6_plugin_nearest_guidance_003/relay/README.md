# 普通生产服务的工具目录转发

两臂使用同一私有包的原受控 launcher。转发器按行传递 stdin 和 stdout 的原始字节。B 收到真实 `tools/list` 后只在 `human_eye_scene_observe.description` 原 JSON 字符串内部插入冻结前缀，保留原有编码、字段和换行。客户端输入、其它响应、失败响应和生产会话均直接传递。

每个实际转发进程在该格的 `business_relay/relay_<pid>` 保存客户端和生产服务各自的两条原始流。`CLOCKS.jsonl` 将每个完整帧的范围、请求 ID、业务方法和单调时钟写入记录。生产进程自己的请求审计继续使用该格的私有配置。第一个线上校验使用真实 Blender X3 场景，验证了按名短入口、原普通查询的显式会话、错误和后续 ping。两臂各发九个请求帧并收到八个响应帧，唯一变更是 B 的合法目录回包。`tools/list` 的无效参数回包保持原字节。两个转发器及其底层生产子进程通过 Windows 进程句柄核实退出，私有 Blender 已关停。 [生产字节与关停回执](D:/HumanEye/runs/M6-PLUGIN-NEAREST-GUIDANCE-003/relay/qualification_001/RESULT.json)

从实施工作树根目录执行下列命令可以在一个新目录复验。资格检查不启动模型。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$run = 'D:/HumanEye/runs/M6-PLUGIN-NEAREST-GUIDANCE-003'
& $python -E -s -B -X utf8 verification/m6_plugin_nearest_guidance_003/relay/qualify.py --out "$run/relay/replay_001"
```
