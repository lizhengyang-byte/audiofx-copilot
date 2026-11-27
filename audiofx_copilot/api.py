"""FastAPI backend + single-page workbench.

Run:  python -m audiofx_copilot.cli serve --port 8000
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from .audio_io import write_wav
from .modules import AXES, by_axis, registry
from .external import CatalogError, load_pipedal_catalog
from .signals import make_stem
from .pipeline import Pipeline, PipelineConfig
from .report import write_report

WEB_DIR = Path(__file__).parent / "web"
RUNS_DIR = Path(os.environ.get("AUDIOFX_RUNS", "runs"))

app = FastAPI(title="AudioFX Copilot", version="0.1.0")
_SESSIONS: Dict[str, dict] = {}


class CustomNode(BaseModel):
    module_id: str
    params: Dict[str, float] = {}
    bypass: bool = False


class EvalRequest(BaseModel):
    intent: str = "手动链路验证"
    stem: str = "full_mix"
    seconds: float = Field(4.0, ge=1.0, le=12.0)
    nodes: List[CustomNode]
    simulated_listening: bool = True


class RunRequest(BaseModel):
    intent: str = Field(..., description="自然语言设计意图")
    stem: str = Field("full_mix", description="drums / bass / vocal / pad / full_mix")
    seconds: float = Field(4.0, ge=1.0, le=12.0)
    simulated_listening: bool = Field(True, description="true=模拟听评（演示），false=仅客观验证")


@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {"ok": True, "modules": len(registry())}


@app.get("/api/modules")
def modules(axis: Optional[str] = None):
    if axis and axis not in AXES:
        raise HTTPException(400, f"axis must be one of {AXES}")
    items = by_axis(axis) if axis else list(registry().values())
    return {"axes": [{"key": a, "zh": {"timbre": "音色", "dynamics": "动态", "spatial": "空间"}[a],
                      "count": len(by_axis(a))} for a in AXES],
            "modules": [m.to_dict() for m in sorted(items, key=lambda m: (m.axis, m.id))]}


_EXTERNAL_CATALOG: Dict[bool, object] = {}


def _catalog(full: bool = False):
    if full not in _EXTERNAL_CATALOG:
        from .external import CATALOG_PATH
        if full and not CATALOG_PATH.exists():
            raise HTTPException(404, "full catalog not fetched; run scripts/fetch_external_catalog.py")
        try:
            _EXTERNAL_CATALOG[full] = load_pipedal_catalog(CATALOG_PATH if full else None)
        except CatalogError as exc:
            raise HTTPException(500, f"external catalog unavailable: {exc}") from exc
    return _EXTERNAL_CATALOG[full]


@app.get("/api/catalog")
def external_catalog(axis: Optional[str] = None, q: Optional[str] = None, full: bool = False):
    """Real open-source plugin catalog (metadata only, not renderable)."""
    cat = _catalog(full)
    try:
        items = cat.filter(axis=axis, query=q)
    except CatalogError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"source": cat.source, "summary": cat.summary(),
            "filtered": len(items),
            "entries": [e.to_dict() for e in items]}


@app.post("/api/run")
def run(req: RunRequest):
    if req.stem not in ("drums", "bass", "vocal", "pad", "full_mix"):
        raise HTTPException(400, "unknown stem")
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    pipe = Pipeline(config=PipelineConfig(output_dir=str(RUNS_DIR)))
    session = pipe.run(req.intent, req.stem, req.seconds,
                       simulated=req.simulated_listening, output_dir=str(RUNS_DIR))
    paths = write_report(session, registry(), RUNS_DIR)
    _SESSIONS[session.stamp] = {"session": session, "report": str(paths["html"])}
    payload = session.to_dict()
    for c in payload["candidates"]:
        preview = ((c.get("validation") or {}).get("metrics") or {}).get("meta", {}).get("preview_path")
        c["preview_url"] = (f"/api/wav/{session.stamp}/{Path(preview).name}" if preview else None)
    return {"stamp": session.stamp, "report_url": f"/api/report/{session.stamp}",
            "session": payload}


@app.post("/api/evaluate")
def evaluate_custom(req: EvalRequest):
    """Validate a user-built chain (manual module selection + parameters)."""
    if req.stem not in ("drums", "bass", "vocal", "pad", "full_mix"):
        raise HTTPException(400, "unknown stem")
    if not req.nodes:
        raise HTTPException(400, "nodes must not be empty")
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    x = make_stem(req.stem, req.seconds)
    pipe = Pipeline(config=PipelineConfig(output_dir=str(RUNS_DIR)))
    try:
        cand = pipe.evaluate_custom(req.intent, [n.model_dump() for n in req.nodes], x,
                                    listen=req.simulated_listening)
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc))
    from .time_utils import stamp_now
    stamp = stamp_now()
    run_dir = RUNS_DIR / f"custom-{stamp}"
    run_dir.mkdir(parents=True, exist_ok=True)
    wav_name = f"{cand.candidate_id}.wav"
    preview_url = None
    if cand.validation and cand.validation.passed:
        from .validate import quick_render
        y = quick_render(cand.chain, pipe.registry, x, pipe.config.sr, cand.headroom)
        write_wav(run_dir / wav_name, y, pipe.config.sr)
        preview_url = f"/api/wav-custom/{stamp}/{wav_name}"
    payload = cand.to_dict()
    payload["preview_url"] = preview_url
    return {"stamp": stamp, "candidate": payload,
            "session": {"intent": req.intent, "stem": req.stem, "seconds": req.seconds,
                        "candidates": [payload], "recommended": cand.candidate_id if cand.perceptual else None,
                        "simulated": req.simulated_listening}}


@app.get("/api/wav-custom/{stamp}/{name}")
def wav_custom(stamp: str, name: str):
    path = RUNS_DIR / f"custom-{stamp}" / name
    if not path.exists():
        raise HTTPException(404, "audio not found")
    return FileResponse(str(path), media_type="audio/wav", filename=name)


@app.get("/api/wav/{stamp}/{name}")
def wav(stamp: str, name: str):
    path = RUNS_DIR / f"run-{stamp}" / name
    if not path.exists():
        raise HTTPException(404, "audio not found")
    return FileResponse(str(path), media_type="audio/wav", filename=name)


@app.get("/api/report/{stamp}")
def report(stamp: str):
    path = RUNS_DIR / "report.html"
    if not path.exists():
        raise HTTPException(404, "该会话没有生成报告")
    return HTMLResponse(path.read_text(encoding="utf-8"))


@app.get("/api/panel-template")
def panel_template():
    """Template for a real listening panel (import with --real-panel)."""
    return {
        "candidates": {
            "<candidate_id>": {
                "scores": {"L1": {"timbre_naturalness": 4, "dynamic_expressiveness": 4,
                                  "spatial_coherence": 3, "artifact_absence": 4,
                                  "usefulness": 4}},
                "abx_trials": 16, "abx_correct": 10, "notes": ["盲听，耳机 HD600"],
            }
        }
    }
