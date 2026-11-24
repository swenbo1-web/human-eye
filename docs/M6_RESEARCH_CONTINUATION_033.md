# M6 下一轮研究 · 优先省掉全场扫描的重查

031/032 的最近距离内核已经冻结并通过隔离发布验收。它是发布候选，本轮不再调整。续推范围按旧路线图的扫描、只读动作和选区交付三条线检查。[旧研究路线](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_RESEARCH_DIRECTION_DEEP_REVIEW.md) · [032 独立复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M3_BVH_WORK_CREDIT_032_REVIEW.md)

## 两份真实归档的新增离线验证

固定用实际 Blender 捕获的世界米坐标及有向原生三角行，阈值按 `2→1→3→4 mm` 依次请求。每档独立计算完整对象宽相。A 用原精确距离和同源可复用的精确结果，B 用 027 的阈值证明，C 假设四档在请求前已知并从最大档求一次，D 则只看已经请求的阈值和已经取得的完备下界。对比覆盖 210＋378 个对象对、四个阈值共 2,352 个判定。四路命中、排除、源面和精确点对相同，未知为零。

| 冻结场景 | A 原精确 | B 原负证书 | C 已知最大档 | D 在线下界 |
| --- | ---: | ---: | ---: | ---: |
| 21 件轨道，求解调用／原工作单位 | 6／5,412 | 10／2,063 | 6／1,071 | 6／1,071 |
| 28 件装配，求解调用／原工作单位 | 32／259,133 | 55／313,762 | 32／144,862 | 44／236,793 |

D 在轨道省 4 次升阈重算，在装配省 11 次。装配 D 对 A 只省约 8.62% 原计量工作。原型额外观察了 192／10,032 个终止界，尚未把观察、合并、缓存和实际采集计入。C 只适用于用户已给出完整阈值组的任务，是重要强对照。轨道固定四档 4 个命中，装配按 `2→1→3→4` 分别为 `19／19／21／21`，证明确实覆盖了升阈带来的新增命中。本轮实际启动 Blender 为零。

轨道来源 `D:/he_m4_rail_source_region_product_native_001/slots/P1/TERMINAL_SOURCE.json` SHA-256 `f2cfa4b64b9525b00ff7c77b4d222ace3676e573687eebb0580ca6efd98bd51a`。装配来源 `D:/he_m4_assembly_cross_asset_product_native_001/slots/P1/TERMINAL_SOURCE.json` SHA-256 `ad5adb6392a5e3487cb6dba4657a9d743561d2b9dfcb1242e4bb5099f5c839ab`。两份均不同于 028 的 24 件现场主例。

## 各方向的去留

- **全场扫描优先推进一轮。** 每个未命中对象对只缓存一项平方下界。它是完成遍历覆盖的所有终止子问题下界之最小值。后续阈值平方严格小于该下界才沿用，等号时重新求证。目标是降低交互升阈的实际工作和完整请求耗时。若只在事前已知全部阈值时获益，保留一次最大档为显式任务形式，在线候选收口。[033 合同](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_SCAN_LOWER_BOUND_033_TASK.md)
- **多障碍直达保留只读能力方向。** 025 已证明首选终点合法时仍可能穿过两个阻挡件，并有真实重开可验的替代位移。两活跃障碍使增量方案未形成收益。下一份真实任务先绑定明确的移动对象、首选位移和允许平移范围，冻结两条路径并交付首阻挡见证、全段间隙和可表达的替代位移。若实际没有独立路径输赢，不启用第二个约束算法或写入。[025 独立复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_ACTION_DOMAIN_ASSEMBLY_025_REVIEW.md)
- **闭盒选区与扫视交付聚焦同帧成组需求。** 同代同盒已有缓存。换区复用虽在轨道少 5.29% TCP 字节，两次真实业务却慢 5.64%。筛选压紧在 Yanyite 旧实测的完整请求中上界约 5.68%。有一个同帧多区真实请求时，先计一次宿主捕获能否替代多次穿越，再比较核心事实、局部证据和回退的总成本。单换盒、静态目录和纯字节压缩都已有对照。[028 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_BOUNDED_SURFACE_SCAN_LIVE_028_REVIEW.md) · [M4 换区实测](/D:/he_m4svc_e/verification/m4_source_region_visual_wire_reuse_001/REPORT.md)
- **代理分块和全失败候选保持收口。** 026 的覆盖证明可供特殊薄面研究复用，已有真实负载的总成本仍高。参数继承需要一份同时存在好候选、近似竞争者及昂贵检查的真实案例，当前已知八候选均失败。[026 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_CERTIFIED_SURFACE_BLOCK_026_REVIEW.md) · [023 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_PARAMETER_CERTIFICATE_023_REVIEW.md)
