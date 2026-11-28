"""Reference DSP implementation (NumPy/SciPy).

Every processor takes a stereo float array ``x`` of shape ``(samples, 2)`` in
the range about [-1, 1] and returns a processed array plus the measured stage
peak.  The implementations are deliberately simple but *physically meaningful*:
they clip, they distort, they add noise and latency, so the validator can
actually catch problems instead of rubber-stamping a no-op.
"""

from __future__ import annotations

import numpy as np
from scipy import signal

EPS = 1e-12


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def to_stereo(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    elif x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x


def _apply_sos(x: np.ndarray, sos: np.ndarray) -> np.ndarray:
    return signal.sosfilt(sos, x, axis=0)


def _biquad_sos(b, a) -> np.ndarray:
    return signal.tf2sos(b, a)


def low_shelf(sr: float, f: float, gain_db: float, q: float = 0.707) -> np.ndarray:
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f / sr
    alpha = np.sin(w0) / (2 * q)
    cw = np.cos(w0)
    b = np.array([A * ((A + 1) - (A - 1) * cw + 2 * np.sqrt(A) * alpha),
                  2 * A * ((A - 1) - (A + 1) * cw),
                  A * ((A + 1) - (A - 1) * cw - 2 * np.sqrt(A) * alpha)])
    a = np.array([(A + 1) + (A - 1) * cw + 2 * np.sqrt(A) * alpha,
                  -2 * ((A - 1) + (A + 1) * cw),
                  (A + 1) + (A - 1) * cw - 2 * np.sqrt(A) * alpha])
    return _biquad_sos(b, a)


def high_shelf(sr: float, f: float, gain_db: float, q: float = 0.707) -> np.ndarray:
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f / sr
    alpha = np.sin(w0) / (2 * q)
    cw = np.cos(w0)
    b = np.array([A * ((A + 1) + (A - 1) * cw + 2 * np.sqrt(A) * alpha),
                  -2 * A * ((A - 1) + (A + 1) * cw),
                  A * ((A + 1) + (A - 1) * cw - 2 * np.sqrt(A) * alpha)])
    a = np.array([(A + 1) - (A - 1) * cw + 2 * np.sqrt(A) * alpha,
                  2 * ((A - 1) - (A + 1) * cw),
                  (A + 1) - (A - 1) * cw - 2 * np.sqrt(A) * alpha])
    return _biquad_sos(b, a)


def peaking(sr: float, f: float, gain_db: float, q: float) -> np.ndarray:
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f / sr
    alpha = np.sin(w0) / (2 * q)
    cw = np.cos(w0)
    b = np.array([1 + alpha * A, -2 * cw, 1 - alpha * A])
    a = np.array([1 + alpha / A, -2 * cw, 1 - alpha / A])
    return _biquad_sos(b, a)


def _hpf_sos(sr: float, cutoff: float, slope_db_oct: float) -> np.ndarray:
    order = 2 if slope_db_oct <= 12 else 4
    return signal.butter(order, cutoff / (sr / 2), btype="highpass", output="sos")


def _lpf_sos(sr: float, cutoff: float) -> np.ndarray:
    return signal.butter(2, min(cutoff, sr / 2 - 100) / (sr / 2), btype="lowpass", output="sos")


def _envelope(x: np.ndarray, sr: float, attack_ms: float, release_ms: float) -> np.ndarray:
    a_att = np.exp(-1.0 / max(1e-6, attack_ms * 1e-3 * sr))
    a_rel = np.exp(-1.0 / max(1e-6, release_ms * 1e-3 * sr))
    peak = np.max(np.abs(x), axis=1)
    env = np.empty_like(peak)
    prev = 0.0
    for i, v in enumerate(peak):
        coeff = a_att if v > prev else a_rel
        prev = coeff * prev + (1 - coeff) * v
        env[i] = prev
    return env


def _smoothed_gain(env: np.ndarray, sr: float, attack_ms=3.0, release_ms=60.0) -> np.ndarray:
    a_att = np.exp(-1.0 / max(1e-6, attack_ms * 1e-3 * sr))
    a_rel = np.exp(-1.0 / max(1e-6, release_ms * 1e-3 * sr))
    g = np.ones_like(env)
    prev = 1.0
    for i, v in enumerate(env):
        coeff = a_att if v < prev else a_rel
        prev = coeff * prev + (1 - coeff) * v
        g[i] = prev
    return g


def _delay(x: np.ndarray, samples: int) -> np.ndarray:
    if samples <= 0:
        return x.copy()
    out = np.zeros_like(x)
    out[samples:] = x[:-samples]
    return out


def _fractional_shift(x: np.ndarray, shift: float) -> np.ndarray:
    n = np.arange(len(x)) - shift
    out = np.empty_like(x)
    for ch in range(x.shape[1]):
        out[:, ch] = np.interp(n, np.arange(len(x)), x[:, ch], left=0.0, right=0.0)
    return out


def _oversample(x: np.ndarray, factor: int = 4) -> np.ndarray:
    return signal.resample_poly(x, factor, 1, axis=0)


def _downsample(x: np.ndarray, factor: int = 4, target_len: int | None = None) -> np.ndarray:
    y = signal.resample_poly(x, 1, factor, axis=0)
    if target_len is not None:
        if y.shape[0] < target_len:
            y = np.vstack([y, np.zeros((target_len - y.shape[0], y.shape[1]))])
        y = y[:target_len]
    return y


def _compress_core(x: np.ndarray, sr: float, threshold_db: float, ratio: float,
                   attack_ms: float, release_ms: float, knee_db: float = 6.0) -> np.ndarray:
    env = _envelope(x, sr, attack_ms, release_ms)
    level_db = 20 * np.log10(env + EPS)
    over = level_db - threshold_db
    gain_db = np.zeros_like(level_db)
    soft = over > -knee_db / 2
    below = (over > -knee_db / 2) & (over <= knee_db / 2)
    if np.any(soft):
        g = np.zeros_like(level_db)
        hard = over > knee_db / 2
        g[hard] = -(over[hard] * (1 - 1 / ratio))
        if np.any(below):
            # quadratic soft knee (static curve)
            g[below] = -((over[below] + knee_db / 2) ** 2 / (2 * knee_db)) * (1 - 1 / ratio)
        gain_db = g
    gain = 10 ** (gain_db / 20.0)
    gain = _smoothed_gain(gain, sr, 1.0, release_ms * 0.5)
    return x * gain[:, None]


def _ms(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mid = (x[:, 0] + x[:, 1]) / 2
    side = (x[:, 0] - x[:, 1]) / 2
    return mid, side


def _from_ms(mid: np.ndarray, side: np.ndarray) -> np.ndarray:
    return np.stack([mid + side, mid - side], axis=1)


# ---------------------------------------------------------------------------
# processors
# ---------------------------------------------------------------------------
def p_tilt(x, sr, p):
    tilt = p["tilt_db"]
    if abs(tilt) < 1e-3:
        return x
    mid = p.get("pivot_hz", 700)
    y = _apply_sos(x, low_shelf(sr, mid / 2.2, -tilt / 2))
    y = _apply_sos(y, high_shelf(sr, mid * 3.2, tilt / 2))
    return y


def p_bell(x, sr, p):
    gain = p["gain_db"]
    if abs(gain) < 1e-6:
        return x
    return _apply_sos(x, peaking(sr, p.get("freq_hz", 1000), gain, max(0.2, p.get("q", 1.0))))


def p_hpf(x, sr, p):
    return _apply_sos(x, _hpf_sos(sr, p["cutoff_hz"], p.get("slope_db_oct", 18)))


def p_saturation(x, sr, p):
    drive = 10 ** (p["drive_db"] / 20.0)
    mix = p["mix"]
    asym = p.get("asymmetry", 0.0)
    up = _oversample(x, 4)
    y = np.tanh(drive * up + asym * drive * up ** 2)
    y = y / max(np.tanh(drive), EPS)
    y = _downsample(y, 4, len(x))
    return (1 - mix) * x + mix * y


def p_exciter(x, sr, p):
    band_hz = p["band_hz"]
    amount = p["amount"] / 100.0
    sos_bp = signal.butter(2, [max(200, band_hz - 1500) / (sr / 2), min(sr / 2 - 200, band_hz + 6000) / (sr / 2)],
                           btype="bandpass", output="sos")
    band = _apply_sos(x, sos_bp)
    up = _oversample(band, 4)
    harm = np.tanh(2.0 * up) - 0.5 * up
    harm = _downsample(harm, 4, len(x))
    return x + amount * 1.4 * harm


def p_transient(x, sr, p):
    attack_db, sustain_db = p["attack_db"], p["sustain_db"]
    peak = np.max(np.abs(x), axis=1)
    fast = _envelope(x, sr, 3.0, 8.0)
    slow = _envelope(x, sr, 30.0, 120.0)
    weight = np.clip((fast - slow) / (fast + EPS), 0, 1)
    g_db = weight * attack_db + (1 - weight) * sustain_db
    gain = 10 ** (g_db / 20.0)
    return x * gain[:, None]


def p_deesser(x, sr, p):
    freq = p["freq_hz"]
    sos_bp = signal.butter(2, [freq / (sr / 2), min(0.95, (freq + 5000) / (sr / 2))], btype="bandpass", output="sos")
    band = _apply_sos(x, sos_bp)
    env = _envelope(band, sr, 2.0, 40.0)
    level_db = 20 * np.log10(env + EPS)
    over = level_db - p["threshold_db"]
    gr_db = -np.clip(over, 0, 30) * (1 - 1 / p["ratio"])
    gain = 10 ** (gr_db / 20.0)
    gain = _smoothed_gain(gain, sr, 2.0, 40.0)
    return x - band + band * gain[:, None]


def p_compressor(x, sr, p):
    y = _compress_core(x, sr, p["threshold_db"], p["ratio"], p["attack_ms"],
                       p["release_ms"], p.get("knee_db", 6.0))
    y = y * 10 ** (p["makeup_db"] / 20.0)
    return y


def p_limiter(x, sr, p):
    ceiling = 10 ** (p["ceiling_db"] / 20.0)
    lookahead = max(1, int(round(p.get("lookahead_ms", 2.0) * 1e-3 * sr)))
    up = _oversample(x, 4)
    true_peak = np.max(np.abs(up), axis=1)
    gain = np.minimum(1.0, ceiling / (true_peak + EPS))
    # attack smoothing over the lookahead window, release per parameter
    g = _smoothed_gain(gain, sr * 4, p.get("lookahead_ms", 2.0), p.get("release_ms", 180.0))
    g = _downsample(g[:, None], 4, len(x))[:, 0]
    y = _delay(x, lookahead) * g[:, None]
    return np.clip(y, -ceiling, ceiling)


def p_clipper(x, sr, p):
    ceiling = 10 ** (p["ceiling_db"] / 20.0)
    drive = 10 ** (p["drive_db"] / 20.0)
    up = _oversample(x, 4)
    y = ceiling * np.tanh(drive * up / ceiling) / max(np.tanh(drive), EPS)
    return _downsample(y, 4, len(x))


def p_gate(x, sr, p):
    env = _envelope(x, sr, p["attack_ms"], p["release_ms"])
    level_db = 20 * np.log10(env + EPS)
    over = level_db - p["threshold_db"]
    # downward expansion below threshold, ratio applied to negative over
    atten_db = np.where(over < 0, over * (p["ratio"] - 1), 0.0)
    gain = 10 ** (np.clip(atten_db, -40, 0) / 20.0)
    gain = _smoothed_gain(gain, sr, p["attack_ms"], p["release_ms"])
    return x * gain[:, None]


def p_parallel_comp(x, sr, p):
    wet = _compress_core(x, sr, p["threshold_db"], p["ratio"], 8.0, 200.0)
    wet = wet * 10 ** (p["makeup_db"] / 20.0)
    return (1 - p["blend"]) * x + p["blend"] * wet


def p_multiband(x, sr, p):
    bands = [(20, 120, p["low_ratio"]), (120, 2500, p["mid_ratio"]), (2500, sr / 2 - 200, p["high_ratio"])]
    out = np.zeros_like(x)
    for lo, hi, ratio in bands:
        sos = signal.butter(4, [lo / (sr / 2), hi / (sr / 2)], btype="bandpass", output="sos")
        band = _apply_sos(x, sos)
        out += _compress_core(band, sr, p["threshold_db"], ratio, 8.0, 150.0)
    out = out * 10 ** (p["makeup_db"] / 20.0)
    return out


def p_upward(x, sr, p):
    env = _envelope(x, sr, 20.0, 200.0)
    level_db = 20 * np.log10(env + EPS)
    below = np.clip(p["threshold_db"] - level_db, 0, None)
    gain_db = np.minimum(p["max_gain_db"], below * (1 - 1 / p["ratio"]))
    gain = _smoothed_gain(10 ** (gain_db / 20.0), sr, 20.0, 200.0)
    return x * gain[:, None]


def p_duck(x, sr, p):
    sos_bp = signal.butter(2, [60 / (sr / 2), min(0.9, p["trigger_hz"] / (sr / 2))], btype="bandpass", output="sos")
    trig = np.max(np.abs(_apply_sos(x, sos_bp)), axis=1)
    trig = trig / (trig.max() + EPS)
    env = _envelope(trig[:, None], sr, 10.0, p["release_ms"])
    depth = abs(p["depth_db"])
    gain_db = -depth * np.clip(env * 2.0, 0, 1)
    gain = 10 ** (gain_db / 20.0)
    gain = _smoothed_gain(gain, sr, 10.0, p["release_ms"])
    return x * gain[:, None]


def p_width(x, sr, p):
    mid, side = _ms(x)
    width = p["width"]
    mono_hz = p.get("mono_below_hz", 120)
    if mono_hz > 0:
        low_side = _apply_sos(side[:, None], _lpf_sos(sr, mono_hz))[:, 0]
        side = side - low_side
    y = _from_ms(mid, side * width)
    return y


def p_haas(x, sr, p):
    mid, side = _ms(x)
    shift = p["delay_ms"] * 1e-3 * sr
    side_d = _fractional_shift(side[:, None], shift)[:, 0] * 10 ** (p["gain_db"] / 20.0)
    return _from_ms(mid, side_d)


def p_early(x, sr, p):
    predelay = int(p["predelay_ms"] * 1e-3 * sr)
    spread = p["spread"]
    rng = np.random.default_rng(7)
    taps = rng.uniform(0.6, 1.4, 6) * (0.012 + spread * 0.025) * sr
    ir = np.zeros(int(max(taps)) + predelay + 8)
    amp = 10 ** (p["level_db"] / 20.0)
    for i, t in enumerate(taps):
        ir[predelay + int(t)] = amp * (0.7 ** i) * (1 if i % 2 else -1)
    out = np.empty_like(x)
    for ch in range(2):
        out[:, ch] = signal.fftconvolve(x[:, ch], ir, mode="same")
    return x + out


def _make_ir(sr: float, decay_s: float, brightness: float, seed: int, density: float = 1.0) -> np.ndarray:
    n = int(decay_s * 1.35 * sr)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, n)
    t = np.arange(n) / sr
    env = np.exp(-t * (6.9 / max(0.05, decay_s)))
    ir = noise * env
    # brightness: blend low-passed and raw noise
    lp = _apply_sos(ir[:, None], _lpf_sos(sr, 1500 + brightness * 7000))[:, 0]
    hp = _apply_sos(ir[:, None], signal.butter(2, 120 / (sr / 2), btype="highpass", output="sos"))[:, 0]
    ir = brightness * hp + (1 - brightness) * lp
    ir[: int(0.004 * sr)] *= np.linspace(0, 1, int(0.004 * sr))
    return ir / (np.sqrt(np.sum(ir ** 2)) + EPS)


def _convolve_stereo(x: np.ndarray, ir_l: np.ndarray, ir_r: np.ndarray, wet: float, predelay: int) -> np.ndarray:
    w = np.empty_like(x)
    w[:, 0] = signal.fftconvolve(x[:, 0], ir_l, mode="full")[: len(x)]
    w[:, 1] = signal.fftconvolve(x[:, 1], ir_r, mode="full")[: len(x)]
    if predelay:
        w = _delay(w, predelay)
    return (1 - wet) * x + wet * w


def p_room(x, sr, p):
    decay = p["decay_s"]
    bright = 1.0 - p["damping"]
    ir_l = _make_ir(sr, decay, bright, seed=11)
    ir_r = _make_ir(sr, decay, bright, seed=23)
    predelay = int(p["predelay_ms"] * 1e-3 * sr)
    return _convolve_stereo(x, ir_l, ir_r, p["wet"], predelay)


def p_plate(x, sr, p):
    ir_l = _make_ir(sr, p["decay_s"], p["brightness"], seed=31)
    ir_r = _make_ir(sr, p["decay_s"], p["brightness"], seed=37)
    return _convolve_stereo(x, ir_l, ir_r, p["wet"], 0)


def p_panner(x, sr, p):
    az = np.deg2rad(p["azimuth_deg"])
    el = np.deg2rad(p["elevation_deg"])
    dist = max(0.25, p["distance_m"])
    # constant power pan, distance attenuation with 1/r law and a floor
    gl = np.cos(az / 2 + np.pi / 4 * np.sin(el)) * 0.7
    gr = np.sin(az / 2 + np.pi / 4 * np.sin(el)) * 0.7
    att = 1.0 / (1.0 + dist / 2.0)
    mono = (x[:, 0] + x[:, 1]) / 2
    return np.stack([mono * gl * att, mono * gr * att], axis=1)


def p_depth(x, sr, p):
    dist = p["distance_m"]
    delay_s = min(0.06, dist / 343.0 * 2)
    d = _delay(x, int(delay_s * sr))
    d = _apply_sos(d, _lpf_sos(sr, p["lowpass_hz"]))
    return (1 - p["mix"]) * x + p["mix"] * d


def p_monobass(x, sr, p):
    mid, side = _ms(x)
    low_side = _apply_sos(side[:, None], _lpf_sos(sr, p["freq_hz"]))[:, 0]
    return _from_ms(mid, side - low_side)


def p_passthrough(x, sr, p):
    return x


PROCESSORS = {
    "tilt": p_tilt,
    "bell": p_bell,
    "hpf": p_hpf,
    "saturation": p_saturation,
    "exciter": p_exciter,
    "transient": p_transient,
    "deesser": p_deesser,
    "compressor": p_compressor,
    "limiter": p_limiter,
    "clipper": p_clipper,
    "gate": p_gate,
    "parallel_comp": p_parallel_comp,
    "multiband": p_multiband,
    "upward": p_upward,
    "duck": p_duck,
    "width": p_width,
    "haas": p_haas,
    "early": p_early,
    "room": p_room,
    "plate": p_plate,
    "panner": p_panner,
    "depth": p_depth,
    "monobass": p_monobass,
    "passthrough": p_passthrough,
}


def render_node(x: np.ndarray, sr: float, spec, params: dict) -> np.ndarray:
    if getattr(spec, "backend", "native") == "plugin":
        from .plugin_host import render_with_binding
        return render_with_binding(spec.binding, to_stereo(x), int(sr), params)
    fn = PROCESSORS.get(spec.dsp)
    if fn is None:
        raise KeyError(f"no processor registered for dsp={spec.dsp!r} (module {spec.id})")
    return fn(to_stereo(x), sr, params)


def render_chain(x: np.ndarray, sr: float, chain, registry, plan=None,
                 collect_stage_peaks: bool = False):
    """Render a chain node by node.

    ``plan`` (a HeadroomPlan) supplies per-node trim / stage gain so that the
    audio that reaches the validator is exactly the audio the planner
    budgeted for.
    """
    y = to_stereo(x)
    peaks = []
    trims = {}
    if plan is not None:
        trims = {s.node_uid: (s.trim_db, s.stage_gain_db) for s in plan.stages}
    for node in chain.nodes:
        spec = registry[node.module_id]
        if node.bypass:
            peaks.append(20 * np.log10(np.max(np.abs(y)) + EPS))
            continue
        trim_db, stage_gain_db = trims.get(node.uid, (node.trim_db, 0.0))
        y = y * 10 ** (trim_db / 20.0)
        y = render_node(y, sr, spec, node.params)
        y = y * 10 ** (stage_gain_db / 20.0)
        if collect_stage_peaks:
            peaks.append(20 * np.log10(np.max(np.abs(y)) + EPS))
    if getattr(chain, "post_gain_db", 0.0):
        y = y * 10 ** (chain.post_gain_db / 20.0)
    return y, peaks
