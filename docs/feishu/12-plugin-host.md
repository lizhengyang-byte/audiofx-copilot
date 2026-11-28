<title>12 插件宿主（PLUGIN_HOST）</title>

# 真实插件测量：VST3 / AU 离线渲染

> 目标：把工程里已经在用的真实插件拉进验证闭环，而不是用内置 DSP 假装它就是那个插件。

## 1. 运行边界

宿主后端是 [`pedalboard`](https://github.com/spotify/pedalboard)（Spotify 开源，MIT）。它是**可选依赖**，不装也能跑 native 链路：

```Bash
pip install -e ".[plugins]"
python -m audiofx_copilot.cli plugin status --json
```

`plugin status` 会返回：

| 字段 | 含义 |
|-|-|
| `available` | 宿主是否可导入 |
| `backend` / `version` | `pedalboard` 版本 |
| `platform` | `linux` / `darwin` / `win32` |
| `formats` | Linux、Windows 只列 `vst3`；macOS 追加 `au` |
| `notes` | 安装提示或平台限制 |

没有宿主、插件路径不存在、插件加载失败，一律抛 `PluginHostUnavailable`。**不使用任何合成数据兜底**，避免把“看起来测过”写进报告。

## 2. 绑定文件

插件以 JSON 描述，字段与内置 `ModuleSpec` 对齐，额外多出宿主相关字段：

```JSON
{
  "id": "plugin.vendor_eq",
  "name": "Vendor EQ",
  "path": "/absolute/path/to/VendorEQ.vst3",
  "plugin_name": "Vendor EQ",
  "axis": "timbre",
  "family": "tone-shaping",
  "params": [{"key": "Gain", "minimum": -12, "maximum": 12, "default": 0, "unit": "dB"}]
}
```

- `path` 必须是本机绝对路径，CI 或无插件机器上会直接失败并给出原因。
- `plugin_name` 用于在插件包内定位具体插件；单插件包可省略。
- `params` 的 `key` 必须与插件暴露的参数名一致，`instance.setattr` 按名写入；名字不匹配会抛错，不做模糊匹配。
- 生成的模块 id 带 binding 内容哈希（`plugin.<slug>.<hash8>`），同一插件不同参数集不会互相覆盖缓存。

示例见 `examples/vst3_binding.json`。

## 3. 五组探针测量

`plugin measure` 用五个探针从“只听输出”反推元数据，全部离线、确定性、可复现：

| 探针 | 信号 | 推得的量 |
|-|-|-|
| 静态增益 | -18 dBFS 程序噪声 2 s | 峰值增益 `peak_gain_db`、峰均比变化 `crest_change_db` |
| 底噪 | 数字静默 2 s | `noise_floor_dbfs`、静默段是否被插件自行生成信号 |
| 延迟 | 单点脉冲 | `latency_samples` / `latency_ms`（取互相关峰） |
| 非线性 | 1 kHz 正弦 -12 dBFS | `thd_percent`、THD+N（含底噪） |
| 空间 | 去相关立体声（左右独立噪声） | `mono_risk`：单声道折叠后的相关系数与损失 |

测量结果写入模块元数据：`measured`、`measurement`（含每项探针的数值与 units），`report.md` 会随候选一起展示。参数极值会重复测一遍，用于估计“参数扫描范围”，但不会生成听感结论。

## 4. 与验证闭环的衔接

1. `spec_from_binding()` 产出 `ModuleSpec(backend="plugin", dsp="plugin")`。
2. `dsp.render_node()` 遇到 `backend == "plugin"` 时懒加载 `render_with_binding()`，其余链路（预检、余量、候选比较、ABX）完全复用 native 路径。
3. `validate` 的 `render_ok`、`finite`、`peak_dbfs`、`true_peak_dbtp`、`dc_offset`、`mono_loss_db` 等检查对插件输出同样生效。
4. 插件若引入延迟，验证器按实测 `latency_samples` 对齐后再比较，避免把延迟误判成相位问题。

## 5. 已知限制

- Linux 无 AU；AU 只在 macOS 可用。
- 部分插件需要 GUI 初始化或授权，无头环境会失败；失败即报错，不降级。
- 插件内部采样率转换、lookahead、 oversampling 会让“静态峰值增益”偏离标称值，以实测为准。
- 只能测量可离线渲染的插件；依赖实时 MIDI 输入或外部时钟的插件不在此范围。

## 6. 复现命令

```Bash
python -m audiofx_copilot.cli plugin status
python -m audiofx_copilot.cli plugin measure examples/vst3_binding.json --json
python -m audiofx_copilot.cli plugin measure examples/vst3_binding.json --out runs/plugin-report.json
```
