"""Seed content: practice areas, the default engagement letter, intake forms and nurture sequences."""

PRACTICE_AREAS = [
	"Personal Injury",
	"Family Law",
	"Employment",
	"Commercial Litigation",
	"Corporate",
	"Estate Planning",
	"Immigration",
	"Criminal Defense",
	"Real Estate",
	"Intellectual Property",
]

# The letter carries three kinds of signature anchors so it works with every
# Tier 1 e-signature provider:
#   /sig1/ and /date1/                  -> Docusign anchor tabs (white text)
#   {{Signature;role=Client;...}}       -> DocuSeal text tags
DEFAULT_ENGAGEMENT_TEMPLATE = {
	"template_name": "Standard engagement letter",
	"default_fee_arrangement": "Hourly",
	"subject": "Engagement letter from {{ firm_name }}",
	"body": """<div style="font-family: Georgia, serif; font-size: 12pt; line-height: 1.5;">
<p>{{ today }}</p>
<p>Dear {{ client_name }},</p>
<p>Thank you for choosing {{ firm_name }}. This letter confirms the terms on which we will represent you
in <strong>{{ matter_title }}</strong>{% if practice_area %} ({{ practice_area }}){% endif %}.</p>
<h3>Scope of representation</h3>
<p>We will represent you in the matter described above. Work outside that scope needs a separate written agreement.</p>
<h3>Fees</h3>
<p>Fee arrangement: <strong>{{ fee_arrangement }}</strong>.</p>
{% if fee_details %}<p>{{ fee_details }}</p>{% endif %}
<h3>Conflicts of interest</h3>
<p>We have checked our records for conflicts of interest and found none that prevent this engagement.</p>
<h3>Your agreement</h3>
<p>Please sign below to confirm these terms.</p>
<p>Sincerely,<br>{{ attorney_name }}<br>{{ firm_name }}</p>
<br>
<table style="width:100%; margin-top: 24px;"><tr>
<td style="width:60%;">Client signature:<br><span style="color:#ffffff;">/sig1/</span>
<span style="font-size:8pt; color:#ffffff;">{{ '{{' }}Signature;role=Client;type=signature;width=200;height=50{{ '}}' }}</span></td>
<td>Date:<br><span style="color:#ffffff;">/date1/</span>
<span style="font-size:8pt; color:#ffffff;">{{ '{{' }}Date;role=Client;type=date{{ '}}' }}</span></td>
</tr></table>
</div>""",
}

INTAKE_FORMS = [
	{
		"title": "Tell us about your legal matter",
		"route": "general",
		"published": 1,
		"intro": "Share a few details and we will contact you, usually within one business day.",
		"questions": [
			{
				"fieldname": "first_name",
				"label": "First name",
				"fieldtype": "Data",
				"required": 1,
				"maps_to": "first_name",
			},
			{
				"fieldname": "last_name",
				"label": "Last name",
				"fieldtype": "Data",
				"required": 1,
				"maps_to": "last_name",
			},
			{"fieldname": "email", "label": "Email", "fieldtype": "Email", "required": 1, "maps_to": "email"},
			{"fieldname": "phone", "label": "Phone", "fieldtype": "Phone", "maps_to": "mobile_no"},
			{
				"fieldname": "practice_area",
				"label": "What is this about?",
				"fieldtype": "Select",
				"required": 1,
				"options": "Personal Injury\nFamily Law\nEmployment\nCommercial Litigation\nCorporate\nEstate Planning\nImmigration\nCriminal Defense\nReal Estate\nIntellectual Property",
				"maps_to": "vl_practice_area",
			},
			{"fieldname": "has_other_party", "label": "Is another person or company involved?", "fieldtype": "Check"},
			{
				"fieldname": "other_parties",
				"label": "Names of the other people or companies",
				"fieldtype": "Small Text",
				"show_if_field": "has_other_party",
				"show_if_value": "1",
				"maps_to": "vl_adverse_parties",
			},
			{"fieldname": "summary", "label": "Briefly, what happened?", "fieldtype": "Small Text", "required": 1},
			{
				"fieldname": "how_heard",
				"label": "How did you hear about us?",
				"fieldtype": "Select",
				"options": "\nReferral\nSearch\nDirectory\nExisting client\nOther",
			},
		],
	},
	{
		"title": "Employment matter intake",
		"route": "employment",
		"practice_area": "Employment",
		"published": 1,
		"intro": "Questions about a workplace issue: termination, discrimination, wages or contracts.",
		"questions": [
			{
				"fieldname": "first_name",
				"label": "First name",
				"fieldtype": "Data",
				"required": 1,
				"maps_to": "first_name",
			},
			{
				"fieldname": "last_name",
				"label": "Last name",
				"fieldtype": "Data",
				"required": 1,
				"maps_to": "last_name",
			},
			{"fieldname": "email", "label": "Email", "fieldtype": "Email", "required": 1, "maps_to": "email"},
			{"fieldname": "phone", "label": "Phone", "fieldtype": "Phone", "maps_to": "mobile_no"},
			{
				"fieldname": "employer",
				"label": "Employer name",
				"fieldtype": "Data",
				"required": 1,
				"maps_to": "vl_adverse_parties",
			},
			{
				"fieldname": "still_employed",
				"label": "Do you still work there?",
				"fieldtype": "Select",
				"options": "Yes\nNo",
				"required": 1,
			},
			{
				"fieldname": "end_date",
				"label": "Last day of work",
				"fieldtype": "Date",
				"show_if_field": "still_employed",
				"show_if_value": "No",
			},
			{
				"fieldname": "issue",
				"label": "What is the issue?",
				"fieldtype": "Select",
				"options": "Termination\nDiscrimination\nUnpaid wages\nContract\nOther",
				"required": 1,
				"maps_to": "vl_matter_type",
			},
			{
				"fieldname": "state",
				"label": "State or country where you work",
				"fieldtype": "Data",
				"maps_to": "vl_jurisdiction",
			},
			{"fieldname": "summary", "label": "Briefly, what happened?", "fieldtype": "Small Text", "required": 1},
		],
	},
]

