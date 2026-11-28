"""Multi-track / bus templates and stem-level parallel chains (roadmap item 2).

A :class:`Project` is the multi-track counterpart of a single :class:`Chain`:

* each **track** owns a source (synthetic stem or WAV path), a main chain, an
  optional constant-power pan and any number of **parallel sends** that process
  the *same* stem through a second chain before being mixed back;
* tracks are summed into named **buses**, each with its own chain;
* buses are summed and optionally passed through a **master chain**;
* every chain gets its own head-room plan, and the master is calibrated to the
  same -3 dBTP target used by single-chain candidates.

The validation gate is the same as the single-chain product: objective checks
(including a project-level bypass comparison against the dry mix) must pass
before any listening claim.  ``audiofx project render`` writes a mix WAV,
``project.json`` and a Markdown report.
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import signal as sp_signal

from .audio_io import read_wav, write_wav
from .dsp import render_chain, to_stereo
from .headroom import apply_trims_to_chain, plan_headroom
from .models import (Chain, HeadroomPlan, MetricSet, Node, ValidationReport,
                     chain_fingerprint)
from .modules import registry as default_registry
from .signals import SR, make_stem, silence_tail
from .validate import (Thresholds, _band_energy_db, _checks, crest_db, lufs,
                       measure_latency_ms, mono_sum_delta_db, quick_render, rms_db,
                       sample_peak_db, stereo_correlation, thd_pct, true_peak_db)

EPS = 1e-12


# --------------------------------------------------------------------------- model
@dataclass
class ParallelSend:
    name: str
    chain: Chain
    gain_db: float = 0.0
    mix: float = 1.0          # 0..1 wet amount of the send's output
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {"name": self.name, "gain_db": self.gain_db, "mix": self.mix,
                "note": self.note, "chain": self.chain.to_dict()}


@dataclass
class Track:
    id: str
    name: str
    chain: Chain
    stem: str = "full_mix"
    audio_path: str = ""
    gain_db: float = 0.0
    pan: float = 0.0          # -1 left, 0 centre, +1 right (constant power)
    bus: str = ""
    sends: List[ParallelSend] = field(default_factory=list)

    def source_kind(self) -> str:
        return f"wav:{self.audio_path}" if self.audio_path else f"stem:{self.stem}"

    def to_dict(self) -> Dict[str, object]:
        return {"id": self.id, "name": self.name, "stem": self.stem,
                "audio_path": self.audio_path, "gain_db": self.gain_db,
                "pan": self.pan, "bus": self.bus, "chain": self.chain.to_dict(),
                "sends": [s.to_dict() for s in self.sends]}


@dataclass
class Bus:
    id: str
    name: str
    chain: Chain
    input_gain_db: float = 0.0

    def to_dict(self) -> Dict[str, object]:
        return {"id": self.id, "name": self.name,
                "input_gain_db": self.input_gain_db, "chain": self.chain.to_dict()}


@dataclass
class Project:
    name: str
    tracks: List[Track]
    buses: List[Bus]
    master_chain: Optional[Chain] = None
    sample_rate: int = SR
    seconds: float = 4.0
    intent: str = ""

    def bus(self, bus_id: str) -> Bus:
        for b in self.buses:
            if b.id == bus_id:
                return b
        raise KeyError(f"unknown bus {bus_id!r}")

    def to_dict(self) -> Dict[str, object]:
        return {"name": self.name, "sample_rate": self.sample_rate,
                "seconds": self.seconds, "intent": self.intent,
                "tracks": [t.to_dict() for t in self.tracks],
                "buses": [b.to_dict() for b in self.buses],
                "master_chain": self.master_chain.to_dict() if self.master_chain else None}


@dataclass
class TrackRender:
    track_id: str
    input_peak_dbfs: float
    output_peak_dbfs: float
    plan: HeadroomPlan
    sends: List[Dict[str, object]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {"track_id": self.track_id, "input_peak_dbfs": self.input_peak_dbfs,
                "output_peak_dbfs": self.output_peak_dbfs, "plan": self.plan.to_dict(),
                "sends": self.sends}


@dataclass
class ProjectResult:
    project: Project
    validation: ValidationReport
    track_renders: List[TrackRender]
    bus_plans: Dict[str, HeadroomPlan]
    master_plan: Optional[HeadroomPlan]
    mix: np.ndarray
    dry_mix: np.ndarray
    sample_rate: int
    stamp: str
    sources: Dict[str, np.ndarray] = field(default_factory=dict)
    stems: Dict[str, np.ndarray] = field(default_factory=dict)
    log: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "project": self.project.to_dict(),
            "validation": self.validation.to_dict(),
            "tracks": [t.to_dict() for t in self.track_renders],
            "bus_plans": {k: v.to_dict() for k, v in self.bus_plans.items()},
            "master_plan": self.master_plan.to_dict() if self.master_plan else None,
            "stamp": self.stamp,
            "source_peak_dbfs": round(sample_peak_db(self.dry_mix), 2),
            "mix_peak_dbtp": round(true_peak_db(self.mix, self.sample_rate), 2),
            "log": self.log,
        }


# ------------------------------------------------------------------- serialisation
def _parse_chain(data: Dict[str, object], reg, label: str) -> Chain:
    nodes: List[Node] = []
    for i, item in enumerate(data.get("nodes") or [], 1):
        item = dict(item)  # type: ignore[arg-type]
        mid = item.get("module_id") or item.get("module")
        if mid not in reg:
            raise KeyError(f"{label}: unknown module {mid!r}")
        spec = reg[mid]
        params = dict(spec.defaults())
        for key, value in (item.get("params") or {}).items():
            if key not in params:
                raise KeyError(f"{label}: module {mid} has no parameter {key!r}")
            params[key] = spec.param(key).clamp(float(value))
        nodes.append(Node(uid=str(item.get("uid") or f"{label}-n{i}"), module_id=mid,
                          params=params, bypass=bool(item.get("bypass", False)),
                          trim_db=float(item.get("trim_db", 0.0)),
                          note=str(item.get("note", ""))))
    if not nodes:
        raise ValueError(f"{label}: empty chain")
    return Chain(name=str(data.get("name", label)), nodes=nodes,
                 intent=str(data.get("intent", "")),
                 post_gain_db=float(data.get("post_gain_db", 0.0)))


def project_from_dict(data: Dict[str, object], reg=None) -> Project:
    reg = reg or default_registry()
    tracks: List[Track] = []
    for i, t in enumerate(data.get("tracks") or [], 1):
        t = dict(t)  # type: ignore[arg-type]
        sends = [ParallelSend(name=str(s.get("name", f"send-{j}")),
                              chain=_parse_chain(s["chain"], reg, f"{t.get('id', i)}/send"),
                              gain_db=float(s.get("gain_db", 0.0)),
                              mix=float(s.get("mix", 1.0)),
                              note=str(s.get("note", "")))
                 for j, s in enumerate(t.get("sends") or [], 1)]
        tracks.append(Track(
            id=str(t.get("id") or f"track-{i}"), name=str(t.get("name") or t.get("id") or f"Track {i}"),
            chain=_parse_chain(t["chain"], reg, f"track {t.get('id', i)}"),
            stem=str(t.get("stem", "full_mix")), audio_path=str(t.get("audio_path", "")),
            gain_db=float(t.get("gain_db", 0.0)), pan=float(t.get("pan", 0.0)),
            bus=str(t.get("bus", "")), sends=sends))
    buses = [Bus(id=str(b.get("id") or f"bus-{i}"), name=str(b.get("name") or b.get("id") or f"Bus {i}"),
                 chain=_parse_chain(b["chain"], reg, f"bus {b.get('id', i)}"),
                 input_gain_db=float(b.get("input_gain_db", 0.0)))
             for i, b in enumerate(data.get("buses") or [], 1)]
    if not tracks:
        raise ValueError("project needs at least one track")
    if not buses:
        buses = [Bus("main", "Main bus", Chain("Main bus", [Node("m1", "dynamics.limiter",
                                                              {"ceiling_db": -1.0, "release_ms": 180.0,
                                                               "lookahead_ms": 2.0})]))]
    master = None
    if data.get("master_chain"):
        master = _parse_chain(data["master_chain"], reg, "master")
    return Project(name=str(data.get("name", "project")), tracks=tracks, buses=buses,
                   master_chain=master, sample_rate=int(data.get("sample_rate", SR)),
                   seconds=float(data.get("seconds", 4.0)), intent=str(data.get("intent", "")))


def load_project(path: str | Path, reg=None) -> Project:
    return project_from_dict(json.loads(Path(path).read_text(encoding="utf-8")), reg)


def save_project(project: Project, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ------------------------------------------------------------------- construction
def chain(name: str, items: List[Tuple[str, Dict[str, float]]], intent: str = "") -> Chain:
    reg = default_registry()
    nodes = []
    for i, (mid, params) in enumerate(items, 1):
        spec = reg[mid]
        defaults = dict(spec.defaults())
        defaults.update({k: spec.param(k).clamp(float(v)) for k, v in params.items()})
        nodes.append(Node(uid=f"{name}-{i}", module_id=mid, params=defaults))
    return Chain(name=name, nodes=nodes, intent=intent)


def _master(intent: str) -> Chain:
    return chain("Master", [("dynamics.limiter", {"ceiling_db": -1.0, "release_ms": 180.0,
                                                   "lookahead_ms": 2.0})], intent)


def template_names() -> List[str]:
    return ["podcast", "music", "parallel-vocal"]


def build_template(name: str, seconds: float = 4.0) -> Project:
    """Three start-from-here templates that exercise the multi-track path."""
    if name == "podcast":
        host = Track("host", "Host", chain("Host", [
            ("timbre.lowcut", {"cutoff_hz": 70.0}),
            ("timbre.presence", {"gain_db": 2.0, "freq_hz": 3500.0}),
            ("timbre.deesser", {"threshold_db": -28.0})]), stem="vocal", bus="voice")
        guest = Track("guest", "Guest", chain("Guest", [
            ("timbre.lowcut", {"cutoff_hz": 75.0}),
            ("timbre.presence", {"gain_db": 1.5, "freq_hz": 3200.0}),
            ("timbre.deesser", {"threshold_db": -30.0})]), stem="vocal", bus="voice",
            pan=0.25, gain_db=-1.0)
        music = Track("music", "Music bed", chain("Music", [
            ("timbre.tilt", {"tilt_db": -1.5}),
            ("spatial.width", {"width": 1.15, "mono_below_hz": 140.0}),
            ("dynamics.duck", {"depth_db": -6.0, "release_ms": 350.0})]),
            stem="pad", bus="music", gain_db=-8.0)
        voice_bus = Bus("voice", "Voice bus", chain("Voice bus", [
            ("dynamics.compressor", {"threshold_db": -20.0, "ratio": 3.0, "makeup_db": 3.0}),
            ("dynamics.limiter", {"ceiling_db": -1.0, "release_ms": 120.0})]))
        music_bus = Bus("music", "Music bus", chain("Music bus", [
            ("dynamics.limiter", {"ceiling_db": -3.0, "release_ms": 200.0})]), input_gain_db=-2.0)
        return Project("Podcast · 双人对话", [host, guest, music], [voice_bus, music_bus],
                       _master("podcast"), seconds=seconds, intent="播客、干净、低延迟、单声道优先")

    if name == "music":
        drums = Track("drums", "Drums", chain("Drums", [
            ("timbre.lowcut", {"cutoff_hz": 40.0}),
            ("timbre.transient", {"attack_db": 1.5, "sustain_db": -0.5}),
            ("timbre.saturation", {"drive_db": 2.0, "mix": 0.2}),
            ("spatial.width", {"width": 1.3, "mono_below_hz": 140.0})]), stem="drums", bus="mix")
        bass = Track("bass", "Bass", chain("Bass", [
            ("timbre.lowcut", {"cutoff_hz": 50.0}),
            ("dynamics.compressor", {"threshold_db": -18.0, "ratio": 4.0, "makeup_db": 3.0}),
            ("spatial.monobass", {"freq_hz": 120.0})]), stem="bass", bus="mix", gain_db=-2.0)
        vocal = Track("vocal", "Vocal", chain("Vocal", [
            ("timbre.lowcut", {"cutoff_hz": 80.0}),
            ("timbre.presence", {"gain_db": 2.0}),
            ("dynamics.compressor", {"threshold_db": -22.0, "ratio": 2.5, "makeup_db": 2.0}),
            ("spatial.plate", {"decay_s": 1.0, "wet": 0.15})]), stem="vocal", bus="mix")
        bus = Bus("mix", "Mix bus", chain("Mix bus", [
            ("dynamics.compressor", {"threshold_db": -16.0, "ratio": 2.5, "makeup_db": 2.0}),
            ("dynamics.limiter", {"ceiling_db": -1.0})]))
        return Project("Music · 鼓/贝斯/人声", [drums, bass, vocal], [bus],
                       _master("music"), seconds=seconds, intent="电影感、宽声场、低频有冲击力")

    if name == "parallel-vocal":
        send = ParallelSend("Parallel saturation", chain("Parallel saturation", [
            ("timbre.saturation", {"drive_db": 8.0, "mix": 0.7})]), gain_db=-8.0, mix=0.6,
            note="重驱动饱和支路，只混入 60%，用于增加密度而不抬高干声峰值")
        vocal = Track("vocal", "Lead vocal", chain("Lead vocal", [
            ("timbre.lowcut", {"cutoff_hz": 85.0}),
            ("timbre.presence", {"gain_db": 2.5}),
            ("timbre.deesser", {"threshold_db": -26.0})]), stem="vocal", bus="voice",
            sends=[send])
        voice_bus = Bus("voice", "Voice bus", chain("Voice bus", [
            ("dynamics.compressor", {"threshold_db": -20.0, "ratio": 3.0, "makeup_db": 2.0}),
            ("spatial.monobass", {"freq_hz": 130.0}),
            ("dynamics.limiter", {"ceiling_db": -1.0})]))
        return Project("Vocal · 并行饱和", [vocal], [voice_bus], _master("parallel"),
                       seconds=seconds, intent="温暖、人声自然、动态克制、并行饱和")

    raise KeyError(f"unknown template {name!r}; choose from {template_names()}")


# ---------------------------------------------------------------------- rendering
def _load_source(track: Track, seconds: float, sr: int) -> np.ndarray:
    if track.audio_path:
        y, file_sr = read_wav(track.audio_path)
        if file_sr != sr:
            y = sp_signal.resample_poly(y, sr, file_sr, axis=0)
        target = int(seconds * sr)
        if len(y) < target:
            y = np.pad(y, ((0, target - len(y)), (0, 0)))
        return y[:target]
    return to_stereo(make_stem(track.stem, seconds, sr))


def _pan_gains(pan: float) -> Tuple[float, float]:
    pan = float(np.clip(pan, -1.0, 1.0))
    theta = (pan + 1.0) * np.pi / 4.0
    return float(np.cos(theta) * np.sqrt(2)), float(np.sin(theta) * np.sqrt(2))


def _render_track(source: np.ndarray, track: Track, reg, sr: int) -> Tuple[np.ndarray, TrackRender]:
    plan = plan_headroom(track.chain, reg, sample_peak_db(source))
    apply_trims_to_chain(track.chain, plan)
    main = quick_render(track.chain, reg, source, sr, plan)
    sends_out = np.zeros_like(main)
    send_info = []
    for send in track.sends:
        send_plan = plan_headroom(send.chain, reg, sample_peak_db(source))
        apply_trims_to_chain(send.chain, send_plan)
        wet = quick_render(send.chain, reg, source, sr, send_plan)
        wet *= (send.mix * 10 ** (send.gain_db / 20.0))
        sends_out += wet
        send_info.append({"name": send.name, "gain_db": send.gain_db, "mix": send.mix,
                          "plan": send_plan.to_dict()})
    out = main + sends_out
    gl, gr = _pan_gains(track.pan)
    out = out * np.array([gl, gr])[None, :]
    out *= 10 ** (track.gain_db / 20.0)
    return out, TrackRender(track.id, round(sample_peak_db(source), 2),
                            round(sample_peak_db(out), 2), plan, send_info)


def _mix_buses(track_outputs: Dict[str, np.ndarray], project: Project) -> Dict[str, np.ndarray]:
    sums = {b.id: np.zeros((len(next(iter(track_outputs.values()))), 2)) for b in project.buses}
    for track in project.tracks:
        bus_id = track.bus or project.buses[0].id
        if bus_id not in sums:
            raise KeyError(f"track {track.id} routes to unknown bus {bus_id!r}")
        sums[bus_id] += track_outputs[track.id]
    return sums


def render_project(project: Project, reg=None, thresholds: Optional[Thresholds] = None,
                  ceiling_db: float = -1.0, margin_db: float = 2.0,
                  max_calibrate: int = 4) -> ProjectResult:
    reg = reg or default_registry()
    th = thresholds or Thresholds()
    sr = project.sample_rate
    tail = silence_tail(np.zeros((int(project.seconds * sr), 2)), 0.6, sr)
    sources: Dict[str, np.ndarray] = {}
    track_out: Dict[str, np.ndarray] = {}
    track_renders: List[TrackRender] = []
    log: List[str] = []

    # Source tails make the noise-floor probe meaningful for the whole mix.
    for track in project.tracks:
        sources[track.id] = np.concatenate([_load_source(track, project.seconds, sr), tail], axis=0)

    for track in project.tracks:
        out, tr = _render_track(sources[track.id], track, reg, sr)
        track_out[track.id] = out
        track_renders.append(tr)
        log.append(f"[{track.id}] 源峰值 {tr.input_peak_dbfs:.2f} dBFS → "
                   f"轨后 {tr.output_peak_dbfs:.2f} dBFS，并联发送 {len(track.sends)} 条")

    bus_inputs = _mix_buses(track_out, project)
    bus_outputs: Dict[str, np.ndarray] = {}
    bus_plans: Dict[str, HeadroomPlan] = {}
    for bus in project.buses:
        inp = bus_inputs[bus.id] * 10 ** (bus.input_gain_db / 20.0)
        plan = plan_headroom(bus.chain, reg, sample_peak_db(inp))
        apply_trims_to_chain(bus.chain, plan)
        bus_outputs[bus.id] = quick_render(bus.chain, reg, inp, sr, plan)
        bus_plans[bus.id] = plan
        log.append(f"[bus {bus.id}] 输入峰值 {sample_peak_db(inp):.2f} dBFS，"
                   f"余量 {plan.reserved_db:.1f} dB，风险 {plan.risk}")

    mix = sum(bus_outputs.values())
    master_plan = None
    if project.master_chain:
        master_plan = plan_headroom(project.master_chain, reg, sample_peak_db(mix))
        apply_trims_to_chain(project.master_chain, master_plan)
        mix = quick_render(project.master_chain, reg, mix, sr, master_plan)

        target = ceiling_db - margin_db
        for _ in range(max_calibrate):
            measured = true_peak_db(mix, sr)
            delta = round(target - measured, 2)
            if abs(delta) <= 0.15:
                break
            project.master_chain.post_gain_db = round(project.master_chain.post_gain_db + delta, 2)
            mix = quick_render(project.master_chain, reg, mix, sr, master_plan)
            log.append(f"主总线校准：{measured:.2f} → {true_peak_db(mix, sr):.2f} dBTP "
                       f"(post_gain {project.master_chain.post_gain_db:+.2f} dB)")

    # Dry reference: same sources/gain/pan, all chains bypassed, no sends.
    dry_tracks: Dict[str, np.ndarray] = {}
    for track in project.tracks:
        src = sources[track.id] * 10 ** (track.gain_db / 20.0)
        gl, gr = _pan_gains(track.pan)
        dry_tracks[track.id] = src * np.array([gl, gr])[None, :]
    dry_mix = sum(_mix_buses(dry_tracks, project).values())

    # Project-level bypass null: bypass every chain and skip parallel sends.
    bypass_tracks: Dict[str, np.ndarray] = {}
    for track in project.tracks:
        bypass_chain = Chain(track.chain.name, [
            Node(n.uid, n.module_id, dict(n.params), bypass=True) for n in track.chain.nodes])
        y = quick_render(bypass_chain, reg, sources[track.id], sr, None)
        y *= 10 ** (track.gain_db / 20.0)
        gl, gr = _pan_gains(track.pan)
        bypass_tracks[track.id] = y * np.array([gl, gr])[None, :]
    bypass_buses = _mix_buses(bypass_tracks, project)
    bypass_out = []
    for bus in project.buses:
        bchain = Chain(bus.chain.name, [Node(n.uid, n.module_id, dict(n.params), bypass=True)
                                       for n in bus.chain.nodes])
        bypass_out.append(quick_render(bchain, reg, bypass_buses[bus.id], sr, None))
    y = sum(bypass_out)
    if project.master_chain:
        mchain = Chain(project.master_chain.name, [
            Node(n.uid, n.module_id, dict(n.params), bypass=True) for n in project.master_chain.nodes])
        mchain.post_gain_db = 0.0
        y = quick_render(mchain, reg, y, sr, None)
    residual = 20 * np.log10(float(np.max(np.abs(y - dry_mix))) + EPS)

    report = _validate_mix(project, dry_mix, mix, residual, bus_plans, reg, sr, th)
    log.append(f"项目验证：{'通过' if report.passed else '未通过'}，"
               f"真峰值 {report.metrics.values['true_peak_db']:.2f} dBTP，"
               f"余量 {report.metrics.values['headroom_db']:.1f} dB")
    return ProjectResult(project=project, validation=report, track_renders=track_renders,
                         bus_plans=bus_plans, master_plan=master_plan, mix=mix,
                         dry_mix=dry_mix, sample_rate=sr,
                         stamp=_dt.datetime.now().strftime("%Y%m%d-%H%M%S"),
                         sources=sources, stems=track_out, log=log)


def _validate_mix(project: Project, dry: np.ndarray, mix: np.ndarray,
                  residual_db: float, bus_plans: Dict[str, HeadroomPlan], reg,
                  sr: int, th: Thresholds) -> ValidationReport:
    axes = set()
    for track in project.tracks:
        axes.update(n for n in track.chain.axes(reg))
        for send in track.sends:
            axes.update(send.chain.axes(reg))
    for bus in project.buses:
        axes.update(bus.chain.axes(reg))
    if project.master_chain:
        axes.update(project.master_chain.axes(reg))
    covered = len(axes & {"timbre", "dynamics", "spatial"}) == 3

    n = min(len(dry), len(mix))
    tail_n = max(1, int(0.2 * sr))
    out_metrics = {
        "true_peak_db": round(true_peak_db(mix[:n], sr), 2),
        "sample_peak_db": round(sample_peak_db(mix[:n]), 2),
        "clipping_samples": int(np.sum(np.abs(mix[:n]) >= 1.0)),
        "headroom_db": round(0.0 - true_peak_db(mix[:n], sr), 2),
        "noise_floor_out_db": round(rms_db(mix[n - tail_n:n]), 2),
        "noise_floor_in_db": round(rms_db(dry[n - tail_n:n]), 2),
        "noise_floor_increase_db": round(rms_db(mix[n - tail_n:n]) - rms_db(dry[n - tail_n:n]), 2),
        "latency_ms": round(measure_latency_ms(dry[:n], mix[:n], sr), 2),
        "thd_pct": 0.0,
        "stereo_correlation": round(stereo_correlation(mix[:n]), 3),
        "mono_sum_delta_db": round(mono_sum_delta_db(mix[:n]), 2),
        "crest_in_db": round(crest_db(dry[:n]), 2),
        "crest_out_db": round(crest_db(mix[:n]), 2),
        "lufs_in": round(lufs(dry[:n], sr), 2),
        "lufs_out": round(lufs(mix[:n], sr), 2),
        "max_band_gain_db": round(_max_band_gain(mix[:n], dry[:n], sr), 2),
        "rms_out_db": round(rms_db(mix[:n]), 2),
    }
    # THD is measured on the master chain with a sine probe: the only place
    # where a single, well-defined fundamental exists in a multi-track mix.
    if project.master_chain:
        probe = silence_tail(np.zeros((int(1.5 * sr), 2)), 0.0, sr)
        probe = np.stack([np.sin(2 * np.pi * 1000 * np.arange(len(probe)) / sr)] * 2, axis=1)
        probe *= 10 ** (-18 / 20)
        out = quick_render(project.master_chain, reg, probe, sr, None)
        out_metrics["thd_pct"] = round(thd_pct(probe, out, sr), 3)
    metrics = MetricSet(values=out_metrics, meta={
        "sample_rate": sr, "source_duration_s": round(n / sr, 2),
        "preview_path": "", "axes": sorted(axes), "thd_scope": "master",
        "headroom_plan_risk": max([p.risk for p in bus_plans.values()] or ["low"]),
    })
    checks = _checks(out_metrics, th, covered, residual_db)
    passed = not any(c.status == "fail" for c in checks)
    report = ValidationReport(candidate_id=f"project-{_hash_project(project)}", passed=passed,
                              checks=checks, metrics=metrics,
                              chain_fingerprint=_hash_project(project))
    return report


def _max_band_gain(y: np.ndarray, x: np.ndarray, sr: int) -> float:
    bands = [(20, 120), (120, 500), (500, 2000), (2000, 6000), (6000, 20000)]
    return max(_band_energy_db(y, sr, lo, hi) - _band_energy_db(x, sr, lo, hi)
               for lo, hi in bands)


def _hash_project(project: Project) -> str:
    import hashlib
    raw = json.dumps(project.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def write_project_outputs(result: ProjectResult, out: str | Path,
                          project_path: Optional[str | Path] = None) -> Dict[str, str]:
    out = Path(out)
    run_dir = out / f"project-{result.stamp}"
    run_dir.mkdir(parents=True, exist_ok=True)
    write_wav(run_dir / "mix.wav", result.mix, result.sample_rate)
    write_wav(run_dir / "dry_mix.wav", result.dry_mix, result.sample_rate)
    stems_dir = run_dir / "stems"
    for track in result.project.tracks:
        audio = result.stems.get(track.id, result.sources.get(track.id))
        if audio is not None:
            write_wav(stems_dir / f"{track.id}.wav", audio, result.sample_rate)
    (run_dir / "project.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if project_path:
        save_project(result.project, run_dir / "project-source.json")
    md = project_report(result)
    (run_dir / "report.md").write_text(md, encoding="utf-8")
    return {"run_dir": str(run_dir), "mix": str(run_dir / "mix.wav"),
            "dry_mix": str(run_dir / "dry_mix.wav"),
            "json": str(run_dir / "project.json"), "markdown": str(run_dir / "report.md")}


def project_report(result: ProjectResult) -> str:
    v = result.validation
    m = v.metrics.values
    lines = [
        f"# 多轨项目报告 · {result.project.name}",
        "",
        f"> 会话 {result.stamp} · {result.sample_rate} Hz · "
        f"源尾静音 0.6 s · 主总线目标 -3 dBTP",
        "",
        "## 结论",
        "",
        f"- 项目验证：**{'通过' if v.passed else '未通过'}**（{sum(1 for c in v.checks if c.status == 'pass')}/{len(v.checks)} 项 pass）",
        f"- 真峰值 **{m['true_peak_db']:.2f} dBTP**，有效余量 **{m['headroom_db']:.1f} dB**，"
        f"THD+N **{m['thd_pct']:.2f}%**（主总线探针），延迟 **{m['latency_ms']:.1f} ms**",
        f"- 轨道 {len(result.project.tracks)} 条，总线 {len(result.project.buses)} 条，"
        f"并行发送 {sum(len(t.sends) for t in result.project.tracks)} 条",
        "",
        "## 轨道与总线",
        "",
        "| 对象 | 链路 | 源/输入峰值 | 输出峰值 | 余量 | 风险 |",
        "|-|-|-|-|-|-|",
    ]
    for tr in result.track_renders:
        track = next(t for t in result.project.tracks if t.id == tr.track_id)
        lines.append(f"| {track.name} | {' → '.join(n.module_id for n in track.chain.nodes)} | "
                     f"{tr.input_peak_dbfs:.2f} dBFS | {tr.output_peak_dbfs:.2f} dBFS | "
                     f"{tr.plan.reserved_db:.1f} dB | {tr.plan.risk} |")
    for bus in result.project.buses:
        plan = result.bus_plans[bus.id]
        lines.append(f"| {bus.name} (bus) | {' → '.join(n.module_id for n in bus.chain.nodes)} | "
                     f"— | — | {plan.reserved_db:.1f} dB | {plan.risk} |")
    if result.project.master_chain:
        lines.append(f"| Master | {' → '.join(n.module_id for n in result.project.master_chain.nodes)} | "
                     f"— | {m['true_peak_db']:.2f} dBTP | {m['headroom_db']:.1f} dB | "
                     f"{result.master_plan.risk if result.master_plan else '—'} |")
    lines += ["", "## 并联发送", "",
              "| 轨道 | 发送 | 混入 | 增益 | 链路 |", "|-|-|-|-|-|"]
    for track in result.project.tracks:
        for send in track.sends:
            lines.append(f"| {track.name} | {send.name} | {send.mix:.0%} | {send.gain_db:+.1f} dB | "
                         f"{' → '.join(n.module_id for n in send.chain.nodes)} |")
    if not any(t.sends for t in result.project.tracks):
        lines.append("| — | 无 | — | — | — |")
    lines += ["", "## 客观验证", "",
              "| 检查 | 结果 | 实测 | 阈值 | 说明 |", "|-|-|-|-|-|"]
    for c in v.checks:
        mark = {"pass": "✅ pass", "warn": "⚠️ warn", "fail": "❌ fail"}[c.status]
        lines.append(f"| {c.label} (`{c.key}`) | {mark} | {c.value} {c.unit} | {c.limit} {c.unit} | {c.detail} |")
    lines += ["", "## 日志", ""] + [f"- {line}" for line in result.log]
    lines += ["", "## 边界", "",
              "- 参考 DSP 为教学级实现；接入真实插件须走 `audiofx plugin measure`，用实测元数据替换本报告的参考值。",
              "- 多轨混音只验证总线输出；单轨内部的相位/单声道问题仍由单链验证与听评负责。",
              "- 本报告不含听感结论；多轨听评需另建面板数据。"]
    return "\n".join(lines)
