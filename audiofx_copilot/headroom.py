"""Gain staging / head-room planner.

This is the "根据算法特性预留信号余量" rule of the product.  The planner does
not use a single global make-up gain: it walks the chain stage by stage and
budgets head-room using each algorithm's declared behaviour:

* static gain the module adds at the current parameter values
* crest-factor growth (positive) or reduction (negative)
* extra margin for every nonlinear stage (saturation, clipper, exciter)
* credits from peak-reducing modules (HPF, limiter, de-esser)
* true-peak ceiling plus a planning margin

Trims are placed *before* the stage that needs them, which is exactly where an
engineer would put them, and the resulting per-stage budget is exposed so a
reviewer can argue with the numbers.
"""

from __future__ import annotations

from typing import Dict, List

from .models import Chain, HeadroomPlan, HeadroomStage, ModuleSpec

CEILING_DBTP = -1.0        # delivery ceiling for the reference chain
PLANNING_MARGIN_DB = 2.0   # extra safety under the ceiling
NONLINEAR_MARGIN_DB = 1.5  # per nonlinear stage, because drive is program dependent
MAX_TRIM_DB = 18.0


def stage_gain_db(spec: ModuleSpec, params: Dict[str, float]) -> float:
    """Static gain the module adds at *these* parameters, in dB.

    This is a gain model, not the rendered result: it exists so the planner can
    budget before a single sample is processed.
    """
    p = params
    dsp = spec.dsp
    if dsp == "tilt":
        return max(0.0, p.get("tilt_db", 0.0)) * 0.5
    if dsp == "bell":
        return max(0.0, p.get("gain_db", 0.0))
    if dsp == "saturation":
        return 0.0
    if dsp == "exciter":
        return 2.0 * p.get("amount", 0.0) / 100.0
    if dsp == "transient":
        return max(0.0, p.get("attack_db", 0.0)) + max(0.0, p.get("sustain_db", 0.0))
    if dsp == "compressor":
        # worst case: full make-up with no gain reduction
        return max(0.0, p.get("makeup_db", 0.0))
    if dsp == "parallel_comp":
        return p.get("blend", 0.0) * max(0.0, p.get("makeup_db", 0.0))
    if dsp == "multiband":
        return max(0.0, p.get("makeup_db", 0.0))
    if dsp == "upward":
        return 0.6 * max(0.0, p.get("max_gain_db", 0.0))
    if dsp == "width":
        return max(0.0, (p.get("width", 1.0) - 1.0) * 3.0)
    if dsp == "duck":
        return 0.0
    return 0.0


def crest_delta(spec: ModuleSpec, params: Dict[str, float]) -> float:
    """Parameter-sensitive crest change.

    ``ModuleSpec.crest_delta_db`` is the value at default settings; a few
    modules scale with drive/attack and are adjusted here.
    """
    base = spec.crest_delta_db
    if spec.dsp == "saturation":
        base = 1.2 * min(1.0, params.get("drive_db", 4.0) / 8.0 + 0.2)
    elif spec.dsp == "exciter":
        base = 0.9 * params.get("amount", 35.0) / 60.0
    elif spec.dsp == "transient":
        base = max(0.0, params.get("attack_db", 0.0)) * 0.6
    elif spec.dsp == "compressor":
        base = -2.0 * min(1.5, params.get("ratio", 3.0) / 3.0)
    elif spec.dsp == "clipper":
        base = -2.5 * min(1.0, 0.4 + params.get("drive_db", 3.0) / 8.0)
    elif spec.dsp == "limiter":
        base = -1.5
    return base


