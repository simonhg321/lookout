"""Lookout: a small private portal for threat write-ups and a feed of collected headlines.

Runs on localhost behind Apache (random path). Readers see everything; only a signed-in editor (passkey) can change anything.
"""
import datetime as dt
import hashlib
import os
import subprocess
import sys
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import bleach
import markdown
from flask import (Blueprint, Flask, Response, abort, current_app, g, jsonify, redirect, render_template, request,
                   session, url_for)
from markupsafe import Markup

import db
import passkeys

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = os.environ.get("LOOKOUT_PREFIX", "").rstrip("/")
TZ = ZoneInfo("America/Los_Angeles")
ENV_FILE = os.path.join(HERE, ".env")

# The only change routes that work without a sign-in. Every other POST needs an editor session.
OPEN_POSTS = {"lk.signin_options", "lk.signin_verify", "lk.enroll_options", "lk.enroll_verify"}

bp = Blueprint("lk", __name__, url_prefix=PREFIX or None,
               static_folder="static", static_url_path="/static", template_folder="templates")

ALLOWED_TAGS = ["p", "br", "hr", "h1", "h2", "h3", "h4", "ul", "ol", "li", "strong", "em", "code", "pre",
                "blockquote", "a", "table", "thead", "tbody", "tr", "th", "td", "del"]


def render_md(text):
    html = markdown.markdown(text or "", extensions=["tables", "fenced_code", "sane_lists"])
    clean = bleach.clean(html, tags=ALLOWED_TAGS, attributes={"a": ["href", "title"]},
                         protocols=["http", "https", "mailto"], strip=True)
    return Markup(clean)


def who():
    """Every change is made by the one editor."""
    return "simon"


def is_editor():
    """True only for a session made by a passkey sign-in whose passkey is still enrolled. This is the lock."""
    if "editor_ok" not in g:
        ok = False
        pk = session.get("pk")
        con = g.get("con")
        if (current_app.secret_key and session.get("editor") is True and isinstance(pk, int)
                and not isinstance(pk, bool) and con is not None):
            row = con.execute("SELECT credential_id FROM passkeys WHERE id=?", (pk,)).fetchone()
            # Row ids can be reused after a delete, so the session also remembers which passkey it was.
            ok = row is not None and session.get("pkc") == _cred_tag(row["credential_id"])
            # Sign out raises the epoch, which ends every session made before it.
            ep = session.get("ep")
            ok = ok and isinstance(ep, int) and not isinstance(ep, bool) and ep == passkeys.get_epoch(con)
        g.editor_ok = ok
    return g.editor_ok


def _cred_tag(credential_id):
    return hashlib.sha256(bytes(credential_id)).hexdigest()[:32]


def _start_session(pk_id):
    row = g.con.execute("SELECT credential_id FROM passkeys WHERE id=?", (pk_id,)).fetchone()
    session.clear()
    session["editor"] = True
    session["pk"] = pk_id
    session["pkc"] = _cred_tag(row["credential_id"])
    session["ep"] = passkeys.get_epoch(g.con)
    session.permanent = True


def jerr(msg, status):
    return jsonify(error=msg), status


@bp.app_context_processor
def _inject():
    return {"editor": is_editor()}


@bp.before_request
def _open():
    g.con = db.connect()
    if request.method == "POST":
        # Only accept posts that started on our own pages, never ones started from another site.
        src = request.headers.get("Origin") or request.headers.get("Referer") or ""
        ours = {request.host, request.headers.get("X-Forwarded-Host", "")} - {""}
        if urlparse(src).netloc not in ours:
            abort(403, "cross-site post refused")
    if request.method not in ("GET", "HEAD"):
        if request.endpoint in OPEN_POSTS:
            if not current_app.secret_key:
                return jerr("sign-in is not set up", 503)
        elif not is_editor():
            return Response("Sign in first.", 403, mimetype="text/plain")


@bp.teardown_request
def _close(exc):
    con = g.pop("con", None)
    if con is not None:
        con.close()


@bp.app_template_filter("when")
def when(iso):
    if not iso:
        return ""
    try:
        t = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).astimezone(TZ)
        return t.strftime("%b %-d, %-I:%M %p")
    except ValueError:
        return iso


@bp.app_template_filter("safe_url")
def safe_url(u):
    return u if urlparse(u or "").scheme in ("http", "https") else ""


def rank_status():
    """('Nov 24, 7:40 PM', '180 rated, ...') for the last ranking run, or None if it has never run."""
    row = g.con.execute("SELECT v FROM kv WHERE k='rank_status'").fetchone()
    if not row:
        return None
    t, _, text = row["v"].partition("|")
    return when(t), text


