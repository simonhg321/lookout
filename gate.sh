#!/usr/bin/env bash
# gate.sh — choose how Lookout is guarded at Apache. Run ON IRONMAN with sudo.
#
#   sudo ~/lookout/gate.sh passkey          no Apache password; Lookout's own passkey lock guards every change
#   sudo ~/lookout/gate.sh closed           Apache password for everything (how install.sh left it)
#   sudo ~/lookout/gate.sh status           show the current mode
#   sudo ~/lookout/gate.sh --undo           put the previous Apache file back (the current one is kept as .undone)
#   ~/lookout/gate.sh print passkey|closed  show what that mode would install; changes nothing, needs no sudo
#   ~/lookout/gate.sh check-lock            ask Lookout itself whether it refuses unsigned changes (no sudo, changes nothing)
#   ~/lookout/gate.sh mode-of <file>        say which mode an Apache file is in (no sudo, changes nothing)
#
# Only /etc/apache2/lookout-location.conf is rewritten (previous copy kept as .prev). Apache is tested before reload.
# passkey mode first checks that Lookout's own lock answers 403 on its own port. If not, nothing is changed.
set -euo pipefail

APP="${LOOKOUT_APP:-/home/shg/lookout}"
LOC=/etc/apache2/lookout-location.conf
HTP=/etc/apache2/.htpasswd-lookout
PORT=8780
MODE="${1:-status}"

usage() { echo "usage: sudo $0 passkey|closed|status|--undo   or   $0 print passkey|closed|check-lock|mode-of <file>" >&2; }

prefix() {
  local h
  h=$(tr -cd 'a-f0-9' < "$APP/prefix.txt") || return 1
  [ -n "$h" ] || { echo "prefix.txt is missing or empty in $APP" >&2; return 1; }
  echo "/x-$h/lookout"
}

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

# Safety interlock for passkey mode: Lookout itself must refuse an unsigned change.
# Args: base URL of the app (no Apache), URL prefix. Goes straight to the app, around Apache, with a
# same-origin Origin header so the app's cross-site check passes and its sign-in check is what answers.
# Needs BOTH HTTP 403 and the text "Sign in first.". There is no way to skip this.
require_app_lock() {
  local base="$1" pfx="$2" out code body
  out=$(curl -s -m 10 -w '\n%{http_code}' -X POST -H "Origin: $base" -d '' "$base$pfx/sources" || true)
  code=${out##*$'\n'}
  body=${out%$'\n'*}
  if [ "$code" != 403 ] || [[ "$body" != *"Sign in first."* ]]; then
    local snip
    snip=${body:0:80}
    snip=${snip//$'\n'/ }
    snip=${snip//$'\r'/ }
    echo "Lookout's own lock did not answer 403 \"Sign in first.\" (got HTTP $code: $snip). NOT changing Apache. The site stays as it is." >&2
    exit 3
  fi
}

# Which mode an Apache file is in: passkey, closed, read-open, open, or unknown.
mode_of() {
  local f="$1" m
  [ -f "$f" ] || { echo unknown; return 0; }
  m=$(grep -o 'gate-mode: [a-z-]*' "$f" | head -n 1 | cut -d' ' -f2 || true)
  if [ -n "$m" ]; then echo "$m"
  elif grep -q 'Require valid-user' "$f" && ! grep -q 'LimitExcept' "$f"; then echo closed
  else echo unknown; fi
}

# Reload Apache. If it fails the new file is on disk but not in effect, so say so plainly.
reload_apache() {
  systemctl reload apache2 || {
    echo "Apache did not reload. The new file is written but NOT in effect. Run: sudo systemctl status apache2" >&2
    exit 4
  }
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
      passkey|closed) P="$(prefix)"; block "$2" "$P"; exit 0 ;;
      *) usage; exit 1 ;;
    esac ;;
  check-lock)
    P="$(prefix)"
    require_app_lock "http://127.0.0.1:${LOOKOUT_PORT:-$PORT}" "$P"
    echo "lock ok"; exit 0 ;;
  mode-of)
    [ -n "${2:-}" ] || { usage; exit 1; }
    mode_of "$2"; exit 0 ;;
  passkey|closed|status|--undo) ;;
  *) usage; exit 1 ;;
esac

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
[ -f "$LOC" ] || { echo "$LOC not found: run install.sh first" >&2; exit 1; }
if [ "$(mode_of "$LOC")" = moved ] && [ "$MODE" != status ]; then
  echo "Lookout has moved to its own hostname (host.sh), so gate.sh no longer applies. To go back: sudo $APP/host.sh --undo" >&2
  exit 1
fi

if [ "$MODE" = status ]; then
  echo "mode: $(mode_now)"
  exit 0
fi

if [ "$MODE" = --undo ]; then
  [ -f "$LOC.prev" ] || { echo "No $LOC.prev to go back to. Nothing changed." >&2; exit 1; }
  PREFIX="$(prefix)"
  case "$(mode_of "$LOC.prev")" in
    passkey) require_app_lock "http://127.0.0.1:$PORT" "$PREFIX" ;;
    closed|read-open) ;;
    open) echo "The previous mode was open, which is retired. Not restoring it." >&2; exit 1 ;;
    *) echo "Could not tell which mode $LOC.prev is in. Not restoring it. Nothing changed." >&2; exit 1 ;;
  esac
  cp -p "$LOC" "$LOC.undone"
  cp -p "$LOC.prev" "$LOC"
  if apache_ok; then
    reload_apache
  else
    echo "Apache config test FAILED. Putting the file back as it was." >&2
    cp -p "$LOC.undone" "$LOC"; exit 2
  fi
  echo "DONE. Mode is now: $(mode_now)"
  exit 0
fi

PREFIX="$(prefix)"
NEW="$(block "$MODE" "$PREFIX")"
if [ "$NEW" = "$(cat "$LOC")" ]; then
  echo "Already in $MODE mode. Nothing changed."
  exit 0
fi

[ "$MODE" = passkey ] && require_app_lock "http://127.0.0.1:$PORT" "$PREFIX"

cp -p "$LOC" "$LOC.prev"
printf '%s\n' "$NEW" > "$LOC"

if apache_ok; then
  reload_apache
else
  echo "Apache config test FAILED. Putting the previous file back." >&2
  cp -p "$LOC.prev" "$LOC"; exit 2
fi
sleep 1
SITE="https://instockornot.club"
READ=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$SITE$PREFIX/" || true)
CHG_OUT=$(curl -s -m 10 -w '\n%{http_code}' -X POST -H "Origin: $SITE" -d 'name=&url=' "$SITE$PREFIX/sources" || true)
CHG=${CHG_OUT##*$'\n'}
CHG_BODY=${CHG_OUT%$'\n'*}
echo "read:                    HTTP $READ"
echo "change without sign-in:  HTTP $CHG"
if [ "$MODE" = passkey ]; then
  echo "expect 200 and 403 with the text \"Sign in first.\" (403 is Lookout refusing)"
  if [ "$READ" = 200 ] && [ "$CHG" = 403 ] && [[ "$CHG_BODY" == *"Sign in first."* ]]; then ok=1; else ok=0; fi
else
  echo "expect 401 and 401 (Apache asking for the password)"
  if [ "$READ" = 401 ] && [ "$CHG" = 401 ]; then ok=1; else ok=0; fi
fi
if [ "$ok" = 1 ]; then echo "CHECKS OK"; else echo "CHECKS DID NOT MATCH. Look at the two lines above."; fi
echo "DONE. Mode is now: $MODE"
