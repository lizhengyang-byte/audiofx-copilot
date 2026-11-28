#!/usr/bin/env python3
"""Generate the SVG artwork used by the repository README.

All artwork is deterministic vector output, so the README stays sharp at any
zoom level and can be regenerated after copy changes:

    python scripts/build_readme_assets.py

Outputs live in docs/assets/.
"""
from __future__ import annotations

import math
import os
from xml.sax.saxutils import escape

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "assets")

INK = "#0f172a"
INK_SOFT = "#475569"
MUTED = "#94a3b8"
LINE = "#e2e8f0"
CARD = "#ffffff"
BG = "#f8fafc"
TEAL = "#0e7490"
TEAL_LIGHT = "#e0f2fe"
AMBER = "#b45309"
AMBER_LIGHT = "#fef3c7"
GREEN = "#15803d"
GREEN_LIGHT = "#dcfce7"
ROSE = "#be123c"
ROSE_LIGHT = "#ffe4e6"
INDIGO = "#4338ca"
INDIGO_LIGHT = "#e0e7ff"

FONT = "'Inter','Segoe UI','Noto Sans SC','PingFang SC','Microsoft YaHei',sans-serif"
MONO = "'JetBrains Mono','SFMono-Regular','Consolas','Noto Sans Mono',monospace"


def header(w: int, h: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">',
    ]


def text(x, y, s, size=16, fill=INK, weight=400, anchor="start", family=FONT, opacity=1.0, spacing=None):
    attrs = [
        f'x="{x}"', f'y="{y}"', f'font-size="{size}"', f'fill="{fill}"',
        f'font-weight="{weight}"', f'font-family="{family}"', f'text-anchor="{anchor}"',
    ]
    if opacity != 1.0:
        attrs.append(f'opacity="{opacity}"')
    if spacing:
        attrs.append(f'letter-spacing="{spacing}"')
    return f"<text {' '.join(attrs)}>{escape(s)}</text>"


def rrect(x, y, w, h, r=14, fill=CARD, stroke=LINE, sw=1, extra=""):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" ry="{r}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'
    )


def chip(x, y, label, fill, fg, size=14, padx=14, h=30, weight=500):
    w = int(len(label) * size * 0.62) + padx * 2
    return rrect(x, y, w, h, r=h / 2, fill=fill, stroke="none") + text(
        x + w / 2, y + h / 2 + size * 0.36, label, size=size, fill=fg, weight=weight, anchor="middle"
    ), w


def card(x, y, w, h, kicker, title, body, accent, accent_bg):
    parts = [rrect(x, y, w, h, r=16)]
    parts.append(f'<rect x="{x}" y="{y}" width="5" height="{h}" rx="2.5" fill="{accent}"/>')
    parts.append(text(x + 24, y + 30, kicker, size=13, fill=accent, weight=700, spacing="1.2"))
    parts.append(text(x + 24, y + 62, title, size=21, fill=INK, weight=700))
    yy = y + 92
    for line in body:
        parts.append(text(x + 24, yy, line, size=14.5, fill=INK_SOFT))
        yy += 24
    return "".join(parts)


