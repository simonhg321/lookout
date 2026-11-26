import os
import re
import sys

import pytest

import cli
import db
import passkeys


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "PREFIX_FILE", str(tmp_path / "prefix.txt"))
    monkeypatch.delenv("LOOKOUT_PREFIX", raising=False)
    monkeypatch.setenv("LOOKOUT_ORIGIN", "https://instockornot.club")


def add_passkey(con, n, label="phone"):
    con.execute("INSERT INTO passkeys(credential_id, public_key, sign_count, label, created) VALUES(?,?,?,?,?)",
                (b"cred%d" % n, b"key", 0, label, db.now()))
    con.commit()


def link_token(out):
    lines = out.strip().splitlines()
    assert len(lines) == 2 and lines[1] == "Good for 10 minutes, one use."
    m = re.fullmatch(r"https://instockornot\.club(.*)/enroll/([\w-]+)", lines[0])
    assert m, lines[0]
    return m.group(1), m.group(2)


def test_link_token_is_valid(con, capsys):
    cli.main(["passkey-link"])
    prefix, token = link_token(capsys.readouterr().out)
    assert prefix == ""
    assert passkeys.token_ok(con, token)


def test_link_prefix_from_file_and_env(con, capsys, tmp_path, monkeypatch):
    (tmp_path / "prefix.txt").write_text(" ab12\n")
    cli.main(["passkey-link"])
    assert link_token(capsys.readouterr().out)[0] == "/x-ab12/lookout"
    monkeypatch.setenv("LOOKOUT_PREFIX", "/env/")  # the environment wins over the file
    cli.main(["passkey-link"])
    assert link_token(capsys.readouterr().out)[0] == "/env"
    monkeypatch.setenv("LOOKOUT_PREFIX", "")  # own hostname: set, and empty
    cli.main(["passkey-link"])
    assert link_token(capsys.readouterr().out)[0] == ""


def test_site_env_file(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("ANTHROPIC_API_KEY=secret-key\nLOOKOUT_PREFIX=\nLOOKOUT_RP_ID='lookout.example.org'\n"
                 "LOOKOUT_ORIGIN=https://lookout.example.org\nLOOKOUT_SECRET=s\n")
    for k in ("LOOKOUT_PREFIX", "LOOKOUT_RP_ID", "ANTHROPIC_API_KEY", "LOOKOUT_SECRET"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LOOKOUT_ORIGIN", "https://already.set")
    db.load_site_env(str(f))
    try:
        assert os.environ["LOOKOUT_PREFIX"] == ""
        assert os.environ["LOOKOUT_RP_ID"] == "lookout.example.org"
        assert os.environ["LOOKOUT_ORIGIN"] == "https://already.set"  # the environment wins
        assert "ANTHROPIC_API_KEY" not in os.environ and "LOOKOUT_SECRET" not in os.environ
    finally:
        os.environ.pop("LOOKOUT_PREFIX", None)
        os.environ["LOOKOUT_RP_ID"] = "localhost"
    db.load_site_env(str(tmp_path / "missing"))  # no file is fine


def test_list_and_remove(con, capsys):
    cli.main(["passkeys"])
    assert capsys.readouterr().out.strip() == "No passkeys enrolled. Run: python cli.py passkey-link"
    add_passkey(con, 1, "phone")
    add_passkey(con, 2, "laptop")
    cli.main(["passkeys"])
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0] == "id  label  created  last used"
    assert len(lines) == 3 and "phone" in lines[1] and "laptop" in lines[2]
    cli.main(["passkey-remove", "1"])
    assert capsys.readouterr().out.strip() == "removed"
    assert [r["label"] for r in passkeys.list_passkeys(con)] == ["laptop"]
    with pytest.raises(SystemExit) as e:
        cli.main(["passkey-remove", "1"])
    assert e.value.code == 1
    assert "no passkey 1" in capsys.readouterr().err


def test_remove_last_then_link_still_works(con, capsys):
    add_passkey(con, 1)
    cli.main(["passkey-remove", "1"])
    capsys.readouterr()
    assert passkeys.list_passkeys(con) == []
    cli.main(["passkey-link"])
    assert passkeys.token_ok(con, link_token(capsys.readouterr().out)[1])


def test_list_command_still_runs(con, capsys):
    cli.main(["list"])
    capsys.readouterr()


def test_link_refuses_prefix_file_without_hex(con, capsys, tmp_path):
    (tmp_path / "prefix.txt").write_text("zzz\n")
    with pytest.raises(SystemExit) as e:
        cli.main(["passkey-link"])
    assert e.value.code == 1
    cap = capsys.readouterr()
    assert "prefix.txt has no usable prefix; set LOOKOUT_PREFIX or fix the file" in cap.err
    assert "/x-/lookout" not in cap.out
    assert con.execute("SELECT COUNT(*) FROM enroll_tokens").fetchone()[0] == 0


def test_list_runs_without_passkeys_library(con, capsys, monkeypatch):
    import importlib
    monkeypatch.setitem(sys.modules, "passkeys", None)
    importlib.reload(cli)  # a top-level "import passkeys" would fail right here
    cli.main(["list"])
    capsys.readouterr()
    with pytest.raises(ImportError):
        cli.main(["passkeys"])


def add_item(con, n, title, score=None, hours_ago=1, hidden=0):
    import datetime as dt
    con.execute("INSERT OR IGNORE INTO sources (id,name,url) VALUES (1,'Feed','https://example.org/feed')")
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    con.execute("INSERT INTO items (id,source_id,guid,title,url,published,fetched,hidden,score,why) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (n, 1, f"g{n}", title, f"https://example.org/{n}", when, when, hidden, score, "because"))
    con.commit()


def item_ids(out):
    lines = out.strip().splitlines()
    assert lines[0].split("\t") == ["id", "score", "source", "published", "title", "url", "why"]
    return [int(l.split("\t")[0]) for l in lines[1:]]


def test_items_best_first_recent_only(con, capsys):
    add_item(con, 1, "low", score=2)
    add_item(con, 2, "high\twith a tab\nand a newline", score=9)
    add_item(con, 3, "old", score=10, hours_ago=100)
    add_item(con, 4, "hidden", score=10, hidden=1)
    add_item(con, 5, "unranked")
    cli.main(["items"])
    out = capsys.readouterr().out
    assert item_ids(out) == [2, 1, 5]
    assert all(len(l.split("\t")) == 7 for l in out.strip().splitlines())
    cli.main(["items", "--min-score", "7", "--hours", "200"])
    assert item_ids(capsys.readouterr().out) == [3, 2]


def test_junk_item_and_back(con, capsys):
    add_item(con, 1, "Sponsored: buy our thing", score=1)
    add_item(con, 2, "real news", score=8)
    cli.main(["junk-item", "1", "99"])
    assert capsys.readouterr().out.strip() == "1 of 2 headlines hidden"
    cli.main(["items"])
    assert item_ids(capsys.readouterr().out) == [2]
    cli.main(["junked"])
    assert item_ids(capsys.readouterr().out) == [1]
    cli.main(["unjunk-item", "1"])
    assert capsys.readouterr().out.strip() == "1 of 1 headlines put back"
    cli.main(["items"])
    assert item_ids(capsys.readouterr().out) == [2, 1]
