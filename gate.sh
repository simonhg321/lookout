#!/usr/bin/env bash
# gate.sh — choose how Lookout is guarded at Apache. Run ON IRONMAN with sudo.
#
#   sudo ~/lookout/gate.sh passkey          no Apache password; Lookout's own passkey lock guards every change
#   sudo ~/lookout/gate.sh closed           Apache password for everything (how install.sh left it)
#   sudo ~/lookout/gate.sh status           show the current mode
#   sudo ~/lookout/gate.sh --undo           put the previous Apache file back (the current one is kept as .undone)
#   ~/lookout/gate.sh print passkey|closed  show what that mode would install; changes nothing, needs no sudo
#
# Only /etc/apache2/lookout-location.conf is rewritten (previous copy kept as .prev). Apache is tested before reload.
# passkey mode first checks that Lookout's own lock answers 403 on its own port. If not, nothing is changed.
set -euo pipefail

APP="${LOOKOUT_APP:-/home/shg/lookout}"
LOC=/etc/apache2/lookout-location.conf
HTP=/etc/apache2/.htpasswd-lookout
PORT=8780
MODE="${1:-status}"

usage() { echo "usage: sudo $0 passkey|closed|status|--undo   or   $0 print passkey|closed" >&2; }

prefix() { echo "/x-$(tr -cd 'a-f0-9' < "$APP/prefix.txt")/lookout"; }

# The Apache block for one mode, on stdout. Used by "print" and by the writing modes.
block() {
  local mode="$1" prefix="$2" head auth=""
  case "$mode" in
    passkey) head="passkey (no Apache password; Lookout's passkey lock guards changes)" ;;
    closed)  head="closed"
             auth="    AuthType Basic
    AuthName \"Lookout\"
    AuthUserFile $HTP
    Require valid-user
" ;;
    *) echo "block: unknown mode $mode" >&2; return 1 ;;
  esac
  cat <<CONF
# Lookout portal: reverse proxy to the local Flask app. gate-mode: $head
<Location "$prefix">
    ProxyPass         "http://127.0.0.1:$PORT$prefix"
    ProxyPassReverse  "http://127.0.0.1:$PORT$prefix"
${auth}    Header set Cache-Control "no-store, no-cache, must-revalidate, private"
    Header set X-Robots-Tag "noindex, nofollow, noarchive"
</Location>
CONF
}

# Safety interlock for passkey mode: Lookout itself must refuse an unsigned change (403).
# Goes straight to the app port, around Apache. There is no way to skip this.
require_app_lock() {
  local code
  code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' -X POST -H 'Origin: https://instockornot.club' -d '' \
         "http://127.0.0.1:$PORT$PREFIX/sources" || true)
  if [ "$code" != 403 ]; then
    echo "Lookout's own lock did not answer 403 (got $code). NOT changing Apache. The site stays as it is." >&2
    exit 3
  fi
}

apache_ok() { apachectl configtest 2>&1 | tee /dev/stderr | grep -q "Syntax OK"; }

mode_now() {
  if grep -q 'gate-mode' "$LOC"; then grep -o 'gate-mode: [a-z-]*' "$LOC" | cut -d' ' -f2; else echo "closed (as installed)"; fi
}

case "$MODE" in
  open|read-open)
    usage
    echo "open and read-open were retired: Lookout's own passkey lock now guards changes. Use: passkey" >&2
    exit 1 ;;
  print)
    case "${2:-}" in
      passkey|closed) block "$2" "$(prefix)"; exit 0 ;;
      *) usage; exit 1 ;;
    esac ;;
  passkey|closed|status|--undo) ;;
  *) usage; exit 1 ;;
esac

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
[ -f "$LOC" ] || { echo "$LOC not found: run install.sh first" >&2; exit 1; }

if [ "$MODE" = status ]; then
  echo "mode: $(mode_now)"
  exit 0
fi

if [ "$MODE" = --undo ]; then
  [ -f "$LOC.prev" ] || { echo "No $LOC.prev to go back to. Nothing changed." >&2; exit 1; }
  cp -p "$LOC" "$LOC.undone"
  cp -p "$LOC.prev" "$LOC"
  if apache_ok; then
    systemctl reload apache2
  else
    echo "Apache config test FAILED. Putting the file back as it was." >&2
    cp -p "$LOC.undone" "$LOC"; exit 2
  fi
  echo "DONE. Mode is now: $(mode_now)"
  exit 0
fi

PREFIX="$(prefix)"
[ "$MODE" = passkey ] && require_app_lock

NEW="$(block "$MODE" "$PREFIX")"
cp -p "$LOC" "$LOC.prev"
printf '%s\n' "$NEW" > "$LOC"

if apache_ok; then
  systemctl reload apache2
else
  echo "Apache config test FAILED. Putting the previous file back." >&2
  cp -p "$LOC.prev" "$LOC"; exit 2
fi
sleep 1
echo "read:                    HTTP $(curl -s -o /dev/null -w '%{http_code}' "https://instockornot.club$PREFIX/")"
echo "change without sign-in:  HTTP $(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Origin: https://instockornot.club' -d 'name=&url=' "https://instockornot.club$PREFIX/sources")"
if [ "$MODE" = passkey ]; then
  echo "expect 200 and 403 (403 is Lookout refusing)"
else
  echo "expect 401 and 401 (Apache asking for the password)"
fi
echo "DONE. Mode is now: $MODE"
