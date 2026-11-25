# Lookout Passkey Sign-In Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Simon signs in to Lookout as editor with a passkey; every change to the site requires that session; no password anywhere.

**Architecture:** A new module `passkeys.py` holds storage, one-time enroll tokens and the WebAuthn ceremonies as plain functions over a SQLite connection. `app.py` gets a signed session cookie, a refuse-by-default lock in `before_request`, and thin routes that call `passkeys.py`. Apache stops asking for a password only after the lock is proven live.

**Tech Stack:** Python 3.10, Flask 3.1, SQLite, `webauthn==3.0.1` (py_webauthn), pytest (local only). Browser side uses `PublicKeyCredential.parseCreationOptionsFromJSON`, `parseRequestOptionsFromJSON` and `credential.toJSON()`; no outside JavaScript.

**Spec:** `/Users/project/lookout/docs/2026-11-25-passkey-sign-in-design.md`

## Global Constraints

- One user, `simon`. Relying party ID `instockornot.club`, name `Lookout`, origin `https://instockornot.club`. All three overridable by env (`LOOKOUT_RP_ID`, `LOOKOUT_ORIGIN`) for local tests only.
- User verification REQUIRED on enroll and sign-in. Resident key REQUIRED (no username at sign-in).
- Session cookie: `HttpOnly`, `Secure`, `SameSite=Lax`, path = `PREFIX or "/"`, lifetime 30 days. Name `lk_session`.
- Secret key: `LOOKOUT_SECRET` in `~/lookout/.env`, 600, never printed. The app reads ONLY that key from the file (not the API key). No secret set = the app refuses every sign-in and every change (fail closed), reads still work.
- Enroll token: 32 random bytes urlsafe, stored as sha256 hex, valid 10 minutes, single use.
- Lock default is refuse. A route is open to POST only if its endpoint is in an explicit allow-list.
- Git: local repo at `/Users/project/lookout`, branch `passkey`. Commit after each task's tests pass. Never delete a file to tidy up; move it to `junk/` (git-ignored).
- Source of truth is `/Users/project/lookout`; ironman gets it by `rsync -a --exclude data --exclude venv --exclude .env --exclude prefix.txt --exclude __pycache__ --exclude junk --exclude tests --exclude docs --exclude .pytest_cache --exclude .git --exclude .gitignore --exclude .superpowers ./ shg@ironman:~/lookout/`, then `kill -HUP` the `lookout.service` MainPID as shg.
- Test interpreter (has flask, bleach, markdown, webauthn 3.0.1, pytest): `/private/tmp/claude-501/-Users-project-dsc/c75e4248-eadd-4791-927e-96c323572377/scratchpad/lktest/venv/bin/python`. Run tests as `<that python> -m pytest tests -v` from `/Users/project/lookout`.
- Nothing on ironman needing `sudo` is run by Claude. Simon runs `gate.sh`.
- Plain wording on every page. No em dashes in page copy.

## Review Focus

1. A POST to any existing change route with no session (and with a forged or expired cookie) must be refused, never executed. Owner: Task 2.
2. A one-time enroll link opened twice, or after 10 minutes, must not enroll a second passkey. Owner: Task 1.
3. Sign-in with a credential that was removed, or with a replayed assertion (old challenge), must fail. Owner: Task 1.
4. `LOOKOUT_SECRET` missing on the server must not fall back to a default key. Owner: Task 2.
5. Removing the last passkey while signed in must still leave recovery possible (the cli link) and must end that session's ability to sign in again. Owner: Task 3.

---

### Task 1: `passkeys.py` (storage, tokens, ceremonies)

**Files:**
- Create: `/Users/project/lookout/passkeys.py`
- Modify: `/Users/project/lookout/db.py` (append two tables to `SCHEMA`)
- Test: `/Users/project/lookout/tests/test_passkeys.py`, `/Users/project/lookout/tests/softauth.py`, `/Users/project/lookout/tests/conftest.py`

**Interfaces (produces):**

