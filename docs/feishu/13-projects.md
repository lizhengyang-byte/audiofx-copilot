<title>13 多轨工程（PROJECTS）</title>

# 多轨 / 总线工程与 stem 级并行链路

> 目标：把“单条链路验证”升级成“整首作品的链路验证”，并且仍然保持先客观达标、再听感评价的顺序。

## 1. 数据模型

```Plaintext
Project
├── tracks[]        Track(name, stem, chain[], pan, mailbox...)
├── buses[]         Bus(name, chain[], gain_db)
├── sends[]         ParallelSend(from_track, to_bus, chain[], gain_db)
└── master          Chain + 目标真峰值（默认 -3 dBTP）
```

JSON 往返由 `Project.to_dict()` / `project_from_dict()` 保证，字段名稳定，可直接入库或进版本控制。示例：

- `examples/project-music.json`
- `examples/project-podcast.json`
- `examples/project-parallel-vocal.json`

## 2. 三套模板

| 模板 | 轨道 | 总线 | 设计意图 |
|-|-|-|-|
| `podcast` | host / guest / music | voice、music | 双人声各自动态与齿音控制，音乐走独立总线做空间与音量管理 |
| `music` | drums / bass / vocal | music | 鼓、贝斯、人声三轴分层，总线统一收尾 |
| `parallel-vocal` | vocal / monobass | vocal | 人声主链 + 并行饱和 send；monobass 专门补空间轴，避免低频相位打架 |

模板只是**起点**，所有参数都可改；`project init --template ...` 会写出一份可编辑的 JSON。

## 3. 信号余量的分层处理

余量不是“整条链最后一个 limiter 拍一下”，而是逐级预算：

1. **逐轨**：按链路最大频段增益与非线性强度估算所需余量，`plan_headroom()` 给出目标峰值，应用 `trim`。
2. **逐 send**：并行支路单独算余量，防止并行饱和把总线顶爆。
3. **逐总线**：总线链再算一次，应用总线 trim。
4. **主总线**：求和后渲染，测真峰值；若超过目标，做 -3 dBTP 闭环校准，最多 4 次迭代，收敛后记录实际值。

求和采用恒定功率 pan（-3 dB 中心），避免能量随声像位置漂移。

## 4. 并行链路的验证方式

- 每条 send 渲染后按 `gain_db` 叠加回目标总线，保持与主链同源、同相位起点。
- `dry_mix.wav` 是同源、同增益、同 pan 但**全链旁通**的参考，用于：

  - 计算整体残差与可闻差异；
  - 项目级 bypass 校验：旁通所有链、跳过 send 后与 dry mix 比较，残差应接近 0。
- `_validate_mix()` 复用单链 `validate._checks`，因此峰值、真峰值、DC、单声道损失、有限性口径完全一致。
- THD 只在 master 链上用正弦探针测量，并标注 `thd_scope="master"`，不把多轨节目素材的“非线性”误当成插件失真。

## 5. 输出

`render_project(project)` 返回结构化结果；`write_project_outputs()` 落盘：

```Plaintext
runs/project-<stamp>/
├── mix.wav            主总线成品
├── dry_mix.wav        全旁通参考
├── stems/*.wav        逐轨 stem（已应用轨内链与 trim）
├── project.json       本次渲染使用的完整工程
└── report.md          验证表 + 链路清单 + 余量预算
```

## 6. CLI / API

```Bash
# 模板
python -m audiofx_copilot.cli project templates
python -m audiofx_copilot.cli project init --template music --out examples/project-music.json

# 渲染 + 验证（可选导出音频）
python -m audiofx_copilot.cli project render examples/project-music.json --out runs/music --audio

# 导出 DAW 工程
python -m audiofx_copilot.cli project export examples/project-music.json --format rpp --out runs/music.rpp
```

HTTP：

- `GET /api/project/templates`
- `POST /api/project/run`，body `{"project": {...}, "render_audio": true}`
- `GET /api/project/mix/{stamp}`
- `POST /api/project/export/{rpp|als}`

## 7. 验收口径

一个多轨工程算“通过”，必须同时满足：

1. 所有 stem 与 mix 有限、无 NaN/Inf；
2. 每级预算后的实际峰值不超目标；
3. master 真峰值 ≤ 目标（默认 -3 dBTP）；
4. bypass 残差低于阈值；
5. 单声道折叠损失在可接受范围（有空间轴时尤其关注）。

听感评价（ABX / 偏好）只在 1–5 全过之后才允许进入，顺序不可颠倒。