def get_post(slug):
    p = g.con.execute("SELECT * FROM posts WHERE slug=?", (slug,)).fetchone()
    if not p:
        abort(404)
    return p


# ---------- share cards (the picture shown when a link is pasted into Teams, Slack or Messages) ----------

_cards = {}  # (title, small print) -> PNG bytes. A handful of write-ups, so no need to ever empty it.


def _card(key):
    """PNG bytes for the site card (key None) or a write-up card. 404 if Pillow or the fonts are missing."""
    if key not in _cards:
        try:
            import card
            _cards[key] = card.site_card() if key is None else card.post_card(*key)
        except (ImportError, OSError):
            abort(404)
        if len(_cards) > 500:
            _cards.pop(next(iter(_cards)))
    return Response(_cards[key], mimetype="image/png")


def card_date(iso):
    try:
        return dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).astimezone(TZ).strftime("%-d %B %Y")
    except (ValueError, TypeError):
        return ""


@bp.get("/card.png")
def site_card():
    return _card(None)


@bp.get("/post/<slug>/card.png")
def post_card(slug):
    p = get_post(slug)
    tag = (p["tags"] or "").split(",")[0].strip()
    meta = " \u00b7 ".join(x for x in (card_date(p["created"]), tag) if x)
    return _card((p["title"], meta))


@bp.app_context_processor
def _share():
    return {"site_url": passkeys.ORIGIN + PREFIX}


# ---------- pages ----------

@bp.get("/")
def index():
    posts = g.con.execute("SELECT * FROM posts WHERE status!='junk' ORDER BY updated DESC").fetchall()
    shelves = {"attack": [], "fix": [], "": []}  # a write-up sits on the shelf named by its tag; no tag = neither
    for p in posts:
        tags = {t.strip().lower() for t in (p["tags"] or "").split(",")}
        shelves["attack" if "attack" in tags else "fix" if tags & {"fix", "patch"} else ""].append(p)
    starred = g.con.execute(
        "SELECT i.*, s.name AS source FROM items i JOIN sources s ON s.id=i.source_id "
        "WHERE i.starred=1 AND i.hidden=0 ORDER BY i.published DESC LIMIT 10").fetchall()
    latest = g.con.execute(
        "SELECT i.*, s.name AS source FROM items i JOIN sources s ON s.id=i.source_id "
        "WHERE i.hidden=0 ORDER BY i.published DESC LIMIT 12").fetchall()
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    top = g.con.execute(
        "SELECT i.*, s.name AS source FROM items i JOIN sources s ON s.id=i.source_id "
        "WHERE i.hidden=0 AND i.score>=7 AND i.published>=? ORDER BY i.score DESC, i.published DESC LIMIT 10",
        (cutoff,)).fetchall()
    return render_template("index.html", shelves=shelves, starred=starred, latest=latest, top=top)


@bp.get("/post/<slug>")
def post(slug):
    p = get_post(slug)
    notes = g.con.execute("SELECT * FROM notes WHERE post_id=? ORDER BY created", (p["id"],)).fetchall()
    return render_template("post.html", p=p, body=render_md(p["body_md"]), notes=notes, render_md=render_md)


@bp.get("/post/<slug>/raw")
def post_raw(slug):
    p = get_post(slug)
    return Response(f"# {p['title']}\n\n{p['body_md']}\n", mimetype="text/plain; charset=utf-8")


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "POST":
        title = request.form.get("title", "").strip() or "Untitled"
        slug = db.slugify(g.con, title)
        t = db.now()
        g.con.execute("INSERT INTO posts (slug,title,body_md,author,tags,source_url,created,updated) VALUES (?,?,?,?,?,?,?,?)",
                      (slug, title, request.form.get("body_md", ""), who(), request.form.get("tags", "").strip(),
                       request.form.get("source_url", "").strip(), t, t))
        g.con.commit()
        return redirect(url_for("lk.post", slug=slug))
    if not is_editor():
        return redirect(url_for("lk.index"))
    return render_template("edit.html", p=None)


@bp.route("/post/<slug>/edit", methods=["GET", "POST"])
def edit(slug):
    p = get_post(slug)
    if request.method == "POST":
        g.con.execute("UPDATE posts SET title=?, body_md=?, tags=?, source_url=?, updated=? WHERE id=?",
                      (request.form.get("title", "").strip() or p["title"], request.form.get("body_md", ""),
                       request.form.get("tags", "").strip(), request.form.get("source_url", "").strip(), db.now(), p["id"]))
        g.con.commit()
        return redirect(url_for("lk.post", slug=slug))
    if not is_editor():
        return redirect(url_for("lk.post", slug=slug))
    return render_template("edit.html", p=p)