NURTURE_SEQUENCES = [
	{
		"sequence_name": "New inquiry follow-up",
		"trigger": "Lead created",
		"enabled": 1,
		"steps": [
			{
				"delay_days": 0,
				"channel": "Email",
				"subject": "We received your inquiry",
				"message": "<p>Hi {{ first_name }},</p><p>Thank you for contacting {{ firm_name }}. A member of our team will reach out shortly. You can also book a consultation here: {{ booking_url }}</p>",
			},
			{
				"delay_days": 3,
				"channel": "Email",
				"subject": "Still need help?",
				"message": "<p>Hi {{ first_name }},</p><p>We have not been able to connect yet. Reply to this email or book a time: {{ booking_url }}</p>",
			},
			{
				"delay_days": 7,
				"channel": "Email",
				"subject": "Checking in",
				"message": "<p>Hi {{ first_name }},</p><p>If you still need help with your matter, we are here. Book a time that suits you: {{ booking_url }}</p>",
			},
		],
	},
	{
		"sequence_name": "Unsigned engagement letter",
		"trigger": "Engagement unsigned",
		"enabled": 1,
		"steps": [
			{
				"delay_days": 2,
				"channel": "Email",
				"subject": "Your engagement letter",
				"message": "<p>Hi {{ first_name }},</p><p>A reminder that your engagement letter is waiting for your signature. Reply with any questions.</p>",
			},
			{
				"delay_days": 5,
				"channel": "Email",
				"subject": "Any questions about the engagement letter?",
				"message": "<p>Hi {{ first_name }},</p><p>Happy to walk you through the engagement letter. Reply to set up a short call.</p>",
			},
		],
	},
	{
		"sequence_name": "Consultation no-show",
		"trigger": "Consultation no-show",
		"enabled": 1,
		"steps": [
			{
				"delay_days": 0,
				"channel": "Email",
				"subject": "Sorry we missed you",
				"message": "<p>Hi {{ first_name }},</p><p>We missed you at your consultation. Book a new time here: {{ booking_url }}</p>",
			},
		],
	},
	{
		"sequence_name": "Closed matter check-in",
		"trigger": "Matter closed",
		"enabled": 1,
		"steps": [
			{
				"delay_days": 30,
				"channel": "Email",
				"subject": "How are things going?",
				"message": "<p>Hi {{ first_name }},</p><p>It has been a month since we closed your matter. If anything new comes up, or someone you know needs help, we are here.</p>",
			},
		],
	},
]
