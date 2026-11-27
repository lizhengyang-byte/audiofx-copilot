"""Build the committed demo reports under docs/demo/.

    python scripts/build_demo.py

Produces, for each scenario: Markdown + HTML report, figures, and a session
JSON.  Audio previews are intentionally not committed (see .gitignore).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audiofx_copilot.modules import registry
from audiofx_copilot.pipeline import Pipeline
from audiofx_copilot.report import write_report

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo"

SCENARIOS = [
    {
        "slug": "cinematic-drums",
        "title": "电影感鼓组 · 宽声场且有冲击力",
        "intent": "电影感、宽声场、低频有冲击力，允许风格化处理",
        "stem": "drums",
        "seconds": 4.0,
    },
    {
        "slug": "warm-vocal",
        "title": "温暖人声 · 动态克制且单声道安全",
        "intent": "温暖、人声自然、动态克制，声场稍宽但要保证单声道安全",
        "stem": "full_mix",
        "seconds": 4.0,
    },
    {
        "slug": "podcast-lowlatency",
        "title": "播客 · 干净通透且低延迟",
        "intent": "播客、干净、通透、低延迟、单声道优先",
        "stem": "vocal",
        "seconds": 3.0,
    },
]


def main() -> None:
    if DEMO.exists():
        shutil.rmtree(DEMO)
    DEMO.mkdir(parents=True, exist_ok=True)
    index = ["# AudioFX Copilot 演示报告", "",
             "> 以下报告由 `python scripts/build_demo.py` 自动生成，听评为**模拟面板**，仅演示门控流程。", ""]

    for sc in SCENARIOS:
        pipe = Pipeline()
        session = pipe.run(sc["intent"], sc["stem"], sc["seconds"],
                           simulated=True, output_dir=str(DEMO / sc["slug"]))
        paths = write_report(session, registry(), DEMO / sc["slug"], name="report")
        rec = session.recommended
        (DEMO / sc["slug"] / "session.json").write_text(
            json.dumps(session.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

        index += [f"## {sc['title']}", "",
                  f"- 意图：`{sc['intent']}`",
                  f"- 测试信号：`{sc['stem']}` {sc['seconds']:g}s，源峰值 {session.source_peak_dbfs:.2f} dBFS",
                  f"- 推荐：`{rec.candidate_id}`（{rec.chain.name.split('·')[0].strip()}）" if rec
                  else "- 推荐：无（本轮无候选通过验证）",
                  f"- 报告：[Markdown]({sc['slug']}/report.md) · [HTML]({sc['slug']}/report.html)",
                  f"- 候选通过率：{sum(1 for c in session.candidates if c.validation and c.validation.passed)}/{len(session.candidates)}",
                  ""]
        if rec:
            m = rec.validation.metrics.values
            index += [f"  - 真峰值 {m['true_peak_db']:.2f} dBTP · 余量 {m['headroom_db']:.1f} dB · "
                      f"THD {m['thd_pct']:.2f}% · 延迟 {m['latency_ms']:.1f} ms · "
                      f"听评 {rec.perceptual.overall:.2f}/5", ""]
        print(f"[{sc['slug']}] recommended={rec.candidate_id if rec else None} "
              f"report={paths['markdown']}")

    (DEMO / "README.md").write_text("\n".join(index), encoding="utf-8")
    print(f"index → {DEMO / 'README.md'}")


if __name__ == "__main__":
    main()
