"""SQLite storage for Lookout. One file, no migrations framework: add columns by hand as we iterate."""
import os
import sqlite3
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
SITE_KEYS = ("LOOKOUT_PREFIX", "LOOKOUT_RP_ID", "LOOKOUT_ORIGIN")


def load_site_env(path=None):
    """Where the site lives (path prefix, passkey domain, full address), from .env, so the web app and cli.py
    agree. Values already in the environment win. Only these three keys are read: the file also holds an
    API key that must stay out of the web app's environment."""
    try:
        with open(path or os.path.join(HERE, ".env"), encoding="utf-8") as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep and k.strip() in SITE_KEYS:
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
    except OSError:
        pass


load_site_env()
DB_PATH = os.environ.get("LOOKOUT_DB", os.path.join(HERE, "data", "lookout.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY,
  slug TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL,
  body_md TEXT NOT NULL DEFAULT '',
  author TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',      -- draft | ready | junk
  tags TEXT NOT NULL DEFAULT '',
  source_url TEXT NOT NULL DEFAULT '',
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY,
  post_id INTEGER NOT NULL REFERENCES posts(id),
  author TEXT NOT NULL,
  body TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'rss',
  url TEXT UNIQUE NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_checked TEXT,
  last_status TEXT
);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES sources(id),
  guid TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '',
  published TEXT NOT NULL,
  fetched TEXT NOT NULL,
  starred INTEGER NOT NULL DEFAULT 0,
  hidden INTEGER NOT NULL DEFAULT 0,
  UNIQUE(source_id, guid)
);
CREATE INDEX IF NOT EXISTS items_published ON items(published DESC);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys (
  id INTEGER PRIMARY KEY, credential_id BLOB UNIQUE NOT NULL, public_key BLOB NOT NULL,
  sign_count INTEGER NOT NULL DEFAULT 0, label TEXT NOT NULL DEFAULT '', created TEXT NOT NULL, last_used TEXT);
CREATE TABLE IF NOT EXISTS enroll_tokens (
  token_hash TEXT PRIMARY KEY, expires TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS challenges (
  id TEXT PRIMARY KEY, challenge BLOB NOT NULL, purpose TEXT NOT NULL, expires TEXT NOT NULL);
"""

# Columns added after the first release. Each is added once, if missing.
ADDED = {
    "items": [("score", "INTEGER"), ("why", "TEXT NOT NULL DEFAULT ''"), ("topics", "TEXT NOT NULL DEFAULT ''"),
              ("ranked_at", "TEXT"), ("rank_model", "TEXT"), ("rank_tries", "INTEGER NOT NULL DEFAULT 0")],
}


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    for table, cols in ADDED.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, decl in cols:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    con.commit()
    return con


def slugify(con, title, want=None):
    import re
    base = re.sub(r"[^a-z0-9]+", "-", (want or title).lower()).strip("-")[:60] or "post"
    slug, n = base, 2
    while con.execute("SELECT 1 FROM posts WHERE slug=?", (slug,)).fetchone():
        slug, n = f"{base}-{n}", n + 1
    return slug
