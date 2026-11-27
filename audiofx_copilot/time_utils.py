"""Tiny time helper (kept separate so tests can freeze it if needed)."""

from __future__ import annotations

import datetime as _dt


def stamp_now() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
