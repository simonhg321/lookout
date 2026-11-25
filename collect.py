"""Read every enabled feed and store new headlines. Run by a timer; safe to run by hand.

    python collect.py            read all enabled sources
    python collect.py -v         same, and print one line per source
"""
import calendar
import datetime as dt
import ipaddress
import socket
import sys
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

import db

UA = "lookout-feedreader/0.1"
MAX_BYTES = 3 * 1024 * 1024


def text_only(html, cap=600):
    t = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    return t[:cap] + ("…" if len(t) > cap else "")


def check_public(url):
    """Refuse addresses on this machine or a private network, so a feed address cannot be used to reach
    local services (the fleet tunnel on :8443, the other apps on this box)."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("not an http(s) address")
    for info in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP):
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError(f"refused: {u.hostname} is not a public address")


def fetch(url):
    for _ in range(5):  # follow redirects by hand so every hop is checked
        check_public(url)
        r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, */*"},
                         timeout=20, stream=True, allow_redirects=False)
        if r.is_redirect and r.headers.get("Location"):
            url = urljoin(url, r.headers["Location"])
            continue
        break
    else:
        raise ValueError("too many redirects")
    r.raise_for_status()
    body = r.raw.read(MAX_BYTES + 1, decode_content=True)
    if len(body) > MAX_BYTES:
        raise ValueError("feed larger than 3 MB")
    return body


def collect_one(con, src):
    feed = feedparser.parse(fetch(src["url"]))
    if feed.bozo and not feed.entries:
        raise ValueError(f"not a readable feed: {feed.bozo_exception}")
    new = 0
    for e in feed.entries[:100]:
        url = e.get("link", "")
        guid = e.get("id") or url or e.get("title", "")
        if not guid:
            continue
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        published = (dt.datetime.fromtimestamp(calendar.timegm(stamp), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                     if stamp else db.now())
        cur = con.execute(
            "INSERT OR IGNORE INTO items (source_id,guid,title,url,summary,published,fetched) VALUES (?,?,?,?,?,?,?)",
            (src["id"], guid[:500], (text_only(e.get("title") or "", 300) or "(no headline)"), url[:1000],
             text_only(e.get("summary", "")), published, db.now()))
        new += cur.rowcount
    return new


def main(verbose=False):
    con = db.connect()
    for src in con.execute("SELECT * FROM sources WHERE enabled=1 ORDER BY name").fetchall():
        try:
            n = collect_one(con, src)
            status = f"ok, {n} new"
        except Exception as e:  # keep going; the error is recorded and shown on the Sources page
            status = f"ERROR: {type(e).__name__}: {str(e)[:200]}"
        con.execute("UPDATE sources SET last_checked=?, last_status=? WHERE id=?", (db.now(), status, src["id"]))
        con.commit()
        if verbose:
            print(f"{src['name']:<28} {status}")
    con.close()
    try:  # scoring is optional: a problem there must never stop collection
        import rank
        rank.main(verbose=verbose)
    except Exception as e:
        if verbose:
            print(f"ranking failed: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main(verbose="-v" in sys.argv)
