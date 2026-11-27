"""Reference module library: 8 timbre + 8 dynamics + 8 spatial modules.

The numbers are engineering estimates for the bundled reference DSP, calibrated
so that head-room budgeting behaves like a real console/DAW rack:

* ``peak_gain_db``   static worst-case gain at default settings
* ``crest_delta_db`` how much the module raises the crest factor (alignment risk)
* ``noise_floor_db`` noise the algorithm adds (reverb tails, saturation grit)
* ``latency_ms``     algorithmic latency
* ``headroom_credit_db`` how much it can *reduce* peak (HPF, limiter, de-esser)

Any third-party rack can be described with the same manifest schema and loaded
with :func:`load_manifest` - the planner and validator never hard-code module
identities.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List

from .models import ModuleSpec, ParamSpec, AXES


def _p(key, label, minimum, maximum, default, unit="", curve="linear", hint=""):
    return ParamSpec(key, label, minimum, maximum, default, unit, curve, hint)


MODULES: Dict[str, ModuleSpec] = {}


def _register(spec: ModuleSpec) -> None:
    MODULES[spec.id] = spec


# ---------------------------------------------------------------------------
# 音色 / Timbre
# ---------------------------------------------------------------------------
_register(ModuleSpec(
    id="timbre.tilt", name="整体倾斜EQ", name_en="Spectral Tilt EQ",
    axis="timbre", family="tone-shaping",
    summary="以 700 Hz 为支点整体倾斜频谱，快速改变冷暖倾向。",
    params=[_p("tilt_db", "倾斜量", -6, 6, 0, "dB", hint="负=偏暗，正=偏亮"),
            _p("pivot_hz", "支点频率", 300, 1200, 700, "Hz", "log")],
    peak_gain_db=0.0, crest_delta_db=0.0, latency_ms=0.0, dsp="tilt",
    tags=["linear", "broadcast"],
))

_register(ModuleSpec(
    id="timbre.presence", name="临场感提升", name_en="Presence Lift",
    axis="timbre", family="tone-shaping",
    summary="3.5 kHz 钟形增益，提高人声/主体的存在感，过量会带来齿音风险。",
    params=[_p("gain_db", "提升量", 0, 6, 2.5, "dB"),
            _p("freq_hz", "中心频率", 2000, 6000, 3500, "Hz", "log"),
            _p("q", "Q 值", 0.5, 1.6, 0.9)],
    peak_gain_db=6.0, crest_delta_db=0.3, latency_ms=0.0, dsp="bell",
    tags=["linear", "vocal"],
))

_register(ModuleSpec(
    id="timbre.lowcut", name="低频切除", name_en="Low Cut / HPF",
    axis="timbre", family="tone-shaping",
    summary="切除无用低频，既清理音色也直接回收峰值余量。",
    params=[_p("cutoff_hz", "截止频率", 20, 120, 45, "Hz", "log"),
            _p("slope_db_oct", "斜率", 12, 24, 18, "dB/oct")],
    peak_gain_db=0.0, crest_delta_db=0.0, headroom_credit_db=1.8,
    latency_ms=0.0, dsp="hpf", tags=["linear", "headroom-credit"],
))

_register(ModuleSpec(
    id="timbre.saturation", name="磁带饱和", name_en="Tape Saturation",
    axis="timbre", family="nonlinear-color",
    summary="tanh 软饱和生成偶次谐波，增加密度；需要 4x 过采样配合余量。",
    params=[_p("drive_db", "驱动量", 0, 12, 4, "dB"),
            _p("mix", "混合比", 0, 1, 0.35),
            _p("asymmetry", "非对称量", 0, 0.3, 0.08)],
    peak_gain_db=4.0, crest_delta_db=1.2, noise_floor_db=-72.0,
    latency_ms=0.0, nonlinear=True, oversample_required=True,
    dsp="saturation", tags=["nonlinear", "needs-oversampling"],
))

_register(ModuleSpec(
    id="timbre.exciter", name="谐波激励", name_en="Harmonic Exciter",
    axis="timbre", family="nonlinear-color",
    summary="高频带整流生成谐波，补足空气感，过量会产生嘶嘶噪声。",
    params=[_p("amount", "强度", 0, 100, 35, "%"),
            _p("band_hz", "作用频带", 2000, 8000, 4000, "Hz", "log")],
    peak_gain_db=2.0, crest_delta_db=0.9, noise_floor_db=-78.0,
    latency_ms=0.0, nonlinear=True, oversample_required=True,
    dsp="exciter", tags=["nonlinear", "air"],
))

_register(ModuleSpec(
    id="timbre.transient", name="瞬态塑形", name_en="Transient Designer",
    axis="timbre", family="envelope-color",
    summary="分离攻击/持续段分别加减，改变「硬度」而不改静态电平。",
    params=[_p("attack_db", "攻击段", -4, 6, 1.5, "dB"),
            _p("sustain_db", "持续段", -6, 3, -1, "dB")],
    peak_gain_db=3.0, crest_delta_db=1.8, latency_ms=0.0,
    dsp="transient", tags=["envelope", "crest-risk"],
))

_register(ModuleSpec(
    id="timbre.deesser", name="动态去齿音", name_en="Dynamic De-esser",
    axis="timbre", family="dynamic-tone",
    summary="6 kHz 以上按包络衰减，抑制齿音并小幅回收峰值。",
    params=[_p("threshold_db", "阈值", -45, -12, -28, "dBFS"),
            _p("ratio", "比率", 1.5, 6, 3),
            _p("freq_hz", "起始频率", 4500, 8000, 6000, "Hz", "log")],
    peak_gain_db=0.0, crest_delta_db=-0.4, headroom_credit_db=0.6,
    latency_ms=1.5, dsp="deesser", tags=["vocal", "headroom-credit"],
))

_register(ModuleSpec(
    id="timbre.body", name="腔体共鸣", name_en="Body Resonator",
    axis="timbre", family="tone-shaping",
    summary="150-350 Hz 共振提升，给声音「体积」，过量会造成浑浊。",
    params=[_p("gain_db", "提升量", 0, 4, 1.5, "dB"),
            _p("freq_hz", "共振频率", 150, 350, 220, "Hz", "log"),
            _p("q", "Q 值", 0.6, 2.0, 1.1)],
    peak_gain_db=4.0, crest_delta_db=0.0, latency_ms=0.0, dsp="bell",
    tags=["linear", "vocal"],
))


# ---------------------------------------------------------------------------
# 动态 / Dynamics
# ---------------------------------------------------------------------------
_register(ModuleSpec(
    id="dynamics.compressor", name="母线压缩", name_en="Bus Compressor",
    axis="dynamics", family="gain-control",
    summary="峰值/RMS 压缩控制整体起伏，需为 makeup 预留静态增益余量。",
    params=[_p("threshold_db", "阈值", -36, 0, -18, "dBFS"),
            _p("ratio", "比率", 1.5, 6, 3),
            _p("attack_ms", "攻击", 2, 50, 12, "ms", "log"),
            _p("release_ms", "释放", 80, 800, 220, "ms", "log"),
            _p("makeup_db", "补偿增益", 0, 12, 3, "dB"),
            _p("knee_db", "软拐点", 0, 12, 6, "dB")],
    peak_gain_db=3.0, crest_delta_db=-2.0, noise_floor_db=-90.0,
    latency_ms=0.0, dsp="compressor", tags=["gain-control", "crest-reduce"],
))

_register(ModuleSpec(
    id="dynamics.limiter", name="真峰值限制器", name_en="True Peak Limiter",
    axis="dynamics", family="gain-control",
    summary="4x 过采样真峰值限制，保证输出不超过天花板。",
    params=[_p("ceiling_db", "天花板", -3, 0, -1.0, "dBTP"),
            _p("release_ms", "释放", 40, 600, 180, "ms", "log"),
            _p("lookahead_ms", "前瞻", 0.5, 5, 2.0, "ms")],
    peak_gain_db=0.0, crest_delta_db=-1.5, headroom_credit_db=2.0,
    latency_ms=2.0, nonlinear=False, oversample_required=True,
    dsp="limiter", tags=["safety", "true-peak"],
))

_register(ModuleSpec(
    id="dynamics.clipper", name="软削波", name_en="Soft Clipper",
    axis="dynamics", family="nonlinear-limit",
    summary="硬性控制峰值的饱和级，效率高但失真上升快，属高风险链路末端。",
    params=[_p("drive_db", "驱动量", 0, 9, 3, "dB"),
            _p("ceiling_db", "上限", -6, 0, -1.5, "dBFS")],
    peak_gain_db=0.0, crest_delta_db=-2.5, noise_floor_db=-70.0,
    latency_ms=0.0, nonlinear=True, oversample_required=True,
    dsp="clipper", tags=["nonlinear", "high-risk"],
))

_register(ModuleSpec(
    id="dynamics.gate", name="扩展/门限", name_en="Expander / Gate",
    axis="dynamics", family="gain-control",
    summary="压低底噪与尾音，低于阈值的信号按比率衰减。",
    params=[_p("threshold_db", "阈值", -60, -20, -42, "dBFS"),
            _p("ratio", "比率", 1.2, 4, 2),
            _p("attack_ms", "攻击", 1, 30, 8, "ms", "log"),
            _p("release_ms", "释放", 60, 500, 200, "ms", "log")],
    peak_gain_db=0.0, crest_delta_db=0.4, noise_floor_db=-6.0,
    latency_ms=0.5, dsp="gate", tags=["noise", "gain-control"],
))

_register(ModuleSpec(
    id="dynamics.parallel", name="并行压缩", name_en="Parallel Compressor",
    axis="dynamics", family="gain-control",
    summary="重压支路与干声混合，提升低电平细节而控制峰值。",
    params=[_p("threshold_db", "阈值", -40, -6, -24, "dBFS"),
            _p("ratio", "比率", 2, 10, 6),
            _p("blend", "混合比", 0, 1, 0.3),
            _p("makeup_db", "支路补偿", 0, 12, 6, "dB")],
    peak_gain_db=3.0, crest_delta_db=-1.2, noise_floor_db=-84.0,
    latency_ms=0.0, dsp="parallel_comp", tags=["gain-control", "loudness"],
))

_register(ModuleSpec(
    id="dynamics.multiband", name="三频段压缩", name_en="3-Band Multiband Comp",
    axis="dynamics", family="gain-control",
    summary="120 Hz / 2.5 kHz 分频后分带压缩，精准控制低频冲击与中频密度。",
    params=[_p("low_ratio", "低频比率", 1.5, 6, 3),
            _p("mid_ratio", "中频比率", 1.5, 6, 2.5),
            _p("high_ratio", "高频比率", 1.5, 6, 2),
            _p("threshold_db", "阈值", -36, -6, -20, "dBFS"),
            _p("makeup_db", "补偿增益", 0, 9, 2, "dB")],
    peak_gain_db=2.0, crest_delta_db=-1.8, noise_floor_db=-88.0,
    latency_ms=1.2, dsp="multiband", tags=["gain-control", "crest-reduce"],
))

_register(ModuleSpec(
    id="dynamics.upward", name="上行压缩", name_en="Upward Compressor",
    axis="dynamics", family="gain-control",
    summary="抬升低电平内容，增加「在场感」，同时抬升底噪，需谨慎配余量。",
    params=[_p("threshold_db", "阈值", -50, -10, -34, "dBFS"),
            _p("ratio", "比率", 1.2, 3, 1.8),
            _p("max_gain_db", "最大提升", 0, 12, 6, "dB")],
    peak_gain_db=6.0, crest_delta_db=-0.6, noise_floor_db=-20.0,
    latency_ms=0.0, dsp="upward", tags=["noise-risk", "loudness"],
))

_register(ModuleSpec(
    id="dynamics.duck", name="侧链闪避", name_en="Sidechain Ducking",
    axis="dynamics", family="gain-control",
    summary="由外部/内置触发信号压低电平，用于人声压过音乐的场景。",
    params=[_p("depth_db", "深度", -18, -2, -8, "dB"),
            _p("release_ms", "释放", 120, 1200, 400, "ms", "log"),
            _p("trigger_hz", "触发频带", 80, 400, 200, "Hz", "log")],
    peak_gain_db=0.0, crest_delta_db=0.6, headroom_credit_db=0.3,
    latency_ms=0.0, dsp="duck", tags=["podcast", "gain-control"],
))


# ---------------------------------------------------------------------------
# 空间 / Spatial
# ---------------------------------------------------------------------------
_register(ModuleSpec(
    id="spatial.width", name="中侧扩展", name_en="Mid/Side Widener",
    axis="spatial", family="stereo-image",
    summary="放大侧信号拓宽声场，低频单声道化保护兼容性。",
    params=[_p("width", "宽度", 0.5, 2.0, 1.25),
            _p("mono_below_hz", "低频单声道化", 0, 300, 120, "Hz", "log")],
    peak_gain_db=2.0, crest_delta_db=-0.2, mono_risk=0.8,
    latency_ms=0.0, dsp="width", tags=["stereo", "mono-risk"],
))

_register(ModuleSpec(
    id="spatial.haas", name="哈斯延迟", name_en="Haas Delay",
    axis="spatial", family="stereo-image",
    summary="侧声道 5-30 ms 延迟制造方向感，对单声道兼容影响最大。",
    params=[_p("delay_ms", "延迟", 3, 30, 12, "ms"),
            _p("gain_db", "侧声道增益", -12, 0, -4, "dB")],
    peak_gain_db=0.0, crest_delta_db=0.5, mono_risk=0.9,
    latency_ms=12.0, dsp="haas", tags=["stereo", "mono-risk", "latency"],
))

_register(ModuleSpec(
    id="spatial.early", name="早期反射簇", name_en="Early Reflection Cluster",
    axis="spatial", family="reverb",
    summary="预延迟后的离散反射，建立房间尺度感，成本低于完整混响。",
    params=[_p("predelay_ms", "预延迟", 5, 60, 18, "ms"),
            _p("level_db", "电平", -30, -6, -16, "dB"),
            _p("spread", "扩散", 0, 1, 0.5)],
    peak_gain_db=-6.0, crest_delta_db=0.8, noise_floor_db=-60.0,
    latency_ms=18.0, dsp="early", mono_risk=0.4, tags=["space", "cheap"],
))

_register(ModuleSpec(
    id="spatial.room", name="算法房间混响", name_en="Algorithmic Room Reverb",
    axis="spatial", family="reverb",
    summary="短混响建立空间归属，湿声会抬升噪声底与持续段电平。",
    params=[_p("decay_s", "衰减时间", 0.2, 2.5, 0.8, "s", "log"),
            _p("predelay_ms", "预延迟", 0, 60, 12, "ms"),
            _p("damping", "高频阻尼", 0, 1, 0.45),
            _p("wet", "湿声比例", 0, 1, 0.22)],
    peak_gain_db=-3.0, crest_delta_db=0.5, noise_floor_db=-48.0,
    latency_ms=12.0, dsp="room", mono_risk=0.2, cpu_cost=2.0, tags=["space"],
))

_register(ModuleSpec(
    id="spatial.plate", name="板式混响", name_en="Plate Reverb",
    axis="spatial", family="reverb",
    summary="高密度板式混响，适合人声与流行制作，湿声能量集中在中高频。",
    params=[_p("decay_s", "衰减时间", 0.3, 3.0, 1.2, "s", "log"),
            _p("brightness", "亮度", 0, 1, 0.6),
            _p("wet", "湿声比例", 0, 1, 0.18)],
    peak_gain_db=-4.0, crest_delta_db=0.4, noise_floor_db=-46.0,
    latency_ms=0.0, dsp="plate", mono_risk=0.3, cpu_cost=2.5, tags=["vocal", "space"],
))

_register(ModuleSpec(
    id="spatial.panner", name="对象声像", name_en="Object Panner",
    axis="spatial", family="positioning",
    summary="等功率声像与距离衰减，把单声道源放到指定方位。",
    params=[_p("azimuth_deg", "方位角", -90, 90, 15, "°"),
            _p("distance_m", "距离", 0.5, 6, 1.5, "m"),
            _p("elevation_deg", "仰角", -30, 30, 0, "°")],
    peak_gain_db=1.0, crest_delta_db=0.0, latency_ms=0.0, dsp="panner",
    tags=["positioning"],
))

_register(ModuleSpec(
    id="spatial.depth", name="距离空气吸收", name_en="Distance / Air Absorption",
    axis="spatial", family="positioning",
    summary="远距离低通与延迟，制造纵深；会增加延迟并压暗高频。",
    params=[_p("distance_m", "距离", 0.5, 20, 3, "m", "log"),
            _p("mix", "混合比", 0, 1, 0.3),
            _p("lowpass_hz", "低通", 3000, 18000, 9000, "Hz", "log")],
    peak_gain_db=-1.0, crest_delta_db=0.2, noise_floor_db=-80.0,
    latency_ms=6.0, dsp="depth", tags=["depth", "latency"],
))

_register(ModuleSpec(
    id="spatial.monobass", name="低频单声道锚定", name_en="Bass Mono Anchor",
    axis="spatial", family="compatibility",
    summary="强制低频中置，提升单声道兼容度，是拓宽类模块的安全搭档。",
    params=[_p("freq_hz", "处理频率", 60, 200, 120, "Hz", "log"),
            _p("slope_db_oct", "过渡斜率", 6, 24, 12, "dB/oct")],
    peak_gain_db=0.0, crest_delta_db=-0.3, headroom_credit_db=0.4,
    latency_ms=0.0, dsp="monobass", tags=["compatibility", "headroom-credit"],
))


ENERGY_HINTS = {
    "timbre": ["timbre.tilt", "timbre.presence", "timbre.saturation", "timbre.body"],
    "dynamics": ["dynamics.compressor", "dynamics.parallel", "dynamics.limiter"],
    "spatial": ["spatial.width", "spatial.room", "spatial.plate", "spatial.depth"],
}


def registry() -> Dict[str, ModuleSpec]:
    """All reference modules keyed by id."""
    return dict(MODULES)


def by_axis(axis: str) -> List[ModuleSpec]:
    if axis not in AXES:
        raise ValueError(f"unknown axis {axis!r}, expected one of {AXES}")
    return sorted([m for m in MODULES.values() if m.axis == axis], key=lambda m: m.id)


def find(query: str) -> List[ModuleSpec]:
    q = query.strip().lower()
    out = []
    for m in MODULES.values():
        blob = f"{m.id} {m.name} {m.name_en} {' '.join(m.tags)}".lower()
        if q in blob:
            out.append(m)
    return out


def load_manifest(path: str | Path) -> Dict[str, ModuleSpec]:
    """Load an external module manifest (JSON list of module objects).

    The schema matches :meth:`ModuleSpec.to_dict`; ``params`` may omit
    ``label``/``hint``.  External modules are merged into the reference
    registry under their own ids.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items: Iterable[dict] = data.get("modules", data) if isinstance(data, dict) else data
    loaded: Dict[str, ModuleSpec] = {}
    for item in items:
        params = [ParamSpec(
            key=p["key"],
            label=p.get("label", p["key"]),
            minimum=float(p["minimum"]),
            maximum=float(p["maximum"]),
            default=float(p["default"]),
            unit=p.get("unit", ""),
            curve=p.get("curve", "linear"),
            hint=p.get("hint", ""),
        ) for p in item["params"]]
        spec = ModuleSpec(
            id=item["id"], name=item.get("name", item["id"]),
            name_en=item.get("name_en", item["id"]),
            axis=item["axis"], family=item.get("family", "external"),
            summary=item.get("summary", ""), params=params,
            peak_gain_db=float(item.get("peak_gain_db", 0)),
            crest_delta_db=float(item.get("crest_delta_db", 0)),
            noise_floor_db=float(item.get("noise_floor_db", 0)),
            latency_ms=float(item.get("latency_ms", 0)),
            nonlinear=bool(item.get("nonlinear", False)),
            oversample_required=bool(item.get("oversample_required", False)),
            headroom_credit_db=float(item.get("headroom_credit_db", 0)),
            mono_risk=float(item.get("mono_risk", 0)),
            cpu_cost=float(item.get("cpu_cost", 1)),
            dsp=item.get("dsp", "passthrough"),
            tags=item.get("tags", []),
        )
        MODULES[spec.id] = spec
        loaded[spec.id] = spec
    return loaded
