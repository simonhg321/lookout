# Lookout: passkey sign-in (short design)

Date: 2026-11-25. Status: awaiting Simon's approval. Size: small change.

## Intent

Simon signs in to Lookout as editor with a passkey (Touch ID, phone or hardware key) and never types a password. It is for him only: no accounts, no other editors.

## Goals, non-goals, anti-goals

- Goal: every change to the site requires a passkey-backed session. Reading stays open to anyone with the link.
- Goal: losing a passkey is recoverable without a password, through ssh to ironman.
- Non-goal: multiple users, roles, or per-person bylines.
- Non-goal: changing how Claude posts (`cli.py` over ssh writes to the database directly and is unaffected).
- Anti-goal: any moment during rollout when the site can be changed with neither the password nor a passkey.
- Anti-goal: a password that can enroll a passkey (the site would be only as strong as the password).

## Approaches considered

- A. Passkey only; Lookout is the lock; recovery by a one-time link made over ssh. **Picked by Simon 2026-11-25**: a phished password gets an attacker nothing.
- B. Passkey daily, password kept to enroll passkeys. Rejected: still only as strong as the password.
- C. Passkey on top of the Apache password. Rejected: more work at every sign-in, not less.

## Design (DSC's calls unless marked)

- **Library:** `webauthn` (py_webauthn), pinned, installed in the venv on ironman. Python 3.10, Flask 3.1 already there.
- **Identity:** one user, `simon`. Relying party ID `instockornot.club`, origin `https://instockornot.club`. User verification required. Discoverable credentials, so sign-in asks for no username.
- **Storage:** new table `passkeys` (credential id, public key, sign count, label, created, last used) and `enroll_tokens` (sha256 of token, expires, used). Created by `db.py` on connect, like the existing tables.
- **Session:** Flask signed cookie, `HttpOnly`, `Secure`, `SameSite=Lax`, path = the Lookout prefix, 30 days. Secret key in `~/lookout/.env` as `LOOKOUT_SECRET`, generated on ironman, never printed. This replaces the cosmetic `lk_editor` cookie.
- **The lock:** `before_request` refuses every non-GET request without a session. The only exceptions are the sign-in endpoints and the enroll endpoints (which need a valid one-time token or an existing session). Default is refuse: a new route is locked unless listed. The existing cross-site check stays.
- **Enrolling:** `cli.py passkey-link` (run over ssh) prints a one-time link good for 10 minutes. Opening it lets the browser create a passkey. A signed-in editor can add more passkeys from a small Passkeys page, and remove them. `cli.py passkeys` lists them; `cli.py passkey-remove N` removes one.
- **Pages:** "Editor sign-in" in the nav becomes a passkey prompt (small inline script, no outside JavaScript). "Reader view" becomes "Sign out". Editor GET pages (`/new`, `/edit`, `/junk`, Passkeys) redirect when not signed in, as now.
- **Apache:** `gate.sh` gets a `passkey` mode (no Apache password; Lookout guards changes) and keeps `closed` (password to read anything, passkey still needed to change). `open` and `read-open` are removed. `gate.sh --undo` restores the previous file.

## Rollout order (so the site is never unguarded)

1. Deploy the app with the lock ON while Apache is still `read-open`. Changes now need the password and a passkey.
2. Simon enrolls his first passkey from a one-time link (the Apache password prompt still appears here, once).
3. Check: sign-in works; every change route refuses without a session, tested from outside.
4. Simon runs `sudo ~/lookout/gate.sh passkey`. Password prompts stop.
5. Check again from outside. Old copies and a database backup are kept, as before.

## Testing

- Automated, local: every POST route refused without a session; token is single-use and expires; sign-in rejects a wrong challenge, wrong origin and unknown credential; a full enroll and sign-in using a software authenticator if one is practical in tests.
- By hand, with Simon: the real Touch ID enroll and sign-in on his Mac and phone. This cannot be automated from here.

## Left to the builder

Exact route names, page wording, library version pin, and whether a software authenticator is practical for the automated test.
