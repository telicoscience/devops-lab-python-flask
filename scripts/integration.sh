#!/usr/bin/env bash
set -euo pipefail
umask 077
scratch=$(mktemp -d)
project="pulseops-ci-$(openssl rand -hex 8)"
export PULSEOPS_DISPOSABLE="$project"
export MONGO_ROOT_PASSWORD APP_DB_PASSWORD LAB_API_TOKEN PULSEOPS_METRICS_TOKEN API_PORT
MONGO_ROOT_PASSWORD=$(openssl rand -hex 32)
APP_DB_PASSWORD=$(openssl rand -hex 32)
LAB_API_TOKEN=$(openssl rand -hex 32)
PULSEOPS_METRICS_TOKEN=$(openssl rand -hex 32)
API_PORT=0
compose() { docker compose --env-file /dev/null -p "$project" -f docker-compose.yml "$@"; }
cleanup() {
  result=$?
  trap - EXIT
  if (( result != 0 )); then
    compose ps -a --format '{{.Service}} {{.State}} {{.Health}}' || true
    # Only emit aggregate counts. Never print raw application or database logs.
    compose logs --no-color --tail 100 2>/dev/null | awk '
      /ERROR|error/ {errors++} /[Aa]uthentication failed/ {auth++}
      /[Tt]imeout/ {timeouts++}
      END {print "Recent errors:",errors+0,"auth failures:",auth+0,"timeouts:",timeouts+0}' || true
  fi
  compose down -v --remove-orphans || result=1
  docker image rm "$project-broken:local" "$project-stable:local" >/dev/null 2>&1 || true
  rm -rf "$scratch"
  exit "$result"
}
trap cleanup EXIT
compose build api
compose up -d --wait --wait-timeout 150
container=$(compose ps -q api)
docker image inspect "$(docker inspect -f '{{.Image}}' "$container")" -f 'image_bytes={{.Size}}'
uid=$(compose exec -T api id -u)
echo "uid=$uid"
test "$uid" = 10001
compose exec -T api python - < scripts/worker_race.py
test "$(docker inspect -f '{{len .Mounts}}' "$container")" = 0
compose exec -T mongodb mongosh --quiet --eval '
  try { db.getSiblingDB("pulseops").auth("pulseops_app","intentionally-wrong"); }
  catch (e) { if (e.code === 18) { print("auth rejected"); quit(0); } throw e; }
  quit(1)'
API_PORT=$(compose port api 5000 | cut -d: -f2)
curl -fsS "http://127.0.0.1:$API_PORT/status" | grep -q 'No public services yet'
curl -fsS "http://127.0.0.1:$API_PORT/api/v1/public/status" | python -c 'import json,sys; assert json.load(sys.stdin)["services"] == []'
curl -fsS "http://127.0.0.1:$API_PORT/demo" | grep -q 'Synthetic demo'
curl -fsS "http://127.0.0.1:$API_PORT/static/demo.js" | grep -q 'demo-fixture'
test "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$API_PORT/metrics")" = 401
curl -fsS -H "Authorization: Bearer $PULSEOPS_METRICS_TOKEN" "http://127.0.0.1:$API_PORT/metrics" | grep -q 'pulseops_database_ready 1'
curl -fsS -H "Authorization: Bearer $PULSEOPS_METRICS_TOKEN" "http://127.0.0.1:$API_PORT/metrics" | grep -q 'pulseops_api_processes 2'
python scripts/smoke.py write "$scratch/id"
compose exec -T api python -c 'from wsgi import app; from application.monitors import migrate; from application.db import create_connections; from mongoengine.connection import get_db; create_connections(app.config); db=get_db(); migrate(db); migrate(db)'
started=$(docker inspect -f "{{.State.StartedAt}}" "$container")
python scripts/probes.py up
compose stop mongodb
python scripts/probes.py down
curl -fsS -H "Authorization: Bearer $PULSEOPS_METRICS_TOKEN" "http://127.0.0.1:$API_PORT/metrics" | grep -q 'pulseops_database_ready 0'
compose start mongodb
python scripts/probes.py up
test "$started" = "$(docker inspect -f "{{.State.StartedAt}}" "$container")"
python scripts/smoke.py read "$scratch/id"
compose down
API_PORT=0
compose up -d --wait --wait-timeout 150
API_PORT=$(compose port api 5000 | cut -d: -f2)
python scripts/smoke.py read "$scratch/id"

# Export only the exact image that passed both persistence checks.
image=$(docker inspect -f '{{.Image}}' "$(compose ps -q api)")
if [[ -n ${EVIDENCE_DIR:-} ]]; then
  mkdir -p "$EVIDENCE_DIR"
  docker save "$image" -o "$EVIDENCE_DIR/image.tar"
  echo "$image" > "$EVIDENCE_DIR/image.id"
  (cd "$EVIDENCE_DIR" && sha256sum image.tar image.id > SHA256SUMS)
fi

# Simulate a bad release in this randomly named Compose project only.
baseline="$project-stable:local"
candidate="$project-broken:local"
docker tag "$image" "$baseline"
printf 'FROM %s\nENV VERCEL_ENV=preview\n' "$baseline" | docker build -t "$candidate" - >/dev/null
history() {
  compose exec -T api python -c '
import os, sys
from pymongo import MongoClient
table = MongoClient(os.environ["MONGODB_URI"]).get_default_database().drill_history
if sys.argv[1] == "seed":
    table.insert_one({"_id":"fixture", "state":"resolved"})
assert table.find_one({"_id":"fixture"}) == {"_id":"fixture", "state":"resolved"}
' "$1"
}
history seed
switch_image() {
  printf 'services:\n  api:\n    image: %s\n' "$1" > "$scratch/override.yml"
  API_PORT=0
  compose -f "$scratch/override.yml" up -d --no-deps --no-build --pull never --force-recreate api
  API_PORT=$(compose port api 5000 | cut -d: -f2)
  for attempt in {1..30}; do
    if curl --max-time 2 -fs "http://127.0.0.1:$API_PORT/health/live" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  return 1
}
echo "rollback baseline=$image"
begin=$(date +%s%3N)
switch_image "$candidate"
python scripts/probes.py down
detected=$(date +%s%3N)
switch_image "$baseline"
test "$(docker inspect -f '{{.Image}}' "$(compose ps -q api)")" = "$image"
python scripts/probes.py up
python scripts/smoke.py read "$scratch/id"
history verify
finish=$(date +%s%3N)
echo "rollback detection_ms=$((detected-begin)) recovery_ms=$((finish-detected))"
