#!/bin/sh
# Builds, pushes and deploys the assistant. Needs docker (buildx), a gcloud login, and
# deploy/settings.env, which is a filled-in copy of deploy/settings.example.env.
#   deploy/deploy.sh [VERSION]
set -eu
cd "$(dirname "$0")/.."
. deploy/settings.env
version=${1:-$(date -u +%Y%m%d-%H%M%S)} images=$REGION-docker.pkg.dev/$PROJECT_ID/blood-agents

docker build --quiet --platform linux/amd64 --provenance=false -f deploy/Dockerfile --target server --build-arg APP=assistant -t "$images/server:$version" .
docker build --quiet --platform linux/amd64 --provenance=false -f deploy/Dockerfile.gateway -t "$images/gateway:$version" .

DOCKER_HOST=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')} DOCKER_CONFIG=$(mktemp -d)
export DOCKER_HOST DOCKER_CONFIG
trap 'rm -r "$DOCKER_CONFIG"' EXIT
gcloud auth print-access-token | docker login -u oauth2accesstoken --password-stdin "https://$REGION-docker.pkg.dev" >/dev/null
docker push --quiet "$images/server:$version"
docker push --quiet "$images/gateway:$version"

if [ -n "${TELEGRAM_USERS:-}" ]; then telegram="s|#telegram ||; s|TELEGRAM_PEOPLE|$TELEGRAM_USERS|"; else telegram="/#telegram /d"; fi
sed -e "$telegram" -e "s/:VERSION/:$version/" -e "s/PROJECT_ID/$PROJECT_ID/g" -e "s/PROJECT_NUMBER/$PROJECT_NUMBER/g" -e "s/REGION/$REGION/g" deploy/service.yaml > "$DOCKER_CONFIG/service.yaml"
gcloud run services replace "$DOCKER_CONFIG/service.yaml" --project "$PROJECT_ID" --region "$REGION" --quiet
