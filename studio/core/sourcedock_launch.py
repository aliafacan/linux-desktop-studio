"""SourceDock CLI transport and request acknowledgement."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import logging
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryFile
import threading
import time
from typing import Callable, Sequence

_LOG = logging.getLogger(__name__)
_ACK = b"SOURCEDOCK_REQUEST_ACCEPTED/1"
_FLAGS = {"updates": "--updates", "details": "--details", "uninstall": "--uninstall",
          "restore": "--restore-app-list"}


class LaunchStatus(str, Enum):
    PROCESS_STARTED = "process_started"
    ALREADY_IN_FLIGHT = "already_in_flight"
    NOT_INSTALLED = "not_installed"
    INVALID_REQUEST = "invalid_request"
    START_FAILED = "start_failed"
    ACCEPTED = "accepted"
    PROCESS_EXITED = "process_exited"


@dataclass(frozen=True)
class LaunchResult:
    status: LaunchStatus
    message: str
    pid: int | None = None
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.status in {LaunchStatus.PROCESS_STARTED, LaunchStatus.ALREADY_IN_FLIGHT, LaunchStatus.ACCEPTED}


_MESSAGES = {
    LaunchStatus.PROCESS_STARTED: "SourceDock started. The window could not be verified.",
    LaunchStatus.ALREADY_IN_FLIGHT: "This SourceDock request is already in progress.",
    LaunchStatus.NOT_INSTALLED: "SourceDock is not installed.",
    LaunchStatus.INVALID_REQUEST: "The SourceDock request is invalid.",
    LaunchStatus.START_FAILED: "SourceDock could not be started.",
    LaunchStatus.ACCEPTED: "SourceDock accepted the request.",
    LaunchStatus.PROCESS_EXITED: "SourceDock exited before acknowledging the request.",
}


class SourceDockLauncher:
    def __init__(
        self,
        resolver: Callable[[], Sequence[str] | None] | None = None,
        *,
        acknowledgement_timeout: float = 2.5,
    ):
        if resolver is None:
            from studio.core.app_inventory import find_sourcedock_command

            resolver = find_sourcedock_command
        self._resolver = resolver
        self._timeout = acknowledgement_timeout
        self._pending: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def launch_async(
        self,
        action: str = "open",
        target: str | Path | None = None,
        *,
        callback: Callable[[LaunchResult], None] | None = None,
    ) -> None:
        """Call back once, from a worker. GTK consumers dispatch it to their main context."""
        started = time.monotonic()

        def work() -> None:
            result = self.launch(action, target, started=started)
            if callback is not None:
                callback(result)

        threading.Thread(target=work, daemon=True, name="sourcedock-launch").start()

    def launch(self, action: str, target: str | Path | None = None, *, started: float | None = None) -> LaunchResult:
        if started is None:
            started = time.monotonic()

        def result(status: LaunchStatus, pid: int | None = None) -> LaunchResult:
            return LaunchResult(status, _MESSAGES[status], pid, round((time.monotonic() - started) * 1000))

        value = str(target or "").strip()
        if action == "restore":
            try:
                path = Path(value)
                if not value or not path.is_file() or path.stat().st_size > 1024 * 1024:
                    return result(LaunchStatus.INVALID_REQUEST)
                value = str(path.resolve())
            except (OSError, RuntimeError, ValueError):
                return result(LaunchStatus.INVALID_REQUEST)
        elif action in {"details", "uninstall"}:
            if not value or value.startswith("-") or any(char in value for char in "\0\n\r"):
                return result(LaunchStatus.INVALID_REQUEST)
        elif action not in {"open", "updates"} or value:
            return result(LaunchStatus.INVALID_REQUEST)

        key = action, value
        with self._lock:
            if key in self._pending:
                return result(LaunchStatus.ALREADY_IN_FLIGHT)
            self._pending.add(key)
        try:
            command = self._resolver()
            _LOG.info("SourceDock executable resolution action=%s found=%s elapsed_ms=%d",
                      action, bool(command), (time.monotonic() - started) * 1000)
            if not command:
                return result(LaunchStatus.NOT_INSTALLED)
            args = list(command)
            if action != "open":
                args.append(_FLAGS[action])
            if value:
                args.append(value)
            with TemporaryFile() as output:
                issued = time.monotonic()
                process = subprocess.Popen(
                    args, start_new_session=True, stdin=subprocess.DEVNULL,
                    stdout=output, stderr=subprocess.DEVNULL,
                )
                _LOG.info("SourceDock process created action=%s spawn_ms=%d", action, (time.monotonic() - issued) * 1000)
                try:
                    status = self._await_acknowledgement(process, output.fileno(), issued + self._timeout)
                    return result(status, process.pid)
                finally:
                    if process.poll() is None:
                        threading.Thread(target=process.wait, daemon=True, name="sourcedock-reap").start()
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            _LOG.warning("SourceDock launch failed action=%s error_type=%s", action, type(exc).__name__)
            return result(LaunchStatus.START_FAILED)
        finally:
            with self._lock:
                self._pending.discard(key)

    @staticmethod
    def _await_acknowledgement(process: subprocess.Popen, output_fd: int, deadline: float) -> LaunchStatus:
        while True:
            if _ACK in os.pread(output_fd, 65536, 0).splitlines():
                return LaunchStatus.ACCEPTED
            remaining = deadline - time.monotonic()
            if process.poll() is not None:
                # The process can write its final acknowledgement between the read and poll.
                if _ACK in os.pread(output_fd, 65536, 0).splitlines():
                    return LaunchStatus.ACCEPTED
                return LaunchStatus.PROCESS_EXITED
            if remaining <= 0:
                return LaunchStatus.PROCESS_STARTED
            try:
                process.wait(timeout=min(0.08, remaining))
            except subprocess.TimeoutExpired:
                pass
