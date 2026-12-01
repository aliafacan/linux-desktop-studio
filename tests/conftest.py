"""Pytest configuration ensuring vendored zorin_ui is importable in clean checkouts."""

from __future__ import annotations

from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parent.parent
_VENDOR = _ROOT / "vendor"
if _VENDOR.is_dir():
    try:
        import zorin_ui  # noqa: F401
    except ImportError:
        sys.path.insert(0, str(_VENDOR))
