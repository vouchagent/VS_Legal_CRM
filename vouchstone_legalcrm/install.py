"""Install and migrate hooks: custom fields and seed data. Everything is idempotent."""

from __future__ import annotations

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from vouchstone_legalcrm import branding
from vouchstone_legalcrm.templates.defaults import (
	DEFAULT_ENGAGEMENT_TEMPLATE,
	INTAKE_FORMS,
	NURTURE_SEQUENCES,
	PRACTICE_AREAS,
)

CONFLICT_STATUSES = "\nPending\nClear\nPossible Conflict\nConflict\nWaived"
FEE_ARRANGEMENTS = "\nHourly\nFlat fee\nContingency\nHybrid"

CUSTOM_FIELDS = {
	"CRM Lead": [
		{"fieldname": "vl_section", "fieldtype": "Section Break", "label": "Legal intake", "insert_after": "facebook"},
		{
			"fieldname": "vl_practice_area",
			"fieldtype": "Link",
			"label": "Practice Area",
			"options": "Practice Area",
			"insert_after": "vl_section",
			"in_standard_filter": 1,
		},
		{
			"fieldname": "vl_matter_type",
			"fieldtype": "Data",
			"label": "Matter Type",
			"insert_after": "vl_practice_area",
		},
		{
			"fieldname": "vl_jurisdiction",
			"fieldtype": "Data",
			"label": "Jurisdiction",
			"insert_after": "vl_matter_type",
		},
		{
			"fieldname": "vl_urgency",
			"fieldtype": "Select",
			"label": "Urgency",
			"options": "\nLow\nNormal\nHigh\nEmergency",
			"insert_after": "vl_jurisdiction",
		},
		{
			"fieldname": "vl_estimated_value",
			"fieldtype": "Currency",
			"label": "Estimated Value",
			"insert_after": "vl_urgency",
		},
		{"fieldname": "vl_col", "fieldtype": "Column Break", "insert_after": "vl_estimated_value"},
		{
			"fieldname": "vl_adverse_parties",
			"fieldtype": "Small Text",
			"label": "Adverse Parties",
			"description": "One per line",
			"insert_after": "vl_col",
		},
		{
			"fieldname": "vl_referrer",
			"fieldtype": "Link",
			"label": "Referred By",
			"options": "Referrer",
			"insert_after": "vl_adverse_parties",
		},
		{
			"fieldname": "vl_conflict_status",
			"fieldtype": "Select",
			"label": "Conflict Status",
			"options": CONFLICT_STATUSES,
			"read_only": 1,
			"insert_after": "vl_referrer",
			"in_list_view": 1,
		},
		{
			"fieldname": "vl_conflict_check",
			"fieldtype": "Link",
			"label": "Conflict Check",
			"options": "Conflict Check",
			"read_only": 1,
			"insert_after": "vl_conflict_status",
		},
		{
			"fieldname": "vl_fit_score",
			"fieldtype": "Int",
			"label": "Fit Score",
			"read_only": 1,
			"insert_after": "vl_conflict_check",
		},
		{
			"fieldname": "vl_intake_summary",
			"fieldtype": "Small Text",
			"label": "Intake Summary",
			"read_only": 1,
			"insert_after": "vl_fit_score",
		},
	],
	"CRM Deal": [
		{"fieldname": "vl_section", "fieldtype": "Section Break", "label": "Legal", "insert_after": "facebook"},
		{
			"fieldname": "vl_practice_area",
			"fieldtype": "Link",
			"label": "Practice Area",
			"options": "Practice Area",
			"insert_after": "vl_section",
			"in_standard_filter": 1,
		},
		{
			"fieldname": "vl_adverse_parties",
			"fieldtype": "Small Text",
			"label": "Adverse Parties",
			"description": "One per line",
			"insert_after": "vl_practice_area",
		},
		{
			"fieldname": "vl_referrer",
			"fieldtype": "Link",
			"label": "Referred By",
			"options": "Referrer",
			"insert_after": "vl_adverse_parties",
		},
		{
			"fieldname": "vl_fee_arrangement",
			"fieldtype": "Select",
			"label": "Fee Arrangement",
			"options": FEE_ARRANGEMENTS,
			"insert_after": "vl_referrer",
		},
		{"fieldname": "vl_col", "fieldtype": "Column Break", "insert_after": "vl_fee_arrangement"},
		{
			"fieldname": "vl_conflict_status",
			"fieldtype": "Select",
			"label": "Conflict Status",
			"options": CONFLICT_STATUSES,
			"read_only": 1,
			"insert_after": "vl_col",
			"in_list_view": 1,
		},
		{
			"fieldname": "vl_conflict_check",
			"fieldtype": "Link",
			"label": "Conflict Check",
			"options": "Conflict Check",
			"read_only": 1,
			"insert_after": "vl_conflict_status",
		},
		{
			"fieldname": "vl_engagement_letter",
			"fieldtype": "Link",
			"label": "Engagement Letter",
			"options": "Engagement Letter",
			"read_only": 1,
			"insert_after": "vl_conflict_check",
		},
		{
			"fieldname": "vl_legal_matter",
			"fieldtype": "Link",
			"label": "Legal Matter",
			"options": "Legal Matter",
			"read_only": 1,
			"insert_after": "vl_engagement_letter",
		},
	],
	"Contact": [
		{
			"fieldname": "vl_party_role",
			"fieldtype": "Select",
			"label": "Party Role",
			"options": "\nClient\nProspective client\nAdverse party\nOpposing counsel\nCo-counsel\nWitness\nExpert\nRelated party",
			"insert_after": "company_name",
		},
	],
	"CRM Organization": [
		{
			"fieldname": "vl_client_number",
			"fieldtype": "Data",
			"label": "Client Number",
			"insert_after": "organization_name",
		},
	],
}

