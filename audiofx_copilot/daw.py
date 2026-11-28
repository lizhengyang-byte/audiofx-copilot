"""DAW project interchange (roadmap item 4).

Two exporters with deliberately different fidelity levels:

* **Reaper ``.RPP``** — plain-text project with track folders per bus, audio
  items referencing the exported stem/mix WAVs and per-track volume/pan.  FX
  topology is written to a sidecar ``<name>.audiofx.json`` because Reaper VST
  entries need the plugin's own 32-bit identifier; inventing one would create a
  project that silently loads nothing.
* **Ableton ``.als``** — gzipped XML Live-set skeleton with audio tracks and
  clip slots.  It carries arrangement, not device chains; Live may ask to
  re-save the set.  The sidecar remains authoritative for the chain.

Both exporters are deterministic and are covered by round-trip parsers in the
test suite.  See ``docs/DAW_INTEROP.md`` for the exact boundary.
"""

from __future__ import annotations

import gzip
import json
import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional

from .project import Project


def _fmt(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))


def _sidecar(project: Project, path: Path) -> Path:
    data = {"format": "audiofx-copilot-project", "version": "0.4",
            "project": project.to_dict(),
            "note": "FX topology sidecar; DAW files carry arrangement/levels only."}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _stem_path(project: Project, track_id: str, audio_dir: Optional[Path], suffix: str) -> Path:
    base = audio_dir or Path("stems")
    return (base / f"{track_id}{suffix}").resolve()


def export_reaper(project: Project, out_path: str | Path,
                  audio_dir: Optional[str | Path] = None,
                  mix_path: Optional[str | Path] = None) -> Path:
    """Write a Reaper 7 ``.RPP`` with bus folders, tracks, items and levels."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio_dir = Path(audio_dir) if audio_dir else out_path.parent / "stems"
    if mix_path:
        mix = Path(mix_path).resolve()
    else:
        mix = (out_path.parent / "mix.wav").resolve()

    lines: List[str] = [
        '<REAPER_PROJECT 0.1 "7.0" 200',
        '  RIPPLE 0',
        f'  SAMPLERATE {project.sample_rate} 0 0',
        f'  PROJECT_NAME "{_esc(project.name)}"',
        '  <PROJNOTES',
        f'    |AudioFX Copilot · {_esc(project.name)}',
        f'    |FX 拓扑见同名 .audiofx.json；本工程只承载轨道、电平与音频摆放。',
        '  >',
    ]

    for bus in project.buses:
        bus_id = f"{{AFX-{uuid.uuid5(uuid.NAMESPACE_URL, project.name + bus.id).hex[:8]}}}"
        lines += [
            '  <TRACK',
            f'    TRACKID {bus_id}',
            f'    NAME "{_esc(bus.name)} (bus)"',
            '    PEAKCOL 16576',
            f'    VOLPAN {_fmt(10 ** (bus.input_gain_db / 20))} 0 1 -1',
            '    MUTESOLO 0 0 0',
            '    IPHASE 0',
            '    PLAYOFFS 0 1',
            '    ISBUS 1 1',
            '    BUSCOMP 0 0 0 0 0',
            '    SHOWINMIX 1 0.67 0.5 1 0.5 0 0 0',
            '    FIXEDLANES 9 0 0 0 0',
            '  >',
        ]
        for track in project.tracks:
            if (track.bus or project.buses[0].id) != bus.id:
                continue
            stem = (Path(track.audio_path).resolve() if track.audio_path
                    else _stem_path(project, track.id, audio_dir, ".wav"))
            gl, gr = _pan_gains(track.pan)
            lines += [
                '  <TRACK',
                f'    TRACKID {_guid(project.name + track.id)}',
                f'    NAME "{_esc(track.name)}"',
                '    PEAKCOL 16576',
                f'    VOLPAN {_fmt(10 ** (track.gain_db / 20))} 0 {_fmt(gl)} {_fmt(gr)}',
                '    MUTESOLO 0 0 0',
                '    IPHASE 0',
                '    PLAYOFFS 0 1',
                '    ISBUS 0 0',
                '    BUSCOMP 0 0 0 0 0',
                '    SHOWINMIX 1 0.67 0.5 1 0.5 0 0 0',
                '    <ITEM',
                '      POSITION 0',
                f'      LENGTH {_fmt(project.seconds)}',
                '      SNAP 0 0 0',
                f'      NAME "{_esc(track.name)} item"',
                f'      VOLPAN 1 0 1 -1',
                f'      SOFFS 0 {_fmt(project.seconds)}',
                '      <SOURCE WAVE',
                f'        FILE "{_esc(str(stem))}"',
                '      >',
                '    >',
                '    <NOTES',
                f'      |chain: {" -> ".join(n.module_id for n in track.chain.nodes)}',
                f'      |sends: {", ".join(s.name for s in track.sends) or "none"}',
                '    >',
                '  >',
            ]
        lines += [
            '  <TRACK',
            f'    TRACKID {_guid(project.name + bus.id + "end")}',
            '    NAME ""',
            '    PEAKCOL 16576',
            '    VOLPAN 1 0 1 -1',
            '    MUTESOLO 1 0 0',
            '    ISBUS 2 -1',
            '  >',
        ]

    lines += [
        '  <TRACK',
        f'    TRACKID {_guid(project.name + "mix")}',
        '    NAME "MIX (print)"',
        '    PEAKCOL 16576',
        '    VOLPAN 1 0 1 -1',
        '    MUTESOLO 0 0 0',
        '    ISBUS 0 0',
        '    <ITEM',
        '      POSITION 0',
        f'      LENGTH {_fmt(project.seconds)}',
        f'      NAME "mix"',
        '      <SOURCE WAVE',
        f'        FILE "{_esc(str(mix))}"',
        '      >',
        '    >',
        '  >',
        '>',
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _sidecar(project, out_path.with_suffix(".audiofx.json"))
    return out_path


def export_ableton(project: Project, out_path: str | Path,
                   audio_dir: Optional[str | Path] = None,
                   mix_path: Optional[str | Path] = None) -> Path:
    """Write a gzipped ``.als`` Live-set skeleton (tracks + clip slots)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio_dir = Path(audio_dir) if audio_dir else out_path.parent / "stems"
    mix = Path(mix_path).resolve() if mix_path else (out_path.parent / "mix.wav").resolve()

    root = ET.Element("Ableton", {
        "MajorVersion": "5", "MinorVersion": "11.0", "SchemaChangeCount": "3",
        "Creator": "AudioFX Copilot", "Revision": "1"})
    live = ET.SubElement(root, "LiveSet")
    tracks = ET.SubElement(live, "Tracks")
    for i, track in enumerate(project.tracks):
        at = ET.SubElement(tracks, "AudioTrack", {"Id": str(i)})
        name = ET.SubElement(at, "Name")
        ET.SubElement(name, "EffectiveName", {"Value": track.name})
        ET.SubElement(at, "ColorIndex", {"Value": str(i % 6)})
        slots = ET.SubElement(at, "ClipSlotList")
        slot = ET.SubElement(slots, "ClipSlot", {"Id": "0"})
        value = ET.SubElement(slot, "Value")
        clip = ET.SubElement(value, "AudioClip", {"Id": "0"})
        cname = ET.SubElement(clip, "Name")
        ET.SubElement(cname, "Value", {"Value": track.name})
        src = (Path(track.audio_path).resolve() if track.audio_path
               else _stem_path(project, track.id, audio_dir, ".wav"))
        ET.SubElement(clip, "SourceFile", {"Value": str(src)})
        ET.SubElement(clip, "StartTime", {"Value": "0"})
        ET.SubElement(clip, "EndTime", {"Value": _fmt(project.seconds)})
        # A minimal arrangement block keeps the track discoverable in Session view.
        ET.SubElement(at, "TrackGroup", {"Value": track.bus or project.buses[0].id})
        ET.SubElement(at, "Volume", {"Value": _fmt(10 ** (track.gain_db / 20))})
    master = ET.SubElement(live, "MasterTrack")
    mname = ET.SubElement(master, "Name")
    ET.SubElement(mname, "EffectiveName", {"Value": "Master"})
    ET.SubElement(master, "ReferenceFile", {"Value": str(mix)})
    ET.SubElement(live, "ProjectName", {"Value": project.name})

    out_path.write_bytes(gzip.compress(ET.tostring(root, encoding="utf-8"), mtime=0))
    _sidecar(project, out_path.with_suffix(".audiofx.json"))
    return out_path


