"""Perceptual evaluation — strictly *after* objective validation.

The product rule is enforced in code: :func:`evaluate` refuses to score a
candidate whose :class:`ValidationReport` is missing or failed
(:class:`GateViolation`).  Scores can come from a real listening panel
(JSON: listeners * dimensions * scores) or from :func:`simulate_panel`, a
clearly-labelled simulation used for demos and CI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
from scipy.stats import binomtest

from .models import (Candidate, DimensionScore, GateViolation, PerceptualReport,
                     chain_fingerprint)

DIMENSIONS = [
    ("timbre_naturalness", "音色自然度", False),
    ("dynamic_expressiveness", "动态表现力", False),
    ("spatial_coherence", "空间一致性", False),
    ("artifact_absence", "瑕疵抑制", False),
    ("usefulness", "制作可用性", False),
]


@dataclass
class PanelData:
    """Real listening data: listeners -> dimension -> 1..5 score."""

    scores: Dict[str, Dict[str, float]]
    abx_trials: int = 0
    abx_correct: int = 0
    notes: Optional[List[str]] = None
    simulated: bool = False


def simulate_panel(candidate: Candidate, seed: int = 0) -> PanelData:
    """Deterministic stand-in for a listening panel (demo / CI only)."""
    assert candidate.validation is not None, "simulate_panel requires a validation report"
    m = candidate.validation.metrics.values
    rng = np.random.default_rng(seed + int(candidate.candidate_id[-2:], 16))
    base = {
        "timbre_naturalness": 4.0 - min(2.0, m["thd_pct"] / 1.5) - max(0.0, (m["max_band_gain_db"] - 3) / 4),
        "dynamic_expressiveness": 3.2 + min(1.5, max(-1.0, (m["crest_out_db"] - 8) / 4)),
        "spatial_coherence": 3.0 + 1.2 * min(1.0, max(0.0, (m["stereo_correlation"] + 0.2))) - max(0.0, -m["mono_sum_delta_db"] - 1),
        "artifact_absence": 4.6 - max(0.0, m["noise_floor_increase_db"] - 2) * 0.4 - max(0.0, m["thd_pct"] - 0.5) * 0.8,
        "usefulness": 4.4 - max(0.0, m["latency_ms"] - 10) / 20 - max(0.0, 2 - m["headroom_db"]) * 0.5,
    }
    scores: Dict[str, Dict[str, float]] = {}
    for i in range(6):
        listener = f"sim-{i + 1}"
        scores[listener] = {}
        for key, mean in base.items():
            jitter = rng.normal(0, 0.35)
            scores[listener][key] = float(np.clip(round(mean + jitter, 1), 1, 5))
    trials = 16
    correct = int(np.clip(round(trials * (0.55 + 0.2 * np.clip(m["headroom_db"] / 10, 0, 1))), 0, trials))
    return PanelData(scores=scores, abx_trials=trials, abx_correct=correct,
                     notes=["模拟听评数据：仅用于演示流程，正式结论需替换为真实听评"],
                     simulated=True)


def _mean_ci(values: List[float]) -> tuple[float, float]:
    arr = np.asarray(values, dtype=float)
    mean = float(arr.mean())
    if len(arr) < 2:
        return mean, 0.0
    sd = float(arr.std(ddof=1))
    # 95% CI, normal approximation (n>=6 in practice)
    return mean, float(1.96 * sd / np.sqrt(len(arr)))


def _validate_panel(panel: PanelData) -> None:
    """Reject malformed listening data instead of silently inventing scores."""
    if not panel.scores:
        raise ValueError("听评数据为空：至少需要一位听评人")
    for listener, scores in panel.scores.items():
        if not scores:
            raise ValueError(f"听评人 {listener} 没有评分")
        for key, score in scores.items():
            if key not in {k for k, _label, _rev in DIMENSIONS}:
                raise ValueError(f"未知听评维度 {key!r}")
            if not (1.0 <= float(score) <= 5.0):
                raise ValueError(f"{listener}/{key} 评分 {score} 超出 1–5")
    if panel.abx_trials < 0 or panel.abx_correct < 0:
        raise ValueError("ABX 次数与正确数不能为负")
    if panel.abx_correct > panel.abx_trials:
        raise ValueError("ABX 正确数不能大于试验次数")


def evaluate(candidate: Candidate, panel: PanelData) -> PerceptualReport:
    if candidate.validation is None:
        raise GateViolation("候选尚未通过客观验证，禁止进入听评")
    if not candidate.validation.passed:
        raise GateViolation("客观验证未达标，必须先调整并复验再听评")
    if (candidate.validation.chain_fingerprint
            and candidate.validation.chain_fingerprint != chain_fingerprint(candidate.chain)):
        raise GateViolation("链路在验证后被修改，旧报告已失效；必须重新验证再听评")
    _validate_panel(panel)

    dims: List[DimensionScore] = []
    for key, label, _reverse in DIMENSIONS:
        values = [s.get(key, 3.0) for s in panel.scores.values()]
        mean, ci = _mean_ci(values)
        dims.append(DimensionScore(key=key, label=label, mean=round(mean, 2), ci95=round(ci, 2)))

    overall = float(np.mean([d.mean for d in dims]))
    abx_acc = 0.0
    p = 1.0
    if panel.abx_trials > 0:
        abx_acc = panel.abx_correct / panel.abx_trials
        try:
            p = float(binomtest(panel.abx_correct, panel.abx_trials, 0.5,
                                alternative="greater").pvalue)
        except Exception:
            p = 1.0
    flagged = [d.label for d in dims if d.mean < 3.0]
    notes = list(panel.notes or [])
    if panel.simulated and not any("模拟" in n for n in notes):
        notes.append("听评为模拟数据，仅演示『先验证后听评』的流程")
    if candidate.validation.metrics.values.get("stereo_correlation", 1.0) < 0.2:
        notes.append("空间维度相关度偏低，需在单声道系统复核")
    return PerceptualReport(
        candidate_id=candidate.candidate_id,
        dimensions=dims,
        overall=round(overall, 2),
        preference_rank=0,
        abx_accuracy=round(abx_acc, 3),
        abx_pvalue=round(p, 4),
        flagged=flagged,
        notes=notes,
    )


def rank(candidates: List[Candidate]) -> List[Candidate]:
    """Order by perceptual overall, then objective headroom; tag ranks."""
    scored = [c for c in candidates if c.perceptual is not None]
    if not scored:
        return []
    scored.sort(key=lambda c: (-c.perceptual.overall,
                              -(c.validation.metrics.values["headroom_db"] if c.validation else 0)))
    for i, c in enumerate(scored, 1):
        c.perceptual.preference_rank = i
    return scored


def recommend(candidates: List[Candidate], min_overall: float = 3.4) -> Optional[Candidate]:
    ranked = rank(candidates)
    for c in ranked:
        if c.perceptual and c.perceptual.overall >= min_overall and not c.perceptual.flagged:
            return c
    return ranked[0] if ranked else None
