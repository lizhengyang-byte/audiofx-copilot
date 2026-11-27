"""Report generation: Markdown + self-contained figures.

The report is the human-facing artifact of one design session: intent, signal,
head-room budget, candidate comparison, validation detail, listening results,
adjustment trace and reproducibility commands.
"""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

from .models import Candidate
from .pipeline import SessionResult

plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["svg.fonttype"] = "none"  # keeps SVG small and text-searchable
_CJK = None
for name in ("Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Zen Hei", "SimHei"):
    try:
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            _CJK = name
            break
    except Exception:
        pass
if _CJK:
    plt.rcParams["font.family"] = _CJK

COLORS = {"pass": "#2e7d32", "warn": "#ef8f00", "fail": "#c62828", "neutral": "#37474f"}


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def _badge(status: str) -> str:
    return {"pass": "✅", "warn": "⚠️", "fail": "❌"}.get(status, "•")


# ---------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------
def plot_headroom(session: SessionResult, out_dir: Path) -> Optional[Path]:
    c = session.recommended or next((x for x in session.candidates if x.headroom), None)
    if c is None or c.headroom is None:
        return None
    plan = c.headroom
    labels = []
    peaks = []
    for s in plan.stages:
        labels.append(s.module_id.replace(".", "\n"))
        peaks.append(s.conservative_peak_db)
    labels.append("输出")
    peaks.append(plan.predicted_peak_dbfs)

    fig, ax = plt.subplots(figsize=(10, max(4.0, 0.38 * len(labels) + 2)))
    y = np.arange(len(labels))
    bars = ax.barh(y, peaks, color="#546e7a", alpha=0.85)
    for b, p in zip(bars, peaks):
        ax.text(p + 0.3, b.get_y() + b.get_height() / 2, f"{p:+.1f}", va="center", fontsize=8)
    ax.axvline(0, color=COLORS["fail"], lw=1.2, label="0 dBFS")
    ax.axvline(plan.target_headroom_db * -1, color=COLORS["warn"], ls="--", lw=1.0,
               label=f"目标峰值 {-plan.target_headroom_db:.1f} dBFS")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("dBFS")
    ax.set_title(f"逐级余量预算 · {c.candidate_id}（总修整 {plan.total_trim_db:+.1f} dB）")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    path = out_dir / "headroom_budget.svg"
    fig.savefig(path, format="svg")
    plt.close(fig)
    return path


