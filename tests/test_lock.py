import importlib
import json
import re

import pytest
from flask.sessions import SecureCookieSessionInterface

import db
import passkeys
from softauth import SoftAuth

ORIGIN = {"Origin": "http://localhost"}


def make_app(monkeypatch, secret="test"):
    monkeypatch.setenv("LOOKOUT_INSECURE_COOKIE", "1")
    if secret is None:
        monkeypatch.delenv("LOOKOUT_SECRET", raising=False)
    else:
        monkeypatch.setenv("LOOKOUT_SECRET", secret)
    import app as appmod
    appmod = importlib.reload(appmod)
    return appmod.create_app(env_file="/nonexistent/.env"), appmod


@pytest.fixture
def lk(con, monkeypatch):
    app, mod = make_app(monkeypatch)
    app.testing = True
    return app


@pytest.fixture
def client(lk):
    return lk.test_client()


def counts(con):
    return [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("posts", "items", "sources")]


def post_json(c, url, body):
    return c.post(url, data=json.dumps(body), content_type="application/json", headers=ORIGIN)


def enroll(c, con, auth=None, label="laptop"):
    auth = auth or SoftAuth()
    token = passkeys.new_enroll_token(con)
    r = post_json(c, "/enroll/options", {"token": token})
    assert r.status_code == 200, r.data
    r = post_json(c, "/enroll/verify", {"token": token, "label": label, "credential": auth.create(r.get_data(as_text=True))})
    assert r.status_code == 200, r.data
    return auth


def sign_in(c, auth):
    r = post_json(c, "/signin/options", {})
    assert r.status_code == 200, r.data
    return post_json(c, "/signin/verify", {"credential": auth.get(r.get_data(as_text=True))})


def make_editor(c, con):
    auth = enroll(c, con)
    c.post("/signout", headers=ORIGIN)
    assert sign_in(c, auth).status_code == 200
    return auth


def fill(rule):
    return re.sub(r"<(?:int:)?(\w+)>", lambda m: "1" if "int:" in m.group(0) else "x", rule.rule)


def test_every_change_route_refused_without_session(lk, client, con):
    open_posts = importlib.import_module("app").OPEN_POSTS
    before = counts(con)
    n = 0
    for rule in lk.url_map.iter_rules():
        if "POST" in rule.methods and rule.endpoint not in open_posts:
            r = client.post(fill(rule), data={"title": "x", "name": "x", "url": "http://x"}, headers=ORIGIN)
            assert r.status_code == 403, (rule.rule, r.status_code)
            n += 1
    assert n >= 7
    assert counts(con) == before


def test_forged_cookie_refused(lk, client, con, monkeypatch):
    other, _ = make_app(monkeypatch, secret="not-the-secret")
    ser = SecureCookieSessionInterface().get_signing_serializer(other)
    client.set_cookie("lk_session", ser.dumps({"editor": True, "pk": 1}))
    assert client.post("/new", data={"title": "forged"}, headers=ORIGIN).status_code == 403
    assert counts(con)[0] == 0


def test_no_secret_fails_closed(con, monkeypatch):
    app, _ = make_app(monkeypatch, secret=None)
    c = app.test_client()
    assert c.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403
    for ep in ("/signin/options", "/signin/verify", "/enroll/options", "/enroll/verify"):
        r = post_json(c, ep, {})
        assert r.status_code == 503, ep
        assert "not set up" in r.get_json()["error"]
    assert c.get("/").status_code == 200


def test_full_sign_in_then_change(client, con):
    make_editor(client, con)
    r = client.post("/new", data={"title": "Hello", "body_md": "b"}, headers=ORIGIN)
    assert r.status_code == 302
    assert con.execute("SELECT COUNT(*) FROM posts WHERE title='Hello'").fetchone()[0] == 1


def test_session_cookie_flags(client, con):
    make_editor(client, con)
    r = post_json(client, "/signin/options", {})
    cookie = [h for h in r.headers.getlist("Set-Cookie") if h.startswith("lk_session=")][0]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Path=/" in cookie


