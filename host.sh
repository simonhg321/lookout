#!/usr/bin/env bash
# host.sh — move Lookout from its long path on the main site to a hostname of its own. Run ON THE SERVER with sudo.
#
#   sudo ~/lookout/host.sh lookout.example.org    move Lookout to that hostname
#   sudo ~/lookout/host.sh --undo                 go back to the long path, as it was before the move
#   ~/lookout/host.sh print lookout.example.org   show the two Apache files it would write; changes nothing, no sudo
#
# What a move changes (every file is copied to /root/lookout-host-backup first):
#   ~/lookout/.env                                 three lines added: LOOKOUT_PREFIX= (empty), LOOKOUT_RP_ID, LOOKOUT_ORIGIN
#   /etc/systemd/system/lookout.service            the Environment=LOOKOUT_PREFIX line is removed (.env now says it)
#   /etc/apache2/sites-available/lookout-host.conf new: the site for the hostname (and enabled)
#   /etc/apache2/lookout-location.conf             the old long path now redirects to the new hostname
#
# Before Apache is touched, Lookout is restarted and must itself refuse an unsigned change. If it does not,
# or Apache's config test fails, everything is put back.
#
# Passkeys belong to the address they were made on. After a move, enroll again:
#   cd ~/lookout && venv/bin/python cli.py passkey-link
set -euo pipefail

APP="${LOOKOUT_APP:-/home/shg/lookout}"
LOC=/etc/apache2/lookout-location.conf
VH=/etc/apache2/sites-available/lookout-host.conf
UNIT=/etc/systemd/system/lookout.service
LE=/etc/letsencrypt/live
FALLBACK_CERT="${LOOKOUT_FALLBACK_CERT:-$LE/instockornot.club-0001}"
BK=/root/lookout-host-backup
PORT=8780
MODE="${1:-}"

usage() { echo "usage: sudo $0 <hostname> | --undo     or     $0 print <hostname>" >&2; }

prefix() {
  local h
  h=$(tr -cd 'a-f0-9' < "$APP/prefix.txt") || return 1
  [ -n "$h" ] || { echo "prefix.txt is missing or empty in $APP" >&2; return 1; }
  echo "/x-$h/lookout"
}

good_host() { [[ "$1" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]]; }

# The certificate folder to use: the hostname's own if it has one, else the main site's.
cert_dir() { if [ -e "$LE/$1/fullchain.pem" ]; then echo "$LE/$1"; else echo "$FALLBACK_CERT"; fi; }

vhost_block() {
  local host="$1" cert="$2"
  cat <<CONF
# Lookout on its own hostname. Written by host.sh. Reads are open; Lookout's passkey lock guards changes.
<VirtualHost *:443>
    ServerName $host
    SSLEngine on
    SSLCertificateFile    $cert/fullchain.pem
    SSLCertificateKeyFile $cert/privkey.pem
    ProxyPreserveHost On
    RequestHeader set X-Forwarded-Proto "https"
    ProxyPass        / http://127.0.0.1:$PORT/
    ProxyPassReverse / http://127.0.0.1:$PORT/
    Header always set Strict-Transport-Security "max-age=31536000"
    Header always set X-Content-Type-Options "nosniff"
    Header always set Referrer-Policy "strict-origin-when-cross-origin"
    Header always set X-Frame-Options "DENY"
    Header set Cache-Control "no-store, no-cache, must-revalidate, private"
    Header set X-Robots-Tag "noindex, nofollow, noarchive"
    ErrorLog \${APACHE_LOG_DIR}/lookout-error.log
    CustomLog \${APACHE_LOG_DIR}/lookout-access.log combined
</VirtualHost>
<VirtualHost *:80>
    ServerName $host
    Redirect permanent / https://$host/
</VirtualHost>
CONF
}

# The old long path sends people on to the new hostname. 302, not 301, so an undo is not fought by browser caches.
moved_block() {
  local host="$1" pfx="$2"
  cat <<CONF
# Lookout moved to its own hostname ($host). gate-mode: moved
RedirectMatch 302 "^$pfx(/.*)?\$" "https://$host\$1"
CONF
}

# Lookout itself must refuse an unsigned change: HTTP 403 with the text "Sign in first.".
app_lock_ok() {
  local base="http://127.0.0.1:$PORT" pfx="$1" out
  out=$(curl -s -m 10 -w '\n%{http_code}' -X POST -H "Origin: $base" -d '' "$base$pfx/sources" || true)
  [ "${out##*$'\n'}" = 403 ] && [[ "${out%$'\n'*}" == *"Sign in first."* ]]
}

set_site_env() {  # args: lines to add (none = just remove ours). Keeps the file's owner and mode.
  local tmp
  tmp=$(mktemp)
  grep -v -E '^LOOKOUT_(PREFIX|RP_ID|ORIGIN)=' "$APP/.env" > "$tmp" || true
  [ -z "$(tail -c 1 "$tmp")" ] || echo >> "$tmp"
  for l in "$@"; do echo "$l" >> "$tmp"; done
  cat "$tmp" > "$APP/.env"
  rm -f "$tmp"
}

restart_app() {
  systemctl daemon-reload
  systemctl restart lookout.service
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1
    curl -s -m 3 -o /dev/null "http://127.0.0.1:$PORT/" && return 0
  done
  return 1
}

apache_ok() { apachectl configtest 2>&1 | tee /dev/stderr | grep -q "Syntax OK"; }

