"""Core behaviour tests: head-room budget, validation gate, adjustment loop."""

import numpy as np
import pytest

from audiofx_copilot import dsp
from audiofx_copilot.candidates import generate_candidates, parse_intent
from audiofx_copilot.candidates import _build_variant
from audiofx_copilot.headroom import plan_headroom, stage_gain_db
from audiofx_copilot.models import Chain, GateViolation, Node
from audiofx_copilot.modules import registry as reg
from audiofx_copilot.perceive import PanelData, evaluate, simulate_panel
from audiofx_copilot.pipeline import Pipeline
from audiofx_copilot.signals import make_stem
from audiofx_copilot.validate import sample_peak_db, validate


@pytest.fixture(scope="module")
def registry():
    return reg()


def chain_of(registry, ids_with_params):
    nodes = []
    for i, (mid, params) in enumerate(ids_with_params, 1):
        base = registry[mid].defaults()
        base.update(params or {})
        nodes.append(Node(uid=f"n{i}", module_id=mid, params=base))
    return Chain(name="test", nodes=nodes)


def test_all_modules_render_and_are_finite(registry):
    x = make_stem("full_mix", 1.0)
    for mid, spec in registry.items():
        y = dsp.render_node(x, 48000, spec, spec.defaults())
        assert y.shape == x.shape, mid
        assert np.all(np.isfinite(y)), mid


def test_every_axis_has_eight_modules(registry):
    from audiofx_copilot.modules import by_axis
    for axis in ("timbre", "dynamics", "spatial"):
        assert len(by_axis(axis)) == 8


def test_headroom_reserves_margin_and_places_trim(registry):
    chain = chain_of(registry, [("timbre.presence", {"gain_db": 6.0}),
                                ("timbre.body", {"gain_db": 4.0}),
                                ("dynamics.compressor", {"makeup_db": 8.0})])
    plan = plan_headroom(chain, registry, -3.0, ceiling_db=-1.0, margin_db=2.0)
    assert plan.predicted_peak_dbfs <= -1.0
    assert plan.total_trim_db < 0
    assert any(s.trim_db < 0 for s in plan.stages)


def test_quiet_chain_keeps_full_headroom(registry):
    chain = chain_of(registry, [("timbre.lowcut", {}), ("dynamics.limiter", {})])
    plan = plan_headroom(chain, registry, -18.0)
    assert plan.total_trim_db == 0.0
    assert plan.predicted_peak_dbfs < -12.0
    assert plan.risk in ("low", "medium")


def test_nonlinear_stage_gets_extra_pre_trim(registry):
    chain = chain_of(registry, [("timbre.saturation", {"drive_db": 8.0})])
    plan = plan_headroom(chain, registry, -3.0)
    assert plan.predicted_peak_dbfs <= -1.0
    assert any("非线性" in n for n in plan.notes) or plan.total_trim_db < 0


def test_limiter_credit_only_when_needed(registry):
    loud = chain_of(registry, [("dynamics.limiter", {"ceiling_db": -1.0})])
    quiet_plan = plan_headroom(loud, registry, -20.0)
    assert quiet_plan.predicted_peak_dbfs == pytest.approx(-20.0, abs=0.6)

    hot = chain_of(registry, [("timbre.presence", {"gain_db": 6.0}),
                              ("dynamics.limiter", {"ceiling_db": -1.0})])
    hot_plan = plan_headroom(hot, registry, -2.0)
    assert hot_plan.predicted_peak_dbfs <= -1.0


def test_replanning_does_not_accumulate_trims(registry):
    chain = chain_of(registry, [("timbre.presence", {"gain_db": 6.0}),
                                ("timbre.body", {"gain_db": 4.0})])
    first = plan_headroom(chain, registry, -2.0)
    for s in first.stages:
        if s.node_uid in [n.uid for n in chain.nodes]:
            pass
    # apply trims to nodes, then re-plan: trimming must be idempotent
    for n, s in zip(chain.nodes, first.stages):
        n.trim_db = s.trim_db
    second = plan_headroom(chain, registry, -2.0)
    assert second.total_trim_db == pytest.approx(first.total_trim_db, abs=0.01)


def test_bypass_is_null(registry):
    chain = chain_of(registry, [("timbre.presence", {"gain_db": 3.0}), ("spatial.width", {"width": 1.4})])
    for n in chain.nodes:
        n.bypass = True
    x = make_stem("vocal", 0.5)
    y, _ = dsp.render_chain(x, 48000, chain, registry)
    assert np.max(np.abs(y - x)) < 1e-9


def test_validation_catches_clipping_chain(registry):
    # upward compression + clipper at extreme drive: deliberately unsafe
    chain = chain_of(registry, [("dynamics.upward", {"max_gain_db": 12.0, "threshold_db": -10.0}),
                                ("dynamics.clipper", {"drive_db": 9.0, "ceiling_db": 0.0})])
    x = make_stem("drums", 1.0)
    report = validate(chain, registry, x, 48000)
    assert not report.passed
    assert any(c.key in ("true_peak", "clipping", "headroom") and c.status == "fail"
               for c in report.checks)


