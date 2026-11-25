# Lookout passkey sign-in: rollout on ironman

Code: branch `passkey`, head b103ebd (97 tests; final review "safe to deploy"). Nothing is deployed yet.
Who does what: DSC runs everything as shg over ssh. Simon does two things: enroll, and one sudo command.

Know before starting: from step 2 the Apache password no longer lets anyone edit. It is passkey or ssh from then on.

## Steps

1. Back up the database on ironman: `data/lookout.db.bak-20261125-passkey`.
2. Install and deploy (as shg):
   - `venv/bin/pip install 'webauthn==3.0.1'` (if pip refuses on Python 3.10, STOP and show the error)
   - rsync from the Mac (exclude list in the plan's Global Constraints)
   - `./setsecret.sh` (prints "secret set"; never prints the secret)
   - `venv/bin/python -c "import app, cli, passkeys"` BEFORE reloading; any error here = stop, the old code is still serving
   - `kill -HUP` the lookout.service MainPID; `systemctl is-active lookout.service`
3. Prove the lock stands on its own (as shg, no sudo):
   - `./gate.sh check-lock` must print "lock ok"
   - secret loaded: `curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Origin: http://127.0.0.1:8780' -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8780$PREFIX/signin/options` must be 200 (503 = secret not loaded)
   - from the Mac, anonymous: pages 200; POST to /new, /sources, /collect still 401 (Apache, read-open)
4. Enroll: `venv/bin/python cli.py passkey-link`, give Simon the link at once (10 minutes, one use). His browser shows the old password box once; if the passkey prompt does not follow, press "Save a passkey" again (a failed try does not spend the link).
5. Simon: sign out, sign in with the passkey, star and unstar one headline. Then add a second passkey from another device on the Passkeys page (his spare).
6. Check `venv/bin/python cli.py passkeys` shows at least one passkey with a "last used" time.
7. Show Simon `./gate.sh print passkey` (exactly what will be written). He runs `sudo ~/lookout/gate.sh passkey`. It refuses by itself if the lock check fails. Expect "CHECKS OK".
8. From the Mac, anonymous: pages 200; each change route 403 "Sign in first.". Simon confirms no password box appears any more.

## Backing out (order matters)

- Gate FIRST: `sudo ~/lookout/gate.sh --undo` (or `closed`), then confirm from outside that POST gives 401.
- Only then touch code. The old app has no lock of its own: old code + passkey gate = anyone can edit.
- Kill every session: `venv/bin/python cli.py signout-all`. Lost every passkey: `cli.py passkey-link` again.

## Not tested until this runs

Real Touch ID / iPhone; the Basic-auth box during step 4; gate.sh's root paths (write, reload, undo, closing checks).

## Known and accepted for now

Every other app on instockornot.club is the same site as Lookout to a browser (a script there could act as a signed-in editor). Fix = own hostname. Simon's call; DSC recommended shipping first.