```python
RP_ID: str; RP_NAME = "Lookout"; ORIGIN: str; USER = "simon"; TOKEN_TTL = 600

def new_enroll_token(con) -> str                      # returns the raw token; stores sha256 + expiry
def token_ok(con, token: str) -> bool                 # exists, unused, not expired (does not consume)
def registration_options(con) -> tuple[str, bytes]    # (options JSON, challenge); excludes already-enrolled credentials
def finish_registration(con, credential: dict, challenge: bytes, label: str, token: str | None) -> int
    # verifies; if token is given it is consumed in the same transaction (raises PasskeyError if not ok); returns passkeys.id
def authentication_options() -> tuple[str, bytes]
def finish_authentication(con, credential: dict, challenge: bytes) -> int   # returns passkeys.id; updates sign_count, last_used
def list_passkeys(con) -> list[sqlite3.Row]           # id, label, created, last_used
def remove_passkey(con, pk_id: int) -> bool
class PasskeyError(Exception)                         # every verification failure is raised as this, with a plain message
```

Tables (in `db.SCHEMA`):

```sql
CREATE TABLE IF NOT EXISTS passkeys (
  id INTEGER PRIMARY KEY, credential_id BLOB UNIQUE NOT NULL, public_key BLOB NOT NULL,
  sign_count INTEGER NOT NULL DEFAULT 0, label TEXT NOT NULL DEFAULT '', created TEXT NOT NULL, last_used TEXT);
CREATE TABLE IF NOT EXISTS enroll_tokens (
  token_hash TEXT PRIMARY KEY, expires TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
```

