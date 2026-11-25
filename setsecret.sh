#!/usr/bin/env bash
# setsecret.sh — give Lookout the secret key it signs sign-in sessions with. Run ON IRONMAN as shg (no sudo).
#
#   ~/lookout/setsecret.sh    adds LOOKOUT_SECRET to ~/lookout/.env if it is not there yet; changes nothing if it is
#
# The secret is never printed. The file stays readable only by shg. Other lines in .env (the API key) are kept.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
ENVF=.env

if [ -f "$ENVF" ] && grep -q '^LOOKOUT_SECRET=' "$ENVF"; then
  echo "already set"
  exit 0
fi

SECRET="$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")"
[ "${#SECRET}" -ge 40 ] || { echo "Could not make a secret. Nothing saved." >&2; exit 1; }

if [ -f "$ENVF" ]; then cp "$ENVF" "$ENVF.tmp"; else : > "$ENVF.tmp"; fi
# keep the last existing line intact even if it had no trailing newline
if [ -s "$ENVF.tmp" ] && [ -n "$(tail -c 1 "$ENVF.tmp")" ]; then printf '\n' >> "$ENVF.tmp"; fi
printf 'LOOKOUT_SECRET=%s\n' "$SECRET" >> "$ENVF.tmp"
mv "$ENVF.tmp" "$ENVF"
chmod 600 "$ENVF"
unset SECRET
echo "secret set"
