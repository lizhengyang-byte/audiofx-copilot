<title>09 演示·电影感鼓组</title>

# AudioFX Copilot 设计报告 · 电影感、宽声场、低频有冲击力，允许风格化处理

> 会话时间：20261127-215604　测试信号：`drums`（峰值 -1.00 dBFS）　听评数据：模拟听评，仅演示流程

## 1. 结论

- **推荐方案**：`balanced-1c07f762`（平衡推荐 · 电影感、宽声场、低频有冲击力，允许风格化处理）
- 真峰值 **-3.00 dBTP**，有效余量 **3.0 dB**，THD+N **0.14%**，延迟 **4.7 ms**，单声道相关度 **0.96**
- 客观验证 **13/13 项通过**；听评总分 **4.39/5**（0 次规则调整，1 次峰值校准）
- 推荐理由：线性塑形叠加轻度饱和与压缩，兼顾质感与可控性，适合大多数交付场景。 余量规划：总修整 -8.7 dB，预计峰值 -3.7 dBFS，风险等级 low。

## 2. 意图解析

原始意图：电影感、宽声场、低频有冲击力，允许风格化处理

| 特征 | 值 |
|-|-|
| brightness | 0.15 |
| cinematic | 1.00 |
| color | 0.20 |
| dynamics | 0.50 |
| loudness | 0.40 |
| low_latency | 0.00 |
| mono_safe | 0.40 |
| naturalness | 0.50 |
| podcast | 0.00 |
| space | 0.80 |
| transient | 0.30 |
| vocal | 0.00 |
| warmth | 0.20 |
| width | 0.80 |

## 3. 候选对比

| 候选 | 定位 | 客观验证 | 真峰值 | 有效余量 | 规则调整 | 听评总分 | 结论 |
|-|-|-|-|-|-|-|-|
| `safe-43103a52` | 保守保真 · 电影感、宽声场、低频有冲击力，允许风格化处理 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.33 | 已听评 |
| `balanced-1c07f762` | 平衡推荐 · 电影感、宽声场、低频有冲击力，允许风格化处理 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.39 | 推荐 |
| `expressive-80718a0e` | 表现力优先 · 电影感、宽声场、低频有冲击力，允许风格化处理 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.31 | 已听评 |
| `mono-70db199f` | 单声道安全 · 电影感、宽声场、低频有冲击力，允许风格化处理 | 通过 | -3.0 dBTP | 3.0 dB | 0 | 4.30 | 已听评 |

