# HTTP API

启动：`audiofx serve --port 8000` → `http://127.0.0.1:8000`

## 端点

### `GET /api/health`
```json
{"ok": true, "modules": 24}
```

### `GET /api/modules[?axis=timbre|dynamics|spatial]`
返回三个方向的统计与模块详情（含参数范围、算法元数据）。

```json
{
  "axes": [{"key": "timbre", "zh": "音色", "count": 8}, ...],
  "modules": [{
     "id": "timbre.saturation", "name": "磁带饱和", "axis": "timbre",
     "params": [{"key": "drive_db", "minimum": 0, "maximum": 12, "default": 4, "unit": "dB"}],
     "peak_gain_db": 4.0, "crest_delta_db": 1.2, "noise_floor_db": -72.0,
     "latency_ms": 0.0, "nonlinear": true, "oversample_required": true,
     "headroom_credit_db": 0.0, "mono_risk": 0.0
  }]
}
```

### `GET /api/catalog[?axis=timbre|dynamics|spatial][&q=...]`

真实开源插件目录（PiPedal / LV2）。默认返回仓库内 4 条真实样例（音色 1、动态 1、空间 2）；抓取完整目录后可用 `full=true` 返回 75 条。条目只含元数据与插件声明的参数范围，`renderable=false`，绑定 DSP 后才可渲染。

```json
{
  "source": {"source": "PiPedal", "repository": "https://github.com/rerdavies/pipedal",
              "license": "MIT", "blob_sha": "995335ba952892055437aacd7bb44e5c76bb7106"},
  "summary": {"total": 4, "by_axis": {"timbre": 1, "dynamics": 1, "spatial": 2},
               "unclassified": 0, "with_controls": 4},
  "filtered": 2,
  "entries": [{
    "name": "GxDelay-Stereo", "display_type": "Delay", "axis": "spatial",
    "audio_inputs": 2, "audio_outputs": 2,
    "controls": [{"name": "R Time", "symbol": "timt_r", "min": 1, "max": 5000, "default": 1000}],
    "renderable": false, "binding_required": true
  }]
}
```

### `POST /api/run`

请求：
```json
{"intent": "温暖、人声自然、动态克制，宽但单声道安全", "stem": "vocal", "seconds": 4, "simulated_listening": true}
```

响应（节选）：

```json
{
  "stamp": "20261127-2140",
  "report_url": "/api/report/20261127-2140",
  "session": {
    "intent": "...", "source_peak_dbfs": -9.06, "simulated": true,
    "recommended": "balanced-82c7a7cf",
    "candidates": [{
      "candidate_id": "balanced-82c7a7cf",
      "status": "recommended",
      "chain": {"post_gain_db": -2.4, "nodes": [{"uid": "t1", "module_id": "timbre.tilt", "params": {...}, "trim_db": -1.2}]},
      "headroom": {"target_headroom_db": 3.0, "reserved_db": 3.4, "predicted_peak_dbfs": -4.0,
                    "total_trim_db": -3.1, "risk": "low", "stages": [...]},
      "validation": {"passed": true, "checks": [{"key": "true_peak", "status": "pass", "value": -3.02, "limit": -1.0}],
                      "metrics": {"values": {"true_peak_db": -3.02, "headroom_db": 3.02, "thd_pct": 0.01, ...}}},
      "perceptual": {"overall": 4.41, "abx_accuracy": 0.69, "dimensions": [...]},
      "adjustments": [...],
      "preview_url": "/api/wav/20261127-2140/balanced-82c7a7cf.wav"
    }]
  }
}
```

`simulated_listening=false` 时只做客观验证，`perceptual` 为 `null`，`recommended` 也为 `null`（因为没有听评就无法排名）。

### `POST /api/evaluate`

手动链路（模块自选、参数自填），仍走同一预算与验证门：

```json
{
  "intent": "手动链路：干净人声 + 轻压缩 + 短混响",
  "stem": "vocal", "seconds": 4, "simulated_listening": true,
  "nodes": [
    {"module_id": "timbre.lowcut", "params": {"cutoff_hz": 70}},
    {"module_id": "dynamics.compressor", "params": {"threshold_db": -18, "ratio": 3, "makeup_db": 2.5}},
    {"module_id": "spatial.room", "params": {"decay_s": 0.6, "wet": 0.12}}
  ]
}
```

返回单个 `candidate` 与只含该候选的 `session`；未知模块/参数或空链路返回 400。

### `GET /api/wav/{stamp}/{name}`
返回 `audio/wav` 预览（16-bit PCM）。

### `GET /api/report/{stamp}`
返回该会话的 HTML 报告。

### `GET /api/panel-template`
返回真实听评 JSON 模板，可直接保存后用于 CLI `--real-panel`。

### 多轨工程

`GET /api/project/templates` → `{"templates": [{"name": "music", "title": "..."}]}`

`POST /api/project/run`

```json
{"project": {"name": "Music", "sample_rate": 48000, "seconds": 4,
             "tracks": [...], "buses": [...]}, "render_audio": true}
```

返回 `ProjectResult.to_dict()`：`validation`、`tracks`、`bus_plans`、`master_plan`、`mix_peak_dbtp`。`render_audio=true` 时额外写 `runs/project-<stamp>/` 并返回 `mix_url`、`report_path`。

`GET /api/project/mix/{stamp}` → `mix.wav`

`POST /api/project/export/{rpp|als}`，body 同上（`render_audio` 忽略），返回工程文件流；同名 `.audiofx.json` sidecar 写在 `runs/`。

### 统计

`POST /api/stats`

```json
{"data": {"rows": [{"listener": "L1", "candidate": "a", "dimension": "overall",
                    "score": 4.2, "condition": "headphones"}]},
 "bootstrap": 500}
```

返回 Bradley–Terry 强度/SE、每题第一名概率、描述统计与双因素 ANOVA。

### 插件

`GET /api/plugin/status` → 宿主可用性、平台、支持的格式、安装提示。

## 错误

| 状态 | 场景 |
|---|---|
| 400 | 非法 axis / 未知 stem |
| 404 | 音频或报告不存在 |
| 500 | 渲染异常（详见服务端日志） |

## 在生产化时需要补的

- 任务化：`POST /api/run` 目前同步执行（4 秒素材约 10–20 秒），并发请求会排队；应改为任务队列 + SSE/轮询。
- 鉴权与配额：当前为本地工作台，未做用户隔离。
- 对象存储：WAV 与报告写在本机 `runs/`，多实例需换共享存储。
