<title>10 演示·温暖人声</title>

# AudioFX Copilot 设计报告 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全

> 会话时间：20261127-215617　测试信号：`full_mix`（峰值 -2.85 dBFS）　听评数据：模拟听评，仅演示流程

## 1. 结论

- **推荐方案**：`mono-ff129cac`（单声道安全 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全）
- 真峰值 **-3.00 dBTP**，有效余量 **3.0 dB**，THD+N **0.00%**，延迟 **3.6 ms**，单声道相关度 **1.00**
- 客观验证 **13/13 项通过**；听评总分 **4.42/5**（0 次规则调整，1 次峰值校准）
- 推荐理由：面向单声道兼容场景：保留低频锚定、去掉高单声道风险模块，优先兼容性与可懂度。 余量规划：总修整 -3.3 dB，预计峰值 -4.4 dBFS，风险等级 low。

## 2. 意图解析

原始意图：温暖、人声自然、动态克制，声场稍宽但要保证单声道安全

| 特征 | 值 |
|-|-|
| brightness | -0.30 |
| color | -0.30 |
| dynamics | 0.50 |
| loudness | 0.40 |
| low_latency | 0.00 |
| mono_safe | 1.00 |
| naturalness | 0.80 |
| podcast | 0.00 |
| space | 0.50 |
| transient | 0.30 |
| vocal | 1.00 |
| warmth | 0.70 |
| width | 0.80 |

## 3. 候选对比

| 候选 | 定位 | 客观验证 | 真峰值 | 有效余量 | 规则调整 | 听评总分 | 结论 |
|-|-|-|-|-|-|-|-|
| `safe-08a8680b` | 保守保真 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.32 | 已听评 |
| `balanced-82c7a7cf` | 平衡推荐 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.41 | 已听评 |
| `expressive-8b9ba4ff` | 表现力优先 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.30 | 已听评 |
| `mono-ff129cac` | 单声道安全 · 温暖、人声自然、动态克制，声场稍宽但要保证单声道安全 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.42 | 推荐 |

