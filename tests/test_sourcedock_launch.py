from pathlib import Path
import sys
from threading import Event

from i18n import TRANSLATIONS, t
from studio.core.sourcedock_launch import LaunchStatus, SourceDockLauncher


def _command(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_source_statuses_have_both_languages():
    for language in ("tr", "en"):
        for status in LaunchStatus:
            key = f"sourcedock_{status.value}"
            assert key in TRANSLATIONS[language]
            assert t(language, key) != key


def test_missing_and_startup_failure():
    assert SourceDockLauncher(lambda: None).launch("updates").status is LaunchStatus.NOT_INSTALLED
    assert SourceDockLauncher(lambda: ["/missing/sourcedock"]).launch("updates").status is LaunchStatus.START_FAILED


def test_acceptance_requires_an_explicit_acknowledgement():
    accepted = _command(
        "import sys; assert sys.argv[1:] == ['--uninstall', 'org.example.App.desktop']; "
        "print('SOURCEDOCK_REQUEST_ACCEPTED/1', flush=True)"
    )
    assert SourceDockLauncher(lambda: accepted).launch("uninstall", "org.example.App.desktop").status is LaunchStatus.ACCEPTED
    clean_exit = _command("pass")
    assert SourceDockLauncher(lambda: clean_exit).launch("open").status is LaunchStatus.PROCESS_EXITED
    legacy = _command("import time; time.sleep(0.4)")
    assert SourceDockLauncher(lambda: legacy, acknowledgement_timeout=0.05).launch("open").status is LaunchStatus.PROCESS_STARTED


def test_duplicate_click_does_not_resolve_or_start_second_process():
    entered = Event()
    resume = Event()
    done = Event()
    results = []

    def resolve():
        entered.set()
        assert resume.wait(timeout=2)
        return _command("print('SOURCEDOCK_REQUEST_ACCEPTED/1', flush=True)")

    launcher = SourceDockLauncher(resolve)
    launcher.launch_async("updates", callback=lambda result: (results.append(result), done.set()))
    assert entered.wait(timeout=2)
    try:
        assert launcher.launch("updates").status is LaunchStatus.ALREADY_IN_FLIGHT
    finally:
        resume.set()
    assert done.wait(timeout=2)
    assert results[0].status is LaunchStatus.ACCEPTED


def test_input_validation_and_restore_path(tmp_path: Path):
    path = tmp_path / "list.json"
    path.write_text('{"schema":1,"apps":[]}')
    command = _command(
        f"import sys; assert sys.argv[1:] == ['--restore-app-list', {str(path)!r}]; "
        "print('SOURCEDOCK_REQUEST_ACCEPTED/1', flush=True)"
    )
    launcher = SourceDockLauncher(lambda: command)
    assert launcher.launch("details", "--bad").status is LaunchStatus.INVALID_REQUEST
    assert launcher.launch("restore", tmp_path / "missing.json").status is LaunchStatus.INVALID_REQUEST
    assert launcher.launch("restore", path).status is LaunchStatus.ACCEPTED
