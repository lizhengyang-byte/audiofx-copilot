"""Rule-based remedial actions for failed validation checks.

Each rule turns a *failed check* into a concrete parameter edit, so the
"调整后重新验证" loop is auditable: the report shows trigger -> action ->
before/after metrics.  Rules never silently bypass a module that carries the
intent (e.g. the limiter stays, only its ceiling moves).
"""

from __future__ import annotations

from typing import Any, Dict, List

from .models import Adjustment, Candidate, ValidationReport

LIMITS = {
    "true_peak": 2.0,      # dB to pull back when over the ceiling
    "headroom": 1.5,
    "noise": 4.0,
    "distortion": 3.0,
}


def _find(chain, module_id):
    return next((n for n in chain.nodes if n.module_id == module_id and not n.bypass), None)


def _clip_param(node, registry, key, factor=None, delta=None):
    spec = registry[node.module_id]
    param = spec.param(key)
    before = node.params.get(key, param.default)
    value = before
    if factor is not None:
        value = before * factor
    if delta is not None:
        value = before + delta
    after = round(param.clamp(value), 3)
    if abs(after - before) < 1e-6:
        return None
    node.params[key] = after
    return {"node": node.uid, "module": node.module_id, "param": key,
            "before": before, "after": after}


def _add_node(chain, module_id, params, registry, prefix="fx"):
    idx = len(chain.nodes) + 1
    from .models import Node
    node = Node(uid=f"{prefix}{idx}", module_id=module_id, params=params)
    chain.nodes.append(node)
    return {"node": node.uid, "module": module_id, "param": "__added__",
            "before": None, "after": params}


def propose(candidate: Candidate, report: ValidationReport, registry) -> Adjustment:
    triggers = [c.key for c in report.checks if c.status == "fail"]
    actions: List[Dict[str, Any]] = []
    chain = candidate.chain

    if any(k in triggers for k in ("true_peak", "sample_peak", "clipping", "headroom")):
        lim = _find(chain, "dynamics.limiter")
        if lim is None:
            actions.append(_add_node(chain, "dynamics.limiter",
                                     {"ceiling_db": -1.0, "release_ms": 150.0, "lookahead_ms": 2.0},
                                     registry))
        else:
            ceiling = lim.params.get("ceiling_db", -1.0)
            act = _clip_param(lim, registry, "ceiling_db", delta=-min(1.5, max(0.3, ceiling + 3.0)))
            if act:
                actions.append(act)
        comp = _find(chain, "dynamics.compressor")
        if comp and "clipping" in triggers:
            act = _clip_param(comp, registry, "makeup_db", delta=-LIMITS["headroom"])
            if act:
                actions.append(act)

    if "noise_floor" in triggers:
        for mid, key, factor in [("spatial.room", "wet", 0.7), ("spatial.plate", "wet", 0.7),
                                 ("spatial.early", "level_db", 0.75),
                                 ("timbre.exciter", "amount", 0.7),
                                 ("timbre.saturation", "mix", 0.75)]:
            node = _find(chain, mid)
            if node:
                if key == "level_db":
                    act = _clip_param(node, registry, key, delta=-4.0)
                else:
                    act = _clip_param(node, registry, key, factor=factor)
                if act:
                    actions.append(act)

    if "distortion" in triggers:
        for mid, key, factor in [("timbre.saturation", "drive_db", None),
                                 ("dynamics.clipper", "drive_db", None),
                                 ("timbre.exciter", "amount", 0.6)]:
            node = _find(chain, mid)
            if node:
                act = (_clip_param(node, registry, key, delta=-2.0) if factor is None
                       else _clip_param(node, registry, key, factor=factor))
                if act:
                    actions.append(act)
        clip = _find(chain, "dynamics.clipper")
        if clip:
            clip.bypass = True
            actions.append({"node": clip.uid, "module": clip.module_id, "param": "bypass",
                            "before": False, "after": True})

    if "mono_compat" in triggers:
        width = _find(chain, "spatial.width")
        if width:
            act = _clip_param(width, registry, "width", delta=-0.25)
            if act:
                actions.append(act)
        haas = _find(chain, "spatial.haas")
        if haas:
            act = _clip_param(haas, registry, "delay_ms", delta=-4.0)
            if act:
                actions.append(act)
        if _find(chain, "spatial.monobass") is None:
            actions.append(_add_node(chain, "spatial.monobass",
                                     {"freq_hz": 140.0, "slope_db_oct": 12.0}, registry))
        else:
            mb = _find(chain, "spatial.monobass")
            act = _clip_param(mb, registry, "freq_hz", delta=20.0)
            if act:
                actions.append(act)

    if "latency" in triggers:
        lim = _find(chain, "dynamics.limiter")
        if lim:
            act = _clip_param(lim, registry, "lookahead_ms", delta=-1.0)
            if act:
                actions.append(act)
        for mid in ("spatial.haas", "spatial.earl", "spatial.plate", "spatial.room"):
            node = _find(chain, mid)
            if node and registry[mid].latency_ms > 8:
                node.bypass = True
                actions.append({"node": node.uid, "module": mid, "param": "bypass",
                                "before": False, "after": True})

    if "crest" in triggers:
        comp = _find(chain, "dynamics.compressor")
        if comp:
            act = _clip_param(comp, registry, "ratio", delta=-0.5)
            if act:
                actions.append(act)
        mb = _find(chain, "dynamics.multiband")
        if mb:
            act = _clip_param(mb, registry, "mid_ratio", delta=-0.4)
            if act:
                actions.append(act)

    if "spectrum" in triggers:
        for mid, key in [("timbre.body", "gain_db"), ("timbre.presence", "gain_db")]:
            node = _find(chain, mid)
            if node:
                act = _clip_param(node, registry, key, delta=-0.8)
                if act:
                    actions.append(act)

    before = {c.key: c.value for c in report.checks}
    return Adjustment(iteration=report.iteration + 1, trigger=triggers, actions=actions,
                      before=before, after={})
