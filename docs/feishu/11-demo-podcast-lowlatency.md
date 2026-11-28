<title>11 演示·播客低延迟</title>

# AudioFX Copilot 设计报告 · 播客、干净、通透、低延迟、单声道优先

> 会话时间：20261127-215630　测试信号：`vocal`（峰值 -8.66 dBFS）　听评数据：模拟听评，仅演示流程

## 1. 结论

- **推荐方案**：`safe-056ca32a`（保守保真 · 播客、干净、通透、低延迟、单声道优先）
- 真峰值 **-3.00 dBTP**，有效余量 **3.0 dB**，THD+N **0.00%**，延迟 **5.8 ms**，单声道相关度 **1.00**
- 客观验证 **13/13 项通过**；听评总分 **4.32/5**（0 次规则调整，1 次峰值校准）
- 推荐理由：以线性音色修正 + 并行压缩为主，尽量不改变原始动态与相位关系。 余量规划：总修整 +0.0 dB，预计峰值 -6.5 dBFS，风险等级 low。

## 2. 意图解析

原始意图：播客、干净、通透、低延迟、单声道优先

| 特征 | 值 |
|-|-|
| brightness | 0.30 |
| color | -0.20 |
| dynamics | 0.50 |
| loudness | 0.40 |
| low_latency | 1.00 |
| mono_safe | 1.00 |
| naturalness | 0.70 |
| podcast | 1.00 |
| space | 0.40 |
| transient | 0.30 |
| vocal | 0.00 |
| warmth | 0.20 |
| width | 0.50 |

## 3. 候选对比

| 候选 | 定位 | 客观验证 | 真峰值 | 有效余量 | 规则调整 | 听评总分 | 结论 |
|-|-|-|-|-|-|-|-|
| `safe-056ca32a` | 保守保真 · 播客、干净、通透、低延迟、单声道优先 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.32 | 推荐 |
| `balanced-3689faca` | 平衡推荐 · 播客、干净、通透、低延迟、单声道优先 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.30 | 已听评 |
| `expressive-559c0ce2` | 表现力优先 · 播客、干净、通透、低延迟、单声道优先 | 未通过 | -3.0 dBTP | 3.0 dB | 3 | — | 未达标 |
| `mono-b24cf3d9` | 单声道安全 · 播客、干净、通透、低延迟、单声道优先 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.24 | 已听评 |