![](https://feishu.cn/file/HjaubcgGxoiEOux1Ej5cRVzpnHg)

## 4. 推荐方案链路与余量

| # | 模块 | 轴 | 关键参数 | 静态增益 | 前置修整 | 预算峰值 |
|-|-|-|-|-|-|-|
| 1 | 整体倾斜EQ (`timbre.tilt`) | timbre | tilt_db=0.59, pivot_hz=700 | +0.3 dB | -2.3 dB | -3.0 dBFS |
| 2 | 低频切除 (`timbre.lowcut`) | timbre | cutoff_hz=45, slope_db_oct=18 | +0.0 dB | +0.0 dB | -4.8 dBFS |
| 3 | 临场感提升 (`timbre.presence`) | timbre | gain_db=2.51, freq_hz=3500, q=0.9 | +2.5 dB | -1.0 dB | -3.0 dBFS |
| 4 | 腔体共鸣 (`timbre.body`) | timbre | gain_db=0.44, freq_hz=240, q=1.1 | +0.4 dB | -0.4 dB | -3.0 dBFS |
| 5 | 磁带饱和 (`timbre.saturation`) | timbre | drive_db=1.4, mix=0.19, asymmetry=0.08 | +0.0 dB | -5.0 dB | -6.0 dBFS |
| 6 | 母线压缩 (`dynamics.compressor`) | dynamics | threshold_db=-16, ratio=2.75, attack_ms=14, release_ms=260 | +3.0 dB | +0.0 dB | -3.0 dBFS |
| 7 | 真峰值限制器 (`dynamics.limiter`) | dynamics | ceiling_db=-1, release_ms=180, lookahead_ms=2 | +0.0 dB | +0.0 dB | -5.0 dBFS |
| 8 | 中侧扩展 (`spatial.width`) | spatial | width=1.41, mono_below_hz=140 | +1.2 dB | +0.0 dB | -3.8 dBFS |
| 9 | 算法房间混响 (`spatial.room`) | spatial | decay_s=1.06, predelay_ms=14, damping=0.5, wet=0.18 | +0.0 dB | +0.0 dB | -3.3 dBFS |
| 10 | 低频单声道锚定 (`spatial.monobass`) | spatial | freq_hz=120, slope_db_oct=12 | +0.0 dB | +0.0 dB | -3.7 dBFS |

余量策略：目标峰值 **-3.0 dBFS**（天花板 -1 dBTP + 2 dB 规划裕度），静态总增益 +7.5 dB，总修整 **-8.7 dB**，风险 `low`。

- t5: 非线性级前额外下压 3.0 dB，使输入峰值 ≤ -6 dBFS

![](https://feishu.cn/file/SjtEbhj24oS28fxQJkTcX9Sinoh)

## 5. 客观验证（先信号与功能，后听感）

| 检查项 | 结果 | 实测 | 阈值 | 说明 |
|-|-|-|-|-|
| 三方向覆盖（音色/动态/空间） (`functional_axes`) | ✅ pass | 1.00 bool | 1.00 bool | 链路覆盖三方向 |
| 旁通直通一致性 (`functional_bypass`) | ✅ pass | -240.00 dB | -80.00 dB | 全旁通与输入的残差 |
| 真峰值 (`true_peak`) | ✅ pass | -3.00 dBTP | -1.00 dBTP | 风险：超限会被平台再压或硬削 |
| 采样峰值 (`sample_peak`) | ✅ pass | -3.76 dBFS | -0.50 dBFS | 风险：采样点逼近满刻度 |
| 削波采样数 (`clipping`) | ✅ pass | 0.00 samples | 0 samples | 风险：硬削波不可逆 |
| 有效余量 (`headroom`) | ✅ pass | 3.00 dB | 2.00 dB | 风险：后续母带/编码无空间 |
| 底噪绝对电平 (`noise_floor`) | ✅ pass | -97.95 dBFS | -45.00 dBFS | 风险：混响/饱和/增益级自噪 |
| 底噪增量 (`noise_increase`) | ✅ pass | 0.00 dB | 6.00 dB | 风险：相对输入噪声恶化 |
| 链路延迟 (`latency`) | ✅ pass | 4.67 ms | 40.00 ms | 风险：影响同步与现场可用性 |
| 非线性失真 (THD+N) (`distortion`) | ✅ pass | 0.14 % | 3.00 % | 1 kHz 正弦探针；时变模块会抬高读数 |
| 单声道兼容性 (`mono_compat`) | ✅ pass | 0.96 corr | 0.30 corr | 单声道叠加电平变化 -0.00 dB |
| 峰均比保留 (`crest`) | ✅ pass | 0.65 dB | 6.00 dB | 风险：动态被压平 |
| 分频段增益上限 (`spectrum`) | ✅ pass | 0.36 dB | 9.00 dB | 风险：频段失衡 |

![](https://feishu.cn/file/GXqrbIX4Go4DOaxyptNcsdFCnZb)

## 6. 听感评价

| 维度 | 均值 | 95% CI |
|-|-|-|
| 音色自然度 | 4.05 | ±0.30 |
| 动态表现力 | 4.57 | ±0.18 |
| 空间一致性 | 4.33 | ±0.20 |
| 瑕疵抑制 | 4.62 | ±0.17 |
| 制作可用性 | 4.37 | ±0.26 |

综合 **4.39/5**，ABX 正确率 **62%**（p=0.227），排名第 1。

- 模拟听评数据：仅用于演示流程，正式结论需替换为真实听评

![](https://feishu.cn/file/G7CQbtRfQotv3Jxd4KacOBTsnQb)

## 7. 调整与复验记录

| 轮次 | 触发 | 动作 |
|-|-|-|
| 峰值校准 | loudness_match | `chain.post_gain_db` · `post_gain_db`：0.0 → -2.34 |

## 8. 复现

```Bash
python -m audiofx_copilot.cli run "电影感、宽声场、低频有冲击力，允许风格化处理" --stem drums --seconds 4 --out runs --report
```

## 9. 限制

- 参考 DSP 为教学级近似实现，指标用于流程验证，不等同于商业插件的实测性能。
- 听评为模拟数据时只验证流程，不得当作听感结论；正式评审需导入真实听评 JSON。
- LUFS 采用 BS.1770 近似（48 kHz），其它采样率使用等效滤波。

*生成于 20261127-215604 · AudioFX Copilot*