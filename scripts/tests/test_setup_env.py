"""Tests for scripts/setup_env.sh, run on a copy of the script and .env.example.

Run from the repo root: uv run --no-project --with pytest pytest scripts/tests
"""

import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    shutil.copy(REPO / "scripts" / "setup_env.sh", tmp_path / "scripts" / "setup_env.sh")
    shutil.copy(REPO / ".env.example", tmp_path / ".env.example")
    return tmp_path


def run(repo: Path, answers: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "setup_env.sh")],
        input="".join(a + "\n" for a in answers),
        capture_output=True,
        text=True,
        timeout=10,
    )


def env(repo: Path) -> dict[str, str]:
    values = {}
    for line in (repo / ".env").read_text().splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            values[name] = value
    return values


def test_plain_choices_create_env(repo: Path) -> None:
    result = run(repo, ["dummy", "local", "device", "no"])
    assert result.returncode == 0, result.stderr
    values = env(repo)
    assert values["CSS_APP_BACKEND"] == "dummy"
    assert values["STT_BACKEND"] == "local"
    assert values["UI_LANGUAGE"] == ""  # the device's language
    assert values["BIND_ADDRESS"] == "127.0.0.1"
    # Values not asked for keep their .env.example defaults.
    assert values["LLM_NAME"] == "apertus-v1-5-70b"
    assert stat.S_IMODE((repo / ".env").stat().st_mode) == 0o600


def test_enter_is_not_a_choice(repo: Path) -> None:
    # Each choice has to be typed out: Enter alone is asked again.
    result = run(repo, ["", "dummy", "", "local", "", "device", "", "no"])
    assert result.returncode == 0, result.stderr
    assert result.stderr.count("Please answer one of") == 4
    assert env(repo)["CSS_APP_BACKEND"] == "dummy"


def test_apertus_hf_and_network(repo: Path) -> None:
    key = r"sk-a&b/c\d|e"  # characters that would break a naive sed replacement
    result = run(repo, ["apertus", key, "hf", "hf_token", "it", "yes"])
    assert result.returncode == 0, result.stderr
    values = env(repo)
    assert values["CSS_APP_BACKEND"] == "apertus"
    assert values["LLM_API_KEY"] == key
    assert values["STT_BACKEND"] == "hf"
    assert values["HF_TOKEN"] == "hf_token"
    assert values["UI_LANGUAGE"] == "it"
    assert values["BIND_ADDRESS"] == "0.0.0.0"
    assert key not in result.stdout + result.stderr  # keys are not echoed


def test_claude_adds_its_key(repo: Path) -> None:
    result = run(repo, ["claude", "sk-ant-test", "local", "device", "no"])
    assert result.returncode == 0, result.stderr
    assert env(repo)["ANTHROPIC_API_KEY"] == "sk-ant-test"


def test_existing_env_keeps_keys_on_enter(repo: Path) -> None:
    (repo / ".env").write_text(
        "CSS_APP_BACKEND=apertus\nLLM_API_KEY=secret\nSTT_BACKEND=hf\n"
        "HF_TOKEN=tok\nBIND_ADDRESS=0.0.0.0\nCUSTOM=kept\n"
    )
    # The same choices typed again; Enter keeps each key.
    result = run(repo, ["apertus", "", "hf", "", "device", "yes"])
    assert result.returncode == 0, result.stderr
    assert env(repo) == {
        "CSS_APP_BACKEND": "apertus",
        "LLM_API_KEY": "secret",
        "STT_BACKEND": "hf",
        "HF_TOKEN": "tok",
        "BIND_ADDRESS": "0.0.0.0",
        "CUSTOM": "kept",
    }


def test_language_set_and_cleared_by_device(repo: Path) -> None:
    assert run(repo, ["dummy", "local", "fr", "no"]).returncode == 0
    assert env(repo)["UI_LANGUAGE"] == "fr"
    assert run(repo, ["dummy", "local", "device", "no"]).returncode == 0
    assert env(repo)["UI_LANGUAGE"] == ""


def test_invalid_choice_is_asked_again(repo: Path) -> None:
    result = run(repo, ["gpt", "dummy", "local", "device", "no"])
    assert result.returncode == 0, result.stderr
    assert "Please answer one of" in result.stderr
    assert env(repo)["CSS_APP_BACKEND"] == "dummy"


def test_stops_when_input_ends(repo: Path) -> None:
    result = run(repo, ["dummy"])
    assert result.returncode != 0
    assert "No answer" in result.stderr
