#!/bin/sh
# Runs the assistant on this computer at http://localhost:8080, with real models and without sign-in.
# Needs blood, caddy, a gcloud login that may use Vertex AI in PROJECT, and a Postgres given by
# PGHOST, PGPORT, PGUSER, PGPASSWORD and PGDATABASE. PROGRAM skips the build.
#   PROJECT=my-project tools/dev.sh
# Arguments go to the program, so this asks its agent Auto every question in a file three times:
#   PROJECT=my-project tools/dev.sh evaluate evals/assistant.json Auto 3
set -eu
cd "$(dirname "$0")/.."
port=${PORT:-8080} server=$((${PORT:-8080} + 10)) out=$((${PORT:-8080} + 11))
if [ -z "${PROGRAM:-}" ]; then PROGRAM=$(mktemp -d)/assistant; blood build assistant.main -o "$PROGRAM"; fi
PORT=$port SERVER_PORT=$server EGRESS_PORT=$out "${CADDY:-caddy}" run --adapter caddyfile --config deploy/Caddyfile 2>/dev/null &
gateway=$!
trap 'kill $gateway' EXIT INT TERM
echo "open http://localhost:$port (the Google token lasts an hour)"
DEV_USER=${DEV_USER:-you@example.com} SERVER_PORT=$server GOOGLE_TOKEN=$(gcloud auth print-access-token) \
GOOGLE_MODELS_URL=http://127.0.0.1:$out/model/v1/projects/$PROJECT/locations/eu DOCS_MCP_URL=http://127.0.0.1:$out/mcp/learn \
AGENTS_DIR=${AGENTS_DIR:-apps/assistant/agents} SKILLS_DIR=${SKILLS_DIR:-apps/assistant/skills} WORKFLOWS_DIR=${WORKFLOWS_DIR:-apps/assistant/workflows} \
EMBEDDINGS_URL=http://127.0.0.1:$out/model/v1/projects/$PROJECT/locations/eu/publishers/google/models/gemini-embedding-2:batchEmbedContents \
DATABASE_HOST=${PGHOST:-127.0.0.1} DATABASE_PORT=${PGPORT:-5432} DATABASE_USER=${PGUSER:-agent} DATABASE_PASSWORD=${PGPASSWORD:-} DATABASE_NAME=${PGDATABASE:-agents} "$PROGRAM" "$@"