![](https://feishu.cn/file/IwjVbdITgoaaGtxbAyVcAEAun6d)

## 4. 推荐方案链路与余量

| # | 模块 | 轴 | 关键参数 | 静态增益 | 前置修整 | 预算峰值 |
|-|-|-|-|-|-|-|
| 1 | 整体倾斜EQ (`timbre.tilt`) | timbre | tilt_db=0.93, pivot_hz=700 | +0.5 dB | +0.0 dB | -8.2 dBFS |
| 2 | 低频切除 (`timbre.lowcut`) | timbre | cutoff_hz=60, slope_db_oct=18 | +0.0 dB | +0.0 dB | -10.0 dBFS |
| 3 | 临场感提升 (`timbre.presence`) | timbre | gain_db=1.97, freq_hz=3500, q=0.9 | +2.0 dB | +0.0 dB | -7.7 dBFS |
| 4 | 腔体共鸣 (`timbre.body`) | timbre | gain_db=0.44, freq_hz=240, q=1.1 | +0.4 dB | +0.0 dB | -7.3 dBFS |
| 5 | 并行压缩 (`dynamics.parallel`) | dynamics | threshold_db=-28, ratio=4, blend=0.2, makeup_db=5 | +1.0 dB | +0.0 dB | -6.3 dBFS |
| 6 | 真峰值限制器 (`dynamics.limiter`) | dynamics | ceiling_db=-1, release_ms=120, lookahead_ms=1 | +0.0 dB | +0.0 dB | -6.3 dBFS |
| 7 | 低频单声道锚定 (`spatial.monobass`) | spatial | freq_hz=140, slope_db_oct=12 | +0.0 dB | +0.0 dB | -6.7 dBFS |
| 8 | 中侧扩展 (`spatial.width`) | spatial | width=1, mono_below_hz=140 | +0.0 dB | +0.0 dB | -6.7 dBFS |
| 9 | 距离空气吸收 (`spatial.depth`) | spatial | distance_m=1, mix=0.12, lowpass_hz=14000 | +0.0 dB | +0.0 dB | -6.5 dBFS |

余量策略：目标峰值 **-3.0 dBFS**（天花板 -1 dBTP + 2 dB 规划裕度），静态总增益 +3.9 dB，总修整 **+0.0 dB**，风险 `low`。

![](https://feishu.cn/file/TLQlb59b8oLc6Fxlb7Ac6FFInqe)

## 5. 客观验证（先信号与功能，后听感）

| 检查项 | 结果 | 实测 | 阈值 | 说明 |
|-|-|-|-|-|
| 三方向覆盖（音色/动态/空间） (`functional_axes`) | ✅ pass | 1.00 bool | 1.00 bool | 链路覆盖三方向 |
| 旁通直通一致性 (`functional_bypass`) | ✅ pass | -240.00 dB | -80.00 dB | 全旁通与输入的残差 |
| 真峰值 (`true_peak`) | ✅ pass | -3.00 dBTP | -1.00 dBTP | 风险：超限会被平台再压或硬削 |
| 采样峰值 (`sample_peak`) | ✅ pass | -3.00 dBFS | -0.50 dBFS | 风险：采样点逼近满刻度 |
| 削波采样数 (`clipping`) | ✅ pass | 0.00 samples | 0 samples | 风险：硬削波不可逆 |
| 有效余量 (`headroom`) | ✅ pass | 3.00 dB | 2.00 dB | 风险：后续母带/编码无空间 |
| 底噪绝对电平 (`noise_floor`) | ✅ pass | -240.00 dBFS | -45.00 dBFS | 风险：混响/饱和/增益级自噪 |
| 底噪增量 (`noise_increase`) | ✅ pass | 0.00 dB | 6.00 dB | 风险：相对输入噪声恶化 |
| 链路延迟 (`latency`) | ✅ pass | 5.77 ms | 40.00 ms | 风险：影响同步与现场可用性 |
| 非线性失真 (THD+N) (`distortion`) | ✅ pass | 0.00 % | 3.00 % | 1 kHz 正弦探针；时变模块会抬高读数 |
| 单声道兼容性 (`mono_compat`) | ✅ pass | 1.00 corr | 0.30 corr | 单声道叠加电平变化 -0.12 dB |
| 峰均比保留 (`crest`) | ✅ pass | -2.86 dB | 6.00 dB | 风险：动态被压平 |
| 分频段增益上限 (`spectrum`) | ✅ pass | 4.19 dB | 9.00 dB | 风险：频段失衡 |

![](https://feishu.cn/file/KcxRbJ4BFoFkoMxz122clIyznub)

## 6. 听感评价

| 维度 | 均值 | 95% CI |
|-|-|-|
| 音色自然度 | 3.60 | ±0.23 |
| 动态表现力 | 4.70 | ±0.21 |
| 空间一致性 | 4.27 | ±0.21 |
| 瑕疵抑制 | 4.77 | ±0.16 |
| 制作可用性 | 4.28 | ±0.27 |

综合 **4.32/5**，ABX 正确率 **62%**（p=0.227），排名第 1。

- 模拟听评数据：仅用于演示流程，正式结论需替换为真实听评

![](https://feishu.cn/file/PTt6bYGaTosQ0QxeGh0c9lafncd)

## 7. 调整与复验记录

| 轮次 | 触发 | 动作 |
|-|-|-|
| 峰值校准 | loudness_match | `chain.post_gain_db` · `post_gain_db`：0.0 → 0.71 |

## 8. 复现

```Bash
python -m audiofx_copilot.cli run "播客、干净、通透、低延迟、单声道优先" --stem vocal --seconds 3 --out runs --report
```

## 9. 限制

- 参考 DSP 为教学级近似实现，指标用于流程验证，不等同于商业插件的实测性能。
- 听评为模拟数据时只验证流程，不得当作听感结论；正式评审需导入真实听评 JSON。
- LUFS 采用 BS.1770 近似（48 kHz），其它采样率使用等效滤波。

*生成于 20261127-215630 · AudioFX Copilot*