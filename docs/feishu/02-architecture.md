<title>02 架构设计（ARCHITECTURE）</title>

# 架构

## 一次会话的数据流

```Plaintext
flowchart LR
    A[自然语言意图] --> B[意图解析\nparse_intent]
    B --> C[候选生成\n3–4 个链路]
    C --> D[逐级余量预算\nplan_headroom]
    D --> E[参考 DSP 渲染\nNumPy/SciPy]
    E --> F[客观验证\n信号 + 功能]
    F -->|未通过| G[规则修正\nadjust.propose]
    G --> D
    F -->|通过| H[真峰值闭环校准\n-3 dBTP 对齐]
    H --> I{验证门\npassed?}
    I -->|否| G
    I -->|是| J[听感评价\n五维 + ABX]
    J --> K[排名 / 推荐]
    K --> L[报告 Markdown/HTML\nWAV 预览]
```

关键点：

1. **预算先于渲染**。`headroom.plan_headroom()` 只看模块元数据与参数，得到每个节点的 `trim_db`、`stage_gain_db`、累计保守峰值；渲染器严格按该预算执行，因此"计划"和"实际"可以逐级对照。
2. **验证不信任计划**。`validate.validate()` 重新测量渲染结果；如果实测峰值高于预测 0.15 dB 以上，`pipeline._calibrate()` 会整体回拉并重测（最多 4 次）。
3. **听评被代码门控**。`perceive.evaluate()` 在缺少报告或报告失败时抛 `GateViolation`，CLI、API、报告都无法绕过。
4. **修正也是被测对象**。`adjust.propose()` 只改参数/旁通/追加安全模块；改完重新走预算→渲染→验证，而不是"改完就算好了"。

## 模块分层

| 层 | 文件 | 职责 | 不负责 |
|-|-|-|-|
| 领域模型 | `models.py` | 模块/节点/链路/候选/报告的数据结构与序列化 | 任何 DSP |
| 模块库 | `modules.py` | 24 个参考模块、算法元数据、外部 manifest 加载 | 参数合法性之外的计算 |
| DSP | `dsp.py` | 每个模块的参考实现（会削波、会加噪、有延迟） | 指标判断 |
| 预算 | `headroom.py` | 逐级增益分账、非线性余量、峰值信用 | 渲染 |
| 设计 | `candidates.py` | 意图关键词→特征→四类候选 | 验证 |
| 验证 | `validate.py` | 真峰值、削波、噪声、THD、单声道、延迟、频谱、旁通 | 听感 |
| 听评 | `perceive.py` | 五维评分聚合、置信区间、ABX、排名、门控 | 客观测量 |
| 修正 | `adjust.py` | 失败项→参数动作 | 决定是否通过 |
| 编排 | `pipeline.py` | 会话状态机、闭环校准、产物落盘 | UI |
| 呈现 | `report.py`, `cli.py`, `api.py`, `web/` | 报告、CLI、HTTP、单页界面 | 业务规则 |

## 会话状态机

```Plaintext
designed → validated → (calibrated) → listened → recommended
             ↘ failed → adjust → validate ↺ (最多 3 轮) → rejected
```

- `designed`：链路生成、预算完成，未渲染。
- `validated`：客观验证全部通过。
- `failed`：仍有 fail 项；可进入修正循环。
- `rejected`：修正轮次用尽仍未通过；不进入听评。
- `listened`：听评完成但未夺魁。
- `recommended`：综合排名第一且无低于 3 分的维度。

## 为什么不用一个大模型端到端生成参数

- **可审计**：每个数字都能追到模块元数据、预算公式或实测指标。
- **可复验**：修正动作是结构化参数变更，重跑结果确定。
- **可比**：候选共享同一测试信号、同一峰值目标、同一评分协议。
- 大模型适合做意图解析与方案叙述；**电平与失真必须由测量决定**。

## 扩展点

| 想扩展 | 改哪里 |
|-|-|
| 新模块 | `modules.py` 或 `load_manifest()` + `dsp.PROCESSORS` 注册处理器 |
| 新意图词 | `candidates.KEYWORDS` |
| 新验证项 | `validate._checks()` + `Thresholds` |
| 新听评维度 | `perceive.DIMENSIONS` + 面板 JSON |
| 新修正规则 | `adjust.propose()` |
| 接真实插件 | 在 `dsp.render_node()` 前做离线渲染适配，保持 `ModuleSpec` 元数据实测 |

## 线程与性能

- 单候选一次完整验证 ≈ 3 次渲染（节目信号 + 正弦探针 + 旁通切片）；4 候选 × 最多 4 轮修正，4 秒节目信号在普通笔记本约 20–40 秒。
- 卷积混响使用 `scipy.signal.fftconvolve`；如需实时，替换为分区卷积并缓存 IR。
- FastAPI 为同步实现，适合本地工作台；生产化应改为任务队列 + 轮询/SSE。