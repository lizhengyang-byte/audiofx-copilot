"""Candidate design: intent -> several comparable chains.

The generator is deterministic: the same intent and the same module library
always produce the same候选 set, which is what makes A/B comparison honest.
Four archetypes are emitted so the reviewer always sees a 保守/平衡/表现/安全
spectrum rather than a single "AI answer".
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .headroom import plan_headroom
from .models import Chain, Candidate, Node

# keyword -> (axis, tag) hints used to bias module choice and parameters
KEYWORDS = {
    "温暖": {"warmth": 0.7, "brightness": -0.3},
    "warm": {"warmth": 0.7, "brightness": -0.3},
    "明亮": {"brightness": 0.6, "warmth": -0.2},
    "bright": {"brightness": 0.6, "warmth": -0.2},
    "自然": {"naturalness": 0.8, "color": -0.3},
    "natural": {"naturalness": 0.8, "color": -0.3},
    "通透": {"naturalness": 0.6, "brightness": 0.3},
    "干净": {"naturalness": 0.7, "color": -0.2},
    "clean": {"naturalness": 0.7, "color": -0.2},
    "复古": {"warmth": 0.5, "color": 0.4},
    "vintage": {"warmth": 0.5, "color": 0.4},
    "空气感": {"brightness": 0.7, "air": 0.6},
    "air": {"brightness": 0.5, "air": 0.6},
    "紧": {"dynamics": 0.75},
    "punchy": {"dynamics": 0.8, "transient": 0.6},
    "有力": {"dynamics": 0.7, "transient": 0.7},
    "宽松": {"dynamics": 0.2},
    "loud": {"dynamics": 0.9, "loudness": 0.7},
    "播客": {"podcast": 1.0, "mono_safe": 0.8, "dynamics": 0.5},
    "podcast": {"podcast": 1.0, "mono_safe": 0.8, "dynamics": 0.5},
    "人声": {"vocal": 1.0, "naturalness": 0.6},
    "vocal": {"vocal": 1.0, "naturalness": 0.6},
    "流行": {"pop": 1.0, "brightness": 0.3, "dynamics": 0.6},
    "pop": {"pop": 1.0, "brightness": 0.3, "dynamics": 0.6},
    "电影": {"cinematic": 1.0, "space": 0.8, "dynamics": 0.5},
    "cinematic": {"cinematic": 1.0, "space": 0.8},
    "现场": {"live": 1.0, "space": 0.6, "mono_safe": 0.5},
    "live": {"live": 1.0, "space": 0.6},
    "宽": {"width": 0.8, "space": 0.5},
    "wide": {"width": 0.8, "space": 0.5},
    "空间": {"space": 0.7},
    "space": {"space": 0.7},
    "单声道": {"mono_safe": 1.0},
    "mono": {"mono_safe": 1.0},
    "低延迟": {"low_latency": 1.0},
    "low latency": {"low_latency": 1.0},
    "母带": {"mastering": 1.0, "naturalness": 0.5},
}


@dataclass
class IntentProfile:
    text: str
    traits: Dict[str, float] = field(default_factory=dict)
    summary: str = ""

    def get(self, key: str, default: float = 0.0) -> float:
        return float(self.traits.get(key, default))

    def to_dict(self) -> Dict[str, object]:
        return {"text": self.text, "traits": self.traits, "summary": self.summary}


def parse_intent(text: str) -> IntentProfile:
    traits: Dict[str, float] = {}
    low = text.lower()
    for kw, hints in KEYWORDS.items():
        if kw in low:
            for k, v in hints.items():
                traits[k] = max(traits.get(k, -1.0), v)
    defaults = {"warmth": 0.2, "brightness": 0.15, "naturalness": 0.5,
                "color": 0.2, "dynamics": 0.5, "space": 0.4, "width": 0.5,
                "mono_safe": 0.4, "loudness": 0.4, "transient": 0.3,
                "low_latency": 0.0, "podcast": 0.0, "vocal": 0.0}
    for k, v in defaults.items():
        traits.setdefault(k, v)
    readable = ", ".join(f"{k}={v:.2f}" for k, v in sorted(traits.items()))
    return IntentProfile(text=text, traits=traits,
                         summary=f"意图特征：{readable}")


def _uid(prefix: str, idx: int) -> str:
    return f"{prefix}{idx}"


def _n(prefix: str, idx: int, module_id: str, params: Dict[str, float]) -> Node:
    return Node(uid=_uid(prefix, idx), module_id=module_id, params=params)


def _params(module_id: str, registry, **overrides) -> Dict[str, float]:
    base = registry[module_id].defaults()
    for k, v in overrides.items():
        base[k] = v
    return base


def _scale(value: float, minimum: float, maximum: float, t: float) -> float:
    """Map t in [0,1] between bounds."""
    t = max(0.0, min(1.0, t))
    return minimum + (maximum - minimum) * t


def _build_variant(kind: str, profile: IntentProfile, registry, source_peak: float) -> Candidate:
    traits = profile.traits
    brightness = traits["brightness"]
    warmth = traits["warmth"]
    dyn = traits["dynamics"]
    space = traits["space"]
    width = traits["width"]
    natural = traits["naturalness"]
    color = traits["color"]
    low_latency = traits["low_latency"] > 0.5
    mono_safe = traits["mono_safe"] >= 0.8

    nodes: List[Node] = []

    # ---- 音色 -------------------------------------------------------------
    tilt = _scale(brightness, -2.0, 2.5, 0.5 + brightness / 2)
    if kind == "expressive":
        tilt += 1.0
    nodes.append(_n("t", 1, "timbre.tilt", _params("timbre.tilt", registry, tilt_db=round(tilt, 2))))

    nodes.append(_n("t", 2, "timbre.lowcut", _params("timbre.lowcut", registry,
                                                     cutoff_hz=45 if not mono_safe else 60)))

    presence = _scale(brightness + traits["vocal"], 0.5, 4.0, 0.5 + brightness / 2)
    if mono_safe:
        presence -= 0.8
    nodes.append(_n("t", 3, "timbre.presence", _params("timbre.presence", registry,
                                                       gain_db=round(max(0.4, presence), 2))))

    body = _scale(warmth, 0.0, 2.2, warmth)
    nodes.append(_n("t", 4, "timbre.body", _params("timbre.body", registry,
                                                   gain_db=round(body, 2),
                                                   freq_hz=210 if warmth > 0.5 else 240)))

    sat_drive = 0.0
    if color > 0 and natural < 0.8:
        sat_drive = _scale(color, 0.0, 7.0, max(0.0, color))
        if kind == "expressive":
            sat_drive += 2.0
        nodes.append(_n("t", 5, "timbre.saturation", _params(
            "timbre.saturation", registry, drive_db=round(sat_drive, 2),
            mix=round(0.15 + 0.2 * color, 2))))
    elif kind == "expressive":
        nodes.append(_n("t", 5, "timbre.exciter", _params(
            "timbre.exciter", registry, amount=round(_scale(brightness, 10, 55, 0.5 + brightness / 2), 1))))

    if traits["transient"] > 0.5 and not mono_safe:
        nodes.append(_n("t", 6, "timbre.transient", _params(
            "timbre.transient", registry,
            attack_db=round(_scale(traits["transient"], 0.8, 3.0, traits["transient"]), 2),
            sustain_db=-1.0)))
    if traits["vocal"] > 0.5:
        nodes.append(_n("t", 7, "timbre.deesser", _params("timbre.deesser", registry,
                                                          threshold_db=-26.0, ratio=3.0)))

    # ---- 动态 -------------------------------------------------------------
    if mono_safe or traits["podcast"] > 0.5:
        if kind == "safe":
            nodes.append(_n("d", 1, "dynamics.parallel", _params(
                "dynamics.parallel", registry, threshold_db=-28.0, ratio=4.0,
                blend=0.20, makeup_db=5.0)))
        elif kind == "expressive":
            nodes.append(_n("d", 1, "dynamics.multiband", _params(
                "dynamics.multiband", registry, threshold_db=-22.0, low_ratio=3.0,
                mid_ratio=2.2, high_ratio=2.0, makeup_db=2.0)))
        else:
            nodes.append(_n("d", 1, "dynamics.compressor", _params(
                "dynamics.compressor", registry, threshold_db=-20.0, ratio=3.0,
                attack_ms=10.0, release_ms=180.0, makeup_db=2.5, knee_db=8.0)))
    elif kind == "safe":
        nodes.append(_n("d", 1, "dynamics.parallel", _params(
            "dynamics.parallel", registry, threshold_db=-26.0, ratio=5.0,
            blend=0.22, makeup_db=5.0)))
    elif kind == "balanced":
        nodes.append(_n("d", 1, "dynamics.compressor", _params(
            "dynamics.compressor", registry, threshold_db=-16.0, ratio=round(_scale(dyn, 2.0, 3.5, dyn), 2),
            attack_ms=14.0, release_ms=260.0, makeup_db=round(_scale(dyn, 2.0, 4.0, dyn), 2))))
    else:
        nodes.append(_n("d", 1, "dynamics.multiband", _params(
            "dynamics.multiband", registry, threshold_db=-18.0, low_ratio=3.5,
            mid_ratio=2.8, high_ratio=2.2, makeup_db=3.0)))

    if kind == "expressive" and traits["loudness"] > 0.5:
        nodes.append(_n("d", 2, "dynamics.parallel", _params(
            "dynamics.parallel", registry, threshold_db=-28.0, ratio=6.0, blend=0.35, makeup_db=7.0)))

    if kind == "mono":
        nodes.append(_n("d", 2, "dynamics.duck", _params(
            "dynamics.duck", registry, depth_db=-5.0, release_ms=350.0, trigger_hz=220.0)))

    nodes.append(_n("d", 3, "dynamics.limiter", _params(
        "dynamics.limiter", registry,
        ceiling_db=-1.0,
        release_ms=120.0 if low_latency else 180.0,
        lookahead_ms=1.0 if low_latency else 2.0)))

    # ---- 空间 -------------------------------------------------------------
    if mono_safe:
        nodes.append(_n("s", 1, "spatial.monobass", _params("spatial.monobass", registry, freq_hz=140)))
        nodes.append(_n("s", 2, "spatial.width", _params("spatial.width", registry,
                                                         width=1.0, mono_below_hz=140)))
    else:
        w = _scale(max(width, traits["space"]), 1.0, 1.55, 0.35 + width / 2)
        if kind == "safe":
            w = min(w, 1.2)
        nodes.append(_n("s", 1, "spatial.width", _params(
            "spatial.width", registry, width=round(w, 2), mono_below_hz=140)))

    if not low_latency:
        if mono_safe:
            pre, lvl, spr = (26.0, -24.0, 0.30) if kind == "mono" else (16.0, -20.0, 0.35)
            nodes.append(_n("s", 3, "spatial.early", _params(
                "spatial.early", registry, predelay_ms=pre, level_db=lvl, spread=spr)))
        elif kind == "expressive":
            nodes.append(_n("s", 3, "spatial.plate", _params(
                "spatial.plate", registry, decay_s=round(_scale(space, 0.8, 2.0, space), 2),
                brightness=0.6, wet=round(0.10 + 0.16 * space, 2))))
        elif kind == "balanced":
            nodes.append(_n("s", 3, "spatial.room", _params(
                "spatial.room", registry, decay_s=round(_scale(space, 0.5, 1.2, space), 2),
                predelay_ms=14.0, damping=0.5, wet=round(0.10 + 0.10 * space, 2))))
        else:
            nodes.append(_n("s", 3, "spatial.early", _params(
                "spatial.early", registry, predelay_ms=22.0, level_db=-22.0, spread=0.45)))

    if mono_safe:
        nodes.append(_n("s", 4, "spatial.depth", _params(
            "spatial.depth", registry, distance_m=1.0, mix=0.12, lowpass_hz=14000)))
    if traits["mono_safe"] >= 0.4 and not mono_safe:
        nodes.append(_n("s", 5, "spatial.monobass", _params("spatial.monobass", registry, freq_hz=120)))

    label = {
        "safe": "保守保真",
        "balanced": "平衡推荐",
        "expressive": "表现力优先",
        "mono": "单声道安全",
    }[kind]
    intent = profile.text
    chain = Chain(name=f"{label} · {intent[:28]}", nodes=nodes, intent=intent)
    plan = plan_headroom(chain, registry, source_peak)
    signature = "|".join(f"{n.module_id}:{n.params}" for n in nodes)
    cid = hashlib.sha1(f"{kind}:{signature}".encode()).hexdigest()[:8]
    return Candidate(
        candidate_id=f"{kind}-{cid}",
        name=f"{label}｜{' / '.join(chain.axes(registry))}",
        intent=intent,
        chain=chain,
        headroom=plan,
        rationale=_rationale(kind, plan, traits),
        status="designed",
    )


def _rationale(kind: str, plan, traits: Dict[str, float]) -> str:
    base = {
        "safe": "以线性音色修正 + 并行压缩为主，尽量不改变原始动态与相位关系。",
        "balanced": "线性塑形叠加轻度饱和与压缩，兼顾质感与可控性，适合大多数交付场景。",
        "expressive": "加大驱动与空间占比，追求风格化表达；非线性与单声道风险较高，需重点复验。",
        "mono": "面向单声道兼容场景：保留低频锚定、去掉高单声道风险模块，优先兼容性与可懂度。",
    }[kind]
    return (f"{base} 余量规划：总修整 {plan.total_trim_db:+.1f} dB，"
            f"预计峰值 {plan.predicted_peak_dbfs:.1f} dBFS，风险等级 {plan.risk}。")


def generate_candidates(intent: str, registry, source_peak_dbfs: float,
                        count: int = 4) -> List[Candidate]:
    profile = parse_intent(intent)
    variants = ["safe", "balanced", "expressive"]
    if profile.traits.get("mono_safe", 0) >= 0.4 or profile.traits.get("podcast", 0) > 0.5:
        variants.append("mono")
    out = [_build_variant(v, profile, registry, source_peak_dbfs) for v in variants[:count]]
    return out


def score_candidates(candidates: List[Candidate], profile: IntentProfile) -> None:
    """Heuristic pre-validation score; validation can veto it later."""
    for c in candidates:
        axes = set(c.chain.axes(registry_default()))
        fit = len(axes) * 8
        if profile.traits.get("mono_safe", 0) > 0.5:
            mono_risk = max(registry_default()[n.module_id].mono_risk for n in c.chain.nodes)
            fit += 10 if mono_risk < 0.5 else -10
        fit += 12 - max(0, c.headroom.total_trim_db) * 2 if c.headroom else 0
        cpu = sum(registry_default()[n.module_id].cpu_cost for n in c.chain.nodes)
        fit += max(0, 8 - cpu)
        c.score = round(min(100.0, max(0.0, fit)), 1)


_REG = None


def bind_registry(reg):
    global _REG
    _REG = reg


def registry_default():
    if _REG is None:
        from .modules import registry
        return registry()
    return _REG
