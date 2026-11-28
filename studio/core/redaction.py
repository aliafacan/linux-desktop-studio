"""Sensitive data masking for logs, history, and diagnostics exports."""

from __future__ import annotations

import re

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s\"']+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password|passwd|secret|token|api_key)\s*[:=]\s*[^\s,;\"']+"), r"\1=[REDACTED]"),
    (re.compile(r"echo\s+['\"]?[^'\"]+['\"]?\s*\|\s*sudo\s+-S"), "echo [REDACTED] | sudo -S"),
)


def redact_sensitive_text(text: str) -> str:
    """Mask common secrets and credentials before persisting or exporting text."""
    result = text or ""
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result
