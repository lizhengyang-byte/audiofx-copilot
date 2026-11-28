"""Roadmap coverage: plugin measurement, multi-track projects, statistics, DAW export."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from audiofx_copilot.daw import export_ableton, export_reaper, parse_ableton, parse_reaper
from audiofx_copilot.dsp import render_chain
from audiofx_copilot.models import Chain, Node
from audiofx_copilot.plugin_host import (MeasuredProfile, PluginBinding, PluginHostUnavailable,
                                         host_status, measure_renderer, spec_from_binding)
from audiofx_copilot.project import (build_template, load_project, project_from_dict,
                                     render_project, save_project, template_names,
                                     write_project_outputs)
from audiofx_copilot.stats import analyze, parse_data, preference_matrix


# --------------------------------------------------------------------- plugin
def _fake_plugin(x: np.ndarray, params: dict) -> np.ndarray:
    gain = float(params.get("gain", 2.0))
    y = np.asarray(x, dtype=np.float64)[:, :2] * gain
    y = np.roll(y, 5, axis=0)
    y[:5] = 0.0
    return y + 1e-5


def test_host_status_reports_without_faking() -> None:
    st = host_status()
    assert isinstance(st.available, bool)
    assert st.formats


def test_measure_renderer_derives_plugin_metadata() -> None:
    measured = measure_renderer(_fake_plugin, sr=48000, params={"gain": 2.0}, seconds=1.0)
    assert measured.peak_gain_db == pytest.approx(6.02, abs=1.5)
    assert measured.latency_ms == pytest.approx(5 / 48000 * 1000, abs=0.05)
    assert measured.noise_floor_db == pytest.approx(-100.0, abs=2.0)
    assert measured.thd_pct < 1.0
    assert measured.nonlinear is False


def test_spec_from_binding_is_renderable_and_carries_measurement() -> None:
    binding = PluginBinding.from_dict({
        "path": "/tmp/vendor_eq.vst3", "plugin_name": "Vendor EQ", "axis": "timbre",
        "params": [{"key": "gain", "minimum": 0, "maximum": 4, "default": 2}],
    })
    measured = measure_renderer(_fake_plugin, params={"gain": 2.0}, seconds=1.0)
    spec = spec_from_binding(binding, measured)
    assert spec.backend == "plugin"
    assert spec.dsp == "plugin"
    assert spec.id.startswith("plugin.")
    assert spec.binding["measured"]["peak_gain_db"] == pytest.approx(6.02, abs=1.5)
    assert spec.param("gain").default == 2.0


def test_plugin_backend_dispatches_through_render_chain(monkeypatch) -> None:
    binding = PluginBinding.from_dict({"path": "/tmp/fake.vst3", "id": "plugin.fake",
                                      "params": [{"key": "gain", "default": 2.0}]})
    measured = measure_renderer(_fake_plugin, params={"gain": 2.0}, seconds=0.5)
    spec = spec_from_binding(binding, measured)
    monkeypatch.setattr("audiofx_copilot.plugin_host.render_with_binding",
                        lambda b, x, sr, params=None: _fake_plugin(x, params or {"gain": 2.0}))
    reg = {spec.id: spec}
    chain = Chain("plugin", [Node("p1", spec.id, {"gain": 2.0})])
    out, _ = render_chain(np.ones((64, 2)) * 0.1, 48000, chain, reg)
    assert np.max(np.abs(out)) > 0.2


def test_measure_binding_without_host_raises() -> None:
    from audiofx_copilot.plugin_host import measure_binding
    if host_status().available:
        pytest.skip("pedalboard installed; failure path not exercised")
    with pytest.raises(PluginHostUnavailable):
        measure_binding(PluginBinding.from_dict({"path": "/tmp/nope.vst3"}))


# -------------------------------------------------------------------- project
@pytest.mark.parametrize("name", template_names())
def test_templates_render_and_pass_gate(name: str) -> None:
    project = build_template(name, seconds=1.5)
    result = render_project(project)
    assert result.validation.passed, [c.key for c in result.validation.failures()]
    assert result.validation.metrics.values["true_peak_db"] <= -1.0
    assert result.validation.metrics.values["headroom_db"] >= 2.0
    assert len(result.track_renders) == len(project.tracks)


def test_parallel_send_is_mixed_on_the_same_stem() -> None:
    project = build_template("parallel-vocal", seconds=1.5)
    result = render_project(project)
    track = project.tracks[0]
    assert len(track.sends) == 1
    assert result.track_renders[0].sends[0]["mix"] == 0.6
    assert result.track_renders[0].sends[0]["plan"]["reserved_db"] is not None


def test_project_json_round_trip(tmp_path: Path) -> None:
    project = build_template("podcast", seconds=1.0)
    path = save_project(project, tmp_path / "project.json")
    loaded = load_project(path)
    assert loaded.name == project.name
    assert [t.id for t in loaded.tracks] == [t.id for t in project.tracks]
    assert [b.id for b in loaded.buses] == [b.id for b in project.buses]
    assert loaded.tracks[0].sends == []


def test_project_rejects_unknown_module() -> None:
    data = {"name": "bad", "tracks": [{"id": "t", "chain": {"nodes": [{"module_id": "nope"}]}}],
            "buses": [{"id": "b", "chain": {"nodes": [{"module_id": "dynamics.limiter"}]}}]}
    with pytest.raises(KeyError):
        project_from_dict(data)


def test_project_outputs_write_stems_and_report(tmp_path: Path) -> None:
    result = render_project(build_template("music", seconds=1.0))
    paths = write_project_outputs(result, tmp_path)
    assert Path(paths["mix"]).exists()
    assert (Path(paths["run_dir"]) / "stems" / "drums.wav").exists()
    md = Path(paths["markdown"]).read_text(encoding="utf-8")
    assert "并联发送" in md and "客观验证" in md


# ---------------------------------------------------------------------- stats
def _panel(base: dict[str, float], listeners: int = 8) -> dict:
    data = {"candidates": {}, "factors": {}}
    for i in range(listeners):
        li = f"L{i}"
        data["factors"][li] = {"condition": "headphones" if i < listeners // 2 else "speaker"}
    rng = np.random.default_rng(3)
    for cid, mean in base.items():
        scores = {}
        for i in range(listeners):
            li = f"L{i}"
            jitter = rng.normal(0, 0.25)
            scores[li] = {k: float(np.clip(round(mean + jitter, 1), 1, 5))
                          for k in ("timbre_naturalness", "dynamic_expressiveness",
                                    "spatial_coherence", "artifact_absence", "usefulness")}
        data["candidates"][cid] = {"scores": scores}
    return data


def test_bradley_terry_recovers_preference_order() -> None:
    data = _panel({"a": 4.4, "b": 3.7, "c": 3.0})
    result = analyze(data, bootstrap=120)
    by_id = {d["candidate"]: d for d in result["descriptives"]}
    assert by_id["a"]["strength"] > by_id["b"]["strength"] > by_id["c"]["strength"]
    assert by_id["a"]["rank_probability"] >= 0.9


def test_anova_detects_candidate_and_ignores_condition() -> None:
    data = _panel({"a": 4.4, "b": 3.7, "c": 3.0})
    result = analyze(data, bootstrap=50)
    terms = {t["term"]: t for t in result["anova"]["terms"]}
    assert terms["candidate"]["p"] < 0.05
    assert terms["condition"]["p"] > 0.05
    assert 0.0 <= terms["candidate"]["partial_eta_sq"] <= 1.0


def test_preference_matrix_ignores_ties() -> None:
    overall = [{"candidate": "a", "listener": "L", "score": 4.0},
               {"candidate": "b", "listener": "L", "score": 4.0},
               {"candidate": "c", "listener": "L", "score": 3.0}]
    wins = preference_matrix(overall, ["a", "b", "c"])
    assert wins.sum() == 2  # a>c and b>c, a-b tie dropped


def test_tidy_rows_schema() -> None:
    rows = {"rows": [
        {"candidate": "a", "listener": "L1", "dimension": "usefulness", "score": 4, "condition": "hp"},
        {"candidate": "a", "listener": "L2", "dimension": "usefulness", "score": 5, "condition": "hp"},
        {"candidate": "b", "listener": "L1", "dimension": "usefulness", "score": 3, "condition": "hp"},
        {"candidate": "b", "listener": "L2", "dimension": "usefulness", "score": 4, "condition": "hp"},
    ]}
    tidy = parse_data(rows)
    assert tidy.candidates == ["a", "b"]
    assert "condition" in tidy.factors


# ------------------------------------------------------------------------ daw
@pytest.mark.parametrize("fmt,parser", [("rpp", parse_reaper), ("als", parse_ableton)])
def test_daw_round_trip(tmp_path: Path, fmt: str, parser) -> None:
    project = build_template("music", seconds=1.0)
    mix = tmp_path / "mix.wav"
    mix.write_bytes(b"")
    target = tmp_path / f"music.{fmt}"
    (export_reaper if fmt == "rpp" else export_ableton)(
        project, target, audio_dir=tmp_path / "stems", mix_path=mix)
    parsed = parser(target)
    assert {"Drums", "Bass", "Vocal"}.issubset(set(parsed["tracks"]))
    assert all(str(f).endswith(".wav") for f in parsed["files"])
    sidecar = json.loads(target.with_suffix(".audiofx.json").read_text(encoding="utf-8"))
    assert sidecar["format"] == "audiofx-copilot-project"
    assert len(sidecar["project"]["tracks"]) == 3


def test_reaper_uses_folder_buses(tmp_path: Path) -> None:
    project = build_template("podcast", seconds=1.0)
    target = export_reaper(project, tmp_path / "podcast.rpp", audio_dir=tmp_path / "stems")
    parsed = parse_reaper(target)
    assert parsed["has_folder_bus"] is True
    assert parsed["has_project_notes"] is True
