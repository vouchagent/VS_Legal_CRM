"""Load local secrets from the repo's .env into the site's encrypted settings.

bench --site <site> execute vouchstone_legalcrm.setup_env.apply
Values are never printed. Blank entries are skipped, so it is safe to run again.
"""

from __future__ import annotations

from pathlib import Path

import frappe


def read(path: str | None = None) -> dict[str, str]:
	file = Path(path) if path else Path(frappe.get_app_path("vouchstone_legalcrm")).parent / ".env"
	if not file.exists():
		frappe.throw(f"No .env file at {file}. Copy .env.example to .env first.")
	values = {}
	for line in file.read_text().splitlines():
		line = line.strip()
		if not line or line.startswith("#") or "=" not in line:
			continue
		key, value = line.split("=", 1)
		values[key.strip()] = value.strip().strip("\"'")
	return values


def apply(path: str | None = None) -> str:
	from vouchstone_legalcrm.api import settings as settings_api

	env = read(path)
	done = []
	if env.get("ANTHROPIC_API_KEY"):
		doc = frappe.get_single("Vouchstone LegalCRM Settings")
		doc.anthropic_api_key = env["ANTHROPIC_API_KEY"]
		doc.ai_enabled = 1
		if env.get("ANTHROPIC_MODEL"):
			doc.ai_model = env["ANTHROPIC_MODEL"]
		doc.save(ignore_permissions=True)  # CLI setup by the site's operator
		done.append("Claude key saved, AI assist on")
	if env.get("SMTP_EMAIL") and env.get("SMTP_PASSWORD"):
		frappe.set_user("Administrator")
		settings_api.save_email(
			env["SMTP_EMAIL"], env["SMTP_PASSWORD"], env.get("SMTP_HOST"), int(env.get("SMTP_PORT") or 587)
		)
		done.append("mailbox connected")
		if env.get("EMAIL_SENDING", "").lower() == "on":
			settings_api.set_email_sending(True)
			done.append("email sending ON")
		else:
			done.append("email sending still off (EMAIL_SENDING=off)")
	frappe.db.commit()  # nosemgrep: CLI setup
	return "; ".join(done) or "Nothing to do: .env has no values filled in"
