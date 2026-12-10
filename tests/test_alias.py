from pathlib import Path

import pytest

from c7s import alias


@pytest.fixture
def interactive(tmp_path, monkeypatch):
    monkeypatch.setattr(alias.sys, "platform", "linux")
    monkeypatch.setattr(alias.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(alias.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(alias.shutil, "which", lambda _: "/test/uv")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("ZDOTDIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return tmp_path


@pytest.mark.parametrize(("shell", "path"), [
    ("bash", ".bashrc"), ("zsh", ".zshrc"), ("fish", ".config/fish/config.fish")
])
def test_install_once(interactive, monkeypatch, shell, path):
    monkeypatch.setenv("SHELL", f"/bin/{shell}")
    answers = iter(["y"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    for _ in range(2):
        alias.offer_alias(interactive / "state")
    assert (interactive / path).read_text().count("uv tool run c7s") == 1


def test_preserve_alias_and_remember_decline(interactive, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/bash")
    existing = interactive / ".bash_aliases"
    existing.write_text("alias c7s='my-launcher'\n")
    answers = iter(["n"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    state = interactive / "state"
    alias.offer_alias(state)
    assert not state.exists()
    existing.unlink()
    alias.offer_alias(state)
    alias.offer_alias(state)
    assert not (interactive / ".bashrc").exists()


def test_noninteractive_no_prompt(interactive, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.setattr(alias.sys.stdin, "isatty", lambda: False)
    alias.offer_alias(interactive / "state")
    assert list(interactive.iterdir()) == []
