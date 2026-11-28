"""Core data models for AudioFX Copilot.

Everything here is serialisable to plain dicts so that CLI output, the web API
and the markdown report all speak the same language.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

AXES = ("timbre", "dynamics", "spatial")
AXIS_ZH = {"timbre": "音色", "dynamics": "动态", "spatial": "空间"}


@dataclass(frozen=True)
class ParamSpec:
    """A single controllable parameter of a module."""

    key: str
    label: str
    minimum: float
    maximum: float
    default: float
    unit: str = ""
    curve: str = "linear"  # linear | log
    hint: str = ""

    def clamp(self, value: float) -> float:
        return float(max(self.minimum, min(self.maximum, value)))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModuleSpec:
    """Static description of an effect module.

    The numeric fields describe *algorithm behaviour*, not taste:
    how much peak gain the module can add, how it moves the crest factor,
    how much noise it injects, what latency it costs.  The head-room planner
    and the validator consume exactly these numbers.
    """

    id: str
    name: str
    name_en: str
    axis: str
    family: str
    summary: str
    params: List[ParamSpec]
    peak_gain_db: float = 0.0          # worst-case static gain at defaults
    crest_delta_db: float = 0.0        # >0 raises crest factor (needs margin)
    noise_floor_db: float = 0.0        # added noise floor, dB
    latency_ms: float = 0.0
    nonlinear: bool = False
    oversample_required: bool = False
    headroom_credit_db: float = 0.0    # >0 lowers peak (HPF, de-esser, limiter)
    mono_risk: float = 0.0             # 0..1, how much it can break mono
    cpu_cost: float = 1.0              # relative realtime cost
    dsp: str = ""                      # processor key used by dsp.render_node
    tags: List[str] = field(default_factory=list)
    # Optional external host binding (VST3/AU).  Native reference modules leave
    # these empty; a bound plugin module carries the host path and parameter
    # mapping so the renderer and the fingerprint can see exactly what ran.
    backend: str = "native"            # native | plugin
    binding: Dict[str, Any] = field(default_factory=dict)

    def param(self, key: str) -> ParamSpec:
        for p in self.params:
            if p.key == key:
                return p
        raise KeyError(f"module {self.id} has no parameter {key}")

    def defaults(self) -> Dict[str, float]:
        return {p.key: p.default for p in self.params}

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["name_zh"] = self.name
        return d


@dataclass
class Node:
    """One instantiation of a module inside a chain."""

    uid: str
    module_id: str
    params: Dict[str, float]
    bypass: bool = False
    trim_db: float = 0.0     # manual trim the planner may override
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Chain:
    name: str
    nodes: List[Node]
    intent: str = ""
    post_gain_db: float = 0.0   # measured-true-peak calibration trim, applied last

    def modules(self, registry) -> List[ModuleSpec]:
        return [registry[n.module_id] for n in self.nodes]

    def axes(self, registry) -> List[str]:
        return sorted({registry[n.module_id].axis for n in self.nodes})

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "intent": self.intent,
                "post_gain_db": self.post_gain_db,
                "nodes": [n.to_dict() for n in self.nodes]}


@dataclass
class HeadroomStage:
    node_uid: str
    module_id: str
    stage_gain_db: float
    trim_db: float
    cumulative_gain_db: float
    conservative_peak_db: float
    reserved_db: float
    rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HeadroomPlan:
    target_headroom_db: float
    reserved_db: float
    source_peak_dbfs: float
    predicted_peak_dbfs: float
    total_trim_db: float
    stages: List[HeadroomStage]
    risk: str
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class ValidationCheck:
    key: str
    label: str
    status: str            # pass | warn | fail
    value: float
    limit: float
    unit: str
    detail: str = ""
    critical: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MetricSet:
    values: Dict[str, float] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"values": self.values, "meta": self.meta}


@dataclass
class ValidationReport:
    candidate_id: str
    passed: bool
    checks: List[ValidationCheck]
    metrics: MetricSet
    render_seconds: float = 0.0
    iteration: int = 0
    chain_fingerprint: str = ""

    def failures(self) -> List[ValidationCheck]:
        return [c for c in self.checks if c.status == "fail"]

    def to_dict(self) -> Dict[str, Any]:
        return {"candidate_id": self.candidate_id, "passed": self.passed,
                "checks": [c.to_dict() for c in self.checks],
                "metrics": self.metrics.to_dict(),
                "render_seconds": self.render_seconds,
                "iteration": self.iteration,
                "chain_fingerprint": self.chain_fingerprint}


@dataclass
class DimensionScore:
    key: str
    label: str
    mean: float
    ci95: float
    comments: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PerceptualReport:
    candidate_id: str
    dimensions: List[DimensionScore]
    overall: float
    preference_rank: int
    abx_accuracy: float
    abx_pvalue: float
    flagged: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"candidate_id": self.candidate_id,
                "dimensions": [d.to_dict() for d in self.dimensions],
                "overall": self.overall,
                "preference_rank": self.preference_rank,
                "abx_accuracy": self.abx_accuracy,
                "abx_pvalue": self.abx_pvalue,
                "flagged": self.flagged,
                "notes": self.notes}


@dataclass
class Adjustment:
    iteration: int
    trigger: List[str]
    actions: List[Dict[str, Any]]
    before: Dict[str, float]
    after: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Candidate:
    candidate_id: str
    name: str
    intent: str
    chain: Chain
    headroom: Optional[HeadroomPlan] = None
    validation: Optional[ValidationReport] = None
    perceptual: Optional[PerceptualReport] = None
    score: float = 0.0
    status: str = "designed"   # designed | validated | rejected | listening | recommended
    adjustments: List[Adjustment] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "name": self.name,
            "intent": self.intent,
            "chain": self.chain.to_dict(),
            "headroom": self.headroom.to_dict() if self.headroom else None,
            "validation": self.validation.to_dict() if self.validation else None,
            "perceptual": self.perceptual.to_dict() if self.perceptual else None,
            "score": self.score,
            "status": self.status,
            "adjustments": [a.to_dict() for a in self.adjustments],
            "rationale": self.rationale,
        }


class GateViolation(RuntimeError):
    """Raised when a candidate is asked for listening scores before passing
    objective validation.  Product rule: 先验证，再听评."""


def chain_fingerprint(chain: Chain) -> str:
    """Stable digest of the exact chain state that was measured.

    A validation report only describes the signal it actually rendered.  If a
    node parameter, bypass flag or trim changes afterwards, the report must be
    treated as stale; otherwise a user could validate one chain and listen to
    another.
    """
    payload = {
        "post_gain_db": round(float(chain.post_gain_db), 4),
        "nodes": [
            {
                "module_id": n.module_id,
                "params": {k: round(float(v), 4) for k, v in sorted(n.params.items())},
                "bypass": bool(n.bypass),
                "trim_db": round(float(n.trim_db), 4),
            }
            for n in chain.nodes
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