# ---------------------------------------------------------------- banner
def banner() -> str:
    w, h = 1600, 620
    out = header(w, h, "AudioFX Copilot banner")
    out.append("<defs>")
    out.append(
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0b1220"/><stop offset="0.55" stop-color="#0f1c31"/>'
        '<stop offset="1" stop-color="#0b1526"/></linearGradient>'
    )
    out.append(
        '<radialGradient id="glow" cx="0.16" cy="0.22" r="0.62">'
        '<stop offset="0" stop-color="#22d3ee" stop-opacity="0.28"/>'
        '<stop offset="1" stop-color="#22d3ee" stop-opacity="0"/></radialGradient>'
    )
    out.append(
        '<linearGradient id="wave1" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0" stop-color="#22d3ee" stop-opacity="0.15"/>'
        '<stop offset="0.5" stop-color="#67e8f9" stop-opacity="0.95"/>'
        '<stop offset="1" stop-color="#22d3ee" stop-opacity="0.2"/></linearGradient>'
    )
    out.append("</defs>")
    out.append(f'<rect width="{w}" height="{h}" fill="url(#bg)"/>')
    out.append(f'<rect width="{w}" height="{h}" fill="url(#glow)"/>')
    for gx in range(0, w, 50):
        out.append(f'<line x1="{gx}" y1="0" x2="{gx}" y2="{h}" stroke="#1e293b" stroke-width="0.5" opacity="0.55"/>')
    for gy in range(0, h, 50):
        out.append(f'<line x1="0" y1="{gy}" x2="{w}" y2="{gy}" stroke="#1e293b" stroke-width="0.5" opacity="0.45"/>')

    # waveform: layered envelopes
    def wave(base_y, amp, cycles, phase, opacity, color, width, dash=None):
        pts = []
        for i in range(0, 121):
            x = 80 + i * (w - 160) / 120
            env = math.sin(math.pi * i / 120) ** 1.2
            y = base_y + amp * env * math.sin(cycles * 2 * math.pi * i / 120 + phase)
            pts.append(f"{x:.1f},{y:.1f}")
        d = f' stroke-dasharray="{dash}"' if dash else ""
        return (
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" opacity="{opacity}"{d}/>'
        )

    out.append(wave(352, 84, 11, 0.3, 0.85, "#67e8f9", 2.4))
    out.append(wave(352, 58, 7.5, 1.1, 0.55, "#fbbf24", 1.6))
    out.append(wave(352, 38, 19, 2.0, 0.4, "#a5b4fc", 1.2, dash="6 8"))
    out.append(wave(352, 112, 3.4, 0.0, 0.16, "#38bdf8", 6))

    # chain nodes along the baseline
    for i, x in enumerate([210, 500, 790, 1080, 1370]):
        out.append(f'<circle cx="{x}" cy="352" r="13" fill="#0b1220" stroke="#22d3ee" stroke-width="2" opacity="0.9"/>')
        out.append(f'<circle cx="{x}" cy="352" r="4.5" fill="#67e8f9"/>')

    out.append(text(90, 118, "AudioFX Copilot", size=76, fill="#f8fafc", weight=800, spacing="-1"))
    out.append(text(92, 176, "音效链路 AI 辅助工作台", size=36, fill="#a5f3fc", weight=600, spacing="1"))
    out.append(text(92, 214, "把「设计 → 余量 → 渲染 → 验证 → 听评 → 交付」串成一条可审计的闭环", size=21, fill="#cbd5e1"))

    x = 92
    y = 470
    for label, fill, fg in [
        ("24 个参考模块", "#0e2a3d", "#7dd3fc"),
        ("13 项验证门", "#2a2113", "#fcd34d"),
        ("45 项自动化测试", "#12281c", "#86efac"),
        ("VST3 / AU · RPP / ALS", "#1b1c3a", "#c7d2fe"),
    ]:
        seg, cw = chip(x, y, label, fill, fg, size=15, padx=18, h=36)
        out.append(seg)
        x += cw + 14

    out.append(text(92, 560, "先验证信号与功能，达标后才允许听感评价；未通过则调整参数并重新测量。", size=17, fill="#94a3b8"))
    out.append(text(w - 92, 560, "github.com/lizhengyang-byte/audiofx-copilot", size=15, fill="#64748b", anchor="end"))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- capability map
