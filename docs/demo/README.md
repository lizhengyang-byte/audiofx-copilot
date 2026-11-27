# AudioFX Copilot 演示报告

> 以下报告由 `python scripts/build_demo.py` 自动生成，听评为**模拟面板**，仅演示门控流程。
> GitHub 版仅保留一张余量预算图，其余图表在本地运行脚本后生成。

## 电影感鼓组 · 宽声场且有冲击力

- 意图：`电影感、宽声场、低频有冲击力，允许风格化处理`
- 测试信号：`drums` 4s，源峰值 -1.00 dBFS
- 推荐：`balanced-1c07f762`（平衡推荐）
- 报告：[Markdown](cinematic-drums/report.md) · [HTML](cinematic-drums/report.html)
- 候选通过率：4/4

  - 真峰值 -3.00 dBTP · 余量 3.0 dB · THD 0.14% · 延迟 4.7 ms · 听评 4.39/5

## 温暖人声 · 动态克制且单声道安全

- 意图：`温暖、人声自然、动态克制，声场稍宽但要保证单声道安全`
- 测试信号：`full_mix` 4s，源峰值 -2.85 dBFS
- 推荐：`mono-ff129cac`（单声道安全）
- 报告：[Markdown](warm-vocal/report.md) · [HTML](warm-vocal/report.html)
- 候选通过率：4/4

  - 真峰值 -3.00 dBTP · 余量 3.0 dB · THD 0.00% · 延迟 3.6 ms · 听评 4.42/5

## 播客 · 干净通透且低延迟

- 意图：`播客、干净、通透、低延迟、单声道优先`
- 测试信号：`vocal` 3s，源峰值 -8.66 dBFS
- 推荐：`safe-056ca32a`（保守保真）
- 报告：[Markdown](podcast-lowlatency/report.md) · [HTML](podcast-lowlatency/report.html)
- 候选通过率：3/4

  - 真峰值 -3.00 dBTP · 余量 3.0 dB · THD 0.00% · 延迟 5.8 ms · 听评 4.32/5
