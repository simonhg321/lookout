#!/usr/bin/env bash
# install.sh — put Lookout behind Apache on ironman and start it. Run ON IRONMAN with sudo.
#
#   sudo ~/lookout/install.sh           install and start
#   sudo ~/lookout/install.sh --undo    stop it and take the web path away (app folder, data and password file stay)
#
# What install changes:
#   /etc/systemd/system/lookout.service           the app, as user shg, on 127.0.0.1:8780 only
#   /etc/systemd/system/lookout-collect.{service,timer}   reads the feeds every 30 minutes
#   /etc/apache2/lookout-location.conf            the password-protected web path
#   /etc/apache2/.htpasswd-lookout                the login (you choose the password)
#   /etc/apache2/sites-enabled/default-ssl.conf   ONE line added: Include of the file above
#                                                 (backup: /root/default-ssl.conf.bak-lookout-<stamp>)
set -euo pipefail

APP=/home/shg/lookout
SSL=/etc/apache2/sites-enabled/default-ssl.conf
LOC=/etc/apache2/lookout-location.conf
HTP=/etc/apache2/.htpasswd-lookout
INC="    Include $LOC"
PORT=8780

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
[ -s "$APP/prefix.txt" ] || { echo "missing $APP/prefix.txt" >&2; exit 1; }
PREFIX="/x-$(tr -cd 'a-f0-9' < "$APP/prefix.txt")/lookout"

reload_apache() {
  if apachectl configtest 2>&1 | tee /dev/stderr | grep -q "Syntax OK"; then systemctl reload apache2; return 0; fi
  return 1
}

if [ "${1:-}" = "--undo" ]; then
  systemctl disable --now lookout-collect.timer lookout.service 2>/dev/null || true
  rm -f /etc/systemd/system/lookout.service /etc/systemd/system/lookout-collect.service /etc/systemd/system/lookout-collect.timer
  systemctl daemon-reload
  if grep -qxF "$INC" "$SSL"; then
    cp -p "$SSL" "/root/default-ssl.conf.bak-lookout-undo-$(date +%Y%m%d-%H%M%S)"
    grep -vxF "$INC" "$SSL" > "$SSL.tmp" && cat "$SSL.tmp" > "$SSL" && rm -f "$SSL.tmp"
  fi
  rm -f "$LOC"
  reload_apache || { echo "Apache config test FAILED after undo. Look at the output above." >&2; exit 2; }
  echo "UNDONE. Lookout is stopped and its web path is gone. Kept: $APP (code and data), $HTP."
  exit 0
fi

[ -x "$APP/venv/bin/python" ] || { echo "missing $APP/venv" >&2; exit 1; }
[ "$(grep -c '</VirtualHost>' "$SSL")" = 1 ] || { echo "expected exactly one </VirtualHost> in $SSL. Nothing changed." >&2; exit 1; }
if grep -qF "$LOC" "$SSL"; then echo "Include line is already in $SSL (re-run is fine)."; fi

echo "== 1/4 login for the portal"
if [ ! -s "$HTP" ]; then
  echo "Choose the password for user 'simon':"
  htpasswd -B -c "$HTP" simon
  chown root:www-data "$HTP"; chmod 640 "$HTP"
else
  echo "$HTP already exists, keeping it. (Add a user later: sudo htpasswd -B $HTP <name>)"
fi

echo "== 2/4 services"
cat > /etc/systemd/system/lookout.service <<UNIT
[Unit]
Description=Lookout portal (Flask, localhost only)
After=network.target

[Service]
Type=simple
User=shg
WorkingDirectory=$APP
Environment=LOOKOUT_PREFIX=$PREFIX
ExecStart=$APP/venv/bin/python -m gunicorn --workers 2 --bind 127.0.0.1:$PORT app:app
Restart=on-failure
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/lookout-collect.service <<UNIT
[Unit]
Description=Lookout feed collection

[Service]
Type=oneshot
User=shg
WorkingDirectory=$APP
ExecStart=$APP/venv/bin/python $APP/collect.py
NoNewPrivileges=true
UNIT
cat > /etc/systemd/system/lookout-collect.timer <<UNIT
[Unit]
Description=Lookout feed collection every 30 minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=30min

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now lookout.service lookout-collect.timer
sleep 2
systemctl is-active --quiet lookout.service || { echo "lookout.service did not start:" >&2; journalctl -u lookout.service -n 20 --no-pager >&2; exit 3; }
echo "lookout.service is running"

echo "== 3/4 Apache"
cat > "$LOC" <<CONF
# Lookout portal: reverse proxy to the local Flask app. Added by ~/lookout/install.sh
<Location "$PREFIX">
    ProxyPass         "http://127.0.0.1:$PORT$PREFIX"
    ProxyPassReverse  "http://127.0.0.1:$PORT$PREFIX"
    AuthType Basic
    AuthName "Lookout"
    AuthUserFile $HTP
    Require valid-user
    Header set Cache-Control "no-store, no-cache, must-revalidate, private"
    Header set X-Robots-Tag "noindex, nofollow, noarchive"
</Location>
CONF
BAK="/root/default-ssl.conf.bak-lookout-$(date +%Y%m%d-%H%M%S)"
if ! grep -qF "$LOC" "$SSL"; then
  cp -p "$SSL" "$BAK"
  awk -v inc="$INC" '/<\/VirtualHost>/{print inc} {print}' "$BAK" > "$SSL.tmp" && cat "$SSL.tmp" > "$SSL" && rm -f "$SSL.tmp"
  echo "added one Include line; backup at $BAK"
fi
if ! reload_apache; then
  echo "Apache config test FAILED. Putting the old config back." >&2
  [ -f "$BAK" ] && cp -p "$BAK" "$SSL"
  rm -f "$LOC"
  exit 4
fi

echo "== 4/4 check"
code_no=$(curl -s -o /dev/null -w '%{http_code}' "https://instockornot.club$PREFIX/" || true)
echo "without a password: HTTP $code_no (want 401)"
echo
echo "DONE. Open:  https://instockornot.club$PREFIX/"
echo "Login: simon and the password you just chose.   Undo: sudo $APP/install.sh --undo"
