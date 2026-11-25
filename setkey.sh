#!/usr/bin/env bash
# setkey.sh — store the Anthropic API key Lookout uses to rank headlines. Run ON IRONMAN as shg (no sudo).
#
#   ~/lookout/setkey.sh           asks for the key (typing is hidden), saves it, re-rates the newest 20, then rates the rest
#   ~/lookout/setkey.sh --remove  takes the key away; ranking stops, everything else keeps working
#
# The key goes in ~/lookout/.env, readable only by shg. It is never printed and never lands in shell history.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=.env

if [ "${1:-}" = "--remove" ]; then
  [ -f "$ENVF" ] && grep -v '^ANTHROPIC_API_KEY=' "$ENVF" > "$ENVF.tmp" && mv "$ENVF.tmp" "$ENVF" && chmod 600 "$ENVF"
  echo "Key removed. Ranking will be skipped from the next run."
  exit 0
fi

printf "Paste the API key (hidden), then Enter: "
read -rs KEY; echo
case "$KEY" in sk-ant-*) ;; *) echo "That does not look like an Anthropic API key (should start with sk-ant-). Nothing saved." >&2; exit 1;; esac
umask 077
{ [ -f "$ENVF" ] && grep -v '^ANTHROPIC_API_KEY=' "$ENVF" || true; echo "ANTHROPIC_API_KEY=$KEY"; } > "$ENVF.tmp"
mv "$ENVF.tmp" "$ENVF"; chmod 600 "$ENVF"; unset KEY
echo "Saved to ~/lookout/.env (readable only by shg)."
echo "Now rating: the newest 20 again as a test, then every headline not rated yet. One line per batch of 20."
venv/bin/python rank.py --redo 20 -v
