# 多轨项目报告 · Music · 鼓/贝斯/人声

> 会话 20261128-164031 · 48000 Hz · 源尾静音 0.6 s · 主总线目标 -3 dBTP

## 结论

- 项目验证：**通过**（13/13 项 pass）
- 真峰值 **-3.00 dBTP**，有效余量 **3.0 dB**，THD+N **0.00%**（主总线探针），延迟 **7.9 ms**
- 轨道 3 条，总线 1 条，并行发送 0 条

## 轨道与总线

| 对象 | 链路 | 源/输入峰值 | 输出峰值 | 余量 | 风险 |
|-|-|-|-|-|-|
| Drums | timbre.lowcut → timbre.transient → timbre.saturation → spatial.width | -1.00 dBFS | -5.43 dBFS | 5.1 dB | low |
| Bass | timbre.lowcut → dynamics.compressor → spatial.monobass | -3.76 dBFS | -6.70 dBFS | 3.4 dB | low |
| Vocal | timbre.lowcut → timbre.presence → dynamics.compressor → spatial.plate | -8.66 dBFS | -6.80 dBFS | 5.8 dB | low |
| Mix bus (bus) | dynamics.compressor → dynamics.limiter | — | — | 5.0 dB | low |
| Master | dynamics.limiter | — | -3.00 dBTP | 3.0 dB | low |

## 并联发送

| 轨道 | 发送 | 混入 | 增益 | 链路 |
|-|-|-|-|-|
| — | 无 | — | — | — |

## 客观验证

| 检查 | 结果 | 实测 | 阈值 | 说明 |
|-|-|-|-|-|
| 三方向覆盖（音色/动态/空间） (`functional_axes`) | ✅ pass | 1.0 bool | 1.0 bool | 链路覆盖三方向 |
| 旁通直通一致性 (`functional_bypass`) | ✅ pass | -240.0 dB | -80.0 dB | 全旁通与输入的残差 |
| 真峰值 (`true_peak`) | ✅ pass | -3.0 dBTP | -1.0 dBTP | 风险：超限会被平台再压或硬削 |
| 采样峰值 (`sample_peak`) | ✅ pass | -3.29 dBFS | -0.5 dBFS | 风险：采样点逼近满刻度 |
| 削波采样数 (`clipping`) | ✅ pass | 0.0 samples | 0 samples | 风险：硬削波不可逆 |
| 有效余量 (`headroom`) | ✅ pass | 3.0 dB | 2.0 dB | 风险：后续母带/编码无空间 |
| 底噪绝对电平 (`noise_floor`) | ✅ pass | -240.0 dBFS | -45.0 dBFS | 风险：混响/饱和/增益级自噪 |
| 底噪增量 (`noise_increase`) | ✅ pass | 0.0 dB | 6.0 dB | 风险：相对输入噪声恶化 |
| 链路延迟 (`latency`) | ✅ pass | 7.94 ms | 40.0 ms | 风险：影响同步与现场可用性 |
| 非线性失真 (THD+N) (`distortion`) | ✅ pass | 0.0 % | 3.0 % | 1 kHz 正弦探针；时变模块会抬高读数 |
| 单声道兼容性 (`mono_compat`) | ✅ pass | 0.993 corr | 0.3 corr | 单声道叠加电平变化 -0.09 dB |
| 峰均比保留 (`crest`) | ✅ pass | -0.77 dB | 6.0 dB | 风险：动态被压平 |
| 分频段增益上限 (`spectrum`) | ✅ pass | -4.01 dB | 9.0 dB | 风险：频段失衡 |

## 日志

- [drums] 源峰值 -1.00 dBFS → 轨后 -5.43 dBFS，并联发送 0 条
- [bass] 源峰值 -3.76 dBFS → 轨后 -6.70 dBFS，并联发送 0 条
- [vocal] 源峰值 -8.66 dBFS → 轨后 -6.80 dBFS，并联发送 0 条
- [bus mix] 输入峰值 -1.16 dBFS，余量 5.0 dB，风险 low
- 主总线校准：-1.63 → -3.00 dBTP (post_gain -1.37 dB)
- 项目验证：通过，真峰值 -3.00 dBTP，余量 3.0 dB

## 边界

- 参考 DSP 为教学级实现；接入真实插件须走 `audiofx plugin measure`，用实测元数据替换本报告的参考值。
- 多轨混音只验证总线输出；单轨内部的相位/单声道问题仍由单链验证与听评负责。
- 本报告不含听感结论；多轨听评需另建面板数据。