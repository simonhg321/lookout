"""Lookout: a small private portal for threat write-ups and a feed of collected headlines.

Runs on localhost behind Apache (random path + password). Everything here is meant to be changed.
"""
import base64
import datetime as dt
import os
import subprocess
import sys
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import bleach
import markdown
from flask import Blueprint, Flask, Response, abort, g, redirect, render_template, request, url_for
from markupsafe import Markup

import db

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = os.environ.get("LOOKOUT_PREFIX", "").rstrip("/")
TZ = ZoneInfo("America/Los_Angeles")
EDITOR_COOKIE = "lk_editor"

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
    """Username from the Basic auth header Apache forwards. Falls back to 'simon'."""
    h = request.headers.get("Authorization", "")
    if h.lower().startswith("basic "):
        try:
            return base64.b64decode(h[6:]).decode("utf-8", "replace").split(":", 1)[0][:40] or "simon"
        except Exception:
            pass
    return "simon"


def is_editor():
    """True once this browser has signed in (see /signin). Only decides which buttons are drawn:
    the real lock is Apache, which asks for the password on anything that changes the site."""
    return request.cookies.get(EDITOR_COOKIE) == "1"


@bp.app_context_processor
def _inject():
    return {"editor": is_editor()}


@bp.before_request
def _open():
    g.con = db.connect()
    if request.method == "POST":
        # The browser sends the saved password to this site on any form post, even one started from
        # another site. Only accept posts that started on our own pages.
        src = request.headers.get("Origin") or request.headers.get("Referer") or ""
        ours = {request.host, request.headers.get("X-Forwarded-Host", "")} - {""}
        if urlparse(src).netloc not in ours:
            abort(403, "cross-site post refused")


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


# ---------- pages ----------

@bp.get("/")
def index():
    posts = g.con.execute("SELECT * FROM posts WHERE status!='junk' ORDER BY updated DESC").fetchall()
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
    return render_template("index.html", posts=posts, starred=starred, latest=latest, top=top)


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


@bp.post("/signin")
def signin():
    """Reaching this at all means Apache accepted the password (it guards every POST), so remember that
    this browser is an editor and start drawing the editor buttons."""
    resp = redirect(url_for("lk.index"))
    resp.set_cookie(EDITOR_COOKIE, "1", max_age=90 * 86400, path=PREFIX or "/", httponly=True, samesite="Lax",
                    secure=request.headers.get("X-Forwarded-Proto", request.scheme) == "https")
    return resp


@bp.get("/reader")
def reader_view():
    """Put the editor buttons away again, to see the site as a reader does."""
    resp = redirect(url_for("lk.index"))
    resp.delete_cookie(EDITOR_COOKIE, path=PREFIX or "/")
    return resp


app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
app.register_blueprint(bp)

if __name__ == "__main__":
    app.run("127.0.0.1", 8780, debug=True)
