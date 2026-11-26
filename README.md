# Lookout

A small threat-awareness portal for a security team. It does two things:

1. **Reads public security news feeds** every 30 minutes and ranks each headline 0 to 10 for how much it matters, with a one-line reason and topic tags.
2. **Hosts plain-language write-ups** of the threats worth a closer look, with notes, drafts and tags.

Reading is open. Every change needs a passkey sign-in.

It is one Flask app, one SQLite file and a timer. No JavaScript framework, no build step.

## Status

Lookout is young and runs in one place so far. As we develop it we will update this repo with fixes. Known rough edges today:

- **The local-run steps below have not been tested end to end.** They were written from the code. If one fails, please open an issue.
- **The example feed address is not verified.** Swap in any RSS or Atom feed you trust.
- **The defaults point at the author's own site.** `LOOKOUT_RP_ID` and `LOOKOUT_ORIGIN` must be set to your domain or passkeys will not work.
- **The deploy scripts are specific to one server.** They carry its paths, user and box name. Treat them as a worked example, not an installer.
- **There is no `requirements.txt` yet.** The packages are listed in the install line below.

## What is in the box

| File | What it does |
|---|---|
| `app.py` | The web app: home, write-ups, the ranked feed, sources, sign-in |
| `collect.py` | Reads every enabled feed and stores new headlines |
| `rank.py` | Scores new headlines with a Claude model |
| `passkeys.py` | Passkey (WebAuthn) storage, enrollment and sign-in |
| `card.py`, `fonts/` | Share cards: the picture shown when a link is pasted into a chat. Fonts are Liberation Serif (SIL Open Font License). |
| `cli.py` | Post write-ups, add sources and manage passkeys from a shell |
| `db.py` | The SQLite schema |
| `install.sh`, `gate.sh` | Put the app behind Apache with systemd, and choose how it is guarded |
| `host.sh` | Move the app from a path on a shared site to a hostname of its own |
| `setkey.sh`, `setsecret.sh` | Store the API key and the session secret in `.env` |
| `seed/` | Example write-ups in Markdown |
| `tests/` | pytest suite, including a software passkey for sign-in tests |

## Run it locally

Needs Python 3.10 or newer.

```sh
python3 -m venv venv
venv/bin/pip install flask gunicorn bleach markdown webauthn==3.0.1 pillow feedparser requests beautifulsoup4 anthropic

export LOOKOUT_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
export LOOKOUT_RP_ID=localhost
export LOOKOUT_ORIGIN=http://localhost:8780
export LOOKOUT_INSECURE_COOKIE=1      # local http only; never set this on a real site

venv/bin/python app.py                # http://localhost:8780
```

In a second shell, with the same variables set:

```sh
venv/bin/python cli.py source "CISA advisories" https://www.cisa.gov/cybersecurity-advisories/all.xml
venv/bin/python collect.py -v         # read the feeds now
venv/bin/python cli.py passkey-link   # prints a one-time link; open it to enroll your passkey
venv/bin/python cli.py post --title "First write-up" < seed/faq.md
```

## Settings

All settings are environment variables. `.env` in the app folder is read for the secret and the API key.

| Variable | Meaning | Default |
|---|---|---|
| `LOOKOUT_SECRET` | Signs sign-in sessions. Required. | none |
| `LOOKOUT_RP_ID` | The site's domain, as passkeys see it | the author's site; set yours |
| `LOOKOUT_ORIGIN` | Full site address, `https://your.domain` | the author's site; set yours |
| `LOOKOUT_PREFIX` | URL path the app is served under | none (served at `/`) |
| `LOOKOUT_DB` | Path to the SQLite file | `data/lookout.db` |
| `ANTHROPIC_API_KEY` | Key used for ranking. With no key, ranking is skipped. | none |
| `LOOKOUT_RANK_MODEL` | Model used for ranking | `claude-haiku-5-5` |

## Ranking

`rank.py` sends headlines to the model in batches of 20 and stores a score, a short reason and topics from a fixed list. The rubric is the `SYSTEM` text near the top of `rank.py`; it is written for a financial-institution security team, so change it to fit yours.

Headlines are untrusted text. The model gets no tools and can only return scores, and every value it returns is checked before it is stored.

## Security notes

- **Changes need a passkey.** The app itself refuses any change without a signed-in session; it does not rely on the web server for that.
- **Recovery is over ssh.** `cli.py passkey-link` prints a one-time enrollment link, `cli.py passkey-remove N` removes a passkey, and `cli.py signout-all` ends every session at once.
- **Feeds cannot reach inward.** The collector refuses any feed address that resolves to a private or local address, and checks every redirect hop.
- **Write-ups are sanitized.** Markdown is rendered and then cleaned before display.
- **Shared domains.** A passkey is tied to the domain. If other apps share that domain, a script on one of them could act as a signed-in editor here, so give Lookout its own hostname when you can.

## Deploying

`install.sh` and `gate.sh` are written for one specific setup: Apache in front, systemd, gunicorn on `127.0.0.1:8780`, and the app folder path set at the top of each script. Read them and change the paths before running them anywhere else. `gate.sh print passkey` shows what it would install without changing anything.

## Tests

```sh
venv/bin/pip install pytest
venv/bin/python -m pytest tests
```

## License

MIT. See [LICENSE](LICENSE).