def capability() -> str:
    w, h = 1600, 1010
    out = header(w, h, "AudioFX Copilot capability map")
    out.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
    out.append(text(80, 84, "能力地图：三个方向，一条闭环", size=38, fill=INK, weight=800))
    out.append(text(80, 120, "设计侧负责“怎么组链”，验证侧负责“信号是否达标”，交付侧负责“能不能听、能不能算、能不能开工”。", size=17, fill=INK_SOFT))

    cols = [
        ("设计侧 · DESIGN", TEAL, TEAL_LIGHT, [
            ("意图解析", "自然语言 → 14 维特征", ["亮度 / 暖度 / 宽度 / 单声道", "低延迟 / 播客倾向 / 风格化"]),
            ("候选生成", "同一意图，3–4 条可比链路", ["保守保真 / 平衡推荐", "表现力优先 / 单声道安全"]),
            ("逐级余量", "按算法事实预留 head-room", ["静态增益 + 峰均比 + 非线性", "限幅信用只在真有峰时计入"]),
            ("插件测量", "VST3 / AU 离线宿主", ["增益 / 底噪 / 延迟 / THD", "单声道风险，五组探针"]),
        ]),
        ("验证侧 · VERIFY", AMBER, AMBER_LIGHT, [
            ("13 项检查", "功能 / 信号 / 质量代理", ["真峰值 · 峰值 · 削波 · 余量", "底噪 · 延迟 · THD · 单声道"]),
            ("门控", "未通过不允许听评", ["GateViolation 代码级阻断", "CLI 与 API 共用同一门"]),
            ("链路指纹", "验证报告只对当时链路有效", ["节点 / 参数 / trim 的摘要", "改过参数，旧报告立即失效"]),
            ("真峰值校准", "所有候选对齐 -3 dBTP", ["闭环迭代 ≤ 4 次", "消除“谁更响谁赢”"]),
        ]),
        ("交付侧 · DELIVER", GREEN, GREEN_LIGHT, [
            ("四类图表", "报告自带可视化", ["余量预算 / 验证矩阵", "听感雷达 / 电平对照"]),
            ("多轨工程", "逐轨 / 逐 send / 逐总线", ["三套模板，stem 级并行", "dry mix 与 bypass 残差"]),
            ("听评统计", "偏好强度 + 显著性", ["Bradley–Terry + bootstrap", "双因素 ANOVA + 偏 η²"]),
            ("DAW 互通", "Reaper / Ableton", ["RPP folder 总线 + NOTES", "ALS 骨架 + FX sidecar"]),
        ]),
    ]
    col_w = 460
    x0 = 80
    gap = 30
    for ci, (head, accent, accent_bg, entries) in enumerate(cols):
        x = x0 + ci * (col_w + gap)
        seg, cw = chip(x, 160, head, accent_bg, accent, size=15, padx=18, h=38, weight=700)
        out.append(seg)
        for ri, (title, sub, bullets) in enumerate(entries):
            y = 218 + ri * 186
            body = [sub] + bullets
            out.append(card(x, y, col_w, 168, f"0{ri + 1}", title, body, accent, accent_bg))

    out.append(text(80, h - 34, "同一套预算、验证与报告同时服务 CLI、HTTP API 与单页工作台，不存在两套逻辑。", size=15, fill=MUTED))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- pipeline
