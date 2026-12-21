# Running Vouchstone LegalCRM on a Mac

## Option A: native (fastest day-to-day)

Requirements: macOS 13 or later, Homebrew, about 4 GB of free disk space.

```bash
make setup-mac
make start
```

`scripts/mac-setup.sh` does the following, and is safe to re-run:

1. `brew install python@3.11 node@20 yarn mariadb@10.11 redis pkg-config uv`
2. Configures MariaDB for utf8mb4 (`$(brew --prefix)/etc/my.cnf.d/frappe.cnf`) and sets the root password (`DB_ROOT_PASSWORD`, default `vouchstone_legalcrm`).
3. Installs `frappe-bench` and creates a bench in `../vouchstone-legalcrm-bench` on Frappe `version-15`.
4. Gets Frappe CRM (`main`) and **links** this repo into the bench, so your edits are live.
5. Creates `legalcrm.localhost` with both apps, turns on developer mode, builds the front end and loads demo data.

Open http://legalcrm.localhost:8000/legalcrm and sign in as `Administrator` / `admin`.

Variables: `BENCH_DIR`, `SITE`, `DB_ROOT_PASSWORD`, `ADMIN_PASSWORD`, `FRAPPE_BRANCH`, `CRM_BRANCH`.

### PDFs (engagement letters)

Frappe renders PDFs with **wkhtmltopdf 0.12.6 (with patched qt)**. Homebrew no longer ships it. Install the macOS package from the wkhtmltopdf packaging releases on GitHub. On Apple Silicon it runs under Rosetta (`softwareupdate --install-rosetta`). Without it, everything works except sending engagement letters.

### Email

New sites have no outgoing email account, so nurture emails and confirmations wait in the Email Queue. Add one in **/app/email-account** (any SMTP provider, or [Mailpit](https://mailpit.axllent.org/) locally: `brew install mailpit && mailpit`, SMTP `localhost:1025`, no login).

## Option B: Docker

Requirements: Docker Desktop or OrbStack, with at least 6 GB of memory allotted.

```bash
make docker-up        # first run ~10 minutes
```

The stack is MariaDB 10.11, Redis 7 and `frappe/bench`, which bootstraps itself with `docker/init.sh`. The repo is mounted at `/workspace/vouchstone_legalcrm` and linked into the bench, so edits are live. Data persists in Docker volumes. `make docker-down` stops the stack, and `docker compose -f docker/docker-compose.yml down -v` resets it.

## Front-end hot reload

```bash
make dev-ui           # Vite on http://legalcrm.localhost:8080/legalcrm/ proxying to :8000
```

`make dev-ui` sets `ignore_csrf` on the site, because the dev server cannot inject the CSRF token. Only do this on a local site.

## Receiving webhooks locally

Vendors need a public HTTPS URL. Use a tunnel:

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
```

Then set the site's host name so the generated webhook URLs use the tunnel:

```bash
bench --site legalcrm.localhost set-config host_name https://<your-tunnel>.trycloudflare.com
```

Each Connector Account page shows the exact webhook URL and OAuth redirect URI to paste into the vendor's developer console. Polling picks up changes every 15 minutes even without a tunnel.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `legalcrm.localhost` does not resolve | Add `127.0.0.1 legalcrm.localhost` to `/etc/hosts` |
| `Access denied for user 'root'` | Re-run with `DB_ROOT_PASSWORD=<your password> make setup-mac` |
| The `/legalcrm` page says the front end is not built | `make build` or `bench build --app vouchstone_legalcrm` |
| Jobs never run (conflict status stuck on Pending) | Use `bench start`, not `bench serve`, so workers run; check `bench doctor` |
| Polling, reminders and nurture never fire | `bench --site legalcrm.localhost enable-scheduler` |
| `PDF generation failed` | Install wkhtmltopdf (see above) |
