# 飞书文档镜像

这里保存飞书项目文件夹中全部 docx 的 Markdown 导出，作为 GitHub 仓库内的可检索镜像。正文的**可编辑源**仍是仓库根目录 `README.md` 与 `docs/*.md`；飞书侧是同一份内容的在线副本。

## 文档清单

| 飞书文档 | GitHub 镜像 | 本地源 |
|---|---|---|
| [00 项目文档](https://my.feishu.cn/docx/MpkMdSnU3oOLpBxYvsScAqbCnye) | [00-project-document.md](00-project-document.md) | 项目主文档（飞书在线编写） |
| [01 项目总览（README）](https://my.feishu.cn/docx/OyNZd1jkCo8mGhx8FbFcJsDZnBg) | [01-project-overview.md](01-project-overview.md) | `README.md` |
| [02 架构设计](https://my.feishu.cn/docx/WpPRdENIxoiqMBxiAxTcl1aDnIp) | [02-architecture.md](02-architecture.md) | `docs/ARCHITECTURE.md` |
| [03 余量预算](https://my.feishu.cn/docx/EWUdd6znioEVuFxeIKCcc8lTnTd) | [03-headroom.md](03-headroom.md) | `docs/HEADROOM.md` |
| [04 评估协议](https://my.feishu.cn/docx/GaUGd5f09o5CT8x4ujeccflxnNf) | [04-evaluation-protocol.md](04-evaluation-protocol.md) | `docs/EVALUATION_PROTOCOL.md` |
| [05 模块库](https://my.feishu.cn/docx/P4ccdQuyDoOciuxUDnvcaIlXnIb) | [05-modules.md](05-modules.md) | `docs/MODULES.md` |
| [06 HTTP API](https://my.feishu.cn/docx/An4qdbuOEo7fjTxN7SVcRMqunNf) | [06-http-api.md](06-http-api.md) | `docs/API.md` |
| [07 真实开源目录](https://my.feishu.cn/docx/Dqq1d1S7coPrMkx4FDYcalG4n43) | [07-external-catalog.md](07-external-catalog.md) | `docs/EXTERNAL_CATALOG.md` |
| [08 演示报告索引](https://my.feishu.cn/docx/LAr6dmjaVoynqDxYSNhckFEAnQd) | [08-demo-index.md](08-demo-index.md) | `docs/demo/README.md` |
| [09 演示·电影感鼓组](https://my.feishu.cn/docx/DWcadjkReoyEQVxLWOMcc8gbnWg) | [09-demo-cinematic-drums.md](09-demo-cinematic-drums.md) | `docs/demo/cinematic-drums/report.md` |
| [10 演示·温暖人声](https://my.feishu.cn/docx/ZFyxdco9coF4KlxZ6JOcLpjsnTE) | [10-demo-warm-vocal.md](10-demo-warm-vocal.md) | `docs/demo/warm-vocal/report.md` |
| [11 演示·播客低延迟](https://my.feishu.cn/docx/Gu40dMuSvovkxSxXgOlc8nvmn6c) | [11-demo-podcast-lowlatency.md](11-demo-podcast-lowlatency.md) | `docs/demo/podcast-lowlatency/report.md` |
| [12 插件宿主](https://my.feishu.cn/docx/Mu4tdhIWcoMPH7x9v1WcU7WYnkf) | [12-plugin-host.md](12-plugin-host.md) | `docs/PLUGIN_HOST.md` |
| [13 多轨工程](https://my.feishu.cn/docx/Ps84di8IvooDiRxomoOcofpHnVg) | [13-projects.md](13-projects.md) | `docs/PROJECTS.md` |
| [14 听评统计](https://my.feishu.cn/docx/VMRydxSegoqQwuxc5rJc4EWjnkO) | [14-stats.md](14-stats.md) | `docs/STATS.md` |
| [15 DAW 互通](https://my.feishu.cn/docx/DsCQdrpM3oWrTKx4qvHciZv2nbf) | [15-daw-interop.md](15-daw-interop.md) | `docs/DAW_INTEROP.md` |

飞书文件夹：https://my.feishu.cn/drive/folder/Bp23fy4LplsRSxdKNaccNSgXnFc

## 同步方式

- 从本地 Markdown 到飞书：使用 `lark-cli drive +import --type docx` 串行导入到上面的飞书文件夹；同名文档按新版本重新导入，不并发。
- 从飞书回到 GitHub：运行 `python scripts/sync_feishu_docs.py`，按 `FEISHU_MANIFEST.json` 逐篇导出 Markdown，覆盖 `docs/feishu/*.md`，然后提交。
- 飞书导出会把相对链接改写成 `https://文件名` 形式；脚本会把已知的 `EXTERNAL_CATALOG.md` 链接修正回 `../EXTERNAL_CATALOG.md`。
- 导出稿保留飞书文档标题与在线图片链接（`feishu.cn/file/...`），图片可读性依赖飞书权限；需要离线可读版本时，以根目录与 `docs/` 下的原始 Markdown 为准。

## 清单

`FEISHU_MANIFEST.json` 记录每篇文档的飞书 token、URL、本地源路径、导出文件与导出日期，供脚本和审计使用。