def pipeline() -> str:
    w, h = 1600, 620
    out = header(w, h, "AudioFX Copilot pipeline")
    out.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
    out.append(text(80, 76, "一条链路如何跑完：状态机，而不是脚本拼接", size=34, fill=INK, weight=800))
    out.append(text(80, 110, "每一步的输出都是下一步的判据；失败回流到参数层，不静默降级。", size=16, fill=INK_SOFT))

    steps = [
        ("意图解析", "14 维特征", TEAL, TEAL_LIGHT),
        ("候选生成", "3–4 条链路", TEAL, TEAL_LIGHT),
        ("逐级预算", "rank → trim", TEAL, TEAL_LIGHT),
        ("DSP 渲染", "会失真 · 会加噪", TEAL, TEAL_LIGHT),
        ("验证门", "13 项检查", AMBER, AMBER_LIGHT),
        ("真峰值校准", "-3 dBTP", AMBER, AMBER_LIGHT),
        ("听评", "五维 + ABX", GREEN, GREEN_LIGHT),
        ("交付", "报告 / 工程", GREEN, GREEN_LIGHT),
    ]
    bw, bh, gap = 168, 104, 20
    x0, y = 80, 200
    for i, (title, sub, accent, accent_bg) in enumerate(steps):
        x = x0 + i * (bw + gap)
        gate = title == "验证门"
        out.append(rrect(x, y, bw, bh, r=14, fill=accent_bg if gate else CARD, stroke=accent, sw=2 if gate else 1))
        out.append(text(x + bw / 2, y + 44, title, size=20, fill=accent if gate else INK, weight=700, anchor="middle"))
        out.append(text(x + bw / 2, y + 72, sub, size=13, fill=INK_SOFT, anchor="middle"))
        if i < len(steps) - 1:
            ax = x + bw + 4
            out.append(f'<line x1="{ax}" y1="{y + bh / 2}" x2="{ax + gap - 8}" y2="{y + bh / 2}" stroke="{MUTED}" stroke-width="1.6"/>')
            out.append(f'<polygon points="{ax + gap - 8},{y + bh / 2} {ax + gap - 16},{y + bh / 2 - 5} {ax + gap - 16},{y + bh / 2 + 5}" fill="{MUTED}"/>')

    # gate branch
    gy = y + bh + 34
    out.append(f'<line x1="{x0 + 4 * (bw + gap) + bw / 2}" y1="{y + bh}" x2="{x0 + 4 * (bw + gap) + bw / 2}" y2="{gy + 74}" stroke="{ROSE}" stroke-width="1.8" stroke-dasharray="7 6"/>')
    out.append(rrect(x0 + 4 * (bw + gap) - 120, gy + 74, 720, 104, r=14, fill=ROSE_LIGHT, stroke=ROSE, sw=1.4))
    out.append(text(x0 + 4 * (bw + gap) - 96, gy + 106, "未通过 → 参数动作 → 重新测量", size=19, fill=ROSE, weight=700))
    out.append(text(x0 + 4 * (bw + gap) - 96, gy + 132, "真峰值压限幅器 · 底噪收湿声 · 单声道减宽 + 低频锚定 · 失真减驱动", size=13.5, fill="#9f1239"))
    out.append(text(x0 + 4 * (bw + gap) - 96, gy + 154, "最多 3 轮；仍失败则拒绝该候选", size=13.5, fill="#9f1239"))
    # loop back arrow
    lx1 = x0 + 4 * (bw + gap) - 120
    ly = gy + 122
    out.append(f'<line x1="{lx1}" y1="{ly}" x2="{x0 + 2 * (bw + gap) + bw / 2}" y2="{ly}" stroke="{ROSE}" stroke-width="1.6" stroke-dasharray="7 6"/>')
    out.append(f'<line x1="{x0 + 2 * (bw + gap) + bw / 2}" y1="{ly}" x2="{x0 + 2 * (bw + gap) + bw / 2}" y2="{y + bh + 8}" stroke="{ROSE}" stroke-width="1.6" stroke-dasharray="7 6"/>')
    out.append(f'<polygon points="{x0 + 2 * (bw + gap) + bw / 2},{y + bh + 4} {x0 + 2 * (bw + gap) + bw / 2 - 5},{y + bh + 14} {x0 + 2 * (bw + gap) + bw / 2 + 5},{y + bh + 14}" fill="{ROSE}"/>')

    out.append(text(80, h - 40, "验证之后改参数：链路指纹失效 → 旧报告作废 → 必须重新预算、渲染、测量。", size=15, fill=INK_SOFT))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- module axes
def modules() -> str:
    w, h = 1600, 720
    out = header(w, h, "AudioFX Copilot module library")
    out.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
    out.append(text(80, 76, "24 个参考模块：音色 · 动态 · 空间", size=34, fill=INK, weight=800))
    out.append(text(80, 110, "每个模块都声明默认参数下的静态增益、峰均比影响、噪声底、延迟、非线性属性与单声道风险。", size=16, fill=INK_SOFT))

    axes = [
        ("音色", "TIMBRE", TEAL, TEAL_LIGHT, ["整体倾斜 EQ", "临场感提升", "低频切除", "磁带饱和", "谐波激励", "瞬态塑形", "动态去齿音", "腔体共鸣"]),
        ("动态", "DYNAMICS", AMBER, AMBER_LIGHT, ["母线压缩", "真峰值限制器", "软削波", "扩展 / 门限", "并行压缩", "三频段压缩", "上行压缩", "侧链闪避"]),
        ("空间", "SPATIAL", INDIGO, INDIGO_LIGHT, ["中侧扩展", "哈斯延迟", "早期反射簇", "算法房间混响", "板式混响", "对象声像", "距离空气吸收", "低频单声道锚定"]),
    ]
    col_w, gap = 460, 30
    for ci, (name, en, accent, accent_bg, items) in enumerate(axes):
        x = 80 + ci * (col_w + gap)
        out.append(rrect(x, 150, col_w, 470, r=18, fill=CARD))
        out.append(f'<rect x="{x}" y="150" width="{col_w}" height="6" rx="3" fill="{accent}"/>')
        out.append(text(x + 26, 200, name, size=26, fill=accent, weight=800))
        out.append(text(x + col_w - 26, 200, f"{en} · 8", size=13, fill=MUTED, anchor="end", spacing="1.5"))
        for ii, item in enumerate(items):
            yy = 230 + ii * 46
            out.append(rrect(x + 22, yy, col_w - 44, 36, r=9, fill=accent_bg, stroke="none"))
            out.append(f'<circle cx="{x + 40}" cy="{yy + 18}" r="4" fill="{accent}"/>')
            out.append(text(x + 56, yy + 24, item, size=15.5, fill=INK, weight=500))
    out.append(text(80, 664, "第三方机架按同一 manifest schema 即可注入同一套预算、验证与报告，不需要改主流程。", size=15, fill=MUTED))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- roadmap
