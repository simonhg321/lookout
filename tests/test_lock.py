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
    enroll(client, con)
    client.post("/signout", headers=ORIGIN)
    row = con.execute("SELECT id, credential_id FROM passkeys").fetchone()
    appmod = importlib.import_module("app")
    payload = {"editor": True, "pk": row["id"], "pkc": appmod._cred_tag(row["credential_id"]),
               "ep": passkeys.get_epoch(con)}
    other, _ = make_app(monkeypatch, secret="not-the-secret")
    bad = SecureCookieSessionInterface().get_signing_serializer(other).dumps(payload)
    good = SecureCookieSessionInterface().get_signing_serializer(lk).dumps(payload)
    client.set_cookie("lk_session", bad)
    assert client.post("/new", data={"title": "forged"}, headers=ORIGIN).status_code == 403
    assert counts(con)[0] == 0
    # Same payload under the right secret works, so the signature alone is what decided above.
    client.set_cookie("lk_session", good)
    assert client.post("/new", data={"title": "real"}, headers=ORIGIN).status_code == 302
    assert counts(con)[0] == 1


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


@pytest.fixture
def prefixed(con, monkeypatch):
    monkeypatch.setenv("LOOKOUT_PREFIX", "/x-abc/lookout")
    app, _ = make_app(monkeypatch)
    app.testing = True
    return app.test_client()


HOSTILE = ("//evil.example", "https://evil.example", "/x-abc/lookout/../../other/", "/x-abc/lookout/%252e%252e/other",
           "/other-app/", "%09/evil.example")


def test_signin_ignores_next(prefixed):
    home = "/x-abc/lookout/"
    for bad in HOSTILE:
        html = prefixed.get("/x-abc/lookout/signin?next=" + bad).get_data(as_text=True)
        for frag in ("evil.example", "other", "%252e", "..", "next"):
            if frag in bad:
                assert frag not in html, (bad, frag)
        m = re.search(r'lkSignIn\(.*, ("[^"]*")\)\'', html)
        assert m and json.loads(m.group(1)) == home, bad


def test_signin_next_must_be_local(client, con):
    html = client.get("/signin?next=//evil.example/x").get_data(as_text=True)
    assert "evil.example" not in html
    m = re.search(r'lkSignIn\(.*, ("[^"]*")\)\'', html)
    assert m and json.loads(m.group(1)) == "/"


def test_passkeys_page_redirect_has_no_next(client, con):
    r = client.get("/passkeys")
    assert r.status_code == 302 and "next" not in r.headers["Location"]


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


def test_enroll_token_spent_by_signed_in_editor(lk, client, con):
    make_editor(client, con)
    token = passkeys.new_enroll_token(con)
    r = post_json(client, "/enroll/options", {"token": token})
    assert r.status_code == 200
    r = post_json(client, "/enroll/verify", {"token": token, "label": "b",
                                             "credential": SoftAuth().create(r.get_data(as_text=True))})
    assert r.status_code == 200
    assert not passkeys.token_ok(con, token)
    before = len(passkeys.list_passkeys(con))
    other = lk.test_client()
    assert post_json(other, "/enroll/options", {"token": token}).status_code == 403
    assert len(passkeys.list_passkeys(con)) == before


def test_signout_ends_old_cookie_everywhere(client, con):
    auth = make_editor(client, con)
    old = client.get_cookie("lk_session").value
    assert client.post("/signout", headers=ORIGIN).status_code == 302
    client.set_cookie("lk_session", old)
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403
    assert counts(con)[0] == 0
    assert sign_in(client, auth).status_code == 200
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 302


def test_cookie_without_epoch_refused(lk, client, con):
    make_editor(client, con)
    row = con.execute("SELECT id, credential_id FROM passkeys").fetchone()
    appmod = importlib.import_module("app")
    payload = {"editor": True, "pk": row["id"], "pkc": appmod._cred_tag(row["credential_id"])}
    ser = SecureCookieSessionInterface().get_signing_serializer(lk)
    client.set_cookie("lk_session", ser.dumps(payload))
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 403
    payload["ep"] = passkeys.get_epoch(con)
    client.set_cookie("lk_session", ser.dumps(payload))
    assert client.post("/new", data={"title": "x"}, headers=ORIGIN).status_code == 302


def test_signout_all_ends_live_session(client, con, capsys):
    import cli
    make_editor(client, con)
    assert client.post("/new", data={"title": "a"}, headers=ORIGIN).status_code == 302
    cli.main(["signout-all"])
    assert capsys.readouterr().out.strip() == "All sessions ended."
    assert client.post("/new", data={"title": "b"}, headers=ORIGIN).status_code == 403


