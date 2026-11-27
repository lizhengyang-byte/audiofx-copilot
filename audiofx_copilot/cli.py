"""Command line interface (Typer).

    audiofx modules --axis spatial
    audiofx design "温暖、人声自然、动态克制" --stem vocal
    audiofx run "电影感、宽声场" --stem drums --out runs --report
    audiofx serve --port 8000
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from .modules import by_axis, registry
from .external import AXIS_ZH, CatalogError, load_pipedal_catalog
from .pipeline import Pipeline, PipelineConfig
from .report import write_report
from .perceive import PanelData

app = typer.Typer(add_completion=False, help="AudioFX Copilot — 音效链路 AI 辅助设计与验证工具")
console = Console()


@app.command("modules")
def list_modules(axis: Optional[str] = typer.Option(None, help="timbre / dynamics / spatial"),
                 as_json: bool = typer.Option(False, "--json", help="输出 JSON")):
    reg = registry()
    items = by_axis(axis) if axis else list(reg.values())
    if as_json:
        console.print_json(json.dumps([m.to_dict() for m in items], ensure_ascii=False))
        return
    table = Table(title=f"模块库（{len(items)}）")
    for col in ("ID", "名称", "方向", "峰值增益", "峰均比", "延迟", "非线性", "单声道风险"):
        table.add_column(col)
    for m in sorted(items, key=lambda x: (x.axis, x.id)):
        table.add_row(m.id, m.name, m.axis, f"{m.peak_gain_db:+.1f} dB",
                      f"{m.crest_delta_db:+.1f} dB", f"{m.latency_ms:.1f} ms",
                      "是" if m.nonlinear else "否", f"{m.mono_risk:.2f}")
    console.print(table)


@app.command("catalog")
def catalog(axis: Optional[str] = typer.Option(None, help="timbre / dynamics / spatial"),
            query: Optional[str] = typer.Option(None, "--q", help="按名称、类型或作者过滤"),
            path: Optional[Path] = typer.Option(None, "--path", help="自定义 PiPedal JSON 路径"),
            full: bool = typer.Option(False, "--full", help="使用抓取到的完整目录"),
            as_json: bool = typer.Option(False, "--json", help="输出 JSON")):
    if full and not path:
        from .external import CATALOG_PATH
        if not CATALOG_PATH.exists():
            raise typer.BadParameter("完整目录尚未抓取，请先运行 python scripts/fetch_external_catalog.py")
        path = CATALOG_PATH
    try:
        cat = load_pipedal_catalog(path)
    except CatalogError as exc:
        raise typer.BadParameter(str(exc)) from exc
    items = cat.filter(axis=axis, query=query)
    if as_json:
        payload = cat.to_dict()
        payload["entries"] = [e.to_dict() for e in items]
        payload["filtered"] = len(items)
        console.print_json(json.dumps(payload, ensure_ascii=False))
        return
    table = Table(title=f"真实开源音效目录（{len(items)}/{len(cat.entries)}）")
    for col in ("模块", "类型", "方向", "参数", "音频 I/O", "作者"):
        table.add_column(col)
    for e in sorted(items, key=lambda x: (x.axis or "zzz", x.name.casefold())):
        table.add_row(e.name, e.display_type, AXIS_ZH.get(e.axis or "", "未分类"),
                      str(len(e.controls)), f"{e.audio_inputs}→{e.audio_outputs}", e.author or "—")
    console.print(table)
    src = cat.source
    console.print(f"[dim]来源 {src.get('repository', '')} · {src.get('license', '')} · "
                  f"blob {str(src.get('blob_sha', ''))[:8]} · {src.get('mode', '')} · "
                  f"仅元数据，绑定 DSP 后才可渲染[/dim]")
    if src.get("mode") == "sample":
        console.print("[dim]当前为 4 条真实样例；完整 75 条请运行 python scripts/fetch_external_catalog.py 后加 --full[/dim]")


@app.command("design")
def design(intent: str = typer.Argument(..., help="设计意图，自然语言"),
           stem: str = typer.Option("full_mix", help="测试信号: drums/bass/vocal/pad/full_mix"),
           seconds: float = typer.Option(4.0, help="测试信号时长"),
           json_out: Optional[Path] = typer.Option(None, "--json-out", help="候选 JSON 输出路径")):
    pipe = Pipeline()
    profile, x, candidates = pipe.design(intent, stem, seconds)
    console.print(f"[bold]意图[/bold] {profile.summary}")
    console.print(f"[bold]源峰值[/bold] {x.shape[0] / pipe.config.sr:.1f}s @ {stem}")
    table = Table(title="候选方案（未验证）")
    for col in ("候选", "链路", "静态增益", "修整", "预算峰值", "风险"):
        table.add_column(col)
    for c in candidates:
        table.add_row(c.candidate_id, " → ".join(n.module_id.split(".")[-1] for n in c.chain.nodes),
                      f"{sum(s.stage_gain_db for s in c.headroom.stages):+.1f} dB",
                      f"{c.headroom.total_trim_db:+.1f} dB",
                      f"{c.headroom.predicted_peak_dbfs:.1f} dBFS", c.headroom.risk)
    console.print(table)
    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps([c.to_dict() for c in candidates], ensure_ascii=False, indent=2),
                            encoding="utf-8")
        console.print(f"已写入 {json_out}")


def _load_panels(path: Optional[Path]) -> dict[str, PanelData]:
    if not path:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    panels: dict[str, PanelData] = {}

    def _mk(obj) -> PanelData:
        return PanelData(scores=obj["scores"], abx_trials=int(obj.get("abx_trials", 0)),
                         abx_correct=int(obj.get("abx_correct", 0)),
                         notes=obj.get("notes", []), simulated=False)

    if "candidates" in data:
        for cid, obj in data["candidates"].items():
            panels[cid] = _mk(obj)
    else:
        panels["*"] = _mk(data)
    return panels


@app.command("run")
def run(intent: str = typer.Argument(..., help="设计意图"),
        stem: str = typer.Option("full_mix"),
        seconds: float = typer.Option(4.0),
        out: Path = typer.Option(Path("runs"), help="输出目录"),
        report: bool = typer.Option(True, "--report/--no-report", help="生成 Markdown/HTML 报告"),
        real_panel: Optional[Path] = typer.Option(None, "--real-panel", help="真实听评 JSON"),
        json_out: Optional[Path] = typer.Option(None, "--json-out")):
    panels = _load_panels(real_panel)
    pipe = Pipeline(config=PipelineConfig(output_dir=str(out)))
    session = pipe.run(intent, stem, seconds, simulated=real_panel is None,
                       output_dir=str(out), panels={k: v for k, v in panels.items() if k != "*"} or None)
    if "*" in panels:
        for c in session.candidates:
            if c.validation and c.validation.passed and c.perceptual is None:
                c.perceptual = pipe.listen(c, panel=panels["*"]).perceptual
        from .perceive import recommend
        rec = recommend([c for c in session.candidates if c.perceptual])
        if rec:
            rec.status = "recommended"
            session.recommended = rec

    for line in session.log:
        console.print(line)

    table = Table(title="候选结果")
    for col in ("候选", "验证", "真峰值", "余量", "THD", "延迟", "听评", "结论"):
        table.add_column(col)
    for c in session.candidates:
        v = c.validation
        table.add_row(c.candidate_id, "通过" if v.passed else "未通过",
                      f"{v.metrics.values['true_peak_db']:.1f} dBTP",
                      f"{v.metrics.values['headroom_db']:.1f} dB",
                      f"{v.metrics.values['thd_pct']:.2f}%",
                      f"{v.metrics.values['latency_ms']:.1f} ms",
                      f"{c.perceptual.overall:.2f}" if c.perceptual else "—",
                      c.status)
    console.print(table)

    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(session.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if report:
        paths = write_report(session, registry(), out)
        console.print(f"[green]报告[/green] {paths['markdown']}  |  {paths['html']}")


@app.command("evaluate")
def evaluate(chain_path: Path = typer.Argument(..., help="自定义链路 JSON（nodes + 可选 intent）"),
             stem: str = typer.Option("full_mix"),
             seconds: float = typer.Option(4.0),
             listen: bool = typer.Option(True, "--listen/--no-listen", help="通过验证后是否做模拟听评")):
    data = json.loads(chain_path.read_text(encoding="utf-8"))
    nodes = data.get("nodes", data if isinstance(data, list) else [])
    intent = data.get("intent", "手动链路验证") if isinstance(data, dict) else "手动链路验证"
    from .signals import make_stem
    pipe = Pipeline()
    x = make_stem(stem, seconds)
    cand = pipe.evaluate_custom(intent, nodes, x, listen=listen)
    v = cand.validation
    console.print(f"[bold]{cand.candidate_id}[/bold] {cand.name}")
    console.print(f"验证：{'通过' if v.passed else '未通过'} · 真峰值 {v.metrics.values['true_peak_db']:.2f} dBTP · "
                  f"余量 {v.metrics.values['headroom_db']:.1f} dB · THD {v.metrics.values['thd_pct']:.2f}%")
    if v.failures():
        for f in v.failures():
            console.print(f"  [red]失败[/red] {f.label}: {f.value}{f.unit} (阈值 {f.limit})")
    if cand.perceptual:
        console.print(f"听评（模拟）：{cand.perceptual.overall:.2f}/5")


@app.command("serve")
def serve(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    import uvicorn
    typer.echo(f"AudioFX Copilot UI → http://127.0.0.1:{port}")
    uvicorn.run("audiofx_copilot.api:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()
