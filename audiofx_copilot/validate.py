"""Objective validation: signal-level checks that run *before* listening.

Order matters and is part of the product contract:

1. functional checks  - the chain renders, covers 音色/动态/空间, bypass is null
2. signal checks      - true peak, clipping, head-room, noise floor, latency
3. quality proxies    - distortion, mono compatibility, spectral sanity

Only if the report ``passed`` may a candidate enter perceptual evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
from scipy import signal as sp_signal

from .dsp import EPS, _apply_sos, render_chain, to_stereo
from .headroom import plan_headroom
from .models import Chain, MetricSet, ValidationCheck, ValidationReport, chain_fingerprint
from .signals import silence_tail, sine


@dataclass
class Thresholds:
    max_true_peak_db: float = -1.0
    max_sample_peak_db: float = -0.5
    min_headroom_db: float = 2.0
    max_clipping_samples: int = 0
    max_noise_increase_db: float = 6.0
    max_noise_floor_abs_db: float = -45.0
    max_thd_pct: float = 3.0
    warn_thd_pct: float = 1.5
    max_latency_ms: float = 40.0
    min_mono_drop_db: float = -3.0
    max_band_boost_db: float = 9.0
    max_crest_loss_db: float = 6.0
    min_correlation: float = 0.3

    def to_dict(self) -> Dict[str, float]:
        return self.__dict__.copy()


def true_peak_db(x: np.ndarray, sr: int = 48000, factor: int = 4) -> float:
    up = sp_signal.resample_poly(x, factor, 1, axis=0)
    peak = float(np.max(np.abs(up))) if up.size else 0.0
    return 20 * np.log10(peak + EPS)


def sample_peak_db(x: np.ndarray) -> float:
    return 20 * np.log10(float(np.max(np.abs(x)) + EPS))


def rms_db(x: np.ndarray) -> float:
    return 20 * np.log10(float(np.sqrt(np.mean(x ** 2)) + EPS))


def crest_db(x: np.ndarray) -> float:
    return sample_peak_db(x) - rms_db(x)


def _k_weight(x: np.ndarray, sr: int = 48000) -> np.ndarray:
    """ITU-R BS.1770 K-weighting (coefficients for 48 kHz)."""
    if sr != 48000:
        # design equivalents when the sample rate differs
        hp = sp_signal.butter(2, 38 / (sr / 2), btype="highpass", output="sos")
        shelf = sp_signal.butter(1, 1500 / (sr / 2), btype="highpass", output="sos")
        return _apply_sos(_apply_sos(x, hp), shelf)
    hp = sp_signal.tf2sos([1.0, -2.0, 1.0], [1.0, -1.9904485, 0.9906708])
    shelf = sp_signal.tf2sos([0.9941404, -1.9882808, 0.9941404],
                             [1.0, -1.9882618, 0.9884227])
    return _apply_sos(_apply_sos(x, hp), shelf)


def lufs(x: np.ndarray, sr: int = 48000) -> float:
    """Gated integrated loudness, BS.1770-style (mono sum of channel powers)."""
    y = _k_weight(to_stereo(x), sr)
    block = int(0.400 * sr)
    hop = int(0.100 * sr)
    powers = []
    for start in range(0, max(1, len(y) - block + 1), hop):
        seg = y[start:start + block]
        powers.append(float(np.mean(seg ** 2)))
    if not powers:
        return -120.0
    powers = np.array(powers)
    block_l = -0.691 + 10 * np.log10(powers + EPS)
    powers = powers[block_l > -70.0]
    if powers.size == 0:
        return -120.0
    rel = -0.691 + 10 * np.log10(np.mean(powers) + EPS) - 10.0
    powers = powers[(-0.691 + 10 * np.log10(powers + EPS)) > rel]
    return float(-0.691 + 10 * np.log10(np.mean(powers) + EPS))


def _noise_increase(y: np.ndarray, x_tail: np.ndarray, sr: int) -> float:
    """Increase over the input's own noise floor; digital silence is not a floor."""
    tail_out = rms_db(y[-int(0.2 * sr):])
    tail_in = rms_db(x_tail[-int(0.2 * sr):])
    if tail_in < -100.0:
        return 0.0
    return max(0.0, tail_out - tail_in)


