<title>AudioFX Copilot 音效链路 AI 辅助工具 · 项目文档</title>

一句话概括：输入一句创作意图，工具在音色、动态、空间三个方向里选模块、组链路、配参数，先按算法特性逐级预留信号余量，再生成可比候选；只有信号与功能验证达标，才允许进入听感评价，失败则调整参数并重新测量。

项目已开源在 [github.com/lizhengyang-byte/audiofx-copilot](https://github.com/lizhengyang-byte/audiofx-copilot)，包含 CLI、FastAPI 单页工作台、24 个参考模块、26 项核心测试与三套演示报告。本文记录需求如何落地、关键设计取舍、演示结果与仍未解决的问题。

# 需求拆解与实现对应

需求不是“做一个混音滤镜”，而是把效果器链路设计变成可验证、可复现、可审计的流程。五条硬要求分别落到独立模块，避免互相遮掩。

| 需求 | 实现 | 可核对证据 |
|-|-|-|
| 音色、动态、空间三方向模块选择 | 24 个参考模块，三方向各 8 个，统一 ModuleSpec 元数据 | audiofx modules --axis spatial；docs/MODULES.md |
| 链路组合与参数设置 | Node 有序链路，支持自定义 JSON 面板；CLI evaluate 与 API 同走一套预算和门控 | examples/custom_chain.json；POST /api/evaluate |
| 按算法特性预留信号余量 | 逐级滚动预算：静态增益、正向峰均比、非线性 1.5 dB、限幅信用、非线性级额外下压 | headroom.py；docs/HEADROOM.md；报告余量瀑布图 |
| 生成可比较的候选方案 | 保守保真、平衡推荐、表现力优先、单声道安全四类候选，同一意图与同一测试信号；渲染后统一校准到 -3 dBTP | candidates.py；pipeline.py 峰值闭环；候选对比表 |
| 先验证、后听评、可调整复验 | 13 项客观检查先行；未通过时 listen() 抛 GateViolation；失败项映射为参数动作，最多 3 轮 | validate.py、perceive.py、adjust.py；测试 test_gate_blocks_listening |

# 一条链路如何跑完

主流程是一个状态机，不是若干脚本的拼接。每一步的输出都进入下一步的判据，失败会回流到参数层，而不是静默降级。

1. 意图解析：把“温暖、人声自然、动态克制”这类描述转成 14 维特征，包括亮度、暖度、空间宽度、单声道安全、低延迟、播客倾向等。
2. 候选生成：按四类定位各生成一条链路，覆盖三方向且模块数量受控，避免“堆插件”式方案。
3. 逐级余量预算：从源峰值出发，逐级累计增益与风险，算出每一级之前需要的前置修整。
4. DSP 渲染：NumPy/SciPy 参考实现，包含 4 倍过采样、卷积混响、真峰值限制器；它会失真、加噪、产生延迟，指标才有意义。
5. 客观验证：功能、信号、质量代理三层共 13 项，未通过不进入听评。
6. 真峰值闭环校准：渲染后实测真峰值，迭代修正 post_gain_db，把所有候选对齐到 -3 dBTP，消除“谁更响谁赢”。
7. 听评与排名：五维评分加 ABX；模拟面板强制标注“仅演示流程”。
8. 调整复验：失败项转成具体参数动作，改完重新预算、渲染、测量，最多 3 轮，仍失败则拒绝。

```bash
pip install -e ".[dev]"
audiofx run "电影感、宽声场、低频有冲击力" --stem drums --seconds 4 --out runs
audiofx serve --port 8000
```

# 三方向模块库与外部接入

项目目录最初没有随附模块文件，因此先建立 24 个参考模块把流程跑通，同时保留外部模块注入能力：第三方机架只要按同一 manifest schema 提供参数与算法元数据，就能通过 load_manifest() 进入同一套预算、验证与报告，不需要改主流程。这一点决定了工具不是只能服务内置模块的demo。

| 方向 | 模块 | 数量 |
|-|-|-|
| 音色 | 整体倾斜 EQ、临场感提升、低频切除、磁带饱和、谐波激励、瞬态塑形、动态去齿音、腔体共鸣 | 8 |
| 动态 | 母线压缩、真峰值限制器、软削波、扩展/门限、并行压缩、三频段压缩、上行压缩、侧链闪避 | 8 |
| 空间 | 中侧扩展、哈斯延迟、早期反射簇、算法房间混响、板式混响、对象声像、距离空气吸收、低频单声道锚定 | 8 |

每个模块声明默认参数下的静态增益、峰均比影响、噪声底、延迟、非线性属性与单声道风险。预算器读的是这些算法事实，不是统一的 makeup 系数。

# 余量预算：从“拍脑袋”改成逐级滚动

第一版实现把每一级的 trim 重复累加，重型链路一度被压到 -60 dBFS，声音被预算器自己吃掉。修正后采用“游标式”预算：只维护一个 running peak，每级更新一次，node.trim_db 是输出结果，不作为下一级的基线。

第二个坑是限幅信用。限制器在链路本来只有 -20 dBFS 时也会被记 2 dB credit，制造假精度。现在只有当本级预测峰值确实超过目标时才计入信用；压缩、限制这类负向峰均比变化也不提前拿来抵消风险。非线性级额外下压 3 dB，保证饱和前输入不高于 -6 dBFS。

静态模型必然有偏差，所以渲染后做闭环校准：实测真峰值与 -3 dBTP 的差值回写到 post_gain_db，重新预算、重新渲染、重新测量，最多 4 次，收敛阈值 0.15 dB。post_gain_db 不参与链路预算，避免规划器与校准互相抵消。

# 候选可比与验证门

候选不是“同一套参数换三个名字”。四类定位在模块选择、增益策略与风险偏好上确实不同，但共享同一意图特征、同一测试信号与同一峰值目标。比较表直接给真峰值、有效余量、THD、延迟、单声道相关度与听评总分，读者能看出差异来自设计还是来自电平。

验证分三层，共 13 项。功能层检查三方向覆盖与全旁通直通一致性（残差 ≤ -80 dB）；信号层检查真峰值 ≤ -1 dBTP、采样峰值 ≤ -0.5 dBFS、零削波、有效余量 ≥ 2 dB、底噪 ≤ -45 dBFS、延迟 ≤ 40 ms；质量代理层检查 1 kHz 正弦探针 THD+N ≤ 3%、单声道相关度、峰均比保留与分频段增益 ≤ +9 dB。

THD 最初直接用节目信号测量，得到 5702% 的荒谬读数。后来改为内部渲染 1 kHz 正弦探针单独测量，节目信号只用于电平、余量与单声道指标。含混响、压缩等时变模块时 THD 仍会偏高，报告里明确注明，不把代理指标包装成实验室结论。

# 听评协议与调整复验

听评只在验证通过后发生，代码层用 GateViolation 阻断绕过。评分采用五维：音色自然度、动态表现力、空间一致性、瑕疵抑制、制作可用性；同时记录 ABX 试验次数、正确数与备注。真实听评通过 --real-panel 导入 JSON，内置模拟面板只用于演示与 CI，并在报告与结论中标注“仅演示流程”。

失败检查映射为参数动作：真峰值超限下压限制器天花板，底噪超标收湿声，单声道不通过减宽度并加低频锚定，失真超标把饱和驱动减半。每轮动作、前后指标与轮次都写入报告；改完必须重新测量，不能只改参数不复验。最多 3 轮，仍不达标则拒绝该候选。

# 演示结果

以“电影感、宽声场、低频有冲击力，允许风格化处理”为意图，drums 测试信号 4 秒，四个候选全部通过 13 项检查，真峰值均对齐 -3.00 dBTP。推荐平衡方案 balanced-1c07f762：有效余量 3.0 dB，THD+N 0.14%，延迟 4.7 ms，单声道相关度 0.96，听评总分 4.39/5。

| 候选 | 定位 | 真峰值 | 有效余量 | 听评总分 |
|-|-|-|-|-|
| safe-43103a52 | 保守保真 | -3.0 dBTP | 3.0 dB | 4.33 |
| balanced-1c07f762 | 平衡推荐 | -3.0 dBTP | 3.0 dB | 4.39 |
| expressive-80718a0e | 表现力优先 | -3.0 dBTP | 3.0 dB | 4.31 |
| mono-70db199f | 单声道安全 | -3.0 dBTP | 3.0 dB | 4.30 |

另有两套场景报告：温暖人声（动态克制且单声道安全）与播客（干净通透、低延迟），均附完整验证矩阵与调整轨迹。GitHub 版每套保留四张 SVG 图表（余量预算、验证矩阵、听感雷达、电平对照），完整报告由 scripts/build_demo.py 重新生成。

# 交付物与复现

仓库结构按职责拆分：models.py 定义数据契约，modules.py 管模块注册，dsp.py 是参考渲染，headroom.py 做预算，validate.py 做客观检查，perceive.py 管听评与门控，adjust.py 把失败翻译成动作，pipeline.py 串状态机，report.py 出 Markdown/HTML 与 SVG 图表。CLI 与 FastAPI 共用同一 pipeline，不存在两套逻辑。

```bash
pytest -q                      # 26 passed
python scripts/build_demo.py   # 重建三套演示报告与四类图表
python -m compileall audiofx_copilot
```

测试覆盖模块注册、余量单调性、候选三方向覆盖、门控阻断听评、失败调整后复验、真峰值校准与报告生成。CI 可直接跑 pytest，不依赖外部音频素材，测试信号由 signals.py 确定性合成。

# 边界、未完成项与下一步

必须说清楚三件事。第一，参考 DSP 是教学级近似，tanh 饱和、包络压缩、合成 IR 的指标用于验证流程，不等同于商业插件实测性能。第二，目前演示听评全部是模拟面板，只能证明流程闭环，不能当作听感结论；正式评审需导入真实听评 JSON。第三，THD 在时变模块上偏高，LUFS 为 BS.1770 近似实现，不能拿去对标母带级测量。

下一步优先级：接入 VST3/AU 离线渲染，把“参考实现”换成真实插件测量；增加多轨与总线模板，支持 stem 级并行链路；补真实听评数据，做偏好模型与多因素方差分析；最后考虑 Reaper/Ableton 工程导出。工具给的是可验证的起点，不替代混音师的最终判断。

# v0.2 优化：把“验证后改动”也堵住

本轮优化不是继续堆功能，而是补三个工程漏洞：验证报告可能被旧链路复用、演示图表没有完整提交、缺少自动回归。三项都已落地并推送。

## 链路指纹：验证报告只对当时那条链路有效

ValidationReport 新增 chain_fingerprint，对节点顺序、模块 ID、参数、旁通、trim 与 post_gain_db 做 SHA-256 摘要。听评前重新计算指纹；只要验证后改过任一参数，旧报告立即失效并抛 GateViolation，必须重新预算、渲染、测量。这样“先验证后听评”不会退化成“先验证、再改链路、然后听评”。新增两项测试覆盖旧报告复用与畸形听评数据。

## 自动回归与完整图表

新增 GitHub Actions：Python 3.10 / 3.11 / 3.12 三版本跑 pytest，另设 demo job 重建三套报告并检查 Markdown 与验证矩阵图表存在。三套演示现在各提交四张 SVG（余量预算、验证矩阵、听感雷达、电平对照），共 12 张，HTML 报告与 session.json 一并纳入版本库，不再只保留一张图。测试从 16 项增至 18 项，全部通过。

## 听评数据不再“缺省填 3 分”

真实面板现在会先校验：空面板、未知维度、评分超出 1–5、ABX 正确数大于试验次数都会直接报 ValueError，不再用默认 3.0 分悄悄补齐。模拟面板仍只用于演示与 CI，并强制标注。

本轮远端提交为 f25ba8f，GitHub 仓库与飞书文档已同步；后续如接入真实听评数据，只需替换 panel JSON，验证门与指纹机制不变。

附件：[audiofx-copilot 源码包（zip，213 KB，含 v0.3 优化）](https://my.feishu.cn/file/UnWtbSpK8oiFuvxSvJEclfsunDc)。GitHub 仓库是代码主副本，压缩包用于离线归档。

GitHub 远端 `main` 最新提交 `f25ba8f`（文档镜像完成：12 篇飞书导出稿已入仓）。v0.3 代码提交 `da5ce1e` 之后运行完整测试：`26 passed`，覆盖真实样例加载、三方向覆盖、GxRat 参数范围保持、默认值越界拒绝、API 只返回元数据等。完整目录抓取脚本依赖网络，不进入离线测试。

仍保留的边界：真实听评目前仍是模拟数据，正式听感结论需要用户提供真实 panel JSON；目录条目在绑定 DSP 前不可渲染。下一步是把 VST3/LV2 离线渲染适配器接进来，让目录条目真正进入余量预算与验证门。

# v0.3.1 文档镜像：飞书全部项目文档回写 GitHub

本轮把项目文档做成双向可追溯的镜像：飞书侧保留在线可读版本，GitHub 侧保留同一批文档的 Markdown 导出，避免“文档只在飞书、仓库里看不到”的断层。

## 飞书侧

在项目文件夹下新建「项目文档镜像」文件夹，串行导入 11 篇 docx：项目总览（README）、架构设计、余量预算、评估协议、模块库、HTTP API、真实开源目录、演示报告索引，以及三套演示报告。加上原有的项目主文档，共 12 篇。

文件夹地址：[项目文档镜像](https://my.feishu.cn/drive/folder/Bp23fy4LplsRSxdKNaccNSgXnFc)。

## GitHub 侧

仓库新增 `docs/feishu/`，保存 12 篇文档的 Markdown 导出与 `FEISHU_MANIFEST.json`。清单记录每篇文档的飞书 token、URL、本地源路径与导出文件，便于审计和重跑。

新增 `scripts/sync_feishu_docs.py`：按清单逐篇调用 `lark-cli drive +export`，覆盖 `docs/feishu/*.md`，并修正飞书导出产生的相对链接异常。后续在飞书改完文档，运行一次脚本再提交即可。

## 同步边界

- 可编辑源仍是仓库根目录 `README.md` 与 `docs/*.md`；飞书是同一内容的在线副本。
- 飞书导出的图片是 `feishu.cn/file/...` 链接，能否显示取决于飞书权限；离线阅读以仓库原始 Markdown 为准。
- 导入是“新建 docx”，不是原地更新已有 docx；本地文档大改后重新导入新版本，避免覆盖飞书侧的人工批注。

# 12 v0.4：Roadmap 四项全部落地

这一版把 README Roadmap 的四项从“计划”改成“可运行、可回归、可复现”，并且不改动原有的单链主流程：新能力以四个独立模块接入，旧的验证门、指纹绑定、听评协议全部沿用。判读顺序仍然是先信号与功能、后听感，任何一项没过就不进入听评。

| Roadmap 项 | 实现载体 | 命令入口 | 文档 |
|-|-|-|-|
| 真实插件测量（VST3/AU） | plugin_host.py + pedalboard 可选宿主 | audiofx plugin status / measure | docs/PLUGIN_HOST.md |
| 多轨 / 总线模板与 stem 并行链路 | project.py + 三套模板 | audiofx project templates / init / render | docs/PROJECTS.md |
| 听评统计增强 | stats.py（BT + 双因素 ANOVA） | audiofx stats | docs/STATS.md |
| DAW 工程互通 | daw.py（RPP / ALS + sidecar） | audiofx project export --format rpp\|als | docs/DAW_INTEROP.md |

## 12.1 真实插件测量：没有宿主就报错，绝不编数字

插件宿主走可选依赖：装 pedalboard（pip install -e ".[plugins]"）才能跑真实 VST3/AU。Linux 与 Windows 只列 VST3，macOS 才把 AU 一起列出来。宿主缺失、插件路径不存在、插件加载失败，统一抛 PluginHostUnavailable，CLI 输出 available=false 并给出安装提示，不会退回合成数据，也不会生成一份看起来很像真的测量报告。

测量方法是“只听输出、反推输入”：用五组确定性探针把插件当黑盒测。程序噪声看过增益与峰均比变化，数字静默看底噪，单脉冲看延迟，1 kHz 正弦看 THD+N，两条互不相关的立体声看单声道折叠风险。测出来的增益、THD、延迟、底噪直接写回 ModuleSpec，后面的预检、余量预算、候选比较、ABX 复用同一套 native 路径，不会出现“插件测一套、链路算另一套”。

明确不可测的边界：需要 GUI 初始化或账号授权的插件、依赖实时 MIDI 或外部时钟的插件、带自适应/机器学习状态且每次渲染不同的插件。采样率转换、lookahead、oversampling 会让标称增益与实测偏离，一律以实测为准。

## 12.2 多轨 / 总线：逐轨、逐 send、逐总线各自预算

单链验证升级为整首作品验证。数据模型是 Project 下挂 Track、Bus、ParallelSend，再加 master，JSON 往返稳定，导出与渲染都可重放。三套模板覆盖典型场景：podcast 是三轨（主持、嘉宾、音乐）加 voice / music 双总线；music 是鼓、贝斯、人声汇入单总线；parallel-vocal 是人声主链加一条并行饱和 send，并带 monobass 的空间轴补位。

余量不再靠最后 limiter 一把压。逐轨按链路最大频段增益与非线性强度算预算并 trim，每条并行 send 单独预算，每个总线再预算一层，master 求和后做 −3 dBTP 闭环校准，最多四轮。声像用恒定功率 pan，避免推子位置一动就整体能量漂移。

通过标准是可判定的：所有 stem 与 mix 有限；每级预算后峰值不超目标；master 真峰值 ≤ −3 dBTP；项目级 bypass 与 dry mix 的残差低于阈值；单声道折叠损失在容许范围内。THD 只在 master 链上用正弦探针测，结果标注 thd_scope="master"，不把总线上的非线性摊到单条轨道头上。一次 render 落盘 mix.wav、dry_mix.wav、stems/、project.json、report.md，stem 取的是“该轨链路之后”的信号，不是干声。

## 12.3 听评统计：偏好强度与显著性一起看

统计模块吃面板结构和长表两种输入，先把五维分数折叠成每人每候选均分；有第二因子（例如 condition）时保留条件维度，不能把条件效应折进平均分里。

偏好模型用 Bradley–Terry，拟合走 MM / Zermelo 迭代而不是裸梯度下降，某个候选被全胜时也不溢出；胜场加 0.5 做半胜平滑，保证强度有限且对称；标准误由数值 Hessian 给出，再用听评人 bootstrap 算“排第一”的概率。方差分析用序贯 Type I，依次检验 candidate、第二因子、交互，输出 F、p 与偏 η²；没有第二因子时自动退化为单因素。

这一轮修掉了三个会直接影响结论的真 bug：似然函数错写成 z 的线性差分而非 pairwise log-sigmoid，导致偏好强度方向可疑；平滑项漏了对称的半胜，导致强度在极端数据下发散、标准误掉到 0；分组键没带 condition，双因素被压成单因素、负方差与负 η² 没有钳制。修完后示例数据标准误回到 0.5–0.75 量级，双因素结构完整保留。

判读规则固定下来：candidate 显著且交互不显著，结论可跨条件；交互显著就必须分条件报告；candidate 不显著时，不许拿平均分高低下结论，只能说“当前样本量下分辨不出”。

## 12.4 DAW 互通：能写真标识就写，写不了放 sidecar

Reaper 侧导出 .rpp：写 PROJNOTES 元信息，每条总线写成 folder track（ISBUS 1 1），子轨依次排进去，再用 folder 结束轨收口；stem 与 mix 作为音频 item 引用，每轨 NOTES 记录链路与 sends。Ableton 侧导出 .als：gzip XML 骨架，含 AudioTrack、ClipSlot、AudioClip、SourceFile、TrackGroup、Volume 与 MasterTrack 的 ReferenceFile。

插件的 32 位 VST 标识无法凭空得到，所以不伪造 FXCHAIN、不写设备链——打开工程不会因为假插件 ID 报错。完整 FX 拓扑与参数写进同名 .audiofx.json sidecar，谁需要精确重建谁读它。Ableton 骨架结构正确、能被解析器回读，但 Live 可能要求“另存一次”后才完全可编辑，这条限制写在文档里，不假装完整。

回读侧提供 parse_reaper 与 parse_ableton，用于回归测试和审计：导出的工程能被自己读回来，轨道数、item 数、总线层级与 sidecar 记录对得上。

## 12.5 验证、演示与交付

新增 19 项 roadmap 测试，全量 45 项通过。三套模板各跑一次 render，均 passed=True，真峰值 −3.00 dBTP，余量 3.0 dB。演示束在 docs/demo/music-project/：多轨报告、project.json、Reaper 工程、Ableton 工程、sidecar、统计结果、插件宿主状态；音频与 stems 体积大，按需用脚本本地生成，不进仓库。

统计示例：candidate 的 F≈194.48、p≈0、偏 η²≈0.903；condition 的 p≈0.0013；交互 p=1.0，因此结论可跨条件，但要说明 condition 本身有主效应。偏好强度 2.673、标准误 0.749、第一名候选的 bootstrap 概率 1.0，属于“样本少但方向非常清楚”的形态。

API 同步补齐：/api/project/templates、/api/project/run、/api/project/mix/{stamp}、/api/project/export/{rpp|als}、/api/stats、/api/plugin/status，均以 TestClient 冒烟验证。版本升到 0.4.0，新增可选依赖组 plugins。

## 12.6 已知限制

本机没有安装 pedalboard，也没有可用的插件样例，所以真实插件测量这一项只验证到“宿主缺失时明确失败”的分支，端到端的真实插件数字需要在装有插件的机器上复跑。Ableton 工程是骨架，可能需要在 Live 里重存。Reaper 的 FX 拓扑只存在于 sidecar，工程本身不含插件块。
