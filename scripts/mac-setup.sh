#!/usr/bin/env bash
# Native macOS setup for Vouchstone LegalCRM (Apple Silicon or Intel).
#
# Installs MariaDB, Redis, Python 3.11, Node 20 and Yarn with Homebrew, creates a
# Frappe bench next to this repo, installs Frappe CRM and links Vouchstone LegalCRM into it.
#
#   ./scripts/mac-setup.sh              # bench in ../vouchstone-legalcrm-bench, site legalcrm.localhost
#   BENCH_DIR=~/benches/vouchstone_legalcrm SITE=firm.localhost ./scripts/mac-setup.sh
#
# Safe to re-run: every step checks whether it is already done.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
BENCH_DIR="${BENCH_DIR:-$(dirname "$REPO")/vouchstone-legalcrm-bench}"
SITE="${SITE:-legalcrm.localhost}"
DB_ROOT_PASSWORD="${DB_ROOT_PASSWORD:-vouchstone_legalcrm}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-admin}"
FRAPPE_BRANCH="${FRAPPE_BRANCH:-version-15}"
CRM_BRANCH="${CRM_BRANCH:-main}"

say() { printf "\n\033[1;33m==> %s\033[0m\n" "$*"; }

if [[ "$(uname)" != "Darwin" ]]; then
	echo "This script is for macOS. On Linux, follow docs/runbooks/mac-setup.md with apt equivalents, or use Docker (make docker-up)."
	exit 1
fi

command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }

say "Installing system packages with Homebrew"
brew install python@3.11 node@20 yarn mariadb@10.11 redis pkg-config uv git >/dev/null
brew link --overwrite --force node@20 >/dev/null 2>&1 || true
brew link --overwrite --force mariadb@10.11 >/dev/null 2>&1 || true

say "Configuring MariaDB for Frappe (utf8mb4)"
MYCNF_DIR="$(brew --prefix)/etc/my.cnf.d"
mkdir -p "$MYCNF_DIR"
cat > "$MYCNF_DIR/frappe.cnf" <<'CNF'
[mysqld]
character-set-client-handshake = FALSE
character-set-server = utf8mb4
collation-server = utf8mb4_unicode_ci
bind-address = 127.0.0.1

[mysql]
default-character-set = utf8mb4
CNF
grep -q "my.cnf.d" "$(brew --prefix)/etc/my.cnf" 2>/dev/null || echo '!includedir '"$MYCNF_DIR" >> "$(brew --prefix)/etc/my.cnf"
brew services restart mariadb@10.11 >/dev/null
sleep 3

say "Setting the MariaDB root password (skipped if already set)"
if mariadb -u root -e "select 1" >/dev/null 2>&1; then
	mariadb -u root -e "ALTER USER 'root'@'localhost' IDENTIFIED VIA mysql_native_password USING PASSWORD('$DB_ROOT_PASSWORD'); FLUSH PRIVILEGES;"
fi
mariadb -u root -p"$DB_ROOT_PASSWORD" -e "select 1" >/dev/null || { echo "Cannot log in to MariaDB as root. Set DB_ROOT_PASSWORD to your existing root password."; exit 1; }

if ! command -v wkhtmltopdf >/dev/null; then
	say "wkhtmltopdf is missing"
	echo "Engagement letters are rendered to PDF with wkhtmltopdf. Install the macOS package from"
	echo "https://github.com/wkhtmltopdf/packaging/releases (0.12.6-2, works on Apple Silicon via Rosetta),"
	echo "then re-run this script. Everything else works without it."
fi

say "Installing frappe-bench"
PY="$(brew --prefix python@3.11)/bin/python3.11"
uv tool install --python "$PY" frappe-bench >/dev/null 2>&1 || uv tool upgrade frappe-bench >/dev/null
export PATH="$HOME/.local/bin:$PATH"

if [[ ! -d "$BENCH_DIR/apps/frappe" ]]; then
	say "Creating the bench in $BENCH_DIR (about 5-10 minutes)"
	bench init --frappe-branch "$FRAPPE_BRANCH" --python "$PY" "$BENCH_DIR"
fi
cd "$BENCH_DIR"

if [[ ! -d apps/crm ]]; then
	say "Getting Frappe CRM ($CRM_BRANCH)"
	bench get-app https://github.com/frappe/crm --branch "$CRM_BRANCH"
fi

if [[ ! -e apps/vouchstone_legalcrm ]]; then
	say "Linking Vouchstone LegalCRM from $REPO"
	ln -s "$REPO" apps/vouchstone_legalcrm
	./env/bin/pip install -e apps/vouchstone_legalcrm
	grep -qx vouchstone_legalcrm sites/apps.txt || printf "\nvouchstone_legalcrm\n" >> sites/apps.txt
	(cd apps/vouchstone_legalcrm && yarn install --check-files)
fi

if [[ ! -d "sites/$SITE" ]]; then
	say "Creating site $SITE"
	bench new-site "$SITE" --db-root-password "$DB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD" --install-app crm --install-app vouchstone_legalcrm
	bench --site "$SITE" set-config developer_mode 1
	bench --site "$SITE" set-config allow_tests 1
	bench --site "$SITE" enable-scheduler
	bench use "$SITE"
	bench build --app vouchstone_legalcrm
	bench --site "$SITE" execute vouchstone_legalcrm.demo.seed || true
fi

grep -q "$SITE" /etc/hosts || echo "Tip: *.localhost already resolves to 127.0.0.1 in most browsers. If yours does not: echo '127.0.0.1 $SITE' | sudo tee -a /etc/hosts"

say "Done"
cat <<MSG
Start Vouchstone LegalCRM:
  cd "$BENCH_DIR" && bench start

Then open http://$SITE:8000/legalcrm  (Administrator / $ADMIN_PASSWORD)
Public pages:  http://$SITE:8000/intake/general   http://$SITE:8000/book   http://$SITE:8000/client-portal
Front-end hot reload (optional, second terminal):  cd "$REPO" && make dev-ui
MSG