def _pan_gains(pan: float) -> tuple[float, float]:
    import math
    import numpy as np
    pan = float(np.clip(pan, -1.0, 1.0))
    theta = (pan + 1.0) * math.pi / 4.0
    return float(math.cos(theta) * math.sqrt(2)), float(math.sin(theta) * math.sqrt(2))


def _esc(text: str) -> str:
    return str(text).replace('"', "'").replace("\n", " ")


def _guid(seed: str) -> str:
    h = uuid.uuid5(uuid.NAMESPACE_URL, seed).hex.upper()
    return "{" + "-".join([h[:8], h[8:12], h[12:16], h[16:20], h[20:32]]) + "}"


def parse_reaper(path: str | Path) -> Dict[str, object]:
    """Small round-trip parser used by tests and audits (not a full RPP parser)."""
    text = Path(path).read_text(encoding="utf-8")
    tracks = re.findall(r'NAME "([^"]*)"', text)
    items = re.findall(r'FILE "([^"]*)"', text)
    return {"tracks": [t for t in tracks if t], "files": items, "items": items,
            "has_project_notes": "<PROJNOTES" in text,
            "has_folder_bus": "ISBUS 1 1" in text}


def parse_ableton(path: str | Path) -> Dict[str, object]:
    raw = gzip.decompress(Path(path).read_bytes())
    root = ET.fromstring(raw)
    names = [e.get("Value") for e in root.iter("EffectiveName")]
    files = [e.get("Value") for e in root.iter("SourceFile")]
    return {"root": root.tag, "tracks": [n for n in names if n and n != "Master"],
            "files": files}


def export_daw(project: Project, fmt: str, out_path: str | Path,
               audio_dir: Optional[str | Path] = None,
               mix_path: Optional[str | Path] = None) -> Path:
    fmt = fmt.lower()
    if fmt in ("rpp", "reaper"):
        return export_reaper(project, out_path, audio_dir, mix_path)
    if fmt in ("als", "ableton"):
        return export_ableton(project, out_path, audio_dir, mix_path)
    raise ValueError(f"unsupported DAW format {fmt!r}; use rpp or als")