def test_session_cookie_secure_by_default(con, monkeypatch):
    app, _ = make_app(monkeypatch)
    monkeypatch.delenv("LOOKOUT_INSECURE_COOKIE")
    import app as appmod
    app = appmod.create_app(env_file="/nonexistent/.env")
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_NAME"] == "lk_session"
    assert app.config["PERMANENT_SESSION_LIFETIME"].days == 30


def test_sign_out_ends_access(client, con):
    make_editor(client, con)
    assert client.post("/signout", headers=ORIGIN).status_code == 302
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403


def test_removed_passkey_session_dies(client, con):
    make_editor(client, con)
    con.execute("DELETE FROM passkeys")
    con.commit()
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403


def test_reused_row_id_does_not_revive_session(client, con):
    make_editor(client, con)
    con.execute("DELETE FROM passkeys")
    con.commit()
    other = SoftAuth()
    opts, chal = passkeys.registration_options(con)
    passkeys.finish_registration(con, other.create(opts), chal, "b", None)
    assert con.execute("SELECT id FROM passkeys").fetchone()["id"] == 1  # same row id as before
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403


def test_enroll_needs_token_or_session(client, con):
    r = post_json(client, "/enroll/options", {"token": "bad"})
    assert r.status_code == 403
    r = post_json(client, "/enroll/options", {})
    assert r.status_code == 403


def test_enroll_verify_needs_token_or_session(client, con):
    token = passkeys.new_enroll_token(con)
    r = post_json(client, "/enroll/options", {"token": token})
    cred = SoftAuth().create(r.get_data(as_text=True))
    r = post_json(client, "/enroll/verify", {"token": "bad", "credential": cred})
    assert r.status_code == 403
    assert passkeys.list_passkeys(con) == []


def test_editor_can_add_second_passkey_without_token(client, con):
    make_editor(client, con)
    r = post_json(client, "/enroll/options", {})
    assert r.status_code == 200
    r = post_json(client, "/enroll/verify", {"label": "phone", "credential": SoftAuth().create(r.get_data(as_text=True))})
    assert r.status_code == 200
    assert len(passkeys.list_passkeys(con)) == 2


def test_enroll_page_bad_token_410(client, con):
    r = client.get("/enroll/nope")
    assert r.status_code == 410
    assert b"This link has expired or was already used." in r.data
    assert b"lkEnroll" not in r.data


def test_enroll_page_good_token(client, con):
    token = passkeys.new_enroll_token(con)
    r = client.get(f"/enroll/{token}")
    assert r.status_code == 200 and b"lkEnroll" in r.data
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_used_token_page_410(client, con):
    token = passkeys.new_enroll_token(con)
    opts = post_json(client, "/enroll/options", {"token": token}).get_data(as_text=True)
    post_json(client, "/enroll/verify", {"token": token, "credential": SoftAuth().create(opts)})
    assert client.get(f"/enroll/{token}").status_code == 410


def test_challenge_not_reusable_after_success(client, con):
    auth = enroll(client, con)
    client.post("/signout", headers=ORIGIN)
    opts = post_json(client, "/signin/options", {}).get_data(as_text=True)
    cred = auth.get(opts)
    assert post_json(client, "/signin/verify", {"credential": cred}).status_code == 200
    client.post("/signout", headers=ORIGIN)
    # same response again, the challenge is gone
    assert post_json(client, "/signin/verify", {"credential": cred}).status_code == 400
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403


def test_challenge_not_reusable_after_failure(client, con):
    auth = enroll(client, con)
    client.post("/signout", headers=ORIGIN)
    opts = post_json(client, "/signin/options", {}).get_data(as_text=True)
    cred = auth.get(opts)
    bad = json.loads(json.dumps(cred))
    bad["response"]["signature"] = bad["response"]["signature"][::-1]
    assert post_json(client, "/signin/verify", {"credential": bad}).status_code == 400
    # the good response for that same challenge no longer works
    r = post_json(client, "/signin/verify", {"credential": cred})
    assert r.status_code == 400 and "error" in r.get_json()


