"""Build the roadmap demo bundle under docs/demo/.

- multi-track project render + report
- Reaper .rpp and Ableton .als exports (+ sidecar)
- listening-panel statistics
- plugin host status snapshot
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from audiofx_copilot.daw import export_daw
from audiofx_copilot.plugin_host import host_status
from audiofx_copilot.project import build_template, render_project, save_project, write_project_outputs
from audiofx_copilot.stats import analyze

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo" / "music-project"


def panel() -> dict:
    rows = []
    for listener, offset in [("L1", 0.4), ("L2", 0.1), ("L3", -0.2), ("L4", 0.3),
                             ("L5", 0.0), ("L6", -0.1), ("L7", 0.2), ("L8", 0.05)]:
        for candidate, base in [("cand-a", 4.4), ("cand-b", 3.7), ("cand-c", 3.0)]:
            for condition, shift in [("headphones", 0.1), ("speaker", -0.1)]:
                rows.append({"listener": listener, "candidate": candidate, "dimension": "overall",
                             "condition": condition, "score": round(base + offset + shift, 2)})
    return {"rows": rows}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    project = build_template("music", seconds=4.0)
    save_project(project, OUT / "project-source.json")
    result = render_project(project)

    tmp = OUT / "_tmp"
    paths = write_project_outputs(result, tmp)
    run_dir = Path(paths["run_dir"])
    for name in ("mix.wav", "dry_mix.wav", "project.json", "report.md"):
        shutil.copy2(run_dir / name, OUT / name)
    stems = OUT / "stems"
    if stems.exists():
        shutil.rmtree(stems)
    shutil.copytree(run_dir / "stems", stems)
    shutil.rmtree(tmp)

    mix = OUT / "mix.wav"
    for fmt in ("rpp", "als"):
        export_daw(project, fmt, OUT / f"music.{fmt}", audio_dir=stems, mix_path=mix)

    stats = analyze(panel(), bootstrap=500)
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "plugin-status.json").write_text(
        json.dumps(host_status().to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"wrote {OUT}")
    print(f"passed={result.validation.passed} true_peak={result.validation.metrics.values['true_peak_db']:.2f}")
    print("top candidate:", stats["descriptives"][0]["candidate"], stats["descriptives"][0]["rank_probability"])


if __name__ == "__main__":
    main()
