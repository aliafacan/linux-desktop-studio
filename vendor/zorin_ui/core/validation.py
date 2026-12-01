from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

from .tokens import repository_root

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PALETTE_ROLES = {
    "background", "surface", "surfaceRaised", "textPrimary", "textSecondary", "border",
    "actionPrimary", "onActionPrimary", "focus", "success", "warning", "error",
}


def relative_luminance(color: str) -> float:
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    bright, dark = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


def validate_semantic(document: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if document.get("schemaVersion") != 1:
        errors.append("schemaVersion must be 1")
    for mode in ("light", "dark"):
        palette = document.get("color", {}).get(mode, {})
        missing = PALETTE_ROLES - palette.keys()
        unknown = palette.keys() - PALETTE_ROLES
        if missing:
            errors.append(f"{mode}: missing roles: {', '.join(sorted(missing))}")
        if unknown:
            errors.append(f"{mode}: unknown roles: {', '.join(sorted(unknown))}")
        for role, value in palette.items():
            if not isinstance(value, str) or not HEX.fullmatch(value):
                errors.append(f"{mode}.{role}: expected #RRGGBB")
        if not missing and all(isinstance(value, str) and HEX.fullmatch(value) for value in palette.values()):
            for foreground, background, label in (
                ("textPrimary", "background", "primary text/background"),
                ("textSecondary", "background", "secondary text/background"),
                ("onActionPrimary", "actionPrimary", "action label/accent"),
            ):
                if contrast_ratio(palette[foreground], palette[background]) < 4.5:
                    errors.append(f"{mode}: {label} contrast is below 4.5:1")
    for group in ("spacing", "radius"):
        for key, value in document.get(group, {}).items():
            if not isinstance(value, (int, float)) or value < 0:
                errors.append(f"{group}.{key}: expected non-negative number")
    return errors


def validate_tree(root: Path) -> list[str]:
    token_root = root / "tokens"
    semantic = json.loads((token_root / "semantic.json").read_text(encoding="utf-8"))
    errors = validate_semantic(semantic)
    for path in sorted((token_root / "brands").glob("*.json")):
        brand = json.loads(path.read_text(encoding="utf-8"))
        if brand.get("id") != path.stem:
            errors.append(f"{path.name}: id must match filename")
        for mode in ("light", "dark"):
            value = brand.get("accent", {}).get(mode)
            if not isinstance(value, str) or not HEX.fullmatch(value):
                errors.append(f"{path.name}: accent.{mode} must be #RRGGBB")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Zorin UI Kit tokens")
    parser.add_argument("--root", type=Path, default=repository_root())
    args = parser.parse_args(argv)
    errors = validate_tree(args.root)
    if errors:
        print("Token validation failed:")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print("Token validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

