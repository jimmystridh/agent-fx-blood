#!/bin/bash
# Starts the agent server and the proxy in front of it. When one of them ends, or the platform wants the
# container to stop, both are asked to finish what they are doing.
set -u
endpoint=${FOUNDRY_PROJECT_ENDPOINT:?is set by Foundry}
scheme=${endpoint%%://*}
place=${endpoint#*://}
export PROJECT_ORIGIN="$scheme://${place%%/*}"
export PROJECT_PATH="/${place#*/}"
export PROJECT_URL="http://127.0.0.1:${EGRESS_PORT:-8081}/project"
export ENTRA_LOGIN_URL="http://127.0.0.1:${EGRESS_PORT:-8081}/entra"
stop=
trap "stop=yes" TERM INT
server & server=$!
caddy run --adapter caddyfile --config "${CADDYFILE:-/etc/caddy/Caddyfile}" & proxy=$!
while [ -z "$stop" ] && kill -0 "$server" 2>/dev/null && kill -0 "$proxy" 2>/dev/null; do sleep 1 & wait $!; done
kill -TERM "$server" "$proxy" 2>/dev/null
wait "$server"
status=$?
wait "$proxy"
exit "$status"
