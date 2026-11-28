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
PLACEHOLDER