def test_signin_options_capped_returns_429(client, con, monkeypatch):
    monkeypatch.setattr(passkeys, "MAX_OPEN_CHALLENGES", 3)
    for _ in range(3):
        assert post_json(lk_other(client), "/signin/options", {}).status_code == 200
    r = post_json(client, "/signin/options", {})
    assert r.status_code == 429
    assert "Too many sign-in attempts in progress" in r.get_json()["error"]
    assert con.execute("SELECT COUNT(*) FROM challenges").fetchone()[0] == 3


def lk_other(client):
    """A fresh cookieless client for the same app."""
    return client.application.test_client()


def test_full_auth_cap_does_not_block_enrollment(lk, client, con, monkeypatch):
    monkeypatch.setattr(passkeys, "MAX_OPEN_CHALLENGES", 3)
    for _ in range(3):
        assert post_json(lk_other(client), "/signin/options", {}).status_code == 200
    assert post_json(client, "/signin/options", {}).status_code == 429
    enroll(client, con)  # token enroll still works with the auth cap full
    assert len(passkeys.list_passkeys(con)) == 1


def test_same_client_holds_one_challenge(client, con):
    for _ in range(3):
        assert post_json(client, "/signin/options", {}).status_code == 200
    assert con.execute("SELECT COUNT(*) FROM challenges").fetchone()[0] == 1
    token = passkeys.new_enroll_token(con)
    assert post_json(client, "/enroll/options", {"token": token}).status_code == 200
    assert con.execute("SELECT COUNT(*) FROM challenges").fetchone()[0] == 1


# ---- share cards ----
PNG = b"\x89PNG\r\n\x1a\n"


def png_size(data):
    assert data[:8] == PNG
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_site_card(client):
    pytest.importorskip("PIL")
    r = client.get("/card.png")
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert png_size(r.data) == (1200, 630)


def test_post_card_and_tags(client, con):
    pytest.importorskip("PIL")
    t = db.now()
    long_title = "A very long title " * 12
    con.execute("INSERT INTO posts (slug,title,body_md,author,tags,created,updated) VALUES ('p1',?,'b','simon','ai-threats,x',?,?)",
                (long_title, t, t))
    con.execute("INSERT INTO posts (slug,title,body_md,author,created,updated) VALUES ('p2','<b>&\"q\"',  'b','simon','bad',?)", (t,))
    con.commit()
    for slug in ("p1", "p2"):
        r = client.get(f"/post/{slug}/card.png")
        assert r.status_code == 200 and png_size(r.data) == (1200, 630)
    assert client.get("/post/nope/card.png").status_code == 404
    page = client.get("/post/p2").get_data(as_text=True)
    assert '<meta property="og:image" content="http://localhost/post/p2/card.png">' in page
    assert '<meta property="og:title" content="&lt;b&gt;&amp;&#34;q&#34;">' in page
    assert '<meta property="og:type" content="article">' in page
    home = client.get("/").get_data(as_text=True)
    assert '<meta property="og:image" content="http://localhost/card.png">' in home
    assert '<meta property="og:type" content="website">' in home


def test_card_without_fonts_is_404(client, monkeypatch):
    pytest.importorskip("PIL")
    import card
    monkeypatch.setattr(card, "FONT_DIR", "/nonexistent")
    import app as appmod
    appmod._cards.clear()
    assert client.get("/card.png").status_code == 404


# ---- shelves: Attack and Fix ----
def test_home_shelves(client, con):
    t = db.now()
    for slug, tags in (("a1", "attack,artex"), ("x1", " Fix ,outages"), ("x2", "patch"), ("f1", "about"), ("n1", "")):
        con.execute("INSERT INTO posts (slug,title,body_md,author,tags,created,updated) VALUES (?,?,'b','simon',?,?,?)",
                    (slug, "Title " + slug, tags, t, t))
    con.commit()
    page = client.get("/").get_data(as_text=True)
    i_attack, i_fix, i_more = page.index('id="attack"'), page.index('id="fix"'), page.index('id="more"')
    assert i_attack < page.index("Title a1") < i_fix < page.index("Title x1") < i_more
    assert i_fix < page.index("Title x2") < i_more  # the older tag still lands on the Fix shelf
    assert page.index("Title f1") > i_more and page.index("Title n1") > i_more
    assert "Two halves of one problem." in page


def test_home_empty_shelves(client):
    page = client.get("/").get_data(as_text=True)
    assert "No write-ups here yet." in page and "First write-up coming soon." in page
    assert 'id="more"' not in page