@bp.post("/post/<slug>/note")
def add_note(slug):
    p = get_post(slug)
    body = request.form.get("body", "").strip()
    if body:
        g.con.execute("INSERT INTO notes (post_id,author,body,created) VALUES (?,?,?,?)", (p["id"], who(), body, db.now()))
        g.con.commit()
    return redirect(url_for("lk.post", slug=slug) + "#notes")


@bp.post("/post/<slug>/status")
def set_status(slug):
    p = get_post(slug)
    status = request.form.get("status")
    if status not in ("draft", "ready", "junk"):
        abort(400)
    g.con.execute("UPDATE posts SET status=?, updated=? WHERE id=?", (status, db.now(), p["id"]))
    g.con.commit()
    return redirect(url_for("lk.index") if status == "junk" else url_for("lk.post", slug=slug))


@bp.get("/junk")
def junk():
    if not is_editor():
        return redirect(url_for("lk.index"))
    posts = g.con.execute("SELECT * FROM posts WHERE status='junk' ORDER BY updated DESC").fetchall()
    return render_template("junk.html", posts=posts)


@bp.get("/feed")
def feed():
    q = request.args.get("q", "").strip()
    src = request.args.get("source", "")
    only_star = request.args.get("starred") == "1"
    sql = ("SELECT i.*, s.name AS source FROM items i JOIN sources s ON s.id=i.source_id WHERE i.hidden=0")
    args = []
    if q:
        sql += " AND (i.title LIKE ? OR i.summary LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if src.isdigit():
        sql += " AND i.source_id=?"
        args.append(int(src))
    if only_star:
        sql += " AND i.starred=1"
    sort = request.args.get("sort", "new")
    min_score = request.args.get("min", "")
    if min_score.isdigit():
        sql += " AND i.score>=?"
        args.append(int(min_score))
    order = " ORDER BY i.score IS NULL, i.score DESC, i.published DESC" if sort == "score" else " ORDER BY i.published DESC"
    items = g.con.execute(sql + order + " LIMIT 200", args).fetchall()
    sources = g.con.execute("SELECT * FROM sources ORDER BY name").fetchall()
    return render_template("feed.html", items=items, sources=sources, q=q, src=src, only_star=only_star,
                           sort=sort, min_score=min_score, rank_status=rank_status())


@bp.post("/item/<int:item_id>/<action>")
def item_action(item_id, action):
    it = g.con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not it:
        abort(404)
    if action == "star":
        g.con.execute("UPDATE items SET starred=1-starred WHERE id=?", (item_id,))
    elif action == "hide":
        g.con.execute("UPDATE items SET hidden=1 WHERE id=?", (item_id,))
    elif action == "draft":
        slug = db.slugify(g.con, it["title"])
        t = db.now()
        body = f"Source: {it['url']}\n\n> {it['summary']}\n\n## What happened\n\n## Why it matters\n\n## What to do\n"
        g.con.execute("INSERT INTO posts (slug,title,body_md,author,source_url,created,updated) VALUES (?,?,?,?,?,?,?)",
                      (slug, it["title"], body, who(), it["url"], t, t))
        g.con.execute("UPDATE items SET starred=1 WHERE id=?", (item_id,))
        g.con.commit()
        return redirect(url_for("lk.edit", slug=slug))
    else:
        abort(400)
    g.con.commit()
    return redirect(request.headers.get("Referer") or url_for("lk.feed"))


@bp.route("/sources", methods=["GET", "POST"])
def sources():
    msg = ""
    if request.method == "POST":
        name, url = request.form.get("name", "").strip(), request.form.get("url", "").strip()
        if urlparse(url).scheme not in ("http", "https") or not name:
            msg = "Need a name and an http(s) feed address."
        else:
            try:
                g.con.execute("INSERT INTO sources (name,url) VALUES (?,?)", (name, url))
                g.con.commit()
                msg = f"Added {name}. It will be read on the next collection."
            except Exception as e:  # duplicate url
                msg = f"Not added: {e}"
    rows = g.con.execute(
        "SELECT s.*, (SELECT COUNT(*) FROM items i WHERE i.source_id=s.id) AS n FROM sources s ORDER BY s.name").fetchall()
    return render_template("sources.html", sources=rows, msg=msg, rank_status=rank_status())


@bp.post("/sources/<int:sid>/toggle")
def source_toggle(sid):
    g.con.execute("UPDATE sources SET enabled=1-enabled WHERE id=?", (sid,))
    g.con.commit()
    return redirect(url_for("lk.sources"))


