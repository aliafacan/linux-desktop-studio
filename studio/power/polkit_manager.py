"""Scoped Polkit rule manager for active, local, authorized users."""

from __future__ import annotations

from dataclasses import dataclass
import getpass
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

POLKIT_RULE_PATH = Path("/etc/polkit-1/rules.d/85-zorin-desktop-studio-hibernate.rules")
_USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]*\$?$")


@dataclass(frozen=True)
class PolkitRuleStatus:
    installed: bool
    path: str
    allows_hibernate: bool
    allows_hybrid_sleep: bool
    allows_suspend_then_hibernate: bool
    content: str = ""


def build_polkit_rule(
    username: str | None = None,
    *,
    allow_hibernate: bool = True,
    allow_hybrid_sleep: bool = True,
    allow_suspend_then_hibernate: bool = True,
) -> str:
    """Build a strict Polkit rule restricted to active, local, authorized users."""
    user = (username or getpass.getuser()).strip()
    if not _USERNAME_RE.match(user):
        raise ValueError(f"Invalid username for Polkit rule: {user!r}")

    actions: list[str] = []
    if allow_hibernate:
        actions.extend(
            [
                "org.freedesktop.login1.hibernate",
                "org.freedesktop.login1.hibernate-multiple-sessions",
            ]
        )
    if allow_hybrid_sleep:
        actions.extend(
            [
                "org.freedesktop.login1.hibernate",
                "org.freedesktop.login1.suspend",
            ]
        )
    if allow_suspend_then_hibernate:
        actions.extend(
            [
                "org.freedesktop.login1.hibernate",
                "org.freedesktop.login1.suspend",
                "org.freedesktop.login1.suspend-then-hibernate",
            ]
        )
    unique_actions = sorted(set(actions))
    if not unique_actions:
        raise ValueError("At least one power action must be selected.")

    action_list_js = ",\n        ".join(f'"{a}"' for a in unique_actions)
    return (
        "// Managed by Zorin Desktop Studio — active, local, authorized user only\n"
        "polkit.addRule(function(action, subject) {\n"
        "    var allowedActions = [\n"
        f"        {action_list_js}\n"
        "    ];\n"
        "    if (allowedActions.indexOf(action.id) !== -1 &&\n"
        "        subject.active &&\n"
        "        subject.local &&\n"
        f'        subject.user === "{user}" &&\n'
        '        (subject.isInGroup("sudo") || subject.isInGroup("adm") || subject.isInGroup("wheel"))) {\n'
        "        return polkit.Result.YES;\n"
        "    }\n"
        "});\n"
    )


def get_polkit_rule_status(rule_path: Path = POLKIT_RULE_PATH) -> PolkitRuleStatus:
    try:
        exists = rule_path.is_file()
    except OSError:
        exists = False
    if not exists:
        return PolkitRuleStatus(
            installed=False,
            path=str(rule_path),
            allows_hibernate=False,
            allows_hybrid_sleep=False,
            allows_suspend_then_hibernate=False,
        )
    try:
        text = rule_path.read_text(encoding="utf-8")
    except OSError:
        text = ""
    return PolkitRuleStatus(
        installed=True,
        path=str(rule_path),
        allows_hibernate="org.freedesktop.login1.hibernate" in text,
        allows_hybrid_sleep="org.freedesktop.login1.suspend" in text and "org.freedesktop.login1.hibernate" in text,
        allows_suspend_then_hibernate="org.freedesktop.login1.suspend-then-hibernate" in text,
        content=text,
    )


def install_polkit_rule(rule_text: str, rule_path: Path = POLKIT_RULE_PATH) -> tuple[bool, str]:
    """Install the Polkit rule via pkexec after explicit user confirmation."""
    if not shutil.which("pkexec"):
        return False, "pkexec command not found"
    with tempfile.NamedTemporaryFile("w", suffix=".rules", delete=False, encoding="utf-8") as tmp:
        tmp.write(rule_text)
        tmp_path = Path(tmp.name)
    try:
        res = subprocess.run(
            ["pkexec", "install", "-m", "0644", str(tmp_path), str(rule_path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if res.returncode == 0:
            return True, f"Installed {rule_path}"
        return False, (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
    finally:
        tmp_path.unlink(missing_ok=True)


def remove_polkit_rule(rule_path: Path = POLKIT_RULE_PATH) -> tuple[bool, str]:
    """Remove the managed Polkit rule via pkexec."""
    if not rule_path.exists():
        return True, "Rule not present"
    if not shutil.which("pkexec"):
        return False, "pkexec command not found"
    res = subprocess.run(
        ["pkexec", "rm", "-f", str(rule_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if res.returncode == 0:
        return True, f"Removed {rule_path}"
    return False, (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
