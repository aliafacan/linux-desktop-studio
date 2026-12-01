"""Safe subprocess execution helpers for Zorin Desktop Studio."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import shutil
import subprocess
import time
from typing import Mapping, Sequence

from studio.core.redaction import redact_sensitive_text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandResult:
    """Structured result from executing a command via argument list."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    missing_binary: bool = False
    duration_ms: float = 0.0

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.missing_binary


def which_binary(name: str) -> str | None:
    """Resolve an executable path via PATH or explicit file path."""
    if not name or not isinstance(name, str):
        return None
    if "/" in name:
        candidate = Path(name)
        if candidate.is_file() and os_access_exec(candidate):
            return str(candidate)
        return None
    return shutil.which(name)


def os_access_exec(path: Path) -> bool:
    import os

    return os.access(path, os.X_OK)


def run_command(
    argv: Sequence[str],
    *,
    timeout: float = 15.0,
    check_binary: bool = True,
    env: Mapping[str, str] | None = None,
    cwd: str | Path | None = None,
    input_text: str | None = None,
    redact_output: bool = True,
) -> CommandResult:
    """Execute a subprocess safely using an explicit argument vector (never shell=True)."""
    if isinstance(argv, (str, bytes)) or not argv:
        raise ValueError("argv must be a non-empty sequence of string arguments")

    args = tuple(str(part) for part in argv)
    if not args[0].strip():
        raise ValueError("Executable name in argv[0] cannot be empty")

    started = time.monotonic()

    if check_binary and which_binary(args[0]) is None:
        elapsed = (time.monotonic() - started) * 1000.0
        return CommandResult(
            argv=args,
            returncode=127,
            stdout="",
            stderr=f"Command not found: {args[0]}",
            missing_binary=True,
            duration_ms=elapsed,
        )

    try:
        proc = subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            env=dict(env) if env is not None else None,
            cwd=str(cwd) if cwd is not None else None,
            input=input_text,
            check=False,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        if redact_output:
            stdout = redact_sensitive_text(stdout)
            stderr = redact_sensitive_text(stderr)
        elapsed = (time.monotonic() - started) * 1000.0
        return CommandResult(
            argv=args,
            returncode=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            duration_ms=elapsed,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = (time.monotonic() - started) * 1000.0
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", errors="replace") if exc.stdout else "")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", errors="replace") if exc.stderr else "")
        if redact_output:
            out = redact_sensitive_text(out)
            err = redact_sensitive_text(err)
        logger.warning("Command timed out after %.1fs: %s", timeout, args[0])
        return CommandResult(
            argv=args,
            returncode=124,
            stdout=out,
            stderr=err or f"Command timed out after {timeout}s",
            timed_out=True,
            duration_ms=elapsed,
        )
    except FileNotFoundError:
        elapsed = (time.monotonic() - started) * 1000.0
        return CommandResult(
            argv=args,
            returncode=127,
            stdout="",
            stderr=f"Command not found: {args[0]}",
            missing_binary=True,
            duration_ms=elapsed,
        )
    except OSError as exc:
        elapsed = (time.monotonic() - started) * 1000.0
        err = redact_sensitive_text(str(exc)) if redact_output else str(exc)
        return CommandResult(
            argv=args,
            returncode=1,
            stdout="",
            stderr=err,
            duration_ms=elapsed,
        )
