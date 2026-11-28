<title>14 听评统计（STATS）</title>

# 听评数据统计：偏好模型与多因素方差分析

> 目标：把“几个人打分”变成可检验的结论——谁更好、好多少、差异是否显著、是否只是听评人或条件造成的。

## 1. 输入格式

两种都支持，按需选一种：

**面板结构**（与 `examples/panel_template.json` 一致）：

```JSON
{
  "candidates": {
    "cand-a": {
      "scores": {"L1": {"timbre_naturalness": 4, "dynamic_expressiveness": 4,
                         "spatial_coherence": 3, "artifact_absence": 4, "usefulness": 4},
                 "L2": {...}},
      "abx_trials": 16, "abx_correct": 11
    }
  }
}
```

**长表 rows**（便于从 Excel / CSV 直接转）：

```JSON
{"rows": [
  {"listener": "L1", "candidate": "cand-a", "condition": "headphones", "score": 4.2},
  {"listener": "L1", "candidate": "cand-a", "condition": "speaker", "score": 3.8}
]}
```

五维分数先折叠为每人每候选的均分（`overall()`），再做偏好与方差分析；不想折叠时可直接传 `score`。

## 2. 描述统计

`descriptives` 每人每候选输出：

| 字段 | 含义 |
|-|-|
| `mean` | 均分 |
| `ci95` | 按听评人 bootstrap 的 95% 置信区间 |
| `strength` | 相对该听评人自身基准的强度（去掉个人打分尺度差异） |
| `se` | 标准误 |
| `p_first` | 该候选排第一的概率（bootstrap） |

## 3. Bradley–Terry 偏好模型

- 由两两比较生成胜场矩阵：同一听评人对两候选的均分比较，同分记弃权。
- 拟合用 **MM / Zermelo 迭代**，而不是梯度下降：候选被完全支配时也不会溢出。
- 半胜平滑 `wins + 0.5`，保证强度有限、可比较，不会出现无穷大。
- 数值 Hessian 求标准误；输出 `strength`（logit 尺度，可换算胜率）与 `rank`。
- `rank_probabilities` 对听评人做 bootstrap，给出每个候选“排第一”的概率，而不是只看点估计。

强度是相对的：`strength=0` 表示与平均候选持平，不是“无差异”。

## 4. 多因素方差分析

`two_way_anova` 使用序贯 Type I 平方和，依次检验：

1. **candidate**：候选间是否存在真实差异；
2. **第二因子**（如 `condition`、`listener`）：条件/听评人是否显著；
3. **交互**：候选的优势是否依赖条件。

输出 `F`、`p`、偏 η²（`partial_eta_sq`）。当第二因子缺失或只有一个水平时，退化为 `one_way_anova`。

判读建议：

- `candidate` 显著、交互不显著 → 结论可以跨条件推广；
- `candidate` 显著、交互显著 → 必须分条件报告，不能合并成一个“总冠军”；
- `candidate` 不显著 → 不要用平均分高低下结论，样本量不足或差异不可闻。

## 5. 与验证闭环的关系

统计只在**客观验证通过之后**运行：

```Plaintext
候选生成 → 预检 → 客观验证（峰值/THD/单声道/延迟）→ 听评采集 → 统计分析 → 结论
```

验证未过的候选不进入偏好矩阵；否则“更差但未被淘汰”的候选会污染强度估计。

## 6. CLI / API

```Bash
python -m audiofx_copilot.cli stats examples/panel_template.json --json
python -m audiofx_copilot.cli stats examples/panel_template.json --bootstrap 1000 --out runs/stats.json
```

HTTP：`POST /api/stats`，body `{"data": {...}, "bootstrap": 500}`。

## 7. 限制

- 样本量小（<6 人）时 bootstrap 区间很宽，结论只能当方向性参考。
- 序贯 Type I 在因子不平衡时对顺序敏感；需要 Type II/III 时应换 statsmodels，本项目刻意保持零额外依赖。
- 偏好模型假设“同一听评人的比较可传递”，实际听评会有疲劳与顺序效应，需在采集阶段用随机顺序抵消。
- 不提供显著性“自动裁决”，p 值与强度必须一起看。
