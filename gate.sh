#!/usr/bin/env bash
# gate.sh — choose who needs the password on Lookout. Run ON IRONMAN with sudo.
#
#   sudo ~/lookout/gate.sh open        no password at all: anyone with the address can read AND change things
#   sudo ~/lookout/gate.sh read-open   anyone with the address can read; saving, posting and adding sources need the password
#   sudo ~/lookout/gate.sh closed      password for everything (how install.sh left it)
#   sudo ~/lookout/gate.sh status      show the current mode
#
# Only /etc/apache2/lookout-location.conf is rewritten (previous copy kept as .prev). Apache is tested before reload.
set -euo pipefail

APP=/home/shg/lookout
LOC=/etc/apache2/lookout-location.conf
HTP=/etc/apache2/.htpasswd-lookout
PORT=8780
MODE="${1:-status}"

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
[ -f "$LOC" ] || { echo "$LOC not found: run install.sh first" >&2; exit 1; }
PREFIX="/x-$(tr -cd 'a-f0-9' < "$APP/prefix.txt")/lookout"

if [ "$MODE" = status ]; then
  echo "mode: $(grep -o 'gate-mode: [a-z-]*' "$LOC" | cut -d' ' -f2 || true)"; [ -n "$(grep -o 'gate-mode' "$LOC" || true)" ] || echo "mode: closed (as installed)"
  exit 0
fi

case "$MODE" in
  open)      AUTH="    # no password" ;;
  read-open) AUTH="    AuthType Basic
    AuthName \"Lookout\"
    AuthUserFile $HTP
    <LimitExcept GET HEAD>
        Require valid-user
    </LimitExcept>" ;;
  closed)    AUTH="    AuthType Basic
    AuthName \"Lookout\"
    AuthUserFile $HTP
    Require valid-user" ;;
  *) echo "usage: sudo $0 open|read-open|closed|status" >&2; exit 1 ;;
esac

cp -p "$LOC" "$LOC.prev"
cat > "$LOC" <<CONF
# Lookout portal: reverse proxy to the local Flask app. gate-mode: $MODE
<Location "$PREFIX">
    ProxyPass         "http://127.0.0.1:$PORT$PREFIX"
    ProxyPassReverse  "http://127.0.0.1:$PORT$PREFIX"
$AUTH
    Header set Cache-Control "no-store, no-cache, must-revalidate, private"
    Header set X-Robots-Tag "noindex, nofollow, noarchive"
</Location>
CONF

if apachectl configtest 2>&1 | tee /dev/stderr | grep -q "Syntax OK"; then
  systemctl reload apache2
else
  echo "Apache config test FAILED. Putting the previous file back." >&2
  cp -p "$LOC.prev" "$LOC"; exit 2
fi
sleep 1
echo "read without password:  HTTP $(curl -s -o /dev/null -w '%{http_code}' "https://instockornot.club$PREFIX/")"
echo "change without password: HTTP $(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Origin: https://instockornot.club' -d 'name=&url=' "https://instockornot.club$PREFIX/sources")"
echo "DONE. Mode is now: $MODE"
