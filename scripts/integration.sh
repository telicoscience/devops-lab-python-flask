#!/usr/bin/env bash
set -euo pipefail
umask 077
scratch=$(mktemp -d)
project="pulseops-ci-$(openssl rand -hex 8)"
export MONGO_ROOT_PASSWORD APP_DB_PASSWORD LAB_API_TOKEN API_PORT
MONGO_ROOT_PASSWORD=$(openssl rand -hex 32)
APP_DB_PASSWORD=$(openssl rand -hex 32)
LAB_API_TOKEN=$(openssl rand -hex 32)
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
test "$(docker inspect -f '{{len .Mounts}}' "$container")" = 0
compose exec -T mongodb mongosh --quiet --eval '
  try { db.getSiblingDB("pulseops").auth("pulseops_app","intentionally-wrong"); }
  catch (e) { if (e.code === 18) { print("auth rejected"); quit(0); } throw e; }
  quit(1)'
API_PORT=$(compose port api 5000 | cut -d: -f2)
python scripts/smoke.py write "$scratch/id"
compose exec -T api python -c 'from wsgi import app; from application.monitors import migrate; from application.db import create_connections; from mongoengine.connection import get_db; create_connections(app.config); db=get_db(); migrate(db); migrate(db)'
started=$(docker inspect -f "{{.State.StartedAt}}" "$container")
python scripts/probes.py up
compose stop mongodb
python scripts/probes.py down
compose start mongodb
python scripts/probes.py up
test "$started" = "$(docker inspect -f "{{.State.StartedAt}}" "$container")"
python scripts/smoke.py read "$scratch/id"
compose down
API_PORT=0
compose up -d --wait --wait-timeout 150
API_PORT=$(compose port api 5000 | cut -d: -f2)
python scripts/smoke.py read "$scratch/id"
