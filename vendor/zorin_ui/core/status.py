"""Toolkit-neutral semantic status contract shared by GTK3 and GTK4 adapters."""

from __future__ import annotations

from typing import Literal

from zorin_ui.core.tokens import Mode, load_tokens

StatusRole = Literal["info", "success", "warning", "error"]

STATUS_ROLES: tuple[StatusRole, ...] = ("info", "success", "warning", "error")

STATUS_ICONS: dict[StatusRole, str] = {
    "info": "dialog-information-symbolic",
    "success": "emblem-default-symbolic",
    "warning": "dialog-warning-symbolic",
    "error": "dialog-error-symbolic",
}

STATUS_ROLE_LABELS: dict[str, dict[StatusRole, str]] = {
    "tr": {
        "info": "Bilgi",
        "success": "Başarılı",
        "warning": "Uyarı",
        "error": "Hata",
    },
    "en": {
        "info": "Info",
        "success": "Success",
        "warning": "Warning",
        "error": "Error",
    },
}


def normalize_status_role(role: str) -> StatusRole:
    if role not in STATUS_ROLES:
        raise ValueError(f"Unknown status role: {role}")
    return role  # type: ignore[return-value]


def status_role_label(role: str, language: str = "tr") -> str:
    resolved = normalize_status_role(role)
    lang = "tr" if language == "tr" else "en"
    return STATUS_ROLE_LABELS[lang][resolved]


def status_colors(role: str, *, brand: str = "default", mode: Mode = "light") -> dict[str, str]:
    resolved = normalize_status_role(role)
    palette = load_tokens(brand).palette(mode)
    fg_key = {
        "info": "actionPrimary",
        "success": "success",
        "warning": "warning",
        "error": "error",
    }[resolved]
    return {
        "foreground": palette[fg_key],
        "text": palette["textPrimary"],
        "muted": palette["textSecondary"],
        "border": palette["border"],
        "surface": palette["surface"],
    }
