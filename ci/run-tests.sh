#!/usr/bin/env bash
# Runs the HAT app tests inside the HAT image (HAT-71), on a new site in a throwaway database.
# Used by .github/workflows/tests.yml; also runnable locally:
#
#   ci/test-in-docker.sh [image]        (starts MariaDB and Redis, then runs this script)
#
# Expects DB_HOST, DB_ROOT_PASSWORD and REDIS_URL in the environment.
set -euo pipefail
cd /home/frappe/frappe-bench
SITE=test.localhost

bench set-config -g db_host "$DB_HOST"
bench set-config -gp db_port 3306
bench set-config -g redis_cache "$REDIS_URL"
bench set-config -g redis_queue "$REDIS_URL"
bench set-config -g redis_socketio "$REDIS_URL"

echo "::group::Create the test site"
bench new-site "$SITE" \
	--mariadb-user-host-login-scope='%' \
	--db-root-username=root \
	--db-root-password="$DB_ROOT_PASSWORD" \
	--admin-password=admin \
	--install-app erpnext \
	--install-app hat
bench --site "$SITE" set-config allow_tests true
echo "::endgroup::"

bench --site "$SITE" run-tests --app hat
