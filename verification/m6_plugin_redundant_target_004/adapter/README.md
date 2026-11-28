# 重复名字只读适配器

`relay.py` 位于私有 stdio 客户端和已安装的 002 普通生产服务之间，复用 003 四向字节记录。A 直接透传。B 只处理已经到达适配器的普通观察请求；最外层参数没有 `focal_id`，查询的三个键严格是 `mode`、`objects`、`focal_id`，模式为 `surface_nearest`，且唯一选择器是 `{"name": N}`，内层 `focal_id` 与 N 的解码文本完全相同。当前宿主 `blender:` 加 64 位十六进制摘要的外形也予以排除。比较保留大小写、空格和 Unicode 字符的原值。

适配器通过原 002 launcher 校验、加载原包的 JSON-RPC 解析器和参数校验器，移去唯一符合条件的内层字段后由原校验器检查全部其余参数。所需的显式会话和 `include_image=false` 仍由正式入口决定。获准后，保持请求 ID、会话和其余参数原值，序列化后一次发送。其他入站帧字节保持一致。生产回包及目录直接按原字节发给客户端。客户端如果在请求进入 stdio 之前执行严格模式校验并拒绝，适配器没有机会收到该请求。

使用原受控依赖 Python 运行 `python -I -B adapter/relay.py --arm A|B --audit-dir <私有目录> --service-config <私有原生配置>`。每次将实际四向协议与时钟存入 `relay_<PID>`，只有 `SERVICE_TX` 可出现变更标记。每次成功转换另有一行 `ADAPTATIONS.jsonl`，包含对应 ID、两侧实测字节长度和时钟。只有用原始协议逐笔核对才能证明实际生产调用数。

`boundaries.py` 离线调用相同的安装解析与参数验证，37 个构造边界包含 4 个合法重复例和 33 个逐字节保留例。该脚本不启动生产子进程、Blender 或模型。原件为本机 `D:/HumanEye/runs/M6-PLUGIN-REDUNDANT-TARGET-004/adapter/BOUNDARIES.json`。历史事务、真实几何及生产读取次数由其各自重放原件判断。
