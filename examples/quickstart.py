"""Minimal programmatic walk-through of the whole loop.

    python examples/quickstart.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audiofx_copilot import Pipeline, registry
from audiofx_copilot.perceive import GateViolation, evaluate, simulate_panel
from audiofx_copilot.report import write_report

pipe = Pipeline()
intent = "温暖、人声自然、动态克制，声场稍宽但单声道安全"
profile, signal, candidates = pipe.design(intent, stem="vocal", seconds=3.0)

print(f"意图特征: {profile.summary}\n")
for c in candidates:
    print(f"[{c.candidate_id}] {c.chain.name}")
    for n in c.chain.nodes:
        print(f"    {n.module_id:22s} {n.params}  前置修整 {n.trim_db:+.2f} dB")
    print(f"    预算峰值 {c.headroom.predicted_peak_dbfs:+.2f} dBFS · "
          f"修整 {c.headroom.total_trim_db:+.2f} dB · 风险 {c.headroom.risk}\n")

# 1) 客观验证（含必要的自动修正）
for c in candidates:
    pipe.validate(c, signal)
    print(f"{c.candidate_id}: passed={c.validation.passed} "
          f"peak={c.validation.metrics.values['true_peak_db']:.2f} dBTP "
          f"adjustments={len(c.adjustments)}")

# 2) 只有通过者才能听评
passed = [c for c in candidates if c.validation.passed]
for c in passed:
    pipe.listen(c, panel=simulate_panel(c), simulated=True)

# 3) 故意展示门控：对未通过候选调用 listen 会抛异常
failed = [c for c in candidates if not c.validation.passed]
if failed:
    try:
        pipe.listen(failed[0], panel=simulate_panel(failed[0]))
    except GateViolation as exc:
        print(f"\n门控生效：{exc}")

# 4) 报告
out = Path("runs/quickstart")
paths = write_report(pipe.run(intent, "vocal", 3.0, simulated=True, output_dir=str(out)),
                     registry(), out)
print(f"\n报告: {paths['markdown']}")
print(f"HTML: {paths['html']}")