- [ ] **Step 1:** Confirm you are on branch `passkey` with a clean tree (`git status`).
- [ ] **Step 2:** Write `tests/conftest.py` (fixture `con`: temp `LOOKOUT_DB`, env `LOOKOUT_RP_ID=localhost`, `LOOKOUT_ORIGIN=http://localhost`) and `tests/softauth.py`: a software authenticator class `SoftAuth(rp_id, origin)` with `create(options_json) -> dict` (ES256 key, `fmt: none` attestation, UP+UV flags, credential JSON as a browser's `toJSON()` would give) and `get(options_json) -> dict` (signed assertion, counter +1). Uses `cryptography` and `cbor2`, which `webauthn` already depends on.
- [ ] **Step 3:** Write failing tests in `tests/test_passkeys.py`:
  - `test_enroll_then_sign_in`: token → `registration_options` → `SoftAuth.create` → `finish_registration` returns an id; `authentication_options` → `SoftAuth.get` → `finish_authentication` returns the same id and `last_used` is set.
  - `test_token_single_use`: second `finish_registration` with the same token raises `PasskeyError`; `token_ok` is False after use.
  - `test_token_expires`: token with `expires` set in the past → `token_ok` False and `finish_registration` raises.
  - `test_wrong_challenge_rejected`: assertion verified against a different challenge raises `PasskeyError`.
  - `test_wrong_origin_rejected`: `SoftAuth(origin="https://evil.example")` assertion raises.
  - `test_removed_passkey_cannot_sign_in`: after `remove_passkey`, `finish_authentication` raises.
  - `test_user_verification_required`: an assertion with the UV flag cleared raises.
  - `test_exclude_enrolled`: `registration_options` JSON lists the existing credential id under `excludeCredentials`.
- [ ] **Step 4:** Run `pytest tests/test_passkeys.py -v` → all FAIL (module missing).
- [ ] **Step 5:** Implement `passkeys.py` and the `db.py` tables. Use `webauthn.generate_registration_options(rp_id=, rp_name=, user_name=USER, user_id=b"simon", authenticator_selection=AuthenticatorSelectionCriteria(resident_key=REQUIRED, user_verification=REQUIRED), exclude_credentials=...)`, `verify_registration_response(..., require_user_verification=True)`, `generate_authentication_options(rp_id=, user_verification=REQUIRED)`, `verify_authentication_response(..., require_user_verification=True)`. Compare token hashes with `hmac.compare_digest`.
- [ ] **Step 6:** Run `pytest tests/test_passkeys.py -v` → all PASS.

### Task 2: the lock, the session and the routes in `app.py`

**Files:**
- Modify: `/Users/project/lookout/app.py`, `templates/base.html`
- Create: `templates/signin.html`, `templates/passkeys.html`, `static/passkey.js`
- Test: `/Users/project/lookout/tests/test_lock.py`

**Interfaces:**
- Consumes: everything in Task 1's block.
- Produces: `is_editor()` now returns `session.get("editor") is True and session.get("pk") is still an enrolled passkey id`. Endpoints: `lk.signin` (GET page), `lk.signin_options` (POST), `lk.signin_verify` (POST), `lk.enroll` (GET `/enroll/<token>` page), `lk.enroll_options` (POST), `lk.enroll_verify` (POST), `lk.passkeys_page` (GET, editor only), `lk.passkey_remove` (POST), `lk.signout` (POST). `OPEN_POSTS = {"lk.signin_options", "lk.signin_verify", "lk.enroll_options", "lk.enroll_verify"}`.

Behavior the tests and signatures do not pin:
- Secret: read `LOOKOUT_SECRET` from the environment, else from the `.env` file next to `app.py` (only that key). If absent, set `app.secret_key = None` and make `is_editor()` False and both `*_verify` routes answer 503 "sign-in is not set up".
- Lock, in `before_request` after the existing cross-site check: non-GET/HEAD and `request.endpoint not in OPEN_POSTS` and not `is_editor()` → 403 with the plain text "Sign in first."
- `enroll_options` / `enroll_verify` accept EITHER a valid token (in the JSON body) OR an editor session. The challenge lives in the session under `chal`, is removed when read, and is tied to its purpose (`"reg"` or `"auth"`).
- On successful sign-in or enroll: `session.clear()`, then `editor=True`, `pk=<id>`, `session.permanent=True`.
- `who()` returns `"simon"` (the Basic-auth parsing goes away). Remove the old `lk_editor` cookie code, `/signin` POST cosmetic route and `/reader`.
- `static/passkey.js`: two functions, `lkEnroll(optionsUrl, verifyUrl, token, label)` and `lkSignIn(optionsUrl, verifyUrl, next)`. If `PublicKeyCredential.parseRequestOptionsFromJSON` is missing, show "This browser is too old for passkeys. Update it and try again." Errors from the server are shown as text in the page, never swallowed.
- `base.html`: reader sees an "Editor sign-in" link to `lk.signin`; editor sees "New write-up", "Passkeys" and a "Sign out" button (POST). Bump `style.css?v=`.

- [ ] **Step 1:** Write failing tests in `tests/test_lock.py` (Flask test client, `LOOKOUT_SECRET=test`, `SoftAuth` for sign-in):
  - `test_every_change_route_refused_without_session`: iterate `app.url_map`, and for every rule that accepts POST and whose endpoint is not in `OPEN_POSTS`, POST with a same-origin `Origin` header → status 403, and the posts/items/sources tables are unchanged.
  - `test_forged_cookie_refused`: a cookie signed with a different secret → 403 on `POST /new`.
  - `test_no_secret_fails_closed`: app built with no `LOOKOUT_SECRET` → `POST /new` 403, `signin_verify` 503, `GET /` 200.
  - `test_full_sign_in_then_change`: enroll via token, sign out, sign in with `SoftAuth`, `POST /new` → 302 and the post exists.
  - `test_sign_out_ends_access`: after `POST /signout`, `POST /new` → 403.
  - `test_removed_passkey_session_dies`: sign in, remove that passkey row directly, `POST /new` → 403.
  - `test_enroll_needs_token_or_session`: `enroll_options` with a bad token and no session → 403.
  - `test_reader_pages_have_no_editor_controls`: `GET /`, `/feed`, `/sources`, `/post/<slug>` as reader contain none of: "New write-up", "Start a write-up", "Move to junk", "Turn off", "Add a source", "Passkeys", "Sign out".
  - `test_cross_site_post_still_refused`: POST with `Origin: https://evil.example` and a valid session → 403.
- [ ] **Step 2:** Run `pytest tests/test_lock.py -v` → FAIL.
- [ ] **Step 3:** Implement per the Interfaces block and the notes above.
- [ ] **Step 4:** Run `pytest tests -v` → all PASS (Task 1 tests included).
- [ ] **Step 5:** Start the app locally against a copy of the live database and load `/`, `/signin`, `/feed` in headless Chrome; read the screenshots; confirm no console errors from `passkey.js` on page load.

### Task 3: recovery from the command line

**Files:**
- Modify: `/Users/project/lookout/cli.py`
- Test: `/Users/project/lookout/tests/test_cli.py`

**Interfaces:**
- Consumes: `passkeys.new_enroll_token`, `list_passkeys`, `remove_passkey`.
- Produces: `python cli.py passkey-link` prints one line, `https://instockornot.club<prefix from prefix.txt or LOOKOUT_PREFIX>/enroll/<token>`, and one line "Good for 10 minutes, one use."; `python cli.py passkeys` prints `id  label  created  last used`; `python cli.py passkey-remove N` prints "removed" or exits 1 with "no passkey N".

- [ ] **Step 1:** Failing tests: `test_link_token_is_valid` (the token in the printed URL passes `token_ok`), `test_list_and_remove`, `test_remove_last_then_link_still_works` (Review Focus 5: remove the only passkey, `passkey-link` still yields a valid token).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `pytest tests -v` → all PASS.

### Task 4: gate script, then rollout on ironman

**Files:**
- Modify: `/Users/project/lookout/gate.sh`
- Create: `/Users/project/lookout/setsecret.sh`

**Decisions:**
- `gate.sh` modes become `passkey` (no `Auth*` lines at all; header comment says Lookout's passkey lock guards changes), `closed` (unchanged), `status`, and `--undo` (copy `$LOC.prev` back, configtest, reload). `open` and `read-open` are removed from the usage text and the `case`. The two closing checks become: "read: HTTP …" and "change without sign-in: HTTP …" (expect 403 from Lookout in `passkey` mode).
- `setsecret.sh` (run on ironman as shg, no sudo): if `.env` has no `LOOKOUT_SECRET`, append one from `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` without echoing it, `chmod 600 .env`, print "secret set". If one exists, print "already set" and change nothing.

- [ ] **Step 1:** `bash -n gate.sh setsecret.sh`.
- [ ] **Step 2 (ironman, as shg):** back up the database (`data/lookout.db.bak-20261125-passkey`); `venv/bin/pip install webauthn==3.0.1` (if pip refuses on Python 3.10, STOP and report the exact error); rsync; `./setsecret.sh`; `kill -HUP` the service; `systemctl is-active lookout.service`.
- [ ] **Step 3 (from this Mac, anonymous):** every page GET 200; `POST /new`, `/sources`, `/collect`, `/item/1/hide`, `/post/faq/status` with a same-origin `Origin` → 401 (Apache, still `read-open`). Then on ironman, straight to `127.0.0.1:8780` with a same-origin `Origin` (bypassing Apache) → 403 from Lookout for each. That second check is the proof the lock stands alone.
- [ ] **Step 4:** `venv/bin/python cli.py passkey-link` over ssh; give Simon the link. He enrolls (Apache's password prompt appears once), signs out, signs in with the passkey, and makes one harmless change (star and unstar a headline).
- [ ] **Step 5:** Tell Simon exactly what `sudo ~/lookout/gate.sh passkey` changes and how to undo it; he runs it.
- [ ] **Step 6 (from this Mac, anonymous):** pages 200; each change route → 403 "Sign in first."; `gate.sh status` says `passkey`. Simon confirms sign-in still works with no password prompt.
- [ ] **Step 7:** Update the FAQ line "Changes need a login, which today is only me" only if Simon wants it changed; update `project_lookout.md` memory, JOURNAL and HANDOFF.
