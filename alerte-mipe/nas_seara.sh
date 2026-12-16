#!/bin/sh
# Task NAS „partener-eu-seara” (DSM → Task Scheduler, root, luni–vineri 19:20).
# Actualizează alerte-mipe/social/seara.txt pe main; commitul pornește postarea Facebook de seară.
# Fără Docker, fără Python: doar curl. Tokenul (GH_TOKEN) e același ca la „alerte-mipe-zilnic”.
set -eu
R=mihaicismaru-bit/civora
P=alerte-mipe/social/seara.txt
API=https://api.github.com/repos/$R/contents/$P
H="Authorization: Bearer $GH_TOKEN"
SHA=$(curl -sS -H "$H" "$API?ref=main" | sed -n 's/^ *"sha": *"\([0-9a-f]*\)".*/\1/p' | head -n 1)
C=$(date -u +%FT%TZ | base64)
S=""; [ -n "$SHA" ] && S=",\"sha\":\"$SHA\""
curl -fsS -X PUT -H "$H" -H "Accept: application/vnd.github+json" "$API" \
  -d "{\"message\":\"partener.eu: postare Facebook de seară\",\"content\":\"$C\",\"branch\":\"main\"$S}" >/dev/null
echo "seara.txt actualizat $(date)"
