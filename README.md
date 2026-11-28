# AudioFX Copilot · 音效链路 AI 辅助工作台

[![tests](https://img.shields.io/badge/tests-45%20passed-2e7d32)](tests) [![CI](https://github.com/lizhengyang-byte/audiofx-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/lizhengyang-byte/audiofx-copilot/actions/workflows/ci.yml) [![python](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml) [![license](https://img.shields.io/badge/license-MIT-546e7a)](LICENSE)

> 输入一句创作意图，工具在 **音色 / 动态 / 空间** 三个方向里选模块、组链路、配参数；
> 先按算法特性逐级预留信号余量，再生成可比候选，**先验证信号与功能，达标后才做听感评价**，
> 失败则自动调整并重新测量，直到通过或被否决。

AudioFX Copilot 是一个面向混音/母带/播客/现场扩声的**链路设计助手**。它不是"一键变好听"的滤镜，而是一个把
*设计 → 余量 → 渲染 → 验证 → 听评 → 修正* 串成可审计闭环的工程工具：

- **手动链路**：CLI `evaluate` / API `POST /api/evaluate` / 工作台 JSON 面板，自己选模块、填参数，仍走同一套预算与门控。
- **24 个参考音效模块**，三方向各 8 个，全部带算法元数据（静态增益、峰均比影响、噪声底、延迟、非线性、单声道风险）。
- **真实开源目录**：导入 PiPedal 的 LV2 插件 JSON（MIT，完整 75 条；仓库附 4 条真实样例），保留插件声明的参数范围；只做发现，不伪装可渲染。
- **逐级余量预算**：按模块算法特性（而不是一个全局 makeup）在每一级预留 head-room，非线性级额外下压。
- **可比候选**：同一意图、同一测试信号生成 3–4 个方案，并做**真峰值对齐**，避免"谁更响谁赢"。
- **验证门**：真峰值/削波/余量/底噪/延迟/失真/单声道/频段增益先过关，**未通过不允许听评**（代码级 `GateViolation`）；报告还绑定链路指纹，验证后改参数会导致报告失效。
- **听评协议**：五维评分 + ABX，支持导入真实听评 JSON；内置模拟面板仅用于演示与 CI，并强制标注。
- **调整复验闭环**：失败项映射为参数动作（降驱动、收湿声、限宽、加低频锚定……），改完必须重新测量。
- **真实插件测量**：`pedalboard` 离线宿主加载 VST3/AU，五组探针实测增益、底噪、延迟、THD、单声道风险；无宿主直接报错，不伪造数据。
- **多轨 / 总线工程**：三套模板（播客、音乐、并行人声），逐轨 / 逐 send / 逐总线分层预算，恒定功率 pan，master 真峰值闭环，dry mix + bypass 残差校验。
- **统计结论**：Bradley–Terry（MM 迭代 + 半胜平滑）偏好强度、bootstrap 第一名概率、双因素方差分析与偏 η²。
- **DAW 互通**：导出 Reaper `.rpp`（folder 总线、stem/mix 引用、链路 NOTES）与 Ableton `.als` 骨架，完整 FX 拓扑写 sidecar，不伪造 VST 标识。
- **交付物**：CLI、FastAPI 单页工作台、Markdown/HTML 报告（含余量预算、验证矩阵、听感雷达、电平对照）、WAV 预览、多轨工程与 DAW 工程文件。

English abstract: *AudioFX Copilot turns a natural-language mixing intent into comparable effect chains across timbre, dynamics and spatial axes. It budgets head-room from each algorithm's declared behaviour, validates the rendered signal and function first, and only then runs a gated perceptual review; failures trigger measurable parameter repairs and re-validation.*

---

## 快速开始

```bash
git clone https://github.com/lizhengyang-byte/audiofx-copilot.git
cd audiofx-copilot
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1) 看模块库 / 看真实开源目录
audiofx modules --axis spatial
audiofx catalog [--axis ...] [--full]  # 默认 4 条真实样例；--full 看抓取后的完整目录

# 2) 只设计候选（不渲染）
audiofx design "温暖、人声自然、动态克制，宽但单声道安全" --stem vocal

# 3) 设计 + 验证 + 听评（模拟面板）+ 报告
audiofx run "电影感、宽声场、低频有冲击力" --stem drums --seconds 4 --out runs

# 4) 打开工作台
audiofx serve --port 8000   # http://127.0.0.1:8000

# 5) 多轨工程 / 真实插件 / 统计 / DAW 导出
audiofx project templates
audiofx project render examples/project-music.json --out runs/music --audio
audiofx plugin status
audiofx stats examples/panel_template.json
audiofx project export examples/project-music.json --format rpp --out runs/music.rpp
```

一次 `run` 会写出：

```
runs/
├── run-20261127-2140/
│   ├── input.wav
│   ├── balanced-1c07f762.wav      # 每个通过验证的候选一个预览
│   └── session.json               # 全量结构化结果
├── report.md
├── report.html
└── assets/*.svg
```

## 多轨 / 插件 / 统计 / DAW 示例（已提交）

- 多轨工程报告：[docs/demo/music-project/report.md](docs/demo/music-project/report.md)，含 `project.json`、`mix.wav`、`dry_mix.wav`、`stems/`、Reaper `.rpp` 与 sidecar。
- 听评统计示例：[docs/demo/music-project/stats.json](docs/demo/music-project/stats.json)，Bradley–Terry 强度 + 双因素 ANOVA。
- 插件宿主状态：[docs/demo/plugin-status.json](docs/demo/plugin-status.json)；无插件机器会明确返回 `available=false`。
- 真实插件绑定示例：[examples/vst3_binding.json](examples/vst3_binding.json)，`audiofx plugin measure` 读取后离线渲染并实测。

## 演示报告（已提交）

- [电影感鼓组 · 宽声场且有冲击力](docs/demo/cinematic-drums/report.md)（HTML 可离线打开）
- [温暖人声 · 动态克制且单声道安全](docs/demo/warm-vocal/report.md)
- [播客 · 干净通透且低延迟](docs/demo/podcast-lowlatency/report.md)
- 报告包含：意图特征、候选对比、逐级余量预算、验证矩阵、听感结果、调整轨迹。每套报告均附四张 SVG 图表（余量预算、验证矩阵、听感雷达、电平对照），可直接在 GitHub 查看。

项目文档（飞书主文档）：https://my.feishu.cn/docx/MpkMdSnU3oOLpBxYvsScAqbCnye  
飞书文档镜像：https://my.feishu.cn/drive/folder/Bp23fy4LplsRSxdKNaccNSgXnFc

## 一条命令看闭环

```bash
python -m audiofx_copilot.cli run "播客、干净通透、低延迟、单声道优先" --stem vocal --seconds 3
```

典型输出（节选）：

```
意图解析：brightness=0.30, ... mono_safe=1.00, podcast=1.00 ...
[safe-056ca32a] 客观验证通过，余量 +3.0 dB，真峰值 -3.0 dBTP，调整 1 轮
[balanced-3689faca] 客观验证通过，余量 +3.1 dB，真峰值 -3.1 dBTP，调整 2 轮
[expressive-559c0ce2] 客观验证通过，余量 +3.1 dB，真峰值 -3.1 dBTP，调整 3 轮
推荐 safe-056ca32a：总分 4.40，余量 3.0 dB，THD 0.00%
```

## 设计原则

### 1. 余量来自算法特性，不是拍脑袋

每个模块声明自己在**默认参数下**的静态增益、峰均比变化、噪声底、延迟、非线性属性与单声道风险；规划器逐级滚动预算：

```
running_peak = source_peak + post_gain
for each stage:
    running += static_gain + max(0, crest_delta) + nonlinear_margin(1.5 dB)
    credit = limiter/clipper credit   # 仅当本级确实有峰可削
    running -= credit
    trim = min(0, allowed_peak - running)        # 需要才压，压在本级之前
    if nonlinear and input > -6 dBFS: extra trim # 非线性级额外 3 dB
```

详见 [docs/HEADROOM.md](docs/HEADROOM.md)。规划是静态模型，渲染后会做**真峰值闭环校准**，把同一意图的所有候选对齐到 `-3 dBTP`，保证 A/B 公平。

### 2. 先验证，后听评

`Pipeline.listen()` 在候选没有 `ValidationReport` 或未通过时抛出 `GateViolation`；CLI/API 也不会把未达标候选送进听评。验证分三层：

| 层 | 检查 |
|---|---|
| 功能 | 三方向覆盖、全旁通直通一致性（≤ -80 dB 残差） |
| 信号 | 真峰值 ≤ -1 dBTP、采样峰值 ≤ -0.5 dBFS、零削波、有效余量 ≥ 2 dB、底噪绝对电平 ≤ -45 dBFS、延迟 ≤ 40 ms |
| 质量代理 | 1 kHz 正弦 THD+N ≤ 3%、单声道相关度/叠加电平、峰均比保留、分频段增益 ≤ +9 dB |

`ValidationReport` 同时记录链路指纹（节点顺序、模块、参数、旁通、trim 与 `post_gain_db` 的摘要）。听评前会重新计算指纹，二者不一致直接抛 `GateViolation`：验证过的链路不能被悄悄改参数后复用旧报告。

### 3. 候选必须可比

同一意图、同一测试信号、同一 `-3 dBTP` 峰值目标，生成**保守保真 / 平衡推荐 / 表现力优先 / 单声道安全**四种定位；比较表直接给真峰值、余量、THD、延迟、听评总分。

### 4. 调整必须可复验

失败检查映射为动作（例：`true_peak` → 限制器天花板下压；`noise_floor` → 湿声×0.7；`mono_compat` → 宽度 -0.25 并加低频锚定；`distortion` → 饱和驱动减半）。每轮动作、前后指标都写入报告，最多 3 轮，仍失败则拒绝。

## 模块库（24）

| 方向 | 模块 |
|---|---|
| 音色 | 整体倾斜EQ · 临场感提升 · 低频切除 · 磁带饱和 · 谐波激励 · 瞬态塑形 · 动态去齿音 · 腔体共鸣 |
| 动态 | 母线压缩 · 真峰值限制器 · 软削波 · 扩展/门限 · 并行压缩 · 三频段压缩 · 上行压缩 · 侧链闪避 |
| 空间 | 中侧扩展 · 哈斯延迟 · 早期反射簇 · 算法房间混响 · 板式混响 · 对象声像 · 距离空气吸收 · 低频单声道锚定 |

完整参数、算法元数据与风险说明见 [docs/MODULES.md](docs/MODULES.md)。第三方机架可按同一 manifest schema 通过 `load_manifest()` 注入（[示例](examples/external_manifest.json)）。

## CLI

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

真实听评数据格式（`--real-panel`）：

```json
{
  "candidates": {
    "balanced-1c07f762": {
      "scores": {"L1": {"timbre_naturalness": 4, "dynamic_expressiveness": 4,
                        "spatial_coherence": 3, "artifact_absence": 5, "usefulness": 4}},
      "abx_trials": 16, "abx_correct": 11,
      "notes": ["盲听，HD600，电平对齐 -3 dBTP"]
    }
  }
}
```

## Web API

`GET /api/modules` · `POST /api/run` · `GET /api/wav/{stamp}/{name}` · `GET /api/report/{stamp}` · `GET /api/panel-template`

新增：

- `GET /api/project/templates`
- `POST /api/project/run` → 渲染并验证多轨工程，可选输出 WAV/报告
- `GET /api/project/mix/{stamp}`
- `POST /api/project/export/{rpp|als}` → 下载 DAW 工程
- `POST /api/stats` → Bradley–Terry + ANOVA
- `GET /api/plugin/status` → 宿主与格式可用性

`POST /api/run` 请求体：

```json
{"intent": "温暖、人声自然、动态克制", "stem": "vocal", "seconds": 4, "simulated_listening": true}
```

详见 [docs/API.md](docs/API.md)。

## 文档

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 数据流、分层、状态机、扩展点 |
| [HEADROOM.md](docs/HEADROOM.md) | 余量模型、静态增益表、信用边界、闭环校准 |
| [EVALUATION_PROTOCOL.md](docs/EVALUATION_PROTOCOL.md) | 测试信号、检查阈值、听评与 ABX、修正规则 |
| [MODULES.md](docs/MODULES.md) | 24 个模块参数与算法元数据 |
| [API.md](docs/API.md) | HTTP 接口与生产化注意事项 |
| [EXTERNAL_CATALOG.md](docs/EXTERNAL_CATALOG.md) | 真实开源 JSON 的来源、许可、归一化与绑定边界 |
| [PLUGIN_HOST.md](docs/PLUGIN_HOST.md) | VST3/AU 宿主、绑定文件、五组探针、失败边界 |
| [PROJECTS.md](docs/PROJECTS.md) | 多轨/总线模型、三套模板、分层余量、并行 send、验收口径 |
| [STATS.md](docs/STATS.md) | 听评数据格式、Bradley–Terry、bootstrap、双因素 ANOVA |
| [DAW_INTEROP.md](docs/DAW_INTEROP.md) | Reaper/Ableton 导出能力、sidecar、互操作边界 |
| [docs/feishu/](docs/feishu/README.md) | 全部项目文档的飞书 docx 导出镜像与同步清单 |

## 项目结构

```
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
docs/feishu/       # 飞书 docx 导出镜像 + FEISHU_MANIFEST.json + 同步脚本说明
examples/          # 快速上手、外部模块 manifest、听评模板、三套多轨工程、VST3 绑定
scripts/build_demo.py
data/external/pipedal/   # 4 条真实样例 + SOURCE + MIT 许可
```

## 可复现性

```bash
pytest -q                      # 45 passed
python scripts/build_demo.py   # 生成 docs/demo/* 报告与四类图表
python scripts/build_roadmap_demo.py  # 多轨工程 + DAW + 统计 + 插件状态
pytest -q                      # 45 passed
```

GitHub Actions 在 Python 3.10 / 3.11 / 3.12 上跑测试，并单独重建设演示报告，检查三份 Markdown 与验证矩阵图表是否生成。真实目录测试直接读仓库内 4 条样例，不依赖网络；完整目录由 `scripts/fetch_external_catalog.py` 按需抓取。

## 限制与边界

- 参考 DSP 是教学级近似（tanh 饱和、包络压缩、合成 IR），指标用于**验证流程**，不代表商业插件实测性能。
- 听评为模拟数据时**只证明流程**，不能当作听感结论；正式评审请导入真实面板。
- THD 在含时变模块（混响/压缩）时会偏高，报告已注明；LUFS 为 BS.1770 近似实现。
- 真实插件测量依赖 `pedalboard` 与本机插件；无宿主、无插件、需 GUI 授权的插件会明确失败，不降级、不造假。
- Ableton `.als` 是结构正确的骨架，Live 可能要求“另存一次”后才完全可编辑；Reaper 不写伪造的 VST FXCHAIN，完整拓扑在 sidecar。
- 统计结论在小样本下只能作方向性参考；序贯 Type I ANOVA 对因子不平衡与顺序敏感。
- 工具给出的是**可验证的起点**，不是替代混音师的最终判断。

## Roadmap

- [x] 插入真实插件测量（VST3/AU 离线渲染）— [PLUGIN_HOST.md](docs/PLUGIN_HOST.md)，`audiofx plugin measure`
- [x] 多轨/总线模板与 stem 级并行链路 — [PROJECTS.md](docs/PROJECTS.md)，`audiofx project render`
- [x] 听评数据统计增强（偏好模型、多因素方差分析）— [STATS.md](docs/STATS.md)，`audiofx stats`
- [x] 与 DAW 工程文件互通（Reaper/Ableton 工程导出）— [DAW_INTEROP.md](docs/DAW_INTEROP.md)，`audiofx project export`

## License

MIT © AudioFX Copilot contributors
