"""End-to-end orchestration: design -> head-room -> validate -> (adjust ->
revalidate) -> listen -> recommend.

The loop is the product's spine:

    candidates = design(intent)
    for c in candidates:
        report = validate(c)          # objective, signal + function
        while not report.passed and iteration < max_adjust:
            c = adjust(c, report)
            report = validate(c)      # re-measure, never assume
    for c in candidates where report.passed:
        perceptual = listen(c)        # only after the gate
"""

from __future__ import annotations

import datetime as _dt
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

import hashlib

from . import adjust as adjust_mod
from .candidates import IntentProfile, generate_candidates, parse_intent, score_candidates
from .headroom import apply_trims_to_chain, plan_headroom
from .models import Adjustment as AdjustmentRecord, Candidate, Chain, Node
from .modules import registry as default_registry
from .perceive import PanelData, evaluate, rank, recommend, simulate_panel
from .signals import SR, make_stem
from .validate import Thresholds, sample_peak_db, validate


@dataclass
class PipelineConfig:
    sr: int = SR
    ceiling_db: float = -1.0
    margin_db: float = 2.0
    max_adjust: int = 3
    tail_s: float = 0.6
    output_dir: Optional[str] = None


@dataclass
class SessionResult:
    intent: str
    profile: IntentProfile
    stem: str
    source_peak_dbfs: float
    candidates: List[Candidate]
    recommended: Optional[Candidate]
    stamp: str
    seconds: float = 4.0
    simulated: bool = True
    output_dir: Optional[str] = None
    log: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "intent": self.intent,
            "profile": self.profile.to_dict(),
            "stem": self.stem,
            "source_peak_dbfs": self.source_peak_dbfs,
            "stamp": self.stamp,
            "seconds": self.seconds,
            "simulated": self.simulated,
            "recommended": self.recommended.candidate_id if self.recommended else None,
            "log": self.log,
            "candidates": [c.to_dict() for c in self.candidates],
        }


def item_name(nodes: List[Node], registry) -> str:
    return "手动链路 · " + " → ".join(n.module_id.split(".")[-1] for n in nodes)


