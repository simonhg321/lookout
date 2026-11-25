"""Tests for gate.sh and setsecret.sh (the parts that need no root and no Apache)."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HEX = "0123456789abcdef"


def run(args, cwd=None, env=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run(args, cwd=cwd, env=e, capture_output=True, text=True)


@pytest.fixture
def app(tmp_path):
    d = tmp_path / "app"
    d.mkdir()
    (d / "prefix.txt").write_text(HEX + "\n")
    return d


def gate(app, *args):
    return run(["bash", str(ROOT / "gate.sh"), *args], env={"LOOKOUT_APP": str(app)})


def test_print_passkey(app):
    r = gate(app, "print", "passkey")
    assert r.returncode == 0, r.stderr
    p = f"/x-{HEX}/lookout"
    assert f'ProxyPass         "http://127.0.0.1:8780{p}"' in r.stdout
    assert f'ProxyPassReverse  "http://127.0.0.1:8780{p}"' in r.stdout
    assert "gate-mode: passkey (no Apache password; Lookout's passkey lock guards changes)" in r.stdout
    for bad in ("AuthType", "AuthName", "AuthUserFile", "Require"):
        assert bad not in r.stdout
    assert "Cache-Control" in r.stdout and "X-Robots-Tag" in r.stdout


def test_print_closed(app):
    r = gate(app, "print", "closed")
    assert r.returncode == 0, r.stderr
    assert "AuthType Basic" in r.stdout
    assert "Require valid-user" in r.stdout
    assert "LimitExcept" not in r.stdout
    assert "gate-mode: closed" in r.stdout


@pytest.mark.parametrize("mode", ["open", "read-open"])
def test_retired_modes(app, mode):
    r = gate(app, mode)
    assert r.returncode == 1
    out = r.stdout + r.stderr
    assert "open and read-open were retired: Lookout's own passkey lock now guards changes. Use: passkey" in out
    assert "usage" in out


def test_print_retired_mode_refused(app):
    r = gate(app, "print", "read-open")
    assert r.returncode == 1


def test_passkey_needs_root(app, tmp_path):
    if os.geteuid() == 0:
        pytest.skip("running as root")
    r = gate(app, "passkey")
    assert r.returncode != 0
    assert "run with sudo" in r.stderr
    assert not Path("/etc/apache2/lookout-location.conf.prev").exists()


def test_undo_needs_root(app):
    if os.geteuid() == 0:
        pytest.skip("running as root")
    r = gate(app, "--undo")
    assert r.returncode != 0
    assert "run with sudo" in r.stderr


@pytest.fixture
def ssh(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    shutil.copy(ROOT / "setsecret.sh", d / "setsecret.sh")
    return d


def mode(p):
    return stat.S_IMODE(p.stat().st_mode)


def test_setsecret_adds_once(ssh):
    env = ssh / ".env"
    env.write_text("ANTHROPIC_API_KEY=keep-me\n")
    r = run(["bash", str(ssh / "setsecret.sh")])
    assert r.returncode == 0, r.stderr
    lines = env.read_text().splitlines()
    assert lines[0] == "ANTHROPIC_API_KEY=keep-me"
    sec = [l for l in lines if l.startswith("LOOKOUT_SECRET=")]
    assert len(sec) == 1 and len(sec[0].split("=", 1)[1]) >= 40
    assert mode(env) == 0o600
    secret = sec[0].split("=", 1)[1]
    assert secret not in r.stdout and secret not in r.stderr
    assert "secret set" in r.stdout
    before = env.read_bytes()
    r2 = run(["bash", str(ssh / "setsecret.sh")])
    assert r2.returncode == 0
    assert "already set" in r2.stdout
    assert env.read_bytes() == before


def test_setsecret_no_trailing_newline(ssh):
    env = ssh / ".env"
    env.write_text("ANTHROPIC_API_KEY=keep-me")
    assert run(["bash", str(ssh / "setsecret.sh")]).returncode == 0
    lines = env.read_text().splitlines()
    assert lines[0] == "ANTHROPIC_API_KEY=keep-me" and lines[1].startswith("LOOKOUT_SECRET=")


def test_setsecret_creates_env(ssh):
    r = run(["bash", str(ssh / "setsecret.sh")])
    assert r.returncode == 0, r.stderr
    env = ssh / ".env"
    assert env.read_text().startswith("LOOKOUT_SECRET=")
    assert mode(env) == 0o600


def test_syntax():
    r = run(["bash", "-n", str(ROOT / "gate.sh")])
    assert r.returncode == 0, r.stderr
    r = run(["bash", "-n", str(ROOT / "setsecret.sh")])
    assert r.returncode == 0, r.stderr
