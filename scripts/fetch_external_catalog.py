"""Fetch the full PiPedal LV2 catalog used by ``audiofx catalog``.

The repository ships a 4-entry real sample so tests and the UI work offline.
Run this script once to download the complete 75-plugin JSON; the file is
gitignored and validated against the same schema before it is used.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audiofx_copilot.external import CATALOG_PATH, load_pipedal_catalog  # noqa: E402

URL = "https://raw.githubusercontent.com/rerdavies/pipedal/main/vite/public/var/uiplugins.json"


def main() -> None:
    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "audiofx-copilot/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if not isinstance(raw, list):
        raise SystemExit("unexpected response: PiPedal catalog is not a JSON array")
    CATALOG_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    catalog = load_pipedal_catalog(CATALOG_PATH)
    summary = catalog.summary()
    print(f"wrote {CATALOG_PATH} · {summary['total']} plugins · "
          f"{summary['with_controls']} with controls · license {catalog.source.get('license')}")


if __name__ == "__main__":
    main()
