<title>07 真实开源目录（EXTERNAL_CATALOG）</title>

# 真实开源音效目录（External Catalog）

本项目不再只有“自己编的 24 个参考模块”。`audiofx_copilot/external.py` 直接读取一份真实开源项目生成的 JSON，把外部插件生态带进工作台，同时严格区分“能查到”和“能渲染”。

## 数据来源

| 项 | 值 |
|-|-|
| 项目 | PiPedal（Raspberry Pi 吉他效果器宿主，LV2 插件宿主） |
| 仓库 | https://github.com/rerdavies/pipedal |
| 文件 | `vite/public/var/uiplugins.json` |
| 默认分支 | `main` |
| blob SHA | `995335ba952892055437aacd7bb44e5c76bb7106` |
| 抓取日期 | 2026-11-27 |
| 许可 | MIT（见 `audiofx_copilot/data/external/pipedal/LICENSE.txt`） |
| 仓库内样例 | `audiofx_copilot/data/external/pipedal/sample.json`（4 个插件，5.8 KB） |
| 完整快照 | 运行 `python scripts/fetch_external_catalog.py` 下载，默认 gitignore |
| 元信息 | `audiofx_copilot/data/external/pipedal/SOURCE.json` |

原始 JSON 是 75 个真实 LV2 插件的目录，字段包括 `uri`、`name`、`plugin_type`、`plugin_display_type`、`author_name`、`audio_inputs`、`audio_outputs`、`description` 和 `controls`。`controls` 里的 `min_value`、`max_value`、`default_value` 是插件声明的参数范围，不是本项目编的。

## 归一化结果

仓库内样例（4 条，离线测试与 UI 默认使用）：音色 1、动态 1、空间 2，4 条均带参数。  
抓取完整目录后（75 条）：音色 45、动态 7、空间 20、未分类 3，73 条带参数。每个条目保留参数名、符号、最小值、最大值、默认值、是否对数、是否整数。

方向标签是**导航启发式**，不是“这个插件只影响一个方向”的声学结论。映射顺序：

1. 先看 `plugin_display_type`：Distortion / Simulator / Filter / Equaliser / Amplifier / Pitch Shifter → 音色；Delay / Reverb / Chorus / Flanger / Phaser → 空间；Compressor / Expander → 动态。
2. 类型未知时看名称与描述关键词，例如 `delay`、`reverb`、`compress`、`distort`、`eq`。
3. 仍无法判断就标为“未分类”，不硬塞进三方向。

## 为什么只做目录，不直接渲染

PiPedal 的 JSON 只描述**插件元数据**，不包含 DSP 实现、滤波器结构、非线性模型、延迟、噪声底或单声道风险。把这些字段猜出来再塞进 `ModuleSpec`，会让工具输出看似精确、实际编造的测量结果，直接破坏“先验证、后听评”的可信度。

因此目录条目统一标记：

```JSON
{"renderable": false, "binding_required": true}
```

要真正进入链路，必须显式绑定一个可渲染的 DSP 后端（例如未来的 VST3/LV2 离线渲染适配器），再重新做逐级余量预算、客观验证和听评。绑定之前，目录只用于发现模块、查看参数范围、挑选候选项。

## 使用方式

```Bash
# 仓库内 4 条真实样例
audiofx catalog

# 抓取后查看完整 75 条
python scripts/fetch_external_catalog.py
audiofx catalog --full

# 只看空间方向
audiofx catalog --axis spatial

# 搜索名称/类型/作者
audiofx catalog --q compressor

# 机器可读
audiofx catalog --axis timbre --json
```

HTTP：

```Plaintext
GET /api/catalog?axis=timbre          # 默认 4 条样例
GET /api/catalog?full=true            # 抓取后 75 条
GET /api/catalog?q=reverb
```

工作台首页的「真实开源目录（样例）」按钮会展示来源、许可、blob 与参数数量，并标注“仅元数据，绑定 DSP 后才可渲染”。

## 更新快照

1. 运行 `python scripts/fetch_external_catalog.py`，脚本从上面的仓库路径取 `uiplugins.json` 并校验。
2. 更新 `SOURCE.json` 的 `blob_sha`、`retrieved_at`。
3. 跑 `pytest -q`；样例测试检查 JSON 结构、URI 唯一性、参数范围与默认值合法性。

## 测试覆盖

`tests/test_external.py` 验证：

- 4 条真实样例、4 个唯一 URI、4 条带参数
- 三个方向都有覆盖（1/1/2），`GxRat`、Delay、Compressor 能正确归位
- `GxRat` 的 DRIVE 参数保持 `0 / 1 / 0.5`，LEVEL 保持 `-20 / 12`
- 条目默认 `renderable=false`、`binding_required=true`
- 非数组 JSON、默认值越界会抛 `CatalogError`