def plan_headroom(chain: Chain, registry, source_peak_dbfs: float,
                  ceiling_db: float = CEILING_DBTP,
                  margin_db: float = PLANNING_MARGIN_DB,
                  post_gain_db: float | None = None) -> HeadroomPlan:
    allowed_peak = min(ceiling_db - margin_db, ceiling_db)
    post_gain = chain.post_gain_db if post_gain_db is None else post_gain_db

    stages: List[HeadroomStage] = []
    notes: List[str] = []
    # post_gain is a delivery trim applied *after* the chain; budgeting it here
    # would make the planner compensate against its own calibration.  It is
    # added back only for the reported final peak.
    running = source_peak_dbfs               # conservative peak after each stage
    static_gain_total = 0.0
    crest_total = 0.0
    nl_total = 0.0
    credit_total = 0.0
    trim_total = 0.0

    for node in chain.nodes:
        spec = registry[node.module_id]
        if node.bypass:
            stages.append(HeadroomStage(
                node_uid=node.uid, module_id=node.module_id, stage_gain_db=0.0,
                trim_db=0.0, cumulative_gain_db=round(static_gain_total, 2),
                conservative_peak_db=round(running, 2), reserved_db=round(-running, 2),
                rationale=f"{spec.name}：旁通，不参与余量预算"))
            continue

        gain = stage_gain_db(spec, node.params)
        crest = crest_delta(spec, node.params)
        nl_margin = NONLINEAR_MARGIN_DB if spec.nonlinear else 0.0
        credit = spec.headroom_credit_db

        running += gain + max(0.0, crest) + nl_margin
        static_gain_total += gain
        crest_total += max(0.0, crest)
        nl_total += nl_margin

        # Peak-reduction credit only exists when the stage has a peak to cut.
        credit_effective = 0.0 if spec.dsp in ("limiter", "clipper") and running < allowed_peak else credit
        running -= credit_effective
        credit_total += credit_effective

        trim = 0.0
        if running > allowed_peak:
            trim = allowed_peak - running
        trim = max(-MAX_TRIM_DB, trim)

        # Nonlinear stages need a further 3 dB of pre-stage head-room: the
        # tanh/tanh transfer curve is program dependent, so the static model
        # is deliberately not trusted here.
        if spec.nonlinear and running + trim > -6.0:
            extra = -6.0 - (running + trim)
            if extra < 0:
                trim += extra
                notes.append(f"{node.uid}: 非线性级前额外下压 {-extra:.1f} dB，使输入峰值 ≤ -6 dBFS")
        trim = max(-MAX_TRIM_DB, trim)
        running += trim
        trim_total += trim

        stages.append(HeadroomStage(
            node_uid=node.uid, module_id=node.module_id,
            stage_gain_db=round(gain, 2), trim_db=round(trim, 2),
            cumulative_gain_db=round(static_gain_total + trim_total, 2),
            conservative_peak_db=round(running, 2), reserved_db=round(-running, 2),
            rationale=_rationale(spec, gain, crest, nl_margin, credit_effective, trim),
        ))

    running += post_gain
    if running > ceiling_db:
        shortfall = running - ceiling_db
        running -= shortfall
        trim_total -= shortfall
        stages.insert(0, HeadroomStage(
            node_uid="__global__", module_id="master.trim", stage_gain_db=0.0,
            trim_db=round(-shortfall, 2), cumulative_gain_db=round(-shortfall, 2),
            conservative_peak_db=round(ceiling_db, 2), reserved_db=round(-ceiling_db, 2),
            rationale=f"整链仍超天花板 {shortfall:.1f} dB，在链路入口追加总修整",
        ))
        notes.append("全局入口追加修整，保证真峰值不超过天花板")

    mono_risk = max([_effective_mono_risk(registry[n.module_id], n.params)
                     for n in chain.nodes if not n.bypass] or [0.0])
    reserved = -running
    risk = "low"
    if reserved < 3.0 or mono_risk >= 0.8:
        risk = "medium"
    if running > ceiling_db or reserved < 1.0:
        risk = "high"

    if mono_risk >= 0.8:
        notes.append("含高单声道风险模块；听评前必须通过单声道兼容性检查")

    return HeadroomPlan(
        target_headroom_db=round(-allowed_peak, 2),
        reserved_db=round(reserved, 2),
        source_peak_dbfs=round(source_peak_dbfs, 2),
        predicted_peak_dbfs=round(running, 2),
        total_trim_db=round(trim_total, 2),
        stages=stages,
        risk=risk,
        notes=notes,
    )


def _effective_mono_risk(spec: ModuleSpec, params: Dict[str, float]) -> float:
    """Mono compatibility risk at the *current* settings, not the worst case."""
    if spec.dsp == "width":
        width = params.get("width", 1.0)
        mono_hz = params.get("mono_below_hz", 120)
        if width <= 1.05:
            return 0.0
        return min(0.9, (width - 1.0) * 1.2) * (1.0 if mono_hz <= 0 else 0.6)
    if spec.dsp == "haas":
        return 0.9 if params.get("gain_db", -4) > -12 else 0.6
    return spec.mono_risk


def _rationale(spec: ModuleSpec, gain: float, crest: float, nl: float,
               credit: float, trim: float) -> str:
    parts = []
    if abs(gain) > 1e-6:
        parts.append(f"静态增益 {gain:+.1f} dB")
    if abs(crest) > 1e-6:
        parts.append(f"峰均比 {'+' if crest > 0 else ''}{crest:.1f} dB")
    if nl > 0:
        parts.append(f"非线性额外 {nl:.1f} dB")
    if credit > 0:
        parts.append(f"峰值回收 {credit:.1f} dB")
    if trim < -1e-6:
        parts.append(f"前置修整 {trim:.1f} dB")
    if not parts:
        parts.append("不改变电平结构，仅需常规余量")
    return f"{spec.name}：" + "，".join(parts)


def apply_trims_to_chain(chain: Chain, plan: HeadroomPlan) -> Chain:
    """Return a copy of the chain with the planner's trims written into nodes."""
    trims = {s.node_uid: s.trim_db for s in plan.stages}
    for node in chain.nodes:
        node.trim_db = trims.get(node.uid, node.trim_db)
    return chain