# Put the long-path setup back from the backup. Used by --undo and by a move that fails part way.
put_back() {
  set_site_env
  cp -p "$BK/lookout.service" "$UNIT"
  cp -p "$BK/lookout-location.conf" "$LOC"
  a2dissite -q lookout-host >/dev/null 2>&1 || true
  restart_app || echo "WARNING: Lookout did not answer after the restart. Run: systemctl status lookout.service" >&2
  if apache_ok; then systemctl reload apache2
  else echo "WARNING: Apache config test failed after putting files back. Run: sudo apachectl configtest" >&2; fi
}

case "$MODE" in
  print)
    HOST="${2:-}"
    good_host "$HOST" || { usage; exit 1; }
    P="$(prefix)"
    echo "## $VH"
    vhost_block "$HOST" "$(cert_dir "$HOST")"
    echo
    echo "## $LOC"
    moved_block "$HOST" "$P"
    exit 0 ;;
  --undo) ;;
  ""|-*) usage; exit 1 ;;
  *) good_host "$MODE" || { echo "that does not look like a hostname: $MODE" >&2; usage; exit 1; } ;;
esac

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }

if [ "$MODE" = --undo ]; then
  [ -f "$BK/lookout.service" ] && [ -f "$BK/lookout-location.conf" ] || { echo "No backup in $BK. Nothing changed." >&2; exit 1; }
  put_back
  P="$(prefix)"
  if app_lock_ok "$P"; then echo "lock ok at the long path"; else echo "WARNING: Lookout's lock did not answer at the long path." >&2; fi
  echo "DONE. Lookout is back on the long path. Passkeys made on the hostname will not work here; the older ones will."
  exit 0
fi

HOST="$MODE"
P="$(prefix)"
[ -f "$LOC" ] || { echo "$LOC not found: run install.sh first" >&2; exit 1; }
[ -f "$APP/.env" ] || { echo "$APP/.env not found: run setsecret.sh first" >&2; exit 1; }
if grep -q 'gate-mode: moved' "$LOC"; then
  echo "Lookout has already moved. To move again, first: sudo $0 --undo" >&2; exit 1
fi
if ! grep -q 'gate-mode: passkey' "$LOC"; then
  echo "The gate is not in passkey mode. Run: sudo $APP/gate.sh passkey   then try again." >&2; exit 1
fi
CERT="$(cert_dir "$HOST")"
[ -e "$CERT/fullchain.pem" ] || { echo "no certificate at $CERT" >&2; exit 1; }
if [ "$CERT" = "$LE/$HOST" ]; then echo "certificate: $HOST has its own"
else echo "certificate: none for $HOST yet, using the main site's ($CERT). Fine behind a proxy that does not check the name; otherwise get one first."; fi

mkdir -p "$BK"
cp -p "$UNIT" "$BK/lookout.service"
cp -p "$LOC" "$BK/lookout-location.conf"
cp -p "$APP/.env" "$BK/env"
chmod 600 "$BK/env"

set_site_env "LOOKOUT_PREFIX=" "LOOKOUT_RP_ID=$HOST" "LOOKOUT_ORIGIN=https://$HOST"
sed -i '/^Environment=LOOKOUT_PREFIX=/d' "$UNIT"
if ! restart_app || ! app_lock_ok ""; then
  echo "Lookout did not come back with its lock working at the new address. Putting everything back." >&2
  put_back; exit 3
fi
echo "lock ok"

vhost_block "$HOST" "$CERT" > "$VH"
moved_block "$HOST" "$P" > "$LOC"
a2ensite -q lookout-host >/dev/null
if apache_ok; then
  systemctl reload apache2 || { echo "Apache did not reload. Putting everything back." >&2; put_back; exit 4; }
else
  echo "Apache config test FAILED. Putting everything back." >&2
  put_back; exit 2
fi
sleep 1

# Checks, asked of this machine's own Apache so they do not depend on DNS.
R="--resolve $HOST:443:127.0.0.1"
READ=$(curl -sk -m 10 $R -o /dev/null -w '%{http_code}' "https://$HOST/" || true)
CHG_OUT=$(curl -sk -m 10 $R -w '\n%{http_code}' -X POST -H "Origin: https://$HOST" -d 'name=&url=' "https://$HOST/sources" || true)
OLD=$(curl -sk -m 10 --resolve instockornot.club:443:127.0.0.1 -o /dev/null -w '%{http_code} %{redirect_url}' "https://instockornot.club$P/feed" || true)
echo "read:                    HTTP $READ   (expect 200)"
echo "change without sign-in:  HTTP ${CHG_OUT##*$'\n'}   (expect 403, Lookout refusing)"
echo "old address:             HTTP ${OLD/$P/<long path>}   (expect 302 to https://$HOST/feed)"
if [ "$READ" = 200 ] && [ "${CHG_OUT##*$'\n'}" = 403 ] && [[ "${CHG_OUT%$'\n'*}" == *"Sign in first."* ]] && [ "$OLD" = "302 https://$HOST/feed" ]; then
  echo "CHECKS OK"
else
  echo "CHECKS DID NOT MATCH. Look at the three lines above. To go back: sudo $0 --undo"
fi
echo "DONE. Lookout is at https://$HOST/"
echo "Next: enroll a passkey for the new address:  cd $APP && venv/bin/python cli.py passkey-link"
