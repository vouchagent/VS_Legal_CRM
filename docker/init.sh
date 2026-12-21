#!/bin/bash
# Bootstraps a bench inside the frappe/bench container on first run, then starts it.
set -euo pipefail
SITE="${SITE:-legalcrm.localhost}"
cd /home/frappe

if [ ! -d frappe-bench/apps/frappe ]; then
	echo "==> Creating bench (first run, ~10 minutes)"
	# The named volume is mounted here empty and owned by root, so bench must be
	# allowed to write into it and told the directory already existing is fine.
	sudo chown frappe:frappe frappe-bench
	# Frappe v15 does not support the image's default Python (3.14); use 3.12.
	PYTHON_BIN="$(PYENV_VERSION=3.12 pyenv which python 2>/dev/null || command -v python3.12 || command -v python3)"
	bench init --ignore-exist --python "$PYTHON_BIN" --skip-redis-config-generation --frappe-branch version-15 frappe-bench
	cd frappe-bench
	bench set-mariadb-host mariadb
	bench set-redis-cache-host redis://redis:6379
	bench set-redis-queue-host redis://redis:6379
	bench set-redis-socketio-host redis://redis:6379
	sed -i '/redis/d' ./Procfile
	sed -i '/watch/d' ./Procfile
	bench get-app https://github.com/frappe/crm --branch main
else
	cd frappe-bench
fi

# Vouchstone LegalCRM is linked, not copied, so edits on your Mac show up immediately.
if [ ! -e apps/vouchstone_legalcrm ]; then
	ln -s /workspace/vouchstone_legalcrm apps/vouchstone_legalcrm
	./env/bin/pip install -e apps/vouchstone_legalcrm
	grep -qx vouchstone_legalcrm sites/apps.txt || printf "\nvouchstone_legalcrm\n" >> sites/apps.txt
	(cd apps/vouchstone_legalcrm && yarn install --check-files)
fi

# The image's MariaDB client requires TLS by default, but the local dev database
# container (reachable only on the compose network) has no certificate.
grep -qs skip-ssl ~/.my.cnf || printf "[client]\nskip-ssl\n" >> ~/.my.cnf

# The marker is written only after setup finishes, so a failed first run is retried.
if [ ! -f "sites/$SITE/.vouchstone-legalcrm-ready" ]; then
	echo "==> Creating site $SITE"
	bench new-site "$SITE" --force --mariadb-root-password "$DB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD" --no-mariadb-socket
	bench --site "$SITE" install-app crm
	bench --site "$SITE" install-app vouchstone_legalcrm
	bench --site "$SITE" set-config developer_mode 1
	bench --site "$SITE" set-config mute_emails 1
	bench --site "$SITE" set-config allow_tests 1
	bench --site "$SITE" enable-scheduler
	bench use "$SITE"
	bench build --app vouchstone_legalcrm
	if [ "${DEMO:-1}" = "1" ]; then bench --site "$SITE" execute vouchstone_legalcrm.demo.seed; fi
	touch "sites/$SITE/.vouchstone-legalcrm-ready"
fi

bench --site "$SITE" migrate
echo "==> Vouchstone LegalCRM is starting at http://$SITE:8000/legalcrm (user Administrator, password $ADMIN_PASSWORD)"
bench start