DEAL_STATUSES = [
	# name, type, colour, probability, position
	("Consultation scheduled", "Open", "gray", 10, 101),
	("Conflict check", "Ongoing", "orange", 30, 102),
	("Engagement sent", "Ongoing", "blue", 70, 103),
	("Engaged", "Won", "green", 100, 104),
	("Declined", "Lost", "red", 0, 105),
]

LEAD_SOURCES = [
	"Intake form",
	"Website",
	"Website booking",
	"Phone call",
	"Text message",
	"Walk-in",
	"Live chat",
	"Client referral",
	"Attorney referral",
	"Bar referral service",
	"Referral",
	"Existing client",
	"Google Ads",
	"Google Business Profile",
	"Social media",
	"Avvo",
	"Justia",
	"FindLaw",
	"Martindale",
	"Directory",
	"LegalZoom",
]

CUSTOM_FIELDS["CRM Lead"] += [
	{
		"fieldname": "vl_lead_score",
		"fieldtype": "Int",
		"label": "Lead Score",
		"insert_after": "vl_intake_summary",
		"read_only": 1,
		"in_standard_filter": 1,
	},
	{
		"fieldname": "vl_lead_grade",
		"fieldtype": "Data",
		"label": "Lead Grade",
		"insert_after": "vl_lead_score",
		"read_only": 1,
	},
	{
		"fieldname": "vl_score_reasons",
		"fieldtype": "Small Text",
		"label": "Score Reasons",
		"insert_after": "vl_lead_grade",
		"read_only": 1,
		"hidden": 1,
	},
	{"fieldname": "vl_incident_date", "fieldtype": "Date", "label": "Incident Date", "insert_after": "vl_jurisdiction"},
	{
		"fieldname": "vl_sms_opt_out",
		"fieldtype": "Check",
		"label": "Opted out of texts",
		"insert_after": "vl_incident_date",
	},
	{
		"fieldname": "vl_fact_timeline",
		"fieldtype": "Long Text",
		"label": "Fact Timeline",
		"insert_after": "vl_sms_opt_out",
		"hidden": 1,
	},
	{
		"fieldname": "vl_ai_brief",
		"fieldtype": "Long Text",
		"label": "AI Brief",
		"insert_after": "vl_fact_timeline",
		"hidden": 1,
	},
	{
		"fieldname": "vl_utm_source",
		"fieldtype": "Data",
		"label": "Campaign Source",
		"insert_after": "vl_score_reasons",
		"read_only": 1,
	},
	{
		"fieldname": "vl_utm_medium",
		"fieldtype": "Data",
		"label": "Campaign Medium",
		"insert_after": "vl_utm_source",
		"read_only": 1,
	},
	{
		"fieldname": "vl_utm_campaign",
		"fieldtype": "Data",
		"label": "Campaign",
		"insert_after": "vl_utm_medium",
		"read_only": 1,
	},
	{
		"fieldname": "vl_landing_page",
		"fieldtype": "Small Text",
		"label": "Landing Page",
		"insert_after": "vl_utm_campaign",
		"read_only": 1,
	},
]


def after_install():
	setup()


def after_migrate():
	setup()