def plot_validation_matrix(session: SessionResult, out_dir: Path) -> Optional[Path]:
    cands = [c for c in session.candidates if c.validation]
    if not cands:
        return None
    keys = [ch.key for ch in cands[0].validation.checks]
    labels = [ch.label for ch in cands[0].validation.checks]
    matrix = []
    for c in cands:
        row = []
        for k in keys:
            ch = next((x for x in c.validation.checks if x.key == k), None)
            row.append({"pass": 1.0, "warn": 0.5, "fail": 0.0}.get(ch.status if ch else "fail", 0.0))
        matrix.append(row)
    fig, ax = plt.subplots(figsize=(10, 0.5 * len(cands) + 2.4))
    im = ax.imshow(np.array(matrix), cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(np.arange(len(keys)))
    ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(np.arange(len(cands)))
    ax.set_yticklabels([c.candidate_id for c in cands], fontsize=8)
    for i in range(len(cands)):
        for j in range(len(keys)):
            ch = next((x for x in cands[i].validation.checks if x.key == keys[j]), None)
            ax.text(j, i, {"pass": "P", "warn": "!", "fail": "X"}.get(ch.status if ch else "fail", "?"),
                    ha="center", va="center", fontsize=9, fontweight="bold")
    ax.set_title("客观验证矩阵（绿=通过 / 黄=警告 / 红=失败）")
    fig.colorbar(im, ax=ax, fraction=0.02, pad=0.02)
    fig.tight_layout()
    path = out_dir / "validation_matrix.svg"
    fig.savefig(path, format="svg")
    plt.close(fig)
    return path


def plot_radar(session: SessionResult, out_dir: Path) -> Optional[Path]:
    cands = [c for c in session.candidates if c.perceptual]
    if not cands:
        return None
    dims = [d.label for d in cands[0].perceptual.dimensions]
    angles = np.linspace(0, 2 * np.pi, len(dims), endpoint=False).tolist()
    angles += angles[:1]
    fig, ax = plt.subplots(figsize=(6.2, 6.2), subplot_kw={"polar": True})
    for c in cands:
        values = [d.mean for d in c.perceptual.dimensions]
        values += values[:1]
        ax.plot(angles, values, lw=1.6, label=c.candidate_id)
        ax.fill(angles, values, alpha=0.08)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(dims, fontsize=9)
    ax.set_ylim(1, 5)
    ax.set_title("听感五维评分（1-5）")
    ax.legend(fontsize=7, loc="upper right", bbox_to_anchor=(1.25, 1.1))
    fig.tight_layout()
    path = out_dir / "listening_radar.svg"
    fig.savefig(path, format="svg")
    plt.close(fig)
    return path


def plot_levels(session: SessionResult, out_dir: Path) -> Optional[Path]:
    cands = [c for c in session.candidates if c.validation]
    if not cands:
        return None
    ids = [c.candidate_id for c in cands]
    peaks = [c.validation.metrics.values["true_peak_db"] for c in cands]
    lufs = [c.validation.metrics.values["lufs_out"] for c in cands]
    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    x = np.arange(len(cands))
    ax.bar(x - 0.2, peaks, width=0.38, label="真峰值 dBTP", color="#546e7a")
    ax.bar(x + 0.2, lufs, width=0.38, label="综合响度 LUFS", color="#8d6e63")
    for i, (p, l) in enumerate(zip(peaks, lufs)):
        ax.text(i - 0.2, p + 0.3, f"{p:.1f}", ha="center", fontsize=7)
        ax.text(i + 0.2, l + 0.3, f"{l:.1f}", ha="center", fontsize=7)
    ax.axhline(-3.0, color=COLORS["warn"], ls="--", lw=1, label="峰值对齐目标 -3 dBTP")
    ax.set_xticks(x)
    ax.set_xticklabels(ids, rotation=20, fontsize=8)
    ax.set_ylabel("dB")
    ax.set_title("候选峰值与响度（峰值已对齐，便于 A/B）")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = out_dir / "levels.svg"
    fig.savefig(path, format="svg")
    plt.close(fig)
    return path


def build_figures(session: SessionResult, out_dir: Path) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, fn in [("headroom", plot_headroom), ("validation", plot_validation_matrix),
                     ("radar", plot_radar), ("levels", plot_levels)]:
        try:
            p = fn(session, out_dir)
            if p:
                paths[name] = p
        except Exception as exc:  # figures must never break the report
            print(f"[warn] figure {name} failed: {exc}")
    return paths


# ---------------------------------------------------------------------------
# markdown
# ---------------------------------------------------------------------------
def _chain_table(c: Candidate, registry) -> str:
    rows = ["| # | 模块 | 轴 | 关键参数 | 静态增益 | 前置修整 | 预算峰值 |",
            "|---|---|---|---|---|---|---|"]
    plan_by_uid = {s.node_uid: s for s in (c.headroom.stages if c.headroom else [])}
    for i, n in enumerate(c.chain.nodes, 1):
        spec = registry[n.module_id]
        st = plan_by_uid.get(n.uid)
        key_params = ", ".join(f"{k}={v:g}" for k, v in list(n.params.items())[:4])
        rows.append(f"| {i} | {spec.name} (`{spec.id}`) | {spec.axis} | {key_params} | "
                    f"{st.stage_gain_db if st else 0:+.1f} dB | {st.trim_db if st else 0:+.1f} dB | "
                    f"{st.conservative_peak_db if st else 0:+.1f} dBFS |")
    return "\n".join(rows)


def _candidate_summary(session: SessionResult) -> str:
    rows = ["| 候选 | 定位 | 客观验证 | 真峰值 | 有效余量 | 规则调整 | 听评总分 | 结论 |",
            "|---|---|---|---|---|---|---|---|"]
    for c in session.candidates:
        v = c.validation
        status = "通过" if v and v.passed else "未通过"
        score = f"{c.perceptual.overall:.2f}" if c.perceptual else "—"
        verdict = ("推荐" if session.recommended and c.candidate_id == session.recommended.candidate_id
                   else {"validated": "待听评", "failed": "未达标", "listened": "已听评",
                         "rejected": "已否决"}.get(c.status, c.status))
        rules = sum(1 for a in c.adjustments if a.trigger != ["loudness_match"])
        rows.append(f"| `{c.candidate_id}` | {c.chain.name} | {status} | "
                    f"{v.metrics.values['true_peak_db']:.1f} dBTP | {v.metrics.values['headroom_db']:.1f} dB | "
                    f"{rules} | {score} | {verdict} |")
    return "\n".join(rows)


def _validation_detail(c: Candidate) -> str:
    rows = ["| 检查项 | 结果 | 实测 | 阈值 | 说明 |", "|---|---|---|---|---|"]
    for ch in c.validation.checks:
        rows.append(f"| {ch.label} (`{ch.key}`) | {_badge(ch.status)} {ch.status} | "
                    f"{_fmt(round(ch.value, 3))} {ch.unit} | {_fmt(ch.limit)} {ch.unit} | {ch.detail} |")
    return "\n".join(rows)


def _adjustment_trace(c: Candidate) -> str:
    if not c.adjustments:
        return "无（首轮客观验证即通过）"
    rows = ["| 轮次 | 触发 | 动作 |", "|---|---|---|"]
    for a in c.adjustments:
        label = "峰值校准" if a.trigger == ["loudness_match"] else f"第 {a.iteration} 轮"
        for act in a.actions:
            rows.append(f"| {label} | {', '.join(a.trigger)} | "
                        f"`{act.get('module')}` · `{act.get('param')}`："
                        f"{act.get('before')} → {act.get('after')} |")
    return "\n".join(rows)


def render_markdown(session: SessionResult, registry, figures: Dict[str, Path]) -> str:
    rec = session.recommended
    lines: List[str] = []
    lines.append(f"# AudioFX Copilot 设计报告 · {session.intent}")
    lines.append("")
    listen_note = "模拟听评，仅演示流程" if session.simulated else "真实听评 / 未执行"
    lines.append(f"> 会话时间：{session.stamp}　测试信号：`{session.stem}`（峰值 {session.source_peak_dbfs:.2f} dBFS）　"
                 f"听评数据：{listen_note}")
    lines.append("")
    lines.append("## 1. 结论")
    if rec:
        m = rec.validation.metrics.values
        lines.append(f"- **推荐方案**：`{rec.candidate_id}`（{rec.chain.name}）")
        lines.append(f"- 真峰值 **{m['true_peak_db']:.2f} dBTP**，有效余量 **{m['headroom_db']:.1f} dB**，"
                     f"THD+N **{m['thd_pct']:.2f}%**，延迟 **{m['latency_ms']:.1f} ms**，"
                     f"单声道相关度 **{m['stereo_correlation']:.2f}**")
        rules = sum(1 for a in rec.adjustments if a.trigger != ["loudness_match"])
        lines.append(f"- 客观验证 **{sum(1 for c in rec.validation.checks if c.status=='pass')}/{len(rec.validation.checks)} 项通过**；"
                     f"听评总分 **{rec.perceptual.overall:.2f}/5**（{rules} 次规则调整，"
                     f"{len(rec.adjustments) - rules} 次峰值校准）")
        lines.append(f"- 推荐理由：{rec.rationale}")
    else:
        lines.append("- 本轮没有候选通过客观验证门，按规则不进入听评、不输出推荐。")
    lines.append("")
    lines.append("## 2. 意图解析")
    lines.append(f"原始意图：{session.intent}")
    lines.append("")
    lines.append("| 特征 | 值 |")
    lines.append("|---|---|")
    for k, v in sorted(session.profile.traits.items()):
        lines.append(f"| {k} | {v:.2f} |")
    lines.append("")
    lines.append("## 3. 候选对比")
    lines.append(_candidate_summary(session))
    lines.append("")
    if "levels" in figures:
        lines.append(f"![候选峰值与响度](assets/{figures['levels'].name})")
        lines.append("")
    lines.append("## 4. 推荐方案链路与余量")
    if rec:
        lines.append(_chain_table(rec, registry))
        lines.append("")
        if rec.headroom:
            lines.append(f"余量策略：目标峰值 **-{rec.headroom.target_headroom_db:.1f} dBFS**（天花板 "
                         f"-1 dBTP + 2 dB 规划裕度），静态总增益 "
                         f"{sum(s.stage_gain_db for s in rec.headroom.stages):+.1f} dB，"
                         f"总修整 **{rec.headroom.total_trim_db:+.1f} dB**，风险 `{rec.headroom.risk}`。")
            if rec.headroom.notes:
                lines.append("")
                for n in rec.headroom.notes:
                    lines.append(f"- {n}")
        if "headroom" in figures:
            lines.append("")
            lines.append(f"![逐级余量预算](assets/{figures['headroom'].name})")
    lines.append("")
    lines.append("## 5. 客观验证（先信号与功能，后听感）")
    if rec:
        lines.append(_validation_detail(rec))
    lines.append("")
    if "validation" in figures:
        lines.append(f"![验证矩阵](assets/{figures['validation'].name})")
        lines.append("")
    lines.append("## 6. 听感评价")
    if rec and rec.perceptual:
        lines.append("| 维度 | 均值 | 95% CI |")
        lines.append("|---|---|---|")
        for d in rec.perceptual.dimensions:
            lines.append(f"| {d.label} | {d.mean:.2f} | ±{d.ci95:.2f} |")
        lines.append("")
        lines.append(f"综合 **{rec.perceptual.overall:.2f}/5**，ABX 正确率 "
                     f"**{rec.perceptual.abx_accuracy:.0%}**（p={rec.perceptual.abx_pvalue:.3f}），"
                     f"排名第 {rec.perceptual.preference_rank}。")
        if rec.perceptual.flagged:
            lines.append(f"低于 3 分的维度：{', '.join(rec.perceptual.flagged)}")
        for n in rec.perceptual.notes:
            lines.append(f"- {n}")
        if "radar" in figures:
            lines.append("")
            lines.append(f"![听感雷达](assets/{figures['radar'].name})")
    else:
        lines.append("未执行听评（客观验证未通过或未提供真实听评数据）。")
    lines.append("")
    lines.append("## 7. 调整与复验记录")
    if rec:
        lines.append(_adjustment_trace(rec))
    lines.append("")
    lines.append("## 8. 复现")
    lines.append("```bash")
    lines.append(f'python -m audiofx_copilot.cli run "{session.intent}" --stem {session.stem} '
                 f'--seconds {session.seconds:g} --out runs --report')
    lines.append("```")
    lines.append("")
    lines.append("## 9. 限制")
    lines.append("- 参考 DSP 为教学级近似实现，指标用于流程验证，不等同于商业插件的实测性能。")
    lines.append("- 听评为模拟数据时只验证流程，不得当作听感结论；正式评审需导入真实听评 JSON。")
    lines.append("- LUFS 采用 BS.1770 近似（48 kHz），其它采样率使用等效滤波。")
    lines.append("")
    lines.append(f"_生成于 {session.stamp} · AudioFX Copilot_")
    return "\n".join(lines)


def render_html(markdown_text: str, figures: Dict[str, Path], title: str = "AudioFX Copilot") -> str:
    """Minimal Markdown-to-HTML for the small subset used above."""
    body: List[str] = []
    in_table = False
    in_code = False
    for raw in markdown_text.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            body.append("<pre><code>" if in_code else "</code></pre>")
            continue
        if in_code:
            body.append(html.escape(line))
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if not in_table:
                body.append("<table>")
                in_table = True
                body.append("<thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cells) + "</tr></thead><tbody>")
            else:
                body.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            body.append("</tbody></table>")
            in_table = False
        if not line:
            body.append("")
        elif line.startswith("### "):
            body.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            body.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            body.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.startswith("> "):
            body.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
        elif line.startswith("- "):
            body.append(f"<li>{_inline(line[2:])}</li>")
        elif line.startswith("!["):
            alt, _, rest = line[2:].partition("](")
            src = rest.rstrip(")")
            name = Path(src).name
            body.append(f'<figure><img src="assets/{name}" alt="{html.escape(alt)}">'
                        f'<figcaption>{html.escape(alt)}</figcaption></figure>')
        else:
            body.append(f"<p>{_inline(line)}</p>")
    if in_table:
        body.append("</tbody></table>")
    css = """
body{font-family:"Noto Sans CJK SC","PingFang SC",system-ui,sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#23272b;line-height:1.65;background:#fafafa}
h1{font-size:26px;border-bottom:3px solid #546e7a;padding-bottom:10px}
h2{font-size:19px;margin-top:36px;color:#37474f}
table{border-collapse:collapse;width:100%;font-size:13px;margin:12px 0;background:#fff}
th,td{border:1px solid #d7dde0;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#eceff1}
code{background:#eceff1;padding:1px 4px;border-radius:3px;font-size:12px}
pre{background:#263238;color:#eceff1;padding:12px;border-radius:6px;overflow:auto}
blockquote{border-left:4px solid #90a4ae;background:#fff;margin:12px 0;padding:8px 14px;color:#546e7a}
figure{margin:18px 0;text-align:center}
img{max-width:100%;border:1px solid #cfd8dc;border-radius:6px;background:#fff}
figcaption{font-size:12px;color:#78909c;margin-top:6px}
"""
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            f"<title>{html.escape(title)}</title><style>{css}</style></head><body>"
            + "\n".join(body) + "</body></html>")


def _inline(text: str) -> str:
    out = html.escape(text)
    out = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", lambda m: f"<strong>{m.group(1)}</strong>", out)
    return out


def write_report(session: SessionResult, registry, target_dir: Path,
                 name: str = "report") -> Dict[str, Path]:
    assets = target_dir / "assets"
    figures = build_figures(session, assets)
    md = render_markdown(session, registry, figures)
    md_path = target_dir / f"{name}.md"
    md_path.write_text(md, encoding="utf-8")
    html_path = target_dir / f"{name}.html"
    html_path.write_text(render_html(md, figures, title=f"AudioFX Copilot · {session.intent}"),
                         encoding="utf-8")
    return {"markdown": md_path, "html": html_path, **{f"fig_{k}": v for k, v in figures.items()}}