class Pipeline:
    def __init__(self, registry: Optional[Dict] = None, config: Optional[PipelineConfig] = None,
                 thresholds: Optional[Thresholds] = None):
        self.registry = registry or default_registry()
        self.config = config or PipelineConfig()
        self.thresholds = thresholds or Thresholds()

    # ------------------------------------------------------------------ design
    def design(self, intent: str, stem: str = "full_mix", seconds: float = 4.0) -> tuple:
        x = make_stem(stem, seconds, self.config.sr)
        profile = parse_intent(intent)
        peak = sample_peak_db(x)
        candidates = generate_candidates(intent, self.registry, peak)
        score_candidates(candidates, profile)
        return profile, x, candidates

    # ------------------------------------------------------------ validation
    def _replan(self, candidate: Candidate, x: np.ndarray) -> None:
        plan = plan_headroom(candidate.chain, self.registry, sample_peak_db(x),
                             self.config.ceiling_db, self.config.margin_db)
        candidate.headroom = plan
        apply_trims_to_chain(candidate.chain, plan)

    def _measure(self, candidate: Candidate, x: np.ndarray, iteration: int = 0) -> None:
        candidate.validation = validate(
            candidate.chain, self.registry, x, self.config.sr, candidate.headroom,
            candidate_id=candidate.candidate_id, iteration=iteration,
            thresholds=self.thresholds, tail_s=self.config.tail_s)

    def _calibrate(self, candidate: Candidate, x: np.ndarray) -> None:
        """Match every candidate to the same true-peak target (-3 dBTP).

        Peak-aligning the candidates is what makes them *comparable*: a chain
        that is 6 dB quieter would otherwise win the listening test for
        loudness reasons alone.  The trim is measured, not assumed.
        """
        target = self.config.ceiling_db - self.config.margin_db
        for _ in range(4):
            measured = candidate.validation.metrics.values["true_peak_db"]
            delta = round(target - measured, 2)
            if abs(delta) <= 0.15:
                break
            before = candidate.chain.post_gain_db
            candidate.chain.post_gain_db = round(before + delta, 2)
            self._replan(candidate, x)
            self._measure(candidate, x)
            candidate.adjustments.append(AdjustmentRecord(
                iteration=0, trigger=["loudness_match"],
                actions=[{"node": "__calibration__", "module": "chain.post_gain_db",
                          "param": "post_gain_db", "before": before,
                          "after": candidate.chain.post_gain_db}],
                before={"true_peak_db": measured},
                after={"true_peak_db": candidate.validation.metrics.values["true_peak_db"]},
            ))

    def validate(self, candidate: Candidate, x: np.ndarray, allow_adjust: bool = True) -> Candidate:
        self._replan(candidate, x)
        self._measure(candidate, x)
        candidate.status = "validated" if candidate.validation.passed else "failed"
        self._calibrate(candidate, x)
        candidate.status = "validated" if candidate.validation.passed else "failed"

        iteration = 0
        while (not candidate.validation.passed and allow_adjust
               and iteration < self.config.max_adjust):
            iteration += 1
            action = adjust_mod.propose(candidate, candidate.validation, self.registry)
            if not action.actions:
                break
            self._replan(candidate, x)
            self._measure(candidate, x, iteration=iteration)
            self._calibrate(candidate, x)
            action.after = {c.key: c.value for c in candidate.validation.checks}
            candidate.adjustments.append(action)
            candidate.status = "validated" if candidate.validation.passed else "failed"
        return candidate

    # ---------------------------------------------------------- custom chain
    def evaluate_custom(self, intent: str, nodes: List[dict], x: np.ndarray,
                        listen: bool = True) -> Candidate:
        """Validate a manually built chain (module selection + parameters).

        This is the manual counterpart of :meth:`design`: the user picks the
        modules and sets parameters, but the same head-room planner, validator
        and gate still apply.
        """
        nodes_out: List[Node] = []
        for i, item in enumerate(nodes, 1):
            mid = item.get("module_id") or item.get("module")
            if mid not in self.registry:
                raise KeyError(f"unknown module {mid!r}")
            spec = self.registry[mid]
            params = dict(spec.defaults())
            for key, value in (item.get("params") or {}).items():
                if key not in params:
                    raise KeyError(f"module {mid} has no parameter {key!r}")
                params[key] = spec.param(key).clamp(float(value))
            nodes_out.append(Node(uid=f"c{i}", module_id=mid, params=params,
                                  bypass=bool(item.get("bypass", False)),
                                  trim_db=float(item.get("trim_db", 0.0))))
        if not nodes_out:
            raise ValueError("empty chain")

        chain = Chain(name=item_name(nodes_out, self.registry), nodes=nodes_out, intent=intent)
        sig = "|".join(f"{n.module_id}:{sorted(n.params.items())}" for n in nodes_out).encode()
        cand = Candidate(candidate_id="custom-" + hashlib.sha1(sig).hexdigest()[:6],
                         name=chain.name, intent=intent, chain=chain,
                         rationale="手动链路：模块与参数由用户指定，流程仍走预算→验证→(听评)。")
        self.validate(cand, x)
        if listen and cand.validation.passed:
            self.listen(cand, simulated=True)
        return cand

    # ------------------------------------------------------------ perceptual
    def listen(self, candidate: Candidate, panel: Optional[PanelData] = None,
               simulated: bool = True, seed: int = 0) -> Candidate:
        if candidate.validation is None or not candidate.validation.passed:
            candidate.status = "rejected"
            return candidate
        if panel is None:
            if not simulated:
                raise ValueError("未提供真实听评数据；如需演示请显式使用 simulated=True")
            panel = simulate_panel(candidate, seed=seed)
        candidate.perceptual = evaluate(candidate, panel)
        candidate.status = "listened"
        return candidate

    # ------------------------------------------------------------------- run
    def run(self, intent: str, stem: str = "full_mix", seconds: float = 4.0,
            simulated: bool = True, output_dir: Optional[str] = None,
            panels: Optional[Dict[str, PanelData]] = None) -> SessionResult:
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        profile, x, candidates = self.design(intent, stem, seconds)
        log = [f"意图解析：{profile.summary}",
               f"测试信号：{stem} {seconds:.1f}s，源峰值 {sample_peak_db(x):.2f} dBFS",
               f"生成候选 {len(candidates)} 个（同一意图、同一测试信号）"]

        for i, c in enumerate(candidates):
            t0 = time.perf_counter()
            self.validate(c, x)
            c.validation.render_seconds = round(time.perf_counter() - t0, 3) if c.validation else 0.0
            status = "通过" if c.validation and c.validation.passed else "未通过"
            log.append(f"[{c.candidate_id}] 客观验证{status}，余量 {c.headroom.reserved_db:+.1f} dB，"
                       f"真峰值 {c.validation.metrics.values['true_peak_db']:.1f} dBTP，"
                       f"调整 {len(c.adjustments)} 轮")
            if c.validation and not c.validation.passed:
                log.append(f"[{c.candidate_id}] 未达标的检查项："
                           + ", ".join(f"{f.key}" for f in c.validation.failures()))

        passed = [c for c in candidates if c.validation and c.validation.passed]
        for i, c in enumerate(passed):
            panel = (panels or {}).get(c.candidate_id)
            if panel is None and not simulated:
                log.append(f"[{c.candidate_id}] 客观验证通过，等待真实听评数据后再出听感结论")
                continue
            self.listen(c, panel=panel, simulated=simulated, seed=i)
            if c.perceptual:
                log.append(f"[{c.candidate_id}] 听评总分 {c.perceptual.overall:.2f}"
                           f"（{'模拟' if simulated else '真实'}听评，ABX {c.perceptual.abx_accuracy:.0%}）")

        rec = recommend(passed)
        if rec:
            rec.status = "recommended"
            log.append(f"推荐 {rec.candidate_id}：总分 {rec.perceptual.overall:.2f}，"
                       f"余量 {rec.validation.metrics.values['headroom_db']:.1f} dB，"
                       f"THD {rec.validation.metrics.values['thd_pct']:.2f}%")
        else:
            log.append("没有通过客观验证的候选；本轮不产出听评结论")

        out = Path(output_dir) if output_dir else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
            self._dump_audio(out, stamp, x, candidates)

        return SessionResult(intent=intent, profile=profile, stem=stem,
                             source_peak_dbfs=round(sample_peak_db(x), 2),
                             candidates=candidates, recommended=rec, stamp=stamp,
                             seconds=seconds, simulated=simulated,
                             output_dir=str(out) if out else None, log=log)

    # --------------------------------------------------------------- helpers
    def _dump_audio(self, out: Path, stamp: str, x: np.ndarray, candidates: List[Candidate]) -> None:
        from .validate import quick_render
        from .audio_io import write_wav
        run_dir = out / f"run-{stamp}"
        run_dir.mkdir(parents=True, exist_ok=True)
        write_wav(run_dir / "input.wav", x, self.config.sr)
        for c in candidates:
            if c.status in ("failed", "rejected"):
                continue
            y = quick_render(c.chain, self.registry, x, self.config.sr, c.headroom)
            write_wav(run_dir / f"{c.candidate_id}.wav", y, self.config.sr)
            if c.validation:
                c.validation.metrics.meta["preview_path"] = str(run_dir / f"{c.candidate_id}.wav")
        (run_dir / "session.json").write_text(
            json.dumps(self_result_dict(candidates, x, self.config.sr), ensure_ascii=False, indent=2),
            encoding="utf-8")


def self_result_dict(candidates: List[Candidate], x: np.ndarray, sr: int) -> Dict:
    return {
        "input": {"sample_rate": sr, "source_peak_dbfs": round(sample_peak_db(x), 2),
                  "duration_s": round(len(x) / sr, 2)},
        "candidates": [c.to_dict() for c in candidates],
    }
