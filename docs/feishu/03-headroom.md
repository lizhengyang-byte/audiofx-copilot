<title>03 余量预算（HEADROOM）</title>

# 余量预算（Head-room Budgeting）

> 目标：在任何算法、任何参数下，链路都不会把节目削掉；并且每个模块都知道自己"花掉"或"回收"了多少余量。

## 为什么不能只用一个 makeup 旋钮

一个母线 makeup 旋钮只能保证**最终**电平；它不能解释：

- 饱和级前是否已经太热（非线性对输入电平高度敏感）；
- 压缩器在节目间隙释放时会不会把峰值顶出去；
- 宽扩展是否把侧信号推到单声道不可用；
- 混响湿声是否把底噪抬到不可接受。

所以本工具把预算拆到**每一级**，并记录每一级的"静态增益 / 峰均比 / 非线性余量 / 峰值回收 / 修整"。

## 模型

```Python
allowed_peak = min(-1.0 - 2.0, -1.0)   # 天花板 -1 dBTP + 2 dB 规划裕度 = -3.0 dBFS
running = source_peak + post_gain

for node in chain:
    gain   = stage_gain_db(node)                 # 当前参数下的静态增益
    crest  = max(0, crest_delta(node))           # 只预算“峰均比变大”
    nl     = 1.5 dB if node.nonlinear else 0     # 非线性保守余量
    credit = node.headroom_credit_db
    if node.dsp in ("limiter", "clipper") and running < allowed_peak:
        credit = 0                               # 没峰可削时，信用不存在

    running += gain + crest + nl - credit
    trim = min(0, allowed_peak - running)        # 需要才压，压在本级之前
    if node.nonlinear and running + trim > -6:   # 非线性级额外 3 dB 输入余量
        trim += -6 - (running + trim)
    running += trim
```

## 静态增益模型（按算法）

| 处理器 | 计入的静态增益 |
|-|-|
| tilt / bell | 正向倾斜/提升量的 50% / 100% |
| saturation | 0（归一化 tanh，但另计峰均比与非线性余量） |
| exciter | 2 dB × amount/100 |
| transient | max(0, attack) + max(0, sustain) |
| compressor | makeup（最坏情况：完全没有增益衰减） |
| parallel_comp | blend × makeup |
| multiband | makeup |
| upward | 0.6 × max_gain |
| width | (width − 1) × 3 dB |
| limiter / clipper | 0（峰值由天花板决定） |

## 峰值信用（credit）的边界

| 模块 | 信用 | 生效条件 |
|-|-|-|
| 低频切除 | 1.8 dB | 总是（实际回收低频能量） |
| 真峰值限制器 | 2.0 dB | **仅当本级预测峰值高于目标** |
| 软削波 | 0（靠 crest −2.5 表达风险） | 高风险，不作为常规信用 |
| 动态去齿音 | 0.6 dB | 总是 |
| 低频单声道锚定 | 0.4 dB | 总是 |

这条规则避免了"链路本来只有 −20 dBFS，却因为挂了限制器被预算成 −23 dBFS"的假精度。

## 闭环校准

静态模型永远会偏。渲染后：

```Python
target = ceiling_db - margin_db          # -3.0 dBTP
for _ in range(4):
    measured = true_peak_db(render)
    delta = target - measured
    if abs(delta) <= 0.15: break
    chain.post_gain_db += delta
    replan(); re-render(); re-measure()
```

作用有两个：

1. **安全**：任何候选最终都在 −3 dBTP 附近，不会因为模型低估而超天花板。
2. **可比**：所有候选被拉到同一峰值，听评不会退化成响度偏好测试。

`post_gain_db` 记录在 `Chain` 上，报告里显示为 `__calibration__` 动作，可追溯。

## 一个工作示例

鼓组信号源峰值 −2.85 dBFS，意图"电影感、宽声场、有冲击力"：

| 级 | 模块 | 静态增益 | 峰均比 | 非线性 | 信用 | 修整 | 预算峰值 |
|-|-|-|-|-|-|-|-|
| 1 | 整体倾斜EQ | +0.6 | 0 | 0 | 0 | −3.0 | −5.2 |
| 2 | 低频切除 | 0 | 0 | 0 | 1.8 | 0 | −7.0 |
| 3 | 临场感提升 | +3.1 | +0.3 | 0 | 0 | 0 | −3.7 |
| 4 | 瞬态塑形 | +1.8 | +1.8 | 0 | 0 | −1.8 | −3.0 |
| 5 | 磁带饱和 | 0 | +1.2 | +1.5 | 0 | −0.7 | −3.0 |
| 6 | 三频段压缩 | +3.0 | 0 | 0 | 0 | 0 | −3.0 → 实测 −3.2 |

> 数字为示例量级；实际值来自 `run` 输出的 `headroom.stages`。

## 已知局限

- 峰均比增量按"最坏对齐"累加，偏保守；对强压缩节目会多压 1–2 dB。
- 压缩器的增益衰减未建模，只按 makeup 计最坏情况；闭环校准会补回部分偏差。
- 真峰值用 4x 过采样估计，非 ITU-R BS.1770-4 的 12x/48-tap 滤波器；对交付够用，对合规认证不够。