def test_registration_challenge_refused_by_sign_in(client, con):
    auth = enroll(client, con)
    client.post("/signout", headers=ORIGIN)
    # leave a "reg" challenge in the session, then offer a sign-in against it
    token = passkeys.new_enroll_token(con)
    post_json(client, "/enroll/options", {"token": token})
    opts = passkeys.authentication_options()[0]
    r = post_json(client, "/signin/verify", {"credential": auth.get(opts)})
    assert r.status_code == 400
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403


def test_sign_in_challenge_refused_by_enroll(client, con):
    token = passkeys.new_enroll_token(con)
    opts = post_json(client, "/signin/options", {}).get_data(as_text=True)
    r = post_json(client, "/enroll/verify", {"token": token, "credential": SoftAuth().create(opts)})
    assert r.status_code == 400
    assert passkeys.list_passkeys(con) == []


def test_bad_json_is_a_clean_error(client, con):
    post_json(client, "/signin/options", {})
    r = client.post("/signin/verify", data="not json", content_type="application/json", headers=ORIGIN)
    assert r.status_code == 400 and "error" in r.get_json()


def test_reader_pages_have_no_editor_controls(client, con):
    t = db.now()
    con.execute("INSERT INTO posts (slug,title,body_md,author,created,updated) VALUES ('p1','P','b','simon',?,?)", (t, t))
    con.commit()
    bad = ["New write-up", "Start a write-up", "Move to junk", "Turn off", "Add a source", "Passkeys", "Sign out"]
    for url in ("/", "/feed", "/sources", "/post/p1", "/signin"):
        r = client.get(url)
        assert r.status_code == 200, url
        for s in bad:
            assert s not in r.get_data(as_text=True), (url, s)
    assert "Editor sign-in" in client.get("/").get_data(as_text=True)


def test_editor_sees_controls(client, con):
    make_editor(client, con)
    html = client.get("/").get_data(as_text=True)
    assert "New write-up" in html and "Passkeys" in html and "Sign out" in html
    assert "Editor sign-in" not in html
    assert client.get("/passkeys").status_code == 200


def test_passkeys_page_editor_only(client, con):
    assert client.get("/passkeys").status_code == 302


def test_passkey_remove(client, con):
    make_editor(client, con)
    other = SoftAuth()
    opts, chal = passkeys.registration_options(con)
    pk = passkeys.finish_registration(con, other.create(opts), chal, "spare", None)
    assert client.post(f"/passkeys/{pk}/remove", headers=ORIGIN).status_code == 302
    assert [r["label"] for r in passkeys.list_passkeys(con)] == ["laptop"]


def test_cross_site_post_still_refused(client, con):
    make_editor(client, con)
    r = client.post("/new", data={"title": "x"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert counts(con)[0] == 0


def test_signin_next_must_be_local(client, con):
    assert b"evil.example" not in client.get("/signin?next=//evil.example/x").data
    assert b"evil.example" not in client.get("/signin?next=https://evil.example/").data
    for bad in ("%09/evil.example", "/%09/evil.example", "%0a/evil.example", "/x%00", "/%7f"):
        assert b"evil.example" not in client.get("/signin?next=" + bad).data, bad
    assert b"/feed" in client.get("/signin?next=/feed").data


def test_old_cookie_cannot_replay_assertion(client, con):
    auth = enroll(client, con)
    client.post("/signout", headers=ORIGIN)
    opts = post_json(client, "/signin/options", {}).get_data(as_text=True)
    saved = client.get_cookie("lk_session").value
    cred = auth.get(opts)
    assert post_json(client, "/signin/verify", {"credential": cred}).status_code == 200
    client.post("/signout", headers=ORIGIN)
    client.set_cookie("lk_session", saved)
    # Many synced passkeys never count up, so the library's counter check cannot be what stops a replay.
    con.execute("UPDATE passkeys SET sign_count=0")
    con.commit()
    r = post_json(client, "/signin/verify", {"credential": cred})
    assert 400 <= r.status_code < 500
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403
    assert counts(con)[0] == 0
