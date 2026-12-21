app_name = "vouchstone_legalcrm"
app_title = "Vouchstone LegalCRM"
app_publisher = "Vouchstone LegalCRM contributors"
app_description = "Legal CRM for law firms with legal connectors, built on Frappe CRM"
app_email = "hello@vouchstone.ai"
app_license = "AGPL-3.0"
app_icon_route = "/legalcrm"

# Branding for pages Frappe renders itself (login, website, desk). See branding.py.
app_logo_url = "/assets/vouchstone_legalcrm/images/logo.svg"
website_context = {
	"favicon": "/assets/vouchstone_legalcrm/images/logo.svg",
	"splash_image": "/assets/vouchstone_legalcrm/images/logo.svg",
}

page_renderer = ["vouchstone_legalcrm.branding.KeepInApp"]
website_path_resolver = ["vouchstone_legalcrm.branding.resolve_path"]
web_include_css = ["/assets/vouchstone_legalcrm/css/vouchstone-legalcrm-web.css"]

required_apps = ["crm"]

add_to_apps_screen = [
	{
		"name": "vouchstone-legalcrm",
		"logo": "/assets/vouchstone_legalcrm/images/logo.svg",
		"title": "Vouchstone LegalCRM",
		"route": "/legalcrm",
		"has_permission": "vouchstone_legalcrm.api.app.has_app_permission",
	}
]

export_python_type_annotations = True
require_type_annotated_api_methods = True

after_install = "vouchstone_legalcrm.install.after_install"
after_migrate = "vouchstone_legalcrm.install.after_migrate"

website_route_rules = [
	{"from_route": "/legalcrm/<path:app_path>", "to_route": "legalcrm"},
	{"from_route": "/intake/<form>", "to_route": "intake"},
	{"from_route": "/book", "to_route": "book"},
	{"from_route": "/sign/<token>", "to_route": "sign"},
	{"from_route": "/pay/<token>", "to_route": "pay"},
	{"from_route": "/client-portal", "to_route": "client_portal"},
]

doc_events = {
	"CRM Lead": {
		"after_insert": "vouchstone_legalcrm.events.lead_after_insert",
		"on_update": "vouchstone_legalcrm.events.lead_on_update",
	},
	"CRM Deal": {
		"after_insert": "vouchstone_legalcrm.events.deal_after_insert",
		"on_update": "vouchstone_legalcrm.events.deal_on_update",
	},
	"Legal Matter": {
		"on_update": "vouchstone_legalcrm.events.matter_on_update",
	},
	"Contact": {
		"on_update": "vouchstone_legalcrm.events.contact_on_update",
	},
	"Email Queue": {
		"after_insert": "vouchstone_legalcrm.events.email_queue_after_insert",
	},
	"System Settings": {
		"on_update": "vouchstone_legalcrm.events.system_settings_on_update",
	},
	"Consultation": {
		"on_update": "vouchstone_legalcrm.events.consultation_on_update",
	},
}

scheduler_events = {
	"cron": {
		# Webhook events that failed and are due for another attempt.
		"* * * * *": ["vouchstone_legalcrm.tasks.process_due_webhook_events"],
		# Polling fallback for connectors (also catches missed webhooks).
		"*/15 * * * *": ["vouchstone_legalcrm.tasks.poll_connectors", "vouchstone_legalcrm.tasks.poll_dockets"],
		# Nurture sequences and consultation reminders.
		"*/10 * * * *": [
			"vouchstone_legalcrm.tasks.run_nurture",
			"vouchstone_legalcrm.tasks.send_consultation_reminders",
		],
		# Signature status safety net for envelopes whose webhooks never arrived.
		"0 * * * *": ["vouchstone_legalcrm.tasks.refresh_open_envelopes"],
		# The agent looks for stalled work: unanswered inquiries, unsigned letters, near deadlines.
		"*/30 * * * *": ["vouchstone_legalcrm.tasks.run_agent"],
	},
	"daily": [
		"vouchstone_legalcrm.tasks.renew_webhooks",
		"vouchstone_legalcrm.tasks.prune_logs",
		"vouchstone_legalcrm.tasks.rescore_leads",
	],
}

permission_query_conditions = {
	"Legal Matter": "vouchstone_legalcrm.permissions.matter_query",
	"Matter Document": "vouchstone_legalcrm.permissions.matter_child_query",
	"Court Case": "vouchstone_legalcrm.permissions.matter_child_query",
	"Docket Entry": "vouchstone_legalcrm.permissions.matter_child_query",
	"Legal Deadline": "vouchstone_legalcrm.permissions.matter_child_query",
	"Portal Message": "vouchstone_legalcrm.permissions.matter_child_query",
}

has_permission = {
	"Legal Matter": "vouchstone_legalcrm.permissions.matter_has_permission",
	"Matter Document": "vouchstone_legalcrm.permissions.matter_child_has_permission",
	"Court Case": "vouchstone_legalcrm.permissions.matter_child_has_permission",
	"Docket Entry": "vouchstone_legalcrm.permissions.matter_child_has_permission",
	"Legal Deadline": "vouchstone_legalcrm.permissions.matter_child_has_permission",
	"Portal Message": "vouchstone_legalcrm.permissions.matter_child_has_permission",
}

# Extension point: other apps can add connectors by listing dotted class paths,
# e.g. vouchstone_legalcrm_connectors = ["my_app.connectors.acme.AcmeConnector"]
vouchstone_legalcrm_connectors = []