def _band_energy_db(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    f, p = sp_signal.welch(to_stereo(x).mean(axis=1), fs=sr, nperseg=min(8192, len(x)))
    mask = (f >= lo) & (f < hi)
    if not np.any(mask):
        return -120.0
    return float(10 * np.log10(np.sum(p[mask]) + EPS))


def thd_pct(x_in: np.ndarray, y_out: np.ndarray, sr: int, freq: float = 1000.0) -> float:
    """THD+N of a steady sine, measured on the last second of output."""
    n = len(y_out)
    seg = y_out[int(0.5 * sr): int(0.5 * sr) + int(1.0 * sr)] if n > 1.5 * sr else y_out
    if len(seg) < 256:
        return 0.0
    mono = seg.mean(axis=1) * np.hanning(len(seg))
    spec = np.abs(np.fft.rfft(mono)) ** 2
    freqs = np.fft.rfftfreq(len(mono), 1 / sr)
    fund_bin = int(np.argmin(np.abs(freqs - freq)))
    lo, hi = max(1, fund_bin - 3), min(len(spec) - 1, fund_bin + 4)
    fund = float(np.sum(spec[lo:hi]))
    total = float(np.sum(spec[1:]))
    rest = max(total - fund, 0.0)
    return float(np.sqrt(rest / (fund + EPS)) * 100.0)


def stereo_correlation(x: np.ndarray) -> float:
    a, b = x[:, 0], x[:, 1]
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return 1.0
    return float(np.corrcoef(a, b)[0, 1])


def mono_sum_delta_db(x: np.ndarray) -> float:
    mono = x.mean(axis=1)
    return sample_peak_db(mono) - sample_peak_db(x)


def measure_latency_ms(x_in: np.ndarray, y_out: np.ndarray, sr: int,
                       search_ms: float = 60.0) -> float:
    """First-arrival delay via cross-correlation of the direct path."""
    mono_in = x_in.mean(axis=1)
    mono_out = y_out.mean(axis=1)
    n = min(len(mono_in), len(mono_out))
    seg = int(min(n, 0.5 * sr))
    max_lag = int(search_ms * 1e-3 * sr)
    if seg <= 8 or max_lag <= 0:
        return 0.0
    corr = sp_signal.correlate(mono_out[:seg + max_lag], mono_in[:seg], mode="full", method="fft")
    lags = np.arange(-len(mono_in[:seg]) + 1, len(mono_out[:seg + max_lag]))
    sel = (lags >= 0) & (lags <= max_lag)
    if not np.any(sel):
        return 0.0
    peak_lag = int(lags[sel][int(np.argmax(np.abs(corr[sel])))])
    return peak_lag / sr * 1e3


def _checks(metrics: Dict[str, float], thresholds: Thresholds,
            axes_covered: bool, bypass_null_db: float) -> List[ValidationCheck]:
    out: List[ValidationCheck] = []
    out.append(ValidationCheck(
        "functional_axes", "三方向覆盖（音色/动态/空间）", "pass" if axes_covered else "fail",
        1.0 if axes_covered else 0.0, 1.0, "bool",
        "链路未同时覆盖三个方向" if not axes_covered else "链路覆盖三方向", critical=True))
    out.append(ValidationCheck(
        "functional_bypass", "旁通直通一致性", "pass" if bypass_null_db <= -80 else "fail",
        bypass_null_db, -80.0, "dB", "全旁通与输入的残差", critical=False))

    checks = [
        ("true_peak", "真峰值", metrics["true_peak_db"], thresholds.max_true_peak_db, "≤", "dBTP",
         "风险：超限会被平台再压或硬削", True),
        ("sample_peak", "采样峰值", metrics["sample_peak_db"], thresholds.max_sample_peak_db, "≤", "dBFS",
         "风险：采样点逼近满刻度", True),
        ("clipping", "削波采样数", metrics["clipping_samples"], thresholds.max_clipping_samples, "≤", "samples",
         "风险：硬削波不可逆", True),
        ("headroom", "有效余量", metrics["headroom_db"], thresholds.min_headroom_db, "≥", "dB",
         "风险：后续母带/编码无空间", True),
        ("noise_floor", "底噪绝对电平", metrics["noise_floor_out_db"], thresholds.max_noise_floor_abs_db, "≤", "dBFS",
         "风险：混响/饱和/增益级自噪", True),
        ("noise_increase", "底噪增量", metrics["noise_floor_increase_db"], thresholds.max_noise_increase_db, "≤", "dB",
         "风险：相对输入噪声恶化", False),
        ("latency", "链路延迟", metrics["latency_ms"], thresholds.max_latency_ms, "≤", "ms",
         "风险：影响同步与现场可用性", True),
    ]
    for key, label, value, limit, op, unit, detail, critical in checks:
        ok = value <= limit if op == "≤" else value >= limit
        status = "pass" if ok else "fail"
        out.append(ValidationCheck(key, label, status, round(float(value), 3), limit, unit, detail, critical))

    thd = metrics["thd_pct"]
    status = "pass" if thd <= thresholds.warn_thd_pct else ("warn" if thd <= thresholds.max_thd_pct else "fail")
    out.append(ValidationCheck("distortion", "非线性失真 (THD+N)", status, round(thd, 3),
                               thresholds.max_thd_pct, "%", "1 kHz 正弦探针；时变模块会抬高读数", True))

    corr = metrics["stereo_correlation"]
    mono_drop = metrics["mono_sum_delta_db"]
    status = "pass" if (corr >= thresholds.min_correlation and mono_drop >= thresholds.min_mono_drop_db) else "fail"
    out.append(ValidationCheck("mono_compat", "单声道兼容性", status, round(corr, 3),
                               thresholds.min_correlation, "corr",
                               f"单声道叠加电平变化 {mono_drop:+.2f} dB", True))

    crest_loss = metrics["crest_in_db"] - metrics["crest_out_db"]
    status = "pass" if crest_loss <= thresholds.max_crest_loss_db else "warn"
    out.append(ValidationCheck("crest", "峰均比保留", status, round(crest_loss, 2),
                               thresholds.max_crest_loss_db, "dB", "风险：动态被压平", False))

    boost = metrics["max_band_gain_db"]
    status = "pass" if boost <= thresholds.max_band_boost_db else "fail"
    out.append(ValidationCheck("spectrum", "分频段增益上限", status, round(boost, 2),
                               thresholds.max_band_boost_db, "dB", "风险：频段失衡", False))
    return out


def validate(chain: Chain, registry, x_in: np.ndarray, sr: int,
             plan: Optional["HeadroomPlan"] = None,
             candidate_id: str = "cand", iteration: int = 0,
             thresholds: Optional[Thresholds] = None,
             tail_s: float = 0.6) -> ValidationReport:
    th = thresholds or Thresholds()
    x = to_stereo(np.asarray(x_in, dtype=np.float64))
    x_tail = silence_tail(x, tail_s, sr)
    plan = plan or plan_headroom(chain, registry, sample_peak_db(x))

    y, _ = render_chain(x_tail, sr, chain, registry, plan)

    # THD must be measured on a steady sine, not on program material: a
    # vocal stem has no "fundamental" to compare harmonics against.
    probe_in = sine(1000.0, 2.0, -18.0, sr)
    probe_out, _ = render_chain(probe_in, sr, chain, registry, plan)

    axes = chain.axes(registry)
    covered = len(set(axes)) == 3

    # bypass-null functional check on a short slice
    bypass_chain = Chain("bypass", [type(n)(**{**n.__dict__, "bypass": True}) for n in chain.nodes])
    y_bypass, _ = render_chain(x[: min(len(x), sr)], sr, bypass_chain, registry, None)
    residual = 20 * np.log10(float(np.max(np.abs(y_bypass - x[: len(y_bypass)]))) + EPS)

    input_len = len(x)
    y_main = y[:input_len]

    metrics = MetricSet(values={
        "true_peak_db": round(true_peak_db(y_main, sr), 2),
        "sample_peak_db": round(sample_peak_db(y_main), 2),
        "clipping_samples": int(np.sum(np.abs(y_main) >= 1.0)),
        "headroom_db": round(0.0 - true_peak_db(y_main, sr), 2),
        "noise_floor_out_db": round(rms_db(y[-int(0.2 * sr):]), 2),
        "noise_floor_in_db": round(rms_db(x_tail[-int(0.2 * sr):]), 2),
        "noise_floor_increase_db": round(_noise_increase(y, x_tail, sr), 2),
        "latency_ms": round(measure_latency_ms(x, y_main, sr), 2),
        "thd_pct": round(thd_pct(probe_in, probe_out, sr), 3),
        "stereo_correlation": round(stereo_correlation(y_main), 3),
        "mono_sum_delta_db": round(mono_sum_delta_db(y_main), 2),
        "crest_in_db": round(crest_db(x), 2),
        "crest_out_db": round(crest_db(y_main), 2),
        "lufs_in": round(lufs(x, sr), 2),
        "lufs_out": round(lufs(y_main, sr), 2),
        "max_band_gain_db": round(max(
            _band_energy_db(y_main, sr, lo, hi) - _band_energy_db(x, sr, lo, hi)
            for lo, hi in [(20, 120), (120, 500), (500, 2000), (2000, 6000), (6000, 20000)]), 2),
        "rms_out_db": round(rms_db(y_main), 2),
    }, meta={
        "sample_rate": sr,
        "source_duration_s": round(input_len / sr, 2),
        "preview_path": "",
        "axes": axes,
        "headroom_plan_risk": plan.risk,
    })

    checks = _checks(metrics.values, th, covered, residual)
    passed = all(c.status != "fail" for c in checks if c.critical) and not any(
        c.status == "fail" for c in checks)
    return ValidationReport(candidate_id=candidate_id, passed=passed, checks=checks,
                            metrics=metrics, iteration=iteration,
                            chain_fingerprint=chain_fingerprint(chain))


def quick_render(chain: Chain, registry, x: np.ndarray, sr: int, plan=None) -> np.ndarray:
    y, _ = render_chain(x, sr, chain, registry, plan)
    return y