def seed_settings_defaults():
	"""Checkbox defaults do not reach a settings record that already exists, so set new ones once."""
	for field, value in {
		"agent_enabled": 1,
		"agent_followup_days": 3,
		"sms_auto_reply": "Thanks for contacting us. We have your message and someone from the firm will reply soon. If this is an emergency, call 911. Reply STOP to opt out.",
		"missed_call_text": "Sorry we missed your call. Reply here with what you need help with, or we will call you back shortly. Reply STOP to opt out.",
	}.items():
		if not frappe.db.exists("Singles", {"doctype": "Vouchstone LegalCRM Settings", "field": field}):
			frappe.db.set_single_value("Vouchstone LegalCRM Settings", field, value)
	settings = frappe.get_doc("Vouchstone LegalCRM Settings")
	if not settings.get_password("capture_key", raise_exception=False):
		import secrets

		settings.capture_key = secrets.token_urlsafe(24)
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)


def setup():
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True)
	seed_deal_statuses()
	seed_lead_sources()
	seed_practice_areas()
	seed_engagement_template()
	seed_intake_forms()
	seed_nurture_sequences()
	sync_connector_catalog()
	seed_settings_defaults()
	branding.complete_first_run_setup()
	branding.apply()
	frappe.db.commit()  # nosemgrep: install hook


def seed_deal_statuses():
	for name, status_type, color, probability, position in DEAL_STATUSES:
		if frappe.db.exists("CRM Deal Status", name):
			continue
		frappe.get_doc(
			{
				"doctype": "CRM Deal Status",
				"deal_status": name,
				"type": status_type,
				"color": color,
				"probability": probability,
				"position": position,
			}
		).insert(ignore_permissions=True)


def seed_lead_sources():
	for source in LEAD_SOURCES:
		if not frappe.db.exists("CRM Lead Source", source):
			frappe.get_doc({"doctype": "CRM Lead Source", "source_name": source}).insert(ignore_permissions=True)


def seed_practice_areas():
	for area in PRACTICE_AREAS:
		if not frappe.db.exists("Practice Area", area):
			frappe.get_doc({"doctype": "Practice Area", "practice_area_name": area}).insert(ignore_permissions=True)


def seed_engagement_template():
	if frappe.db.exists("Engagement Template", DEFAULT_ENGAGEMENT_TEMPLATE["template_name"]):
		return
	frappe.get_doc({"doctype": "Engagement Template", **DEFAULT_ENGAGEMENT_TEMPLATE}).insert(ignore_permissions=True)


def seed_intake_forms():
	for form in INTAKE_FORMS:
		if frappe.db.exists("Intake Form Template", form["route"]):
			continue
		frappe.get_doc({"doctype": "Intake Form Template", **form}).insert(ignore_permissions=True)
		if form.get("practice_area") and frappe.db.exists("Practice Area", form["practice_area"]):
			frappe.db.set_value("Practice Area", form["practice_area"], "intake_form", form["route"])


def seed_nurture_sequences():
	for seq in NURTURE_SEQUENCES:
		if not frappe.db.exists("Nurture Sequence", seq["sequence_name"]):
			frappe.get_doc({"doctype": "Nurture Sequence", **seq}).insert(ignore_permissions=True)


def sync_connector_catalog():
	"""Mirror the code registry into Legal Connector records."""
	from vouchstone_legalcrm.core.connectors import all_connectors
	from vouchstone_legalcrm.integrations.accounts import load_extensions

	load_extensions()
	for cls in all_connectors():
		values = {
			"connector_name": cls.name,
			"category": cls.category,
			"tier": str(cls.tier),
			"auth_type": cls.auth_type,
			"verification": cls.verification,
			"capabilities": json.dumps(sorted(cls.capabilities)),
			"docs_url": cls.docs_url or None,
			"default_url_template": getattr(cls, "url_template", None) or None,
		}
		if frappe.db.exists("Legal Connector", cls.key):
			frappe.db.set_value("Legal Connector", cls.key, values, update_modified=False)
		else:
			frappe.get_doc({"doctype": "Legal Connector", "connector_key": cls.key, **values}).insert(
				ignore_permissions=True
			)
	# Catalog rows for tools no longer offered are removed, unless a firm still has an account on one.
	keys = [cls.key for cls in all_connectors()]
	for stale in frappe.get_all("Legal Connector", filters={"name": ["not in", keys]}, pluck="name"):
		if not frappe.db.exists("Connector Account", {"connector": stale}):
			frappe.delete_doc("Legal Connector", stale, ignore_permissions=True, force=True)
