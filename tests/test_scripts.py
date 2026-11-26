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
    r = run(["bash", "-n", str(ROOT / "host.sh")])
    assert r.returncode == 0, r.stderr


# ---- review round 1 ----
import http.server
import threading


def serve(handler_fn):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            handler_fn(self)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def reply(h, code, body):
    h.send_response(code)
    h.send_header("Content-Length", str(len(body)))
    if code == 302:
        h.send_header("Location", "/login")
    h.end_headers()
    h.wfile.write(body.encode())


def check_lock(app, port):
    return run(["bash", str(ROOT / "gate.sh"), "check-lock"],
               env={"LOOKOUT_APP": str(app), "LOOKOUT_PORT": str(port)})


@pytest.mark.parametrize("code,body,want", [
    (403, "Sign in first.", 0),
    (403, "cross-site post refused", 3),
    (302, "", 3),
    (200, "ok", 3),
])
def test_check_lock_responses(app, code, body, want):
    srv = serve(lambda h: reply(h, code, body))
    try:
        r = check_lock(app, srv.server_port)
    finally:
        srv.shutdown()
    assert r.returncode == want, (r.stdout, r.stderr)
    if want == 0:
        assert "lock ok" in r.stdout
    else:
        assert "NOT changing Apache" in r.stderr
        assert f'did not answer 403 "Sign in first." (got HTTP {code}: {body}).' in r.stderr
        assert "(got 403)" not in r.stderr


def test_check_lock_message_shows_short_one_line_body(app):
    srv = serve(lambda h: reply(h, 403, "line one\nline two " + "x" * 200))
    try:
        r = check_lock(app, srv.server_port)
    finally:
        srv.shutdown()
    assert r.returncode == 3
    err = r.stderr.strip()
    assert len(err.splitlines()) == 1
    assert "(got HTTP 403: line one line two " in err
    assert "x" * 62 in err and "x" * 63 not in err
    assert err.endswith("NOT changing Apache. The site stays as it is.")


def test_check_lock_huge_body_still_gives_message(app):
    srv = serve(lambda h: reply(h, 403, "y" * 300_000))
    try:
        r = check_lock(app, srv.server_port)
    finally:
        srv.shutdown()
    assert r.returncode == 3, (r.returncode, r.stderr[-200:])
    assert 'did not answer 403 "Sign in first."' in r.stderr
    assert "(got HTTP 403: " + "y" * 80 + ")." in r.stderr


def test_check_lock_nothing_listening(app):
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r = check_lock(app, port)
    assert r.returncode == 3
    assert "NOT changing Apache" in r.stderr


def test_check_lock_sends_same_origin(app):
    seen = {}

    def fn(h):
        seen["path"] = h.path
        ok = h.headers.get("Origin") == f"http://127.0.0.1:{h.server.server_port}"
        reply(h, 403, "Sign in first." if ok else "cross-site post refused")

    srv = serve(fn)
    try:
        r = check_lock(app, srv.server_port)
    finally:
        srv.shutdown()
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert seen["path"] == f"/x-{HEX}/lookout/sources"


@pytest.mark.parametrize("mode", ["passkey", "closed"])
@pytest.mark.parametrize("content", [None, "", "zzz\n"])
def test_print_needs_real_prefix(tmp_path, mode, content):
    d = tmp_path / "noprefix"
    d.mkdir()
    if content is not None:
        (d / "prefix.txt").write_text(content)
    r = gate(d, "print", mode)
    assert r.returncode != 0
    assert "<Location" not in r.stdout


@pytest.mark.parametrize("name,text,want", [
    ("passkey", "# x gate-mode: passkey (no Apache password; y)\n<Location>\n</Location>\n", "passkey"),
    ("closed", "# x gate-mode: closed\n AuthType Basic\n Require valid-user\n", "closed"),
    ("readopen", "# x gate-mode: read-open\n <LimitExcept GET HEAD>\n Require valid-user\n </LimitExcept>\n", "read-open"),
    ("open", "# x gate-mode: open\n    # no password\n", "open"),
    ("noheader_closed", "AuthType Basic\nRequire valid-user\n", "closed"),
    ("noheader_limit", "<LimitExcept GET>\nRequire valid-user\n</LimitExcept>\n", "unknown"),
    ("garbage", "hello\n", "unknown"),
])
def test_mode_of(tmp_path, name, text, want):
    f = tmp_path / name
    f.write_text(text)
    r = run(["bash", str(ROOT / "gate.sh"), "mode-of", str(f)])
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == want


# ---- host.sh: Lookout on its own hostname ----
def host(app, *args, env=None):
    e = {"LOOKOUT_APP": str(app)}
    e.update(env or {})
    return run(["bash", str(ROOT / "host.sh"), *args], env=e)


def test_host_print(app):
    r = host(app, "print", "lookout.example.org", env={"LOOKOUT_FALLBACK_CERT": "/certs/main"})
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "ServerName lookout.example.org" in out
    assert "ProxyPass        / http://127.0.0.1:8780/" in out
    assert "SSLCertificateFile    /certs/main/fullchain.pem" in out
    assert "${APACHE_LOG_DIR}/lookout-error.log" in out
    assert "Redirect permanent / https://lookout.example.org/" in out
    assert "gate-mode: moved" in out
    assert f'RedirectMatch 302 "^/x-{HEX}/lookout(/.*)?$" "https://lookout.example.org$1"' in out
    for bad in ("AuthType", "Require valid-user"):
        assert bad not in out


@pytest.mark.parametrize("bad", ["", "nodots", "UPPER.example.org", "a b.example.org", "x.example.org/path",
                                 "-x.example.org", "x..example.org", '"; rm -rf /"'])
def test_host_print_refuses_bad_names(app, bad):
    r = host(app, "print", bad)
    assert r.returncode != 0
    assert "ServerName" not in r.stdout


def test_host_needs_root(app):
    if os.geteuid() == 0:
        pytest.skip("running as root")
    for args in (["lookout.example.org"], ["--undo"]):
        r = host(app, *args)
        assert r.returncode != 0
        assert "run with sudo" in r.stderr


def test_host_no_args_is_usage(app):
    r = host(app)
    assert r.returncode != 0 and "usage:" in r.stderr


def test_gate_refuses_after_move_text():
    """gate.sh reads the moved marker that host.sh writes."""
    assert "gate-mode: moved" in (ROOT / "host.sh").read_text()
    assert '= moved ]' in (ROOT / "gate.sh").read_text()


def test_mode_of_moved(tmp_path):
    f = tmp_path / "loc"
    f.write_text('# Lookout moved to its own hostname (x.example.org). gate-mode: moved\nRedirectMatch 302 "^/a(/.*)?$" "https://x$1"\n')
    r = run(["bash", str(ROOT / "gate.sh"), "mode-of", str(f)])
    assert r.stdout.strip() == "moved"
