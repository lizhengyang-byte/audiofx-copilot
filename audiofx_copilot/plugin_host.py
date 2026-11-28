"""Offline VST3/AU measurement adapter (roadmap item 1).

The adapter does **not** invent plugin metadata.  It loads a real plugin through
an offline host, renders deterministic probes through the plugin itself, and
derives the numbers the head-room planner consumes:

* static peak gain      -> impulse / program peak ratio
* crest-factor change   -> crest(out) - crest(in)
* added noise floor     -> RMS of the rendered digital-silence tail
* latency               -> impulse peak position
* THD+N                 -> 1 kHz sine probe
* mono risk             -> L/R correlation on decorrelated stereo noise

Only after that measurement is a :class:`~audiofx_copilot.models.ModuleSpec`
created.  If no host (``pedalboard``) or no plugin is available, the call fails
with :class:`PluginHostUnavailable`; there is no fallback that fabricates
plugin numbers.

Usage::

    audiofx plugin status
    audiofx plugin measure examples/vst3_binding.json --out measured.json
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np

from .models import ModuleSpec, ParamSpec
from .signals import SR, sine
from .validate import crest_db, rms_db, sample_peak_db, stereo_correlation, thd_pct, true_peak_db

Renderer = Callable[[np.ndarray, Dict[str, float]], np.ndarray]


class PluginHostUnavailable(RuntimeError):
    """Raised when no offline plugin host or plugin binary is available."""


class PluginBindingError(ValueError):
    """Raised for malformed or incomplete plugin bindings."""


@dataclass
class HostStatus:
    available: bool
    backend: str
    platform: str
    formats: List[str]
    detail: str
    version: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "available": self.available,
            "backend": self.backend,
            "platform": self.platform,
            "formats": self.formats,
            "detail": self.detail,
            "version": self.version,
        }


def host_status() -> HostStatus:
    """Report whether a real offline plugin host is usable on this machine."""
    plat = platform.system()
    formats = []
    if plat == "Darwin":
        formats = ["AU", "VST3"]
    elif plat in ("Linux", "Windows"):
        formats = ["VST3"]
    if importlib.util.find_spec("pedalboard") is None:
        return HostStatus(False, "pedalboard", plat, formats,
                          "未安装 pedalboard；运行 `pip install -e \".[plugins]\"` 后可用")
    import pedalboard  # type: ignore
    return HostStatus(True, "pedalboard", plat, formats,
                      "pedalboard 已安装，可离线加载 VST3/AU", getattr(pedalboard, "__version__", ""))


@dataclass
class PluginBinding:
    path: str
    plugin_name: Optional[str] = None
    axis: str = "timbre"
    module_id: Optional[str] = None
    display_name: Optional[str] = None
    family: str = "external"
    summary: str = ""
    params: List[Dict[str, object]] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    host: str = "pedalboard"

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "PluginBinding":
        if not data.get("path"):
            raise PluginBindingError("plugin binding needs a `path`")
        return cls(
            path=str(data["path"]),
            plugin_name=(str(data["plugin_name"]) if data.get("plugin_name") else None),
            axis=str(data.get("axis", "timbre")),
            module_id=(str(data["id"]) if data.get("id") else None),
            display_name=(str(data["name"]) if data.get("name") else None),
            family=str(data.get("family", "external")),
            summary=str(data.get("summary", "")),
            params=list(data.get("params") or []),
            tags=list(data.get("tags") or []),
            host=str(data.get("host", "pedalboard")),
        )

    @classmethod
    def load(cls, path: str | Path) -> "PluginBinding":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> Dict[str, object]:
        return {
            "path": self.path,
            "plugin_name": self.plugin_name,
            "axis": self.axis,
            "id": self.module_id,
            "name": self.display_name,
            "family": self.family,
            "summary": self.summary,
            "params": self.params,
            "tags": self.tags,
            "host": self.host,
        }

    def defaults(self) -> Dict[str, float]:
        return {str(p["key"]): float(p.get("default", 0.0)) for p in self.params}


def _ensure_stereo(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x[:, :2]


@dataclass
class MeasuredProfile:
    peak_gain_db: float
    crest_delta_db: float
    noise_floor_db: float
    latency_ms: float
    thd_pct: float
    mono_risk: float
    nonlinear: bool
    probes: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "peak_gain_db": round(self.peak_gain_db, 2),
            "crest_delta_db": round(self.crest_delta_db, 2),
            "noise_floor_db": round(self.noise_floor_db, 2),
            "latency_ms": round(self.latency_ms, 2),
            "thd_pct": round(self.thd_pct, 3),
            "mono_risk": round(self.mono_risk, 2),
            "nonlinear": self.nonlinear,
            "probes": {k: round(v, 3) for k, v in self.probes.items()},
        }


def measure_renderer(renderer: Renderer, sr: int = SR, params: Optional[Dict[str, float]] = None,
                     seconds: float = 2.0, seed: int = 7) -> MeasuredProfile:
    """Measure a plugin purely through its rendered output.

    ``renderer`` receives ``(stereo_array, params)`` and returns the processed
    stereo array.  This is the only place where plugin numbers are produced,
    which makes it testable with a deterministic fake plugin.
    """
    rng = np.random.default_rng(seed)
    p = dict(params or {})
    n = int(seconds * sr)
    t = np.arange(n) / sr

    # --- program probe: peak gain + crest change ---------------------------
    prog = rng.normal(0, 1, size=(n, 2))
    prog /= max(1e-9, np.max(np.abs(prog)))
    prog *= 10 ** (-12 / 20)
    out = _ensure_stereo(renderer(prog, p))
    out = out[:n]
    peak_gain = sample_peak_db(out) - sample_peak_db(prog)
    crest_delta = crest_db(out) - crest_db(prog)

    # --- silence probe: added noise floor ----------------------------------
    silence = np.zeros((int(1.0 * sr), 2))
    noise_out = _ensure_stereo(renderer(silence, p))
    noise_floor = rms_db(noise_out)
    if noise_floor < -120:
        noise_floor = -120.0

    # --- impulse probe: latency --------------------------------------------
    imp_len = int(0.5 * sr)
    impulse = np.zeros((imp_len, 2))
    impulse[100, 0] = 0.5
    imp_out = _ensure_stereo(renderer(impulse, p))[:imp_len]
    peak_idx = int(np.argmax(np.abs(imp_out[:, 0])))
    latency_ms = max(0.0, (peak_idx - 100) / sr * 1000.0)

    # --- sine probe: THD+N -------------------------------------------------
    probe = sine(1000.0, 1.0, -18.0, sr)
    sine_out = _ensure_stereo(renderer(probe, p))[: len(probe)]
    harmonic = thd_pct(probe, sine_out, sr)

    # --- decorrelated stereo probe: mono risk ------------------------------
    left = rng.normal(0, 1, size=(int(0.5 * sr), 1))
    right = np.roll(left, 97, axis=0)
    stereo = np.concatenate([left, right], axis=1) * 10 ** (-12 / 20)
    st_out = _ensure_stereo(renderer(stereo, p))[: len(stereo)]
    corr = stereo_correlation(st_out)
    mono_risk = float(np.clip(1.0 - (corr + 1.0) / 2.0, 0.0, 1.0))

    nonlinear = bool(harmonic > 0.5 or crest_delta > 0.8)
    return MeasuredProfile(
        peak_gain_db=float(peak_gain),
        crest_delta_db=float(crest_delta),
        noise_floor_db=float(noise_floor),
        latency_ms=float(latency_ms),
        thd_pct=float(harmonic),
        mono_risk=mono_risk,
        nonlinear=nonlinear,
        probes={"true_peak_out_db": true_peak_db(out, sr), "program_seconds": seconds},
    )


def pedalboard_renderer(binding: PluginBinding, sr: int = SR) -> Renderer:
    """Create a renderer backed by a real VST3/AU plugin via pedalboard."""
    status = host_status()
    if not status.available:
        raise PluginHostUnavailable(status.detail)
    if not Path(binding.path).exists():
        raise PluginHostUnavailable(f"插件文件不存在：{binding.path}")

    from pedalboard import load_plugin  # type: ignore

    try:
        plugin = (load_plugin(binding.path, plugin_name=binding.plugin_name)
                  if binding.plugin_name else load_plugin(binding.path))
    except Exception as exc:  # pragma: no cover - depends on host/plugin
        raise PluginHostUnavailable(f"无法加载插件 {binding.path}：{exc}") from exc

    def render(x: np.ndarray, params: Dict[str, float]) -> np.ndarray:
        for key, value in params.items():
            if hasattr(plugin, key):
                setattr(plugin, key, float(value))
        audio = np.ascontiguousarray(_ensure_stereo(x).T.astype(np.float32))
        try:
            processed = plugin.process(audio, sample_rate=sr)
        except TypeError:
            processed = plugin.process(audio)
        out = np.asarray(processed, dtype=np.float64).T
        return _ensure_stereo(out)

    return render


def _slug(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug[:32] or "plugin"


def spec_from_binding(binding: PluginBinding, measured: MeasuredProfile) -> ModuleSpec:
    """Build a renderable ModuleSpec from a real measurement."""
    digest = hashlib.sha1(
        json.dumps(binding.to_dict(), sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:8]
    module_id = binding.module_id or f"plugin.{_slug(Path(binding.path).stem)}.{digest}"
    name = binding.display_name or binding.plugin_name or Path(binding.path).stem
    params: List[ParamSpec] = []
    for item in binding.params:
        key = str(item["key"])
        params.append(ParamSpec(
            key=key,
            label=str(item.get("label", key)),
            minimum=float(item.get("minimum", 0.0)),
            maximum=float(item.get("maximum", 1.0)),
            default=float(item.get("default", 0.0)),
            unit=str(item.get("unit", "")),
            curve=str(item.get("curve", "linear")),
            hint=str(item.get("hint", "")),
        ))
    binding_dict = binding.to_dict()
    binding_dict["measured"] = measured.to_dict()
    return ModuleSpec(
        id=module_id,
        name=name,
        name_en=name,
        axis=binding.axis,
        family=binding.family,
        summary=binding.summary or "真实插件（实测元数据）",
        params=params,
        peak_gain_db=round(measured.peak_gain_db, 2),
        crest_delta_db=round(measured.crest_delta_db, 2),
        noise_floor_db=round(measured.noise_floor_db, 2),
        latency_ms=round(measured.latency_ms, 2),
        nonlinear=measured.nonlinear,
        oversample_required=measured.nonlinear,
        headroom_credit_db=0.0,
        mono_risk=round(measured.mono_risk, 2),
        cpu_cost=2.0,
        dsp="plugin",
        tags=list(binding.tags) + ["measured", "external"],
        backend="plugin",
        binding=binding_dict,
    )


def measure_binding(binding: PluginBinding, sr: int = SR) -> ModuleSpec:
    """Load a real plugin, measure it, and return the bound ModuleSpec."""
    renderer = pedalboard_renderer(binding, sr=sr)
    measured = measure_renderer(renderer, sr=sr, params=binding.defaults())
    return spec_from_binding(binding, measured)


def render_with_binding(binding: Dict[str, object], x: np.ndarray, sr: int,
                        params: Optional[Dict[str, float]] = None) -> np.ndarray:
    """Render through a bound plugin. Used by ``dsp.render_node``."""
    b = PluginBinding.from_dict(binding)
    renderer = pedalboard_renderer(b, sr=sr)
    return renderer(x, params or b.defaults())
