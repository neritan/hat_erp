#!/usr/bin/env bash
# Run the CI tests locally against an image (default: the one built from this checkout as hat:test).
#   ci/test-in-docker.sh neritan/hat:dev
set -euo pipefail
IMAGE="${1:-hat:test}"
NET="hat-ci-$$"
cleanup() { docker rm -f "$NET-db" "$NET-redis" "$NET-tests" >/dev/null 2>&1 || true; docker network rm "$NET" >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker network create "$NET" >/dev/null
docker run -d --name "$NET-db" --network "$NET" --network-alias db \
	-e MARIADB_ROOT_PASSWORD=root \
	--health-cmd "mariadb-admin ping -h localhost -uroot -proot" --health-interval 3s --health-retries 40 \
	mariadb:11.8 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci \
	--skip-character-set-client-handshake --skip-innodb-read-only-compressed >/dev/null
docker run -d --name "$NET-redis" --network "$NET" --network-alias redis redis:alpine >/dev/null
until [ "$(docker inspect -f '{{.State.Health.Status}}' "$NET-db")" = healthy ]; do sleep 2; done

# The script goes in as an argument (not a mounted file, so this also works when Docker runs on
# another host; not stdin, which bench reads and would swallow the rest of the script).
# Run detached and print the log afterwards, so the output and the exit code survive any terminal.
docker run -d --name "$NET-tests" --network "$NET" -e PYTHONUNBUFFERED=1 \
	-e DB_HOST=db -e DB_ROOT_PASSWORD=root -e REDIS_URL=redis://redis:6379 \
	--entrypoint bash "$IMAGE" -c "$(cat "$(dirname "$0")/run-tests.sh")" >/dev/null
docker logs -f "$NET-tests" 2>&1 || true
exit "$(docker wait "$NET-tests")"
