"""Export all Feishu project docs to Markdown under ``docs/feishu/``.

The Feishu folder is the online mirror; this script pulls the docx exports back
into GitHub so the repository always contains the current Feishu text. It uses
the ``lark-cli`` logged-in user session and the tokens recorded in
``docs/feishu/FEISHU_MANIFEST.json``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIRROR = ROOT / "docs" / "feishu"
MANIFEST = MIRROR / "FEISHU_MANIFEST.json"


def export_doc(title: str, url: str, file_name: str) -> None:
    cmd = [
        "lark-cli", "drive", "+export",
        "--url", url,
        "--file-extension", "markdown",
        "--file-name", file_name,
        "--output-dir", str(MIRROR),
        "--overwrite",
        "--as", "user",
    ]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"export failed for {title}: {proc.stderr or proc.stdout}")
    payload = proc.stdout[proc.stdout.find("{"):]
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"cannot parse export result for {title}: {exc}\n{proc.stdout}")
    if not data.get("ok"):
        raise SystemExit(f"export rejected for {title}: {proc.stdout}")
    path = Path(data["data"]["saved_path"])
    print(f"exported {title} -> {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")


def main() -> None:
    meta = json.loads(MANIFEST.read_text(encoding="utf-8"))
    main_doc = meta["main_document"]
    export_doc(main_doc["title"], main_doc["url"], Path(main_doc["exported_file"]).name)
    time.sleep(2)
    for item in meta["documents"]:
        export_doc(item["title"], item["url"], Path(item["exported_file"]).name)
        time.sleep(2)
    # Feishu export rewrites a relative link to a fake root host.
    for md in MIRROR.glob("*.md"):
        text = md.read_text(encoding="utf-8")
        text = text.replace("](" + "https://EXTERNAL_CATALOG.md)", "](../EXTERNAL_CATALOG.md)")
        md.write_text(text, encoding="utf-8")
    print(f"synced {1 + len(meta['documents'])} Feishu docs into {MIRROR}")


if __name__ == "__main__":
    main()
