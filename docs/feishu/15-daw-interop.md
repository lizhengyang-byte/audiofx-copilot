<title>15 DAW 互通（DAW_INTEROP）</title>

# DAW 工程互通：Reaper / Ableton 导出

> 目标：验证结论不只是本工具里的一份报告，而是能变成工程师真正会打开的工程文件。

## 1. 总体策略

`export_daw(project, fmt, target, audio_dir, mix_path)` 支持 `rpp`（Reaper）与 `als`（Ableton Live）。

两类文件都遵循同一原则：**能写真的就写真的，写不了的绝不伪造标识**。

- 音频引用、轨道名、folder 总线结构、每轨链路说明：真实写入。
- VST 插件的 32 位标识（Reaper FXCHAIN 所需）：本工具无法凭空得到，因此不写 FXCHAIN。
- 完整 FX 拓扑写入同名 sidecar：`<target>.audiofx.json`，包含工程 JSON、链路、参数、sends、总线。

这样打开工程不会因为伪造的插件 ID 报错，同时保留全部设计信息，可被本工具重新读回或二次导入。

## 2. Reaper `RPP`

写出内容：

- `<PROJNOTES>`：工程名、生成时间、工具版本；
- 每条总线一个 **folder track**（`ISBUS 1 1`），子轨紧随其后，folder 结束轨收尾；
- 每条轨道一个音频 item，引用 `stems/<track>.wav`；主总线 item 引用 `mix.wav`；
- 每轨 `NOTES` 写该轨链路（模块 id + 关键参数）与 sends；
- 采样率、工程长度、声道数按工程配置写入。

`parse_reaper()` 可回读轨道名、引用文件、是否含 notes / folder bus，用于往返测试与导入校验。

## 3. Ableton `ALS`

`.als` 是 gzip 压缩的 XML。本项目生成**可解析骨架**：

- `AudioTrack`（每条轨）、`ClipSlot` / `AudioClip` / `SourceFile` 指向 stem；
- `TrackGroup` 表达总线分组；
- `Volume` 写入轨增益；
- `MasterTrack` 的 `ReferenceFile` 指向 `mix.wav`；
- 工程基本信息（tempo、时间线长度）。

`parse_ableton()` 验证 root 为 `Ableton`、轨道名、stem 文件列表。

**限制**：Live 对 `.als` 版本与字段完整性要求很高，本骨架可能需要在 Live 中“另存一次”才完全可编辑。这是有意取舍：宁可生成结构正确、可解析的骨架，也不生成看似完整但打开即崩的文件。

## 4. 工作流建议

```Bash
# 1) 渲染并验证多轨工程
python -m audiofx_copilot.cli project render examples/project-music.json --out runs/music --audio

# 2) 导出 Reaper 工程（含 sidecar）
python -m audiofx_copilot.cli project export examples/project-music.json \
  --format rpp --out runs/music.rpp --audio-dir runs/music/stems --mix runs/music/mix.wav

# 3) 导出 Ableton 骨架
python -m audiofx_copilot.cli project export examples/project-music.json \
  --format als --out runs/music.als --audio-dir runs/music/stems --mix runs/music/mix.wav
```

打开后：

1. 先听 `mix.wav` 参考；
2. 按轨 `NOTES` 里的链路手工挂载插件（或用 sidecar 做批量导入脚本）；
3. 在 DAW 内做最终听感确认，把结论回填到本工具的报告。

## 5. 互操作边界

| 能力 | 状态 |
|-|-|
| 轨道 / 总线 / folder 结构 | 真实写入 |
| stem 与 mix 引用 | 真实写入 |
| 链路与参数说明 | 真实写入（RPP NOTES / sidecar） |
| Reaper FXCHAIN + VST 标识 | 不写，避免伪造 |
| Ableton 设备链 | 不写，只写分组与音量 |
| 工程回读 | 支持（`parse_reaper` / `parse_ableton`） |
| 真实 DAW 打开验证 | 骨架，可能要求重存 |

## 6. API

`POST /api/project/export/{rpp|als}`，body `{"project": {...}}`，返回文件流（同名 sidecar 写在同目录）。

## 7. 后续可做

- 从已安装插件枚举真实 VST 标识，生成合法 FXCHAIN；
- 解析 DAW 现有工程，反向生成本工具的 Project；
- 支持 Reaper `RPP` 的 region / marker 表达候选方案，便于 A/B 切换。