![](https://feishu.cn/file/NwwJbh2kaoJGHYx44bScfwhNnid)

## 4. 推荐方案链路与余量

| # | 模块 | 轴 | 关键参数 | 静态增益 | 前置修整 | 预算峰值 |
|-|-|-|-|-|-|-|
| 1 | 整体倾斜EQ (`timbre.tilt`) | timbre | tilt_db=-0.43, pivot_hz=700 | +0.0 dB | -0.1 dB | -3.0 dBFS |
| 2 | 低频切除 (`timbre.lowcut`) | timbre | cutoff_hz=60, slope_db_oct=18 | +0.0 dB | +0.0 dB | -4.8 dBFS |
| 3 | 临场感提升 (`timbre.presence`) | timbre | gain_db=0.92, freq_hz=3500, q=0.9 | +0.9 dB | +0.0 dB | -3.6 dBFS |
| 4 | 腔体共鸣 (`timbre.body`) | timbre | gain_db=1.54, freq_hz=210, q=1.1 | +1.5 dB | -1.0 dB | -3.0 dBFS |
| 5 | 动态去齿音 (`timbre.deesser`) | timbre | threshold_db=-26, ratio=3, freq_hz=6000 | +0.0 dB | +0.0 dB | -3.6 dBFS |
| 6 | 母线压缩 (`dynamics.compressor`) | dynamics | threshold_db=-20, ratio=3, attack_ms=10, release_ms=180 | +2.5 dB | -1.9 dB | -3.0 dBFS |
| 7 | 侧链闪避 (`dynamics.duck`) | dynamics | depth_db=-5, release_ms=350, trigger_hz=220 | +0.0 dB | -0.3 dB | -3.0 dBFS |
| 8 | 真峰值限制器 (`dynamics.limiter`) | dynamics | ceiling_db=-1, release_ms=180, lookahead_ms=2 | +0.0 dB | +0.0 dB | -5.0 dBFS |
| 9 | 低频单声道锚定 (`spatial.monobass`) | spatial | freq_hz=140, slope_db_oct=12 | +0.0 dB | +0.0 dB | -5.4 dBFS |
| 10 | 中侧扩展 (`spatial.width`) | spatial | width=1, mono_below_hz=140 | +0.0 dB | +0.0 dB | -5.4 dBFS |
| 11 | 早期反射簇 (`spatial.early`) | spatial | predelay_ms=26, level_db=-24, spread=0.3 | +0.0 dB | +0.0 dB | -4.6 dBFS |
| 12 | 距离空气吸收 (`spatial.depth`) | spatial | distance_m=1, mix=0.12, lowpass_hz=14000 | +0.0 dB | +0.0 dB | -4.4 dBFS |

余量策略：目标峰值 **-3.0 dBFS**（天花板 -1 dBTP + 2 dB 规划裕度），静态总增益 +5.0 dB，总修整 **-3.3 dB**，风险 `low`。

![](https://feishu.cn/file/PRh6b2tOsoM9NMxVQaFcNW7Knsf)

## 5. 客观验证（先信号与功能，后听感）

| 检查项 | 结果 | 实测 | 阈值 | 说明 |
|-|-|-|-|-|
| 三方向覆盖（音色/动态/空间） (`functional_axes`) | ✅ pass | 1.00 bool | 1.00 bool | 链路覆盖三方向 |
| 旁通直通一致性 (`functional_bypass`) | ✅ pass | -240.00 dB | -80.00 dB | 全旁通与输入的残差 |
| 真峰值 (`true_peak`) | ✅ pass | -3.00 dBTP | -1.00 dBTP | 风险：超限会被平台再压或硬削 |
| 采样峰值 (`sample_peak`) | ✅ pass | -3.01 dBFS | -0.50 dBFS | 风险：采样点逼近满刻度 |
| 削波采样数 (`clipping`) | ✅ pass | 0.00 samples | 0 samples | 风险：硬削波不可逆 |
| 有效余量 (`headroom`) | ✅ pass | 3.00 dB | 2.00 dB | 风险：后续母带/编码无空间 |
| 底噪绝对电平 (`noise_floor`) | ✅ pass | -240.00 dBFS | -45.00 dBFS | 风险：混响/饱和/增益级自噪 |
| 底噪增量 (`noise_increase`) | ✅ pass | 0.00 dB | 6.00 dB | 风险：相对输入噪声恶化 |
| 链路延迟 (`latency`) | ✅ pass | 3.62 ms | 40.00 ms | 风险：影响同步与现场可用性 |
| 非线性失真 (THD+N) (`distortion`) | ✅ pass | 0.00 % | 3.00 % | 1 kHz 正弦探针；时变模块会抬高读数 |
| 单声道兼容性 (`mono_compat`) | ✅ pass | 1.00 corr | 0.30 corr | 单声道叠加电平变化 -0.02 dB |
| 峰均比保留 (`crest`) | ✅ pass | -3.26 dB | 6.00 dB | 风险：动态被压平 |
| 分频段增益上限 (`spectrum`) | ✅ pass | -0.69 dB | 9.00 dB | 风险：频段失衡 |

![](https://feishu.cn/file/Wujyb3NqKoeKj3x0NRJctvfRncc)

## 6. 听感评价

| 维度 | 均值 | 95% CI |
|-|-|-|
| 音色自然度 | 4.08 | ±0.45 |
| 动态表现力 | 4.68 | ±0.17 |
| 空间一致性 | 4.25 | ±0.24 |
| 瑕疵抑制 | 4.72 | ±0.21 |
| 制作可用性 | 4.38 | ±0.36 |

综合 **4.42/5**，ABX 正确率 **62%**（p=0.227），排名第 1。

- 模拟听评数据：仅用于演示流程，正式结论需替换为真实听评

![](https://feishu.cn/file/HpRLb9TBWoc0KAxInf0cvu9Pnnc)

## 7. 调整与复验记录

| 轮次 | 触发 | 动作 |
|-|-|-|
| 峰值校准 | loudness_match | `chain.post_gain_db` · `post_gain_db`：0.0 → 0.76 |

## 8. 复现

```Bash
python -m audiofx_copilot.cli run "温暖、人声自然、动态克制，声场稍宽但要保证单声道安全" --stem full_mix --seconds 4 --out runs --report
```

## 9. 限制

- 参考 DSP 为教学级近似实现，指标用于流程验证，不等同于商业插件的实测性能。
- 听评为模拟数据时只验证流程，不得当作听感结论；正式评审需导入真实听评 JSON。
- LUFS 采用 BS.1770 近似（48 kHz），其它采样率使用等效滤波。

*生成于 20261127-215617 · AudioFX Copilot*