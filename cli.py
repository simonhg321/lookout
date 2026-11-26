"""Command line for Lookout, used over ssh so a Claude can post without a web login.

    python cli.py post --title "T" [--author dsc] [--tags a,b] [--source-url URL] [--slug s] < body.md
    python cli.py post --slug existing-slug --update < body.md      replace the body of an existing post
    python cli.py note --slug s [--author dsc] < note.txt
    python cli.py source NAME URL
    python cli.py list
    python cli.py items [--hours 48] [--min-score N]   feed headlines, best first (tab-separated)
    python cli.py junk-item ID [ID ...]   hide feed headlines that are ads or junk (can be undone)
    python cli.py unjunk-item ID [ID ...] put them back
    python cli.py junked                  list hidden feed headlines
    python cli.py passkey-link            one-time link to enroll a passkey (recovery over ssh)
    python cli.py passkeys                list enrolled passkeys
    python cli.py passkey-remove N        remove passkey number N
    python cli.py signout-all             end every signed-in session (the kill switch)
"""
import argparse
import os
import re
import sys

import db

PREFIX_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prefix.txt")


def public_prefix():
    if "LOOKOUT_PREFIX" in os.environ:  # set on purpose (may be empty: Lookout on its own hostname)
        return os.environ["LOOKOUT_PREFIX"].rstrip("/")
    if os.path.exists(PREFIX_FILE):
        with open(PREFIX_FILE) as f:
            h = re.sub(r"[^a-f0-9]", "", f.read().strip())
        if not h:
            print("prefix.txt has no usable prefix; set LOOKOUT_PREFIX or fix the file", file=sys.stderr)
            sys.exit(1)
        return "/x-" + h + "/lookout"
    return ""


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("post")
    p.add_argument("--title"); p.add_argument("--author", default="dsc"); p.add_argument("--tags", default="")
    p.add_argument("--source-url", default=""); p.add_argument("--slug"); p.add_argument("--update", action="store_true")
    n = sub.add_parser("note")
    n.add_argument("--slug", required=True); n.add_argument("--author", default="dsc")
    s = sub.add_parser("source"); s.add_argument("name"); s.add_argument("url")
    sub.add_parser("list")
    it = sub.add_parser("items"); it.add_argument("--hours", type=int, default=48); it.add_argument("--min-score", type=int, default=0)
    for name in ("junk-item", "unjunk-item"):
        sub.add_parser(name).add_argument("ids", type=int, nargs="+")
    sub.add_parser("junked")
    sub.add_parser("passkey-link")
    sub.add_parser("passkeys")
    pr = sub.add_parser("passkey-remove"); pr.add_argument("n", type=int)
    sub.add_parser("signout-all")
    a = ap.parse_args(argv)
    con = db.connect()
    t = db.now()

    if a.cmd == "post":
        body = sys.stdin.read()
        if a.update:
            row = con.execute("SELECT id FROM posts WHERE slug=?", (a.slug,)).fetchone()
            if not row:
                sys.exit(f"no post with slug {a.slug!r}")
            con.execute("UPDATE posts SET body_md=?, updated=? WHERE id=?", (body, t, row["id"]))
            if a.title:
                con.execute("UPDATE posts SET title=? WHERE id=?", (a.title, row["id"]))
            slug = a.slug
        else:
            if not a.title:
                sys.exit("--title is required for a new post")
            slug = db.slugify(con, a.title, a.slug)
            con.execute("INSERT INTO posts (slug,title,body_md,author,tags,source_url,created,updated) VALUES (?,?,?,?,?,?,?,?)",
                        (slug, a.title, body, a.author, a.tags, a.source_url, t, t))
        con.commit()
        print(slug)
    elif a.cmd == "note":
        row = con.execute("SELECT id FROM posts WHERE slug=?", (a.slug,)).fetchone()
        if not row:
            sys.exit(f"no post with slug {a.slug!r}")
        con.execute("INSERT INTO notes (post_id,author,body,created) VALUES (?,?,?,?)", (row["id"], a.author, sys.stdin.read().strip(), t))
        con.commit()
        print("note added")
    elif a.cmd == "source":
        con.execute("INSERT OR IGNORE INTO sources (name,url) VALUES (?,?)", (a.name, a.url))
        con.commit()
        print("ok")
    elif a.cmd in ("items", "junked"):
        import datetime as dt
        sql = ("SELECT i.id, i.score, s.name AS source, i.published, i.title, i.url, i.why "
               "FROM items i JOIN sources s ON s.id=i.source_id ")
        if a.cmd == "junked":
            rows = con.execute(sql + "WHERE i.hidden=1 ORDER BY i.published DESC").fetchall()
        else:
            since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=a.hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            rows = con.execute(sql + "WHERE i.hidden=0 AND i.published>=? AND COALESCE(i.score,0)>=? "
                               "ORDER BY COALESCE(i.score,-1) DESC, i.published DESC", (since, a.min_score)).fetchall()
        clean = lambda v: " ".join(str(v).split())  # headlines are outside text: keep each on one line
        print("id\tscore\tsource\tpublished\ttitle\turl\twhy")
        for r in rows:
            print("\t".join(clean("-" if v is None else v) for v in r))
    elif a.cmd in ("junk-item", "unjunk-item"):
        n = 0
        for i in a.ids:
            n += con.execute("UPDATE items SET hidden=? WHERE id=?", (1 if a.cmd == "junk-item" else 0, i)).rowcount
        con.commit()
        print(f"{n} of {len(a.ids)} headlines {'hidden' if a.cmd == 'junk-item' else 'put back'}")
    elif a.cmd == "passkey-link":
        import passkeys
        origin = os.environ.get("LOOKOUT_ORIGIN", "https://instockornot.club")
        print(f"{origin}{public_prefix()}/enroll/{passkeys.new_enroll_token(con)}")
        print("Good for 10 minutes, one use.")
    elif a.cmd == "passkeys":
        import passkeys
        rows = passkeys.list_passkeys(con)
        if not rows:
            print("No passkeys enrolled. Run: python cli.py passkey-link")
        else:
            print("id  label  created  last used")
            for r in rows:
                print(f"{r['id']}  {r['label'] or '-'}  {r['created']}  {r['last_used'] or 'never'}")
    elif a.cmd == "signout-all":
        import passkeys
        passkeys.bump_epoch(con)
        print("All sessions ended.")
    elif a.cmd == "passkey-remove":
        import passkeys
        if passkeys.remove_passkey(con, a.n):
            print("removed")
        else:
            print(f"no passkey {a.n}", file=sys.stderr)
            sys.exit(1)
    elif a.cmd == "list":
        for r in con.execute("SELECT slug,status,author,updated,title FROM posts ORDER BY updated DESC"):
            print(f"{r['updated']}  {r['status']:<6} {r['author']:<8} {r['slug']:<40} {r['title']}")
        print()
        for r in con.execute("SELECT name,enabled,last_checked,last_status FROM sources ORDER BY name"):
            print(f"{'on ' if r['enabled'] else 'off'} {r['name']:<28} {r['last_checked'] or 'never':<21} {r['last_status'] or ''}")


if __name__ == "__main__":
    main()
