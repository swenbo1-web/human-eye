# 078 普通 App 实测

三条零模型预飞均合格。随后按固定顺序开 Artec A、Artec B、风持 B 共三个独立 Sol/medium 会话，每格在同一线程各发两问。三格共六次投递，无补格。两臂沿用同一 480 秒、18 次实际场景执行的累计上限。第一问获准查看及登记，第二问由 App 实际接受后才开放试笔。风持全程只读。

## 零模型预飞

| 入口 | 实际结果 | 全程秒 |
| --- | --- | ---: |
| Artec A | 077 原流程已试笔，收到同稿图，另存文件由独立 Blender 进程重开 | 97.014 |
| Artec B | 已绑定范围内的比较返回评估请求。评估实收可撤回预览请求，原样发送后得到真实试稿、同稿图及独立重开文件 | 117.950 |
| 风持 B | 实收横线对应及纵向组织过渡未知，写入未开放 | 20.528 |

Artec 两份工程稿的生效几何摘要一致。同一中性近照像素最大差为 13/255，较修前有 18,174 像素差至少 4/255。工程操作者按真实回包完成闭环。[A 预飞回执](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_pre_a001/artec_A/RESULT.json) · [B 预飞回执](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_pre_001/artec_B/RESULT.json) · [风持预飞回执](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_pre_001/wind_B/RESULT.json)

## 正式三格

| 顺序 | 首次最终答复秒 | 追问结果 | 到场景执行 | 实收 PNG | 总墙钟秒 |
| --- | ---: | --- | ---: | ---: | ---: |
| Artec A | 177.728 | App 接受后，首个场景执行事件触发旧观察器错误 | 6 | 10 | 210.885 |
| Artec B | 223.255 | App 接受后，首个场景执行事件触发同一错误 | 5 | 8 | 262.618 |
| 风持 B | 170.900 | 111.009 秒给出追问最终答复，保留现稿 | 9 | 6 | 292.249 |

两个 Artec 追问各有一个真实的 App 业务开始事件，均在登记及转发前因旧观察器仍绑定首问而中断。上表按真实到达场景服务计数。三格同一预算内的报告用量合计为输入 793,803 token，其中缓存输入 661,504，输出 13,225，其中推理 6,594。总墙钟 765.752 秒。PNG 数按模型实际收到的原图字节计，全部在首问收到，追问同线程可以沿用已到图。三格都没有模型试笔或新成品。两份 Artec 原生几何均精确保持，524 个未标面的误差 RMS 为 0.305150 mm，超复量界面积 59.698862 mm²。[逐格审计与实际客户端收到的证据](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_formal_001/AUDITED.json)

Artec 两格都在机器提名前口头指出画面左侧健康眼下，自己的具体像素和框在定位建议后才见于终答。可核到的自选原生面都无可写三角角点，也没有该次冻结损伤。机器给出的面 73242 有三个合法角和 0.870225 mm 实测凹陷。A 实际调用比较时仍被旧已登记检查拒绝，B 首问未发比较。独立合格自选损伤为 0/2，自然交互效果因追问阻断无法比较。[盲评点位、面和实际损伤](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/scoring/FIRST_TURN_TEXT_POINTS_PRIVATE.json)

风持在定位建议前实际收到两张斜侧原图，自己给出当前像素 [800, 825]、历史像素 [770, 805]，可追到对应文件中的真实可见面。随后四次真实比较均留转移资格未知。最终复核两份正面图 [920, 840] 的横向起伏为 +0.520 和 −0.159 mm，水平样点 15/15，维持历史组织与现眼型过渡未证，最终建议保留现稿。旧固定纵线的 15/57 和模型另选位置的覆盖分别记录。[风持客户端及原生结果](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_formal_001/wind_B/INDEPENDENT_AUDIT.json)

## 同线程计数故障

活着的风持格由一次短时本机观察器等到首问终结及同线程追问的真实 App 新执行身份，保留旧执行序列、总上限及原截止。真实绑定比第一条追问业务开始早 57.915 秒。该观察器由本次操作启动，执行会话 44914 以状态 0 正常结束，后续 Windows 进程核对未找到匹配进程。原短时脚本没有单独写下 PID。永久修复已接入普通运行器，使用两份已消耗 Artec 格的真实 App 原帧零推理回放通过，并保留首次回放夹具失败。两个 Artec 原结果仍为中断。[风持实时绑定](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/app_formal_001/wind_B/METER_ADVANCE_AFTER_FIRST_TURN.json) · [Artec A 回放](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/meter_regression_002/artec_A/RESULT.json) · [Artec B 回放](D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078/consumer/meter_regression_002/artec_B/RESULT.json)