def roadmap() -> str:
    w, h = 1600, 640
    out = header(w, h, "AudioFX Copilot roadmap")
    out.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
    out.append(text(80, 76, "v0.4：四项 Roadmap 全部落地", size=34, fill=INK, weight=800))
    out.append(text(80, 110, "不改动单链主流程：新能力以独立模块接入，旧的门控、指纹与听评协议全部沿用。", size=16, fill=INK_SOFT))

    items = [
        ("真实插件测量", "VST3 / AU 离线渲染，五组探针", "plugin_host.py · audiofx plugin measure", TEAL),
        ("多轨 / 总线", "stem 级并行链路，逐级预算", "project.py · audiofx project render", GREEN),
        ("听评统计增强", "Bradley–Terry + 双因素 ANOVA", "stats.py · audiofx stats", AMBER),
        ("DAW 工程互通", "Reaper RPP / Ableton ALS 导出", "daw.py · audiofx project export", INDIGO),
    ]
    for i, (title, sub, cmd, accent) in enumerate(items):
        y = 156 + i * 90
        out.append(rrect(80, y, 1440, 74, r=14, fill=CARD))
        out.append(f'<circle cx="118" cy="{y + 37}" r="15" fill="{GREEN_LIGHT}"/>')
        out.append(f'<path d="M 111 {y + 37} l 5 5 l 10 -10" stroke="{GREEN}" stroke-width="2.2" fill="none" stroke-linecap="round"/>')
        out.append(text(152, y + 31, title, size=20, fill=INK, weight=700))
        out.append(text(152, y + 56, sub, size=13.5, fill=INK_SOFT))
        out.append(text(760, y + 44, cmd, size=14, fill=accent, family=MONO))
        out.append(text(1480, y + 44, "docs/" + {"真实插件测量": "PLUGIN_HOST.md", "多轨 / 总线": "PROJECTS.md", "听评统计增强": "STATS.md", "DAW 工程互通": "DAW_INTEROP.md"}[title], size=13, fill=MUTED, anchor="end", family=MONO))

    out.append(f'<line x1="80" y1="596" x2="1520" y2="596" stroke="{LINE}" stroke-width="2"/>')
    marks = [("v0.1", "闭环成立", 260), ("v0.2", "指纹与回归", 600), ("v0.3", "真实目录", 940), ("v0.4", "Roadmap 收口", 1300)]
    for label, desc, x in marks:
        out.append(f'<circle cx="{x}" cy="596" r="7" fill="{TEAL}"/>')
        out.append(text(x, 572, label, size=15, fill=INK, weight=700, anchor="middle"))
        out.append(text(x, 628, desc, size=12.5, fill=MUTED, anchor="middle"))
    out.append("</svg>")
    return "\n".join(out)


def write(name: str, body: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body + "\n")
    print(f"wrote {path} ({len(body)} bytes)")


if __name__ == "__main__":
    write("banner.svg", banner())
    write("capability-map.svg", capability())
    write("pipeline.svg", pipeline())
    write("modules.svg", modules())
    write("roadmap.svg", roadmap())
