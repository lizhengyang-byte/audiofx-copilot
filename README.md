# AudioFX Copilot · 音效链路 AI 辅助工作台

[![tests](https://img.shields.io/badge/tests-45%20passed-2e7d32)](tests) [![CI](https://github.com/lizhengyang-byte/audiofx-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/lizhengyang-byte/audiofx-copilot/actions/workflows/ci.yml) [![python](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml) [![license](https://img.shields.io/badge/license-MIT-546e7a)](LICENSE)

![AudioFX Copilot](docs/assets/banner.svg)

> 输入一句创作意图，工具在 **音色 / 动态 / 空间** 三个方向里选模块、组链路、配参数；
> 先按算法特性逐级预留信号余量，再生成可比候选，**先验证信号与功能，达标后才做听感评价**；
> 失败则自动调整参数并重新测量，直到通过或被否决。

它**不是**"一键变好听"的滤镜，也**不是**只会堆插件的推荐器。它是一套面向混音、母带、播客与现场扩声的**链路设计 + 验证工作台**：把设计意图、余量预算、渲染测量、听感评价、工程交付串成一条可审计的闭环，每一步都留下可复核的数字。

English abstract: *AudioFX Copilot turns a natural-language mixing intent into comparable effect chains across timbre, dynamics and spatial axes. It budgets head-room from each algorithm's declared behaviour, validates the rendered signal and function first, and only then runs a gated perceptual review; failures trigger measurable parameter repairs and re-validation.*

---

## 目录

- [产品一览](#产品一览)
- [为什么需要它](#为什么需要它三个真实的工程问题)
- [能力地图](#能力地图)
- [一条链路如何跑完](#一条链路如何跑完)
- [三条硬规则](#三条硬规则)
- [听评与统计](#听评与统计从打分到可检验的结论)
- [多轨 / 总线与 DAW 交付](#多轨--总线与-daw-交付)
- [真实插件测量](#真实插件测量vst3--au-离线宿主)
- [快速开始](#快速开始)
- [工作台、CLI 与 API](#工作台cli-与-api)
- [模块库](#模块库24-个参考模块)
- [文档地图](#文档地图)
- [项目结构](#项目结构)
- [质量与可复现](#质量与可复现)
- [Roadmap](#roadmap)
- [边界与限制](#边界与限制)

## 产品一览

| 维度 | 现状 |
|---|---|
| 参考模块 | 24 个，三方向各 8 个，全部带算法元数据 |
| 客观检查 | 13 项，功能 / 信号 / 质量代理三层 |
| 候选策略 | 保守保真 · 平衡推荐 · 表现力优先 · 单声道安全 |
| 工程能力 | 单链、多轨 / 总线、并行 send、stem 级输出 |
| 插件 | VST3 / AU 离线宿主（可选依赖 `pedalboard`），五组探针实测 |
| 听评统计 | 五维评分 + ABX，Bradley–Terry 强度、bootstrap、双因素 ANOVA |
| 交付 | Markdown / HTML 报告 + 四类图表 + WAV + Reaper `.rpp` / Ableton `.als` |
| 接口 | CLI、FastAPI 单页工作台、HTTP API 三套入口共用同一 pipeline |
| 质量 | 45 项自动化测试，Python 3.10 / 3.11 / 3.12 CI |

## 为什么需要它：三个真实的工程问题

混音链路的难点往往不在"有没有好插件"，而在三件靠经验硬扛的事。

1. **响度会掩盖差异。** 两条链路谁"更好"，常常只是谁更响；电平不对齐，A/B 就没有意义。
2. **余量靠试出来。** 饱和、压缩、混响叠加后，哪一级会顶爆、该在哪一级先压，凭耳朵反复试成本高，而且不可复现。
3. **听感结论没有证据链。** "我觉得更自然"无法回溯：用了什么模块、参数多少、信号是否真的达标、听评是否在达标之后做的。

这个工具的解法是三条一一对应的硬规则：**真峰值对齐**、**按算法事实逐级预算**、**验证门 + 链路指纹**。三条都落到代码里，而不是写在文档里的约定。

## 能力地图

![能力地图](docs/assets/capability-map.svg)

设计侧负责"怎么组链"，验证侧负责"信号是否达标"，交付侧负责"能不能听、能不能算、能不能开工"。三侧共用同一套预算与报告代码——CLI、API 与工作台不存在两套逻辑。

## 一条链路如何跑完

![工作流](docs/assets/pipeline.svg)

主流程是一个状态机，不是若干脚本的拼接。每一步的输出都是下一步的判据：

1. **意图解析**：把"温暖、人声自然、动态克制"这类描述转成 14 维特征（亮度、暖度、空间宽度、单声道安全、低延迟、播客倾向等）。
2. **候选生成**：按四类定位各生成一条链路，覆盖三方向且模块数量受控，避免"堆插件"式方案。
3. **逐级余量预算**：从源峰值出发，逐级累计增益与风险，算出每一级之前需要的前置修整。
4. **DSP 渲染**：NumPy / SciPy 参考实现，含 4 倍过采样、卷积混响与真峰值限制器——它会失真、加噪、引入延迟，指标才有意义。
5. **客观验证**：功能、信号、质量代理三层共 13 项，未通过不进入听评。
6. **真峰值闭环校准**：渲染后实测真峰值，迭代修正 `post_gain_db`，把候选对齐到 −3 dBTP。
7. **听评与排名**：五维评分 + ABX；模拟面板强制标注"仅演示流程"。
8. **交付**：报告、图表、WAV、多轨工程与 DAW 工程文件。

```bash
pip install -e ".[dev]"
audiofx run "电影感、宽声场、低频有冲击力" --stem drums --seconds 4 --out runs
audiofx serve --port 8000
```

## 三条硬规则

### 1. 余量来自算法特性，不是拍脑袋

每个模块声明自己在**默认参数下**的静态增益、峰均比变化、噪声底、延迟、非线性属性与单声道风险；规划器只维护一个 running peak，逐级滚动：先累计静态增益与峰均比增长、扣掉本级可用的限幅信用，再看还差多少需要在这一级之前压掉；非线性级额外预留 3 dB。

![逐级余量预算](docs/demo/cinematic-drums/assets/headroom_budget.svg)

上图是真实演示的预算结果：饱和级被压到 −6.0 dB，限制器级 −5.0 dB，其余按需 −3.0…−4.8 dB，最终输出收敛在 −3.0 dBFS 目标线。规划是静态模型，渲染后还会做**真峰值闭环校准**（最多 4 轮），把所有候选对齐到同一目标——这一步决定了 A/B 是否公平。

详见 [docs/HEADROOM.md](docs/HEADROOM.md)。

### 2. 先验证，后听评

`Pipeline.listen()` 在候选缺少 `ValidationReport` 或未通过时抛 `GateViolation`；CLI 与 API 也不会把未达标候选送进听评。验证分三层：

| 层 | 检查 |
|---|---|
| 功能 | 三方向覆盖、全旁通直通一致性（≤ −80 dB 残差） |
| 信号 | 真峰值 ≤ −1 dBTP、采样峰值 ≤ −0.5 dBFS、零削波、有效余量 ≥ 2 dB、底噪 ≤ −45 dBFS、延迟 ≤ 40 ms |
| 质量代理 | 1 kHz 正弦 THD+N ≤ 3%、单声道相关度与叠加电平、峰均比保留、分频段增益 ≤ +9 dB |

![验证矩阵](docs/demo/cinematic-drums/assets/validation_matrix.svg)

`ValidationReport` 同时记录**链路指纹**（节点顺序、模块、参数、旁通、trim 与 `post_gain_db` 的摘要）。听评前重新计算指纹，不一致直接抛 `GateViolation`：验证过的链路不能被悄悄改参数后复用旧报告。

### 3. 候选必须可比

同一意图、同一测试信号、同一 −3 dBTP 峰值目标，生成**保守保真 / 平衡推荐 / 表现力优先 / 单声道安全**四种定位；比较表直接给真峰值、有效余量、THD、延迟与听评总分，读者能看出差异来自设计还是来自电平。

| 候选 | 定位 | 真峰值 | 有效余量 | 听评总分 |
|---|---|---|---|---|
| safe-43103a52 | 保守保真 | −3.0 dBTP | 3.0 dB | 4.33 |
| balanced-1c07f762 | 平衡推荐 | −3.0 dBTP | 3.0 dB | 4.39 |
| expressive-80718a0e | 表现力优先 | −3.0 dBTP | 3.0 dB | 4.31 |
| mono-70db199f | 单声道安全 | −3.0 dBTP | 3.0 dB | 4.30 |

## 听评与统计：从打分到可检验的结论

听评只在验证通过后发生。评分采用五维：音色自然度、动态表现力、空间一致性、瑕疵抑制、制作可用性；同时记录 ABX 试验次数、正确数与备注。真实数据用 `--real-panel` 导入 JSON，内置模拟面板只用于演示与 CI，并在报告与结论里强制标注。

![听感雷达](docs/demo/cinematic-drums/assets/listening_radar.svg)

统计不做到"平均分排名"就收工，而要同时回答两个问题：**好多少**，以及**这个差异是否可能只是噪声**。

- **偏好强度**：Bradley–Terry 模型，MM / Zermelo 迭代拟合（被全胜的候选也不溢出），半胜平滑 `wins + 0.5`，数值 Hessian 给标准误，再对听评人做 bootstrap 得到"排第一"的概率。
- **显著性**：序贯 Type I 双因素 ANOVA，依次检验 candidate、第二因子（如 `condition`）与交互，输出 `F`、`p` 与偏 η²。

演示数据的结论形态：candidate `F≈194.48`、`p≈0`、`η²≈0.903`；condition `p≈0.0013`；交互 `p=1.0`——候选差异显著且不随条件翻转，可以跨条件报告，但 condition 本身的主效应要写清楚。

判读规则固定下来：candidate 显著且交互不显著 → 可跨条件；交互显著 → 必须分条件报告；candidate 不显著 → 不许拿平均分高低下结论。详见 [docs/STATS.md](docs/STATS.md)。

## 多轨 / 总线与 DAW 交付

单链验证解决"这条链好不好"，多轨工程解决"整首作品成不成立"。数据模型是 `Project → Track / Bus / ParallelSend → master`，三套模板覆盖典型场景：

| 模板 | 轨道 | 总线 | 设计意图 |
|---|---|---|---|
| `podcast` | host / guest / music | voice、music | 双人声各自动态与齿音控制，音乐独立总线 |
| `music` | drums / bass / vocal | music | 鼓、贝斯、人声三轴分层，总线统一收尾 |
| `parallel-vocal` | vocal / monobass | vocal | 人声主链 + 并行饱和 send，monobass 补空间轴 |

余量不是"最后 limiter 拍一下"，而是逐轨、逐 send、逐总线各自预算，master 求和后做 −3 dBTP 闭环校准（最多 4 轮）。声像用恒定功率 pan；`dry_mix.wav` 是同源同增益的全旁通参考，用来做项目级 bypass 残差校验。THD 只在 master 链用正弦探针测，并标注 `thd_scope="master"`。

交付侧提供两条出口：

- **Reaper `.rpp`**：`PROJNOTES` 元信息、每条总线一个 folder track（`ISBUS 1 1`）、stem / mix 作为音频 item、每轨 `NOTES` 记录链路与 sends。
- **Ableton `.als`**：gzip XML 骨架，含 `AudioTrack`、`ClipSlot`、`AudioClip`、`SourceFile`、`TrackGroup`、`Volume` 与 MasterTrack 引用。

插件 32 位标识无法凭空得到，因此**不伪造 FXCHAIN、不写设备链**；完整 FX 拓扑写进同名 `.audiofx.json` sidecar。工程结构可被 `parse_reaper` / `parse_ableton` 回读，用于往返测试与审计。

演示产物：[docs/demo/music-project/report.md](docs/demo/music-project/report.md)（含 `project.json`、`music.rpp`、`music.als`、sidecar 与统计结果）。

## 真实插件测量：VST3 / AU 离线宿主

参考 DSP 是教学级近似，真实插件必须真测。`plugin_host.py` 用 `pedalboard` 作为离线宿主（可选依赖），五组确定性探针从"只听输出"反推元数据：

| 探针 | 信号 | 推得的量 |
|---|---|---|
| 静态增益 | −18 dBFS 程序噪声 | 峰值增益、峰均比变化 |
| 底噪 | 数字静默 | 底噪电平、是否自生成信号 |
| 延迟 | 单点脉冲 | `latency_samples` / `latency_ms` |
| 非线性 | 1 kHz 正弦 | THD、THD+N |
| 空间 | 去相关立体声 | 单声道折叠风险 |

测得的增益、THD、延迟、底噪直接写回 `ModuleSpec`，后续预检、余量、候选比较、ABX 全部复用同一套 native 路径。宿主缺失、插件路径不存在、加载失败一律抛 `PluginHostUnavailable`——**不降级、不造假**，CLI 明确返回 `available=false` 并给安装提示。

## 快速开始

```bash
git clone https://github.com/lizhengyang-byte/audiofx-copilot.git
cd audiofx-copilot
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1) 看模块库与真实开源目录
audiofx modules --axis spatial
audiofx catalog            # 默认 4 条真实样例；--full 看抓取后的完整目录

# 2) 只设计候选（不渲染）
audiofx design "温暖、人声自然、动态克制，宽但单声道安全" --stem vocal

# 3) 设计 + 验证 + 听评 + 报告
audiofx run "电影感、宽声场、低频有冲击力" --stem drums --seconds 4 --out runs

# 4) 打开单页工作台
audiofx serve --port 8000   # http://127.0.0.1:8000

# 5) 多轨 / 插件 / 统计 / DAW
audiofx project templates
audiofx project render examples/project-music.json --out runs/music --audio
audiofx plugin status
audiofx stats examples/panel_template.json
audiofx project export examples/project-music.json --format rpp --out runs/music.rpp
```

一次 `run` 会写出：

```text
runs/
├── run-20261127-2140/
│   ├── input.wav
│   ├── balanced-1c07f762.wav      # 每个通过验证的候选一个预览
│   └── session.json               # 全量结构化结果
├── report.md
├── report.html
└── assets/*.svg                   # 余量预算 / 验证矩阵 / 听感雷达 / 电平对照
```

三套已提交的演示报告：[电影感鼓组](docs/demo/cinematic-drums/report.md) · [温暖人声](docs/demo/warm-vocal/report.md) · [播客低延迟](docs/demo/podcast-lowlatency/report.md)。每套都附完整验证矩阵、候选对比、逐级预算、听感结果与调整轨迹。

## 工作台、CLI 与 API

工作台是一个 FastAPI 单页应用，能改意图、看候选、听预览、读报告，与 CLI 共用同一 pipeline。

`POST /api/run` 请求体：

```json
{"intent": "温暖、人声自然、动态克制", "stem": "vocal", "seconds": 4, "simulated_listening": true}
```

<details>
<summary><b>完整 CLI</b></summary>

```text
audiofx modules [--axis timbre|dynamics|spatial] [--json]
audiofx design "意图" [--stem ...] [--seconds N] [--json-out candidates.json]
audiofx run "意图" [--stem ...] [--out runs] [--report/--no-report] [--real-panel panel.json]
audiofx evaluate examples/custom_chain.json [--stem vocal] [--listen/--no-listen]
audiofx serve [--host 0.0.0.0] [--port 8000]

audiofx project templates
audiofx project init --template podcast|music|parallel-vocal --out project.json
audiofx project render project.json [--out DIR] [--audio]
audiofx project export project.json --format rpp|als --out FILE [--audio-dir DIR] [--mix WAV]

audiofx plugin status [--json]
audiofx plugin measure binding.json [--json] [--out FILE]

audiofx stats panel.json [--bootstrap N] [--json] [--out FILE]
```

</details>

<details>
<summary><b>HTTP API</b></summary>

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/modules` | 模块库与元数据 |
| POST | `/api/run` | 设计与验证，返回候选与报告 |
| GET | `/api/wav/{stamp}/{name}` | 候选预览音频 |
| GET | `/api/report/{stamp}` | Markdown / HTML 报告 |
| GET | `/api/panel-template` | 听评 JSON 模板 |
| GET | `/api/project/templates` | 多轨模板列表 |
| POST | `/api/project/run` | 渲染并验证多轨工程 |
| GET | `/api/project/mix/{stamp}` | 多轨 mix 音频 |
| POST | `/api/project/export/{rpp\|als}` | 下载 DAW 工程 |
| POST | `/api/stats` | Bradley–Terry + ANOVA |
| GET | `/api/plugin/status` | 宿主与格式可用性 |

详见 [docs/API.md](docs/API.md)。

</details>

## 模块库：24 个参考模块

![模块库](docs/assets/modules.svg)

每个模块都带默认参数下的算法事实，而不是统一的 makeup 系数。完整参数、风险说明与外部注入方式见 [docs/MODULES.md](docs/MODULES.md)；第三方机架按同一 manifest schema 即可通过 `load_manifest()` 接入（[示例](examples/external_manifest.json)）。

真实开源目录另有一路：导入 PiPedal 的 LV2 插件 JSON（MIT，完整 75 条，仓库附 4 条真实样例），保留插件声明的参数范围。目录**只做发现**，在绑定 DSP 之前不宣称可渲染——这条边界写在 [docs/EXTERNAL_CATALOG.md](docs/EXTERNAL_CATALOG.md)。

## 文档地图

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 数据流、分层、状态机、扩展点 |
| [HEADROOM.md](docs/HEADROOM.md) | 余量模型、静态增益表、信用边界、闭环校准 |
| [EVALUATION_PROTOCOL.md](docs/EVALUATION_PROTOCOL.md) | 测试信号、阈值、听评与 ABX、修正规则 |
| [MODULES.md](docs/MODULES.md) | 24 个模块的参数与算法元数据 |
| [API.md](docs/API.md) | HTTP 接口与生产化注意事项 |
| [EXTERNAL_CATALOG.md](docs/EXTERNAL_CATALOG.md) | 真实开源 JSON 的来源、许可与绑定边界 |
| [PLUGIN_HOST.md](docs/PLUGIN_HOST.md) | VST3/AU 宿主、绑定文件、五组探针、失败边界 |
| [PROJECTS.md](docs/PROJECTS.md) | 多轨/总线模型、模板、分层余量、验收口径 |
| [STATS.md](docs/STATS.md) | 听评数据格式、Bradley–Terry、ANOVA |
| [DAW_INTEROP.md](docs/DAW_INTEROP.md) | Reaper/Ableton 导出能力与互操作边界 |
| [docs/feishu/](docs/feishu/README.md) | 全部项目文档的飞书 docx 导出镜像与同步清单 |

飞书主文档：https://my.feishu.cn/docx/MpkMdSnU3oOLpBxYvsScAqbCnye

## 项目结构

<details>
<summary><b>展开目录</b></summary>

```text
audiofx_copilot/
├── models.py      # ModuleSpec / Node / Chain / Candidate / 报告结构
├── modules.py     # 24 个参考模块 + manifest 加载
├── dsp.py         # NumPy/SciPy 参考实现（会失真、会加噪、会有延迟）
├── headroom.py    # 逐级余量预算
├── candidates.py  # 意图解析 + 四类候选生成
├── validate.py    # 客观验证与阈值
├── perceive.py    # 听评协议、门控、ABX、排名
├── external.py    # 真实开源目录导入（PiPedal LV2 JSON）
├── plugin_host.py # pedalboard 宿主、插件绑定、五组探针测量
├── project.py     # 多轨/总线/并行 send、模板、分层预算、工程渲染
├── stats.py       # Bradley–Terry、bootstrap、双因素 ANOVA
├── daw.py         # Reaper .rpp / Ableton .als 导出与回读
├── adjust.py      # 失败项 → 参数动作
├── pipeline.py    # 设计→预算→验证→校准→修正→听评→推荐
├── report.py      # Markdown/HTML + 图表
├── cli.py / api.py / web/index.html
tests/             # 45 项测试（26 核心 + 19 roadmap）
docs/              # 架构、模块、余量、评估协议、API、演示报告
docs/assets/       # README 使用的矢量插图（可重新生成）
docs/feishu/       # 飞书 docx 导出镜像 + 清单 + 同步脚本说明
examples/          # 快速上手、外部 manifest、听评模板、三套多轨工程、VST3 绑定
scripts/           # build_demo / build_roadmap_demo / build_readme_assets / 目录抓取
data/external/pipedal/   # 4 条真实样例 + SOURCE + MIT 许可
```

</details>

## 质量与可复现

```bash
pytest -q                             # 45 passed
python scripts/build_demo.py          # 重建三套演示报告与四类图表
python scripts/build_roadmap_demo.py  # 多轨工程 + DAW + 统计 + 插件状态
python scripts/build_readme_assets.py # 重建 README 插图
```

测试覆盖模块注册、余量单调性、候选三方向覆盖、门控阻断听评、失败调整后复验、真峰值校准、链路指纹、插件宿主失败边界、多轨分层预算、DAW 往返回读与统计拟合。CI 在 Python 3.10 / 3.11 / 3.12 上跑测试，并单独重建设演示报告、检查 Markdown 与验证矩阵图表是否生成。测试信号由 `signals.py` 确定性合成，不依赖外部音频素材。

## Roadmap

![Roadmap](docs/assets/roadmap.svg)

- [x] 真实插件测量（VST3/AU 离线渲染）— [PLUGIN_HOST.md](docs/PLUGIN_HOST.md)，`audiofx plugin measure`
- [x] 多轨/总线模板与 stem 级并行链路 — [PROJECTS.md](docs/PROJECTS.md)，`audiofx project render`
- [x] 听评数据统计增强（偏好模型、多因素方差分析）— [STATS.md](docs/STATS.md)，`audiofx stats`
- [x] 与 DAW 工程文件互通（Reaper/Ableton 工程导出）— [DAW_INTEROP.md](docs/DAW_INTEROP.md)，`audiofx project export`

## 边界与限制

- 参考 DSP 是教学级近似（tanh 饱和、包络压缩、合成 IR），指标用于**验证流程**，不代表商业插件实测性能。
- 听评为模拟数据时**只证明流程**，不能当作听感结论；正式评审请导入真实面板。
- THD 在含时变模块（混响/压缩）时会偏高，报告已注明；LUFS 为 BS.1770 近似实现。
- 真实插件测量依赖 `pedalboard` 与本机插件；无宿主、无插件、需 GUI 授权的插件会明确失败，不降级、不造假。
- Ableton `.als` 是结构正确的骨架，Live 可能要求"另存一次"后才完全可编辑；Reaper 不写伪造的 VST FXCHAIN，完整拓扑在 sidecar。
- 统计结论在小样本下只能作方向性参考；序贯 Type I ANOVA 对因子不平衡与顺序敏感。
- 工具给出的是**可验证的起点**，不是替代混音师的最终判断。

## License

MIT © AudioFX Copilot contributors