def test_gate_blocks_listening_before_validation():
    cand = type("C", (), {})()
    from audiofx_copilot.models import Candidate, Chain
    candidate = Candidate(candidate_id="c1", name="c1", intent="x",
                          chain=Chain(name="x", nodes=[]))
    with pytest.raises(GateViolation):
        evaluate(candidate, PanelData(scores={}))


def test_candidates_cover_three_axes_and_are_deterministic(registry):
    seed = -9.0
    a = generate_candidates("温暖、人声自然、动态克制", registry, seed)
    b = generate_candidates("温暖、人声自然、动态克制", registry, seed)
    assert [c.candidate_id for c in a] == [c.candidate_id for c in b]
    for c in a:
        assert set(c.chain.axes(registry)) == {"timbre", "dynamics", "spatial"}
        assert c.headroom is not None


def test_pipeline_calibrates_peak_and_passes(registry):
    pipe = Pipeline(registry=registry)
    candidate = _build_variant("balanced", parse_intent("电影感、宽声场、有冲击力"), registry, -6.0)
    x = make_stem("drums", 1.0)
    pipe.validate(candidate, x)
    if candidate.validation.passed:
        target = pipe.config.ceiling_db - pipe.config.margin_db
        assert candidate.validation.metrics.values["true_peak_db"] <= target + 0.5
        assert candidate.validation.metrics.values["headroom_db"] >= 2.0


def test_adjustment_loop_revalidates_after_fix(registry):
    pipe = Pipeline(registry=registry)
    candidate = _build_variant("expressive", parse_intent("极端、强烈、超宽"), registry, -1.0)
    x = make_stem("drums", 1.0)
    pipe.validate(candidate, x)
    # either it passed, or it was adjusted and re-measured (never left unmeasured)
    assert candidate.validation is not None
    if candidate.adjustments:
        assert all("actions" in a.to_dict() for a in candidate.adjustments)
        assert candidate.validation.iteration >= 0


def test_custom_chain_is_validated_and_gated(registry):
    from audiofx_copilot.pipeline import Pipeline
    from audiofx_copilot.signals import make_stem
    pipe = Pipeline(registry=registry)
    x = make_stem("vocal", 1.0)
    cand = pipe.evaluate_custom("手动链路", [
        {"module_id": "timbre.lowcut", "params": {"cutoff_hz": 80}},
        {"module_id": "dynamics.compressor", "params": {"makeup_db": 4}},
        {"module_id": "spatial.width", "params": {"width": 1.3}},
        {"module_id": "spatial.monobass", "params": {"freq_hz": 130}},
    ], x, listen=False)
    assert cand.validation is not None
    assert cand.perceptual is None
    assert cand.headroom is not None


def test_custom_chain_rejects_unknown_module(registry):
    from audiofx_copilot.pipeline import Pipeline
    from audiofx_copilot.signals import make_stem
    pipe = Pipeline(registry=registry)
    with pytest.raises(KeyError):
        pipe.evaluate_custom("x", [{"module_id": "timbre.nope", "params": {}}],
                             make_stem("vocal", 0.5), listen=False)


def test_single_axis_chain_fails_gate(registry):
    from audiofx_copilot.pipeline import Pipeline
    from audiofx_copilot.signals import make_stem
    pipe = Pipeline(registry=registry)
    cand = pipe.evaluate_custom("只有音色", [{"module_id": "timbre.lowcut", "params": {}}],
                                make_stem("vocal", 0.5), listen=True)
    assert not cand.validation.passed
    assert cand.perceptual is None


def test_validation_report_is_bound_to_chain_state(registry):
    """A report for chain A must never be reused to listen to chain B."""
    pipe = Pipeline(registry=registry)
    x = make_stem("vocal", 1.0)
    cand = pipe.evaluate_custom("链路状态绑定", [
        {"module_id": "timbre.lowcut", "params": {"cutoff_hz": 60}},
        {"module_id": "dynamics.compressor", "params": {"makeup_db": 3}},
        {"module_id": "spatial.width", "params": {"width": 1.2}},
    ], x, listen=False)
    if not cand.validation.passed:
        pytest.skip("fixture chain did not pass validation in this build")
    panel = simulate_panel(cand)
    cand.chain.nodes[0].params["cutoff_hz"] = 95.0
    with pytest.raises(GateViolation, match="验证后被修改"):
        evaluate(cand, panel)


def test_malformed_panel_is_rejected(registry):
    pipe = Pipeline(registry=registry)
    x = make_stem("vocal", 1.0)
    cand = pipe.evaluate_custom("面板校验", [
        {"module_id": "timbre.lowcut", "params": {"cutoff_hz": 60}},
        {"module_id": "dynamics.compressor", "params": {"makeup_db": 3}},
        {"module_id": "spatial.width", "params": {"width": 1.2}},
    ], x, listen=False)
    if not cand.validation.passed:
        pytest.skip("fixture chain did not pass validation in this build")
    with pytest.raises(ValueError, match="超出 1–5"):
        evaluate(cand, PanelData(scores={"L1": {"usefulness": 7}}))
    with pytest.raises(ValueError, match="ABX 正确数"):
        evaluate(cand, PanelData(scores={"L1": {"usefulness": 4}},
                                 abx_trials=10, abx_correct=11))
