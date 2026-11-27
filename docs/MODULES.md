# 模块库 · 24 个参考音效模块

> 另有一份真实开源插件目录（PiPedal 75 个 LV2 插件，仓库附 4 条样例；仅元数据，不可直接渲染），见 [EXTERNAL_CATALOG.md](EXTERNAL_CATALOG.md)。

> 每个模块的参数默认值、算法元数据（静态增益 / 峰均比 / 底噪 / 延迟 / 非线性 / 单声道风险）都会被余量规划器与验证器直接消费。
> 元数据是“预算输入”，不是宣传参数：它们应当来自实测或厂商手册，并可随 manifest 替换。

## 音色 / timbre

| ID | 模块 | 关键参数（默认） | 静态增益 | 峰均比 | 底噪 | 延迟 | 非线性 | 单声道风险 | 算法说明 |
|---|---|---|---|---|---|---|---|---|---|
| `timbre.body` | 腔体共鸣 / Body Resonator | gain_db=1.5dB · freq_hz=220Hz · q=1.1 | +4.0 dB | +0.0 dB | +0 dB | 0.0 ms | 否 | 0.00 | 150-350 Hz 共振提升，给声音「体积」，过量会造成浑浊。 |
| `timbre.deesser` | 动态去齿音 / Dynamic De-esser | threshold_db=-28dBFS · ratio=3 · freq_hz=6000Hz | +0.0 dB | -0.4 dB | +0 dB | 1.5 ms | 否 | 0.00 | 6 kHz 以上按包络衰减，抑制齿音并小幅回收峰值。 |
| `timbre.exciter` | 谐波激励 / Harmonic Exciter | amount=35% · band_hz=4000Hz | +2.0 dB | +0.9 dB | -78 dB | 0.0 ms | 是（4x） | 0.00 | 高频带整流生成谐波，补足空气感，过量会产生嘶嘶噪声。 |
| `timbre.lowcut` | 低频切除 / Low Cut / HPF | cutoff_hz=45Hz · slope_db_oct=18dB/oct | +0.0 dB | +0.0 dB | +0 dB | 0.0 ms | 否 | 0.00 | 切除无用低频，既清理音色也直接回收峰值余量。 |
| `timbre.presence` | 临场感提升 / Presence Lift | gain_db=2.5dB · freq_hz=3500Hz · q=0.9 | +6.0 dB | +0.3 dB | +0 dB | 0.0 ms | 否 | 0.00 | 3.5 kHz 钟形增益，提高人声/主体的存在感，过量会带来齿音风险。 |
| `timbre.saturation` | 磁带饱和 / Tape Saturation | drive_db=4dB · mix=0.35 · asymmetry=0.08 | +4.0 dB | +1.2 dB | -72 dB | 0.0 ms | 是（4x） | 0.00 | tanh 软饱和生成偶次谐波，增加密度；需要 4x 过采样配合余量。 |
| `timbre.tilt` | 整体倾斜EQ / Spectral Tilt EQ | tilt_db=0dB · pivot_hz=700Hz | +0.0 dB | +0.0 dB | +0 dB | 0.0 ms | 否 | 0.00 | 以 700 Hz 为支点整体倾斜频谱，快速改变冷暖倾向。 |
| `timbre.transient` | 瞬态塑形 / Transient Designer | attack_db=1.5dB · sustain_db=-1dB | +3.0 dB | +1.8 dB | +0 dB | 0.0 ms | 否 | 0.00 | 分离攻击/持续段分别加减，改变「硬度」而不改静态电平。 |

## 动态 / dynamics

| ID | 模块 | 关键参数（默认） | 静态增益 | 峰均比 | 底噪 | 延迟 | 非线性 | 单声道风险 | 算法说明 |
|---|---|---|---|---|---|---|---|---|---|
| `dynamics.clipper` | 软削波 / Soft Clipper | drive_db=3dB · ceiling_db=-1.5dBFS | +0.0 dB | -2.5 dB | -70 dB | 0.0 ms | 是（4x） | 0.00 | 硬性控制峰值的饱和级，效率高但失真上升快，属高风险链路末端。 |
| `dynamics.compressor` | 母线压缩 / Bus Compressor | threshold_db=-18dBFS · ratio=3 · attack_ms=12ms · release_ms=220ms | +3.0 dB | -2.0 dB | -90 dB | 0.0 ms | 否 | 0.00 | 峰值/RMS 压缩控制整体起伏，需为 makeup 预留静态增益余量。 |
| `dynamics.duck` | 侧链闪避 / Sidechain Ducking | depth_db=-8dB · release_ms=400ms · trigger_hz=200Hz | +0.0 dB | +0.6 dB | +0 dB | 0.0 ms | 否 | 0.00 | 由外部/内置触发信号压低电平，用于人声压过音乐的场景。 |
| `dynamics.gate` | 扩展/门限 / Expander / Gate | threshold_db=-42dBFS · ratio=2 · attack_ms=8ms · release_ms=200ms | +0.0 dB | +0.4 dB | -6 dB | 0.5 ms | 否 | 0.00 | 压低底噪与尾音，低于阈值的信号按比率衰减。 |
| `dynamics.limiter` | 真峰值限制器 / True Peak Limiter | ceiling_db=-1dBTP · release_ms=180ms · lookahead_ms=2ms | +0.0 dB | -1.5 dB | +0 dB | 2.0 ms | 否（4x） | 0.00 | 4x 过采样真峰值限制，保证输出不超过天花板。 |
| `dynamics.multiband` | 三频段压缩 / 3-Band Multiband Comp | low_ratio=3 · mid_ratio=2.5 · high_ratio=2 · threshold_db=-20dBFS | +2.0 dB | -1.8 dB | -88 dB | 1.2 ms | 否 | 0.00 | 120 Hz / 2.5 kHz 分频后分带压缩，精准控制低频冲击与中频密度。 |
| `dynamics.parallel` | 并行压缩 / Parallel Compressor | threshold_db=-24dBFS · ratio=6 · blend=0.3 · makeup_db=6dB | +3.0 dB | -1.2 dB | -84 dB | 0.0 ms | 否 | 0.00 | 重压支路与干声混合，提升低电平细节而控制峰值。 |
| `dynamics.upward` | 上行压缩 / Upward Compressor | threshold_db=-34dBFS · ratio=1.8 · max_gain_db=6dB | +6.0 dB | -0.6 dB | -20 dB | 0.0 ms | 否 | 0.00 | 抬升低电平内容，增加「在场感」，同时抬升底噪，需谨慎配余量。 |