@bp.post("/collect")
def collect_now():
    subprocess.Popen([sys.executable, os.path.join(HERE, "collect.py")], cwd=HERE,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return redirect(url_for("lk.sources"))


# ---------- passkey sign-in ----------

def _keep_challenge(purpose, chal):
    """The challenge lives on the server; the cookie only carries its id."""
    passkeys.drop_challenge(g.con, session.pop("chal", None))
    session["chal"] = passkeys.save_challenge(g.con, chal, purpose)


def _take_challenge(purpose):
    """Delete the challenge before anything is verified, so it works once and only for its purpose.
    Returns None when it is missing, expired, used or for the other purpose."""
    cid = session.pop("chal", None)
    try:
        return passkeys.take_challenge(g.con, cid, purpose)
    except passkeys.PasskeyError:
        return None


def _json_body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


@bp.get("/signin")
def signin():
    return render_template("signin.html", mode="signin")


@bp.post("/signin/options")
def signin_options():
    opts, chal = passkeys.authentication_options()
    try:
        _keep_challenge("auth", chal)
    except passkeys.PasskeyError as e:
        return jerr(str(e), 429)
    return Response(opts, mimetype="application/json")


@bp.post("/signin/verify")
def signin_verify():
    chal = _take_challenge("auth")
    cred = _json_body().get("credential")
    if chal is None or not isinstance(cred, dict):
        return jerr("That sign-in did not start properly. Try again.", 400)
    try:
        pk_id = passkeys.finish_authentication(g.con, cred, chal)
    except passkeys.PasskeyError as e:
        return jerr(str(e), 400)
    _start_session(pk_id)
    return jsonify(ok=True)


@bp.get("/enroll/<token>")
def enroll(token):
    if not passkeys.token_ok(g.con, token):
        resp = Response(render_template("signin.html", mode="expired"), 410)
    else:
        resp = Response(render_template("signin.html", mode="enroll", token=token))
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _enroll_allowed(token):
    return is_editor() or (isinstance(token, str) and passkeys.token_ok(g.con, token))


@bp.post("/enroll/options")
def enroll_options():
    if not _enroll_allowed(_json_body().get("token")):
        return jerr("This enroll link has expired or was already used.", 403)
    opts, chal = passkeys.registration_options(g.con)
    try:
        _keep_challenge("reg", chal)
    except passkeys.PasskeyError as e:
        return jerr(str(e), 429)
    return Response(opts, mimetype="application/json")


@bp.post("/enroll/verify")
def enroll_verify():
    chal = _take_challenge("reg")
    body = _json_body()
    token, cred, label = body.get("token"), body.get("credential"), body.get("label")
    if not _enroll_allowed(token):
        return jerr("This enroll link has expired or was already used.", 403)
    if chal is None or not isinstance(cred, dict):
        return jerr("That enrolment did not start properly. Try again.", 400)
    try:
        pk_id = passkeys.finish_registration(g.con, cred, chal, label if isinstance(label, str) else "",
                                             token if isinstance(token, str) else None)
    except passkeys.PasskeyError as e:
        return jerr(str(e), 400)
    _start_session(pk_id)
    return jsonify(ok=True)


@bp.get("/passkeys")
def passkeys_page():
    if not is_editor():
        return redirect(url_for("lk.signin"))
    return render_template("passkeys.html", keys=passkeys.list_passkeys(g.con), current=session.get("pk"))


@bp.post("/passkeys/<int:pk_id>/remove")
def passkey_remove(pk_id):
    passkeys.remove_passkey(g.con, pk_id)
    return redirect(url_for("lk.passkeys_page") if is_editor() else url_for("lk.index"))


@bp.post("/signout")
def signout():
    passkeys.bump_epoch(g.con)  # one editor, so signing out ends every session, not just this cookie
    session.clear()
    return redirect(url_for("lk.index"))


def read_secret(env_file):
    """LOOKOUT_SECRET from the environment, else from env_file. Only that one key is read from the file:
    it also holds an API key that must stay out of this process's environment."""
    v = os.environ.get("LOOKOUT_SECRET", "").strip()
    if v:
        return v
    try:
        with open(env_file, encoding="utf-8") as f:
            for line in f:
                k, sep, val = line.strip().partition("=")
                if sep and k.strip() == "LOOKOUT_SECRET":
                    return val.strip().strip("\"'")
    except OSError:
        pass
    return None


def create_app(env_file=ENV_FILE):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    # No secret means no sessions: nobody can sign in and every change is refused. There is no fallback key.
    app.secret_key = read_secret(env_file) or None
    app.config.update(
        SESSION_COOKIE_NAME="lk_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_PATH=PREFIX or "/",
        SESSION_COOKIE_SECURE=os.environ.get("LOOKOUT_INSECURE_COOKIE") != "1",
        PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30),
    )
    app.register_blueprint(bp)
    return app


app = create_app()

if __name__ == "__main__":
    app.run("127.0.0.1", 8780, debug=True)
