import json
import os
import subprocess
from pathlib import Path

import pytest

from codex_trading.operations import paper_start
from codex_trading.operations.lock import ProcessLock
from tests.operations.test_paper_setup import project as project
from tests.operations.test_paper_setup import run


@pytest.fixture
def stack(project, monkeypatch):
    report = run(project)
    launched = []

    class Sources:
        def __init__(self):
            self.waits = []
            self.terminated = False
            self.killed = False

        def poll(self):
            return None

        def wait(self, timeout):
            self.waits.append(timeout)
            return 0

        def terminate(self):
            self.terminated = True

        def kill(self):
            self.killed = True

    process = Sources()
    monkeypatch.setattr(paper_start.signal, "signal", lambda *_: None)
    monkeypatch.setattr(
        __import__("subprocess"), "Popen", lambda args, **_: launched.append(args) or process
    )
    monkeypatch.setattr(paper_start, "supervise", lambda *_args, **_kwargs: 0)
    return project, report, launched, process


def start(stack):
    return paper_start.main(["--env-file", str(stack[0] / ".env.windows")])


def test_starts_separate_read_only_sources_and_passes_prepared_worker_config(stack, monkeypatch):
    root, report, launched, process = stack
    monkeypatch.setenv("CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE", "UTC")

    def supervise(path, env_file, **kwargs):
        assert path == Path(report["worker_config"])
        assert env_file == root / ".env.windows"
        assert os.environ["CODEX_TRADING_MODE"] == "PAPER"
        assert os.environ["CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE"] == "Europe/Helsinki"
        return 0

    monkeypatch.setattr(paper_start, "supervise", supervise)
    assert start(stack) == 0
    assert len(launched) == 2 and "codex_trading.news" in launched[0]
    assert "codex_trading.operations.analysis_worker" in launched[1]
    assert "--allow-network" in launched[0] and "--run" in launched[0]
    assert "SYNTHETIC_SECRET" not in " ".join(launched[0])
    assert (root / "var/SOURCES_STOP_REQUESTED").exists()
    assert process.waits == [10, 10]
    assert os.environ["CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE"] == "UTC"


@pytest.mark.parametrize("failure", ["mode", "credential_overlay", "outside_path", "stop"])
def test_rejects_unsafe_preparation_before_starting_anything(stack, failure):
    root, report, launched, _ = stack
    if failure == "mode":
        report["environment"]["CODEX_TRADING_MODE"] = "DEMO"
    elif failure == "credential_overlay":
        report["environment"]["CODEX_TRADING_MT5__PASSWORD"] = "SYNTHETIC_SECRET"
    elif failure == "outside_path":
        report["news_config"] = str(root / "research/output/news.json")
    else:
        (root / "var/STOP_REQUESTED").touch()
    (root / "config/paper-setup.windows.json").write_text(json.dumps(report))
    assert start(stack) == 2 and not launched


def test_sources_stop_and_environment_restores_when_supervisor_fails(stack, monkeypatch):
    _, report, _, process = stack
    before = {key: os.environ.get(key) for key in report["environment"]}

    def fail(*_args, **_kwargs):
        raise RuntimeError("SYNTHETIC_SECRET_DO_NOT_LOG")

    monkeypatch.setattr(paper_start, "supervise", fail)
    assert start(stack) == 2
    assert process.waits == [10, 10]
    assert {key: os.environ.get(key) for key in before} == before


def test_only_one_prepared_stack_can_control_the_account(stack):
    _, report, launched, _ = stack
    account = json.loads(Path(report["worker_config"]).read_text())["execution"]["account_ref"]
    with ProcessLock("paper-stack-" + account):
        assert start(stack) == 2
    assert not launched


def test_hung_source_process_has_bounded_shutdown(stack, monkeypatch):
    _, _, _, process = stack

    def wait(timeout):
        if not process.killed:
            raise subprocess.TimeoutExpired("SYNTHETIC_SOURCE", timeout)
        return 0

    monkeypatch.setattr(process, "wait", wait)
    assert start(stack) == 0
    assert process.terminated and process.killed


def test_notification_opt_in_reaches_actual_prepared_supervisor(stack, monkeypatch):
    from types import SimpleNamespace

    from pydantic import SecretStr

    monkeypatch.setattr(
        paper_start,
        "Settings",
        lambda **_: SimpleNamespace(
            mode=SimpleNamespace(value="PAPER"),
            telegram=SimpleNamespace(
                bot_token=SecretStr("SYNTHETIC_SECRET"), chat_id=SecretStr("SYNTHETIC_CHAT")
            ),
        ),
    )
    calls = []
    monkeypatch.setattr(paper_start, "supervise", lambda *_a, **kw: calls.append(kw) or 0)
    assert paper_start.main(["--env-file", str(stack[0] / ".env.windows"), "--notifications"]) == 0
    assert calls[0]["notifications"] is True and callable(calls[0]["maintenance"])