## 空间 / spatial

| ID | 模块 | 关键参数（默认） | 静态增益 | 峰均比 | 底噪 | 延迟 | 非线性 | 单声道风险 | 算法说明 |
|---|---|---|---|---|---|---|---|---|---|
| `spatial.depth` | 距离空气吸收 / Distance / Air Absorption | distance_m=3m · mix=0.3 · lowpass_hz=9000Hz | -1.0 dB | +0.2 dB | -80 dB | 6.0 ms | 否 | 0.00 | 远距离低通与延迟，制造纵深；会增加延迟并压暗高频。 |
| `spatial.early` | 早期反射簇 / Early Reflection Cluster | predelay_ms=18ms · level_db=-16dB · spread=0.5 | -6.0 dB | +0.8 dB | -60 dB | 18.0 ms | 否 | 0.40 | 预延迟后的离散反射，建立房间尺度感，成本低于完整混响。 |
| `spatial.haas` | 哈斯延迟 / Haas Delay | delay_ms=12ms · gain_db=-4dB | +0.0 dB | +0.5 dB | +0 dB | 12.0 ms | 否 | 0.90 | 侧声道 5-30 ms 延迟制造方向感，对单声道兼容影响最大。 |
| `spatial.monobass` | 低频单声道锚定 / Bass Mono Anchor | freq_hz=120Hz · slope_db_oct=12dB/oct | +0.0 dB | -0.3 dB | +0 dB | 0.0 ms | 否 | 0.00 | 强制低频中置，提升单声道兼容度，是拓宽类模块的安全搭档。 |
| `spatial.panner` | 对象声像 / Object Panner | azimuth_deg=15° · distance_m=1.5m · elevation_deg=0° | +1.0 dB | +0.0 dB | +0 dB | 0.0 ms | 否 | 0.00 | 等功率声像与距离衰减，把单声道源放到指定方位。 |
| `spatial.plate` | 板式混响 / Plate Reverb | decay_s=1.2s · brightness=0.6 · wet=0.18 | -4.0 dB | +0.4 dB | -46 dB | 0.0 ms | 否 | 0.30 | 高密度板式混响，适合人声与流行制作，湿声能量集中在中高频。 |
| `spatial.room` | 算法房间混响 / Algorithmic Room Reverb | decay_s=0.8s · predelay_ms=12ms · damping=0.45 · wet=0.22 | -3.0 dB | +0.5 dB | -48 dB | 12.0 ms | 否 | 0.20 | 短混响建立空间归属，湿声会抬升噪声底与持续段电平。 |
| `spatial.width` | 中侧扩展 / Mid/Side Widener | width=1.25 · mono_below_hz=120Hz | +2.0 dB | -0.2 dB | +0 dB | 0.0 ms | 否 | 0.80 | 放大侧信号拓宽声场，低频单声道化保护兼容性。 |

## 风险分级约定

- `nonlinear=True` 的模块在预算中被追加 **1.5 dB** 保守余量，且在输入峰值高于 **-6 dBFS** 时额外下压。
- `headroom_credit_db > 0` 表示模块可回收峰值（HPF、限制器、去齿音、单声道锚定）；限制器/削波的信用**只在确实超天花板时生效**。
- `mono_risk ≥ 0.8` 的模块（宽扩展 >1.05、哈斯）会触发 `medium` 风险标记；听评前必须通过单声道兼容性检查。
- 参考 DSP 的噪声底与延迟为工程近似值，用于流程验证；接入真实插件时应按实测值更新 manifest。

## 外部模块 manifest

示意（完整示例见 `examples/external_manifest.json`）：

```json
{ "modules": [ {
  "id": "timbre.vendor_eq", "name": "厂商 EQ", "name_en": "Vendor EQ",
  "axis": "timbre", "family": "tone-shaping", "summary": "外部注入的均衡模块",
  "params": [{"key": "gain_db", "minimum": -6, "maximum": 6, "default": 0, "unit": "dB"}],
  "peak_gain_db": 6.0, "crest_delta_db": 0.0, "noise_floor_db": -110,
  "latency_ms": 0.0, "nonlinear": false, "headroom_credit_db": 0,
  "mono_risk": 0.0, "dsp": "bell"
} ] }
```

```python
from audiofx_copilot.modules import load_manifest
load_manifest('examples/external_manifest.json')
```
