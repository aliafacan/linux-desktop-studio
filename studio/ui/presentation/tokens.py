"""Scale-aware local palette and type roles (GTK CSS points)."""

from __future__ import annotations

PALETTES = {
    "dark": {
        "background": "#171A20", "sidebar": "#20242C", "surface": "#242A33",
        "raised": "#2C333E", "border": "#353C46", "text": "#F1F4F8",
        "secondary": "#AAB5C3", "muted": "#929FAF", "accent": "#83B4F5",
        "selected": "#304565", "on_accent": "#171A20", "knob": "#F1F4F8", "success": "#78D2A3", "warning": "#E8BC70", "danger": "#F28D92",
        "chart_grid": "#414A57", "chart_axis": "#AAB5C3",
    },
    "light": {
        "background": "#F4F6F9", "sidebar": "#E9EDF3", "surface": "#FFFFFF",
        "raised": "#F8FAFD", "border": "#DCE2EA", "text": "#1E2937",
        "secondary": "#526174", "muted": "#64748B", "accent": "#2465BF",
        "selected": "#DCEBFC", "on_accent": "#FFFFFF", "knob": "#FFFFFF", "success": "#23794F", "warning": "#956414", "danger": "#BA3D49",
        "chart_grid": "#C6D0DC", "chart_axis": "#526174",
    },
}

TYPE_ROLES = {"page_title": 21, "metric": 27, "card_title": 13, "section": 13,
              "body": 10.75, "secondary": 10, "technical": 9.5}


def css_variables(mode: str) -> str:
    palette = PALETTES["dark" if mode == "dark" else "light"]
    return "\n".join(f"@define-color ds_{key} {value};" for key, value in palette.items())
