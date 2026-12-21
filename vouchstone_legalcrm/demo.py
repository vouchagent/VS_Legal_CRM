"""Demo data so a new install has something to look at.

bench --site <site> execute vouchstone_legalcrm.demo.seed
Everything created here is fictional. Run ``vouchstone_legalcrm.demo.clear`` to remove it.
"""

from __future__ import annotations

import frappe
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

DEMO_TAG = "vouchstone-legalcrm-demo"

LEADS = [
	("Rita", "Okafor", "rita.okafor@example.com", "Employment", "Northwind Logistics", "Intake form"),
	("Sam", "Lee", "sam.lee@example.com", "Family Law", "Jordan Lee", "Referral"),
	("Priya", "Nair", "priya.nair@example.com", "Immigration", "", "Directory"),
	("Tom", "Becker", "tom.becker@example.com", "Personal Injury", "Metro Transit Authority", "Website booking"),
	("Ana", "Souza", "ana.souza@example.com", "Estate Planning", "", "Existing client"),
]

DEALS = [
	(
		"Marcus",
		"Hale",
		"marcus.hale@example.com",
		"Commercial Litigation",
		"Brightline Foods",
		"Consultation scheduled",
		"Referral",
	),
	(
		"Elena",
		"Vasquez",
		"elena.vasquez@example.com",
		"Employment",
		"Crestview Hotels",
		"Conflict check",
		"Intake form",
	),
	("Owen", "Park", "owen.park@example.com", "Corporate", "", "Engagement sent", "LegalZoom"),
	("Grace", "Kim", "grace.kim@example.com", "Real Estate", "Harbor Point Developers", "Engaged", "Referral"),
]


def seed():
	frappe.flags.vouchstone_legalcrm_sync_jobs = True
	settings = frappe.get_single("Vouchstone LegalCRM Settings")
	if not settings.booking_attorney:
		settings.booking_attorney = "Administrator"
	settings.save()
	if not frappe.db.exists("Referrer", "Dana Whitfield, Esq."):
		frappe.get_doc(
			{"doctype": "Referrer", "referrer_name": "Dana Whitfield, Esq.", "referrer_type": "Attorney"}
		).insert()

	for first, last, email, area, adverse, source in LEADS:
		if frappe.db.exists("CRM Lead", {"email": email}):
			continue
		frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": first,
				"last_name": last,
				"email": email,
				"mobile_no": "+1 555 0100",
				"vl_practice_area": area,
				"vl_adverse_parties": adverse,
				"source": source,
				"lead_owner": "Administrator",
				"_user_tags": DEMO_TAG,
			}
		).insert()

	from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

	for first, last, email, area, adverse, status, source in DEALS:
		if frappe.db.exists("CRM Lead", {"email": email}):
			continue
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": first,
				"last_name": last,
				"email": email,
				"vl_practice_area": area,
				"vl_adverse_parties": adverse,
				"source": source,
				"vl_referrer": "Dana Whitfield, Esq." if source == "Referral" else None,
				"lead_owner": "Administrator",
				"_user_tags": DEMO_TAG,
			}
		).insert()
		deal_name = convert_to_deal(lead=lead.name)
		frappe.db.set_value(
			"CRM Deal",
			deal_name,
			{
				"deal_value": 12000,
				"deal_owner": "Administrator",
				"vl_practice_area": area,
				"vl_adverse_parties": adverse,
			},
		)
		from vouchstone_legalcrm.services.conflicts import run_check

		check = frappe.get_doc("Conflict Check", run_check("CRM Deal", deal_name))
		if status != "Conflict check":
			for hit in check.hits:
				hit.disposition = "Not a conflict"
			check.status = "Clear"
			check.save()
			check.submit()
		deal = frappe.get_doc("CRM Deal", deal_name)
		deal.status = status
		deal.save()
		frappe.get_doc(
			{
				"doctype": "Consultation",
				"lead": lead.name,
				"attendee_name": f"{first} {last}",
				"attendee_email": email,
				"attorney": "Administrator",
				"starts_at": add_to_date(now_datetime(), days=-3, hours=1),
				"ends_at": add_to_date(now_datetime(), days=-3, hours=2),
				"status": "Completed",
			}
		).insert()

	matter_name = frappe.db.get_value("Legal Matter", {"client_name": ["like", "%Grace Kim%"]})
	if matter_name:
		matter = frappe.get_doc("Legal Matter", matter_name)
		for title, days, kind in (
			("Due diligence report", 5, "Contract"),
			("Closing", 21, "Contract"),
			("Title review", -1, "Internal"),
		):
			frappe.get_doc(
				{
					"doctype": "Legal Deadline",
					"matter": matter.name,
					"title": title,
					"due_date": add_days(nowdate(), days),
					"deadline_type": kind,
					"source": "Manual",
				}
			).insert()
		for name in ("Purchase agreement draft v3.docx", "Title report.pdf", "Site survey.pdf"):
			frappe.get_doc(
				{
					"doctype": "Matter Document",
					"matter": matter.name,
					"file_name": name,
					"provider": "Box",
					"url": "https://app.box.com/",
					"external_id": f"demo-{name}",
					"modified_on": now_datetime(),
				}
			).insert()
		case = frappe.get_doc(
			{
				"doctype": "Court Case",
				"matter": matter.name,
				"case_name": "Harbor Point Developers v. Kim",
				"court": "nysd",
				"docket_number": "1:26-cv-04821",
				"url": "https://www.courtlistener.com/",
			}
		).insert()
		for n, desc, days in ((1, "Complaint filed", -20), (7, "Answer to complaint", -6), (9, "Scheduling order", -1)):
			frappe.get_doc(
				{
					"doctype": "Docket Entry",
					"court_case": case.name,
					"matter": matter.name,
					"entry_number": str(n),
					"date_filed": add_days(nowdate(), days),
					"description": desc,
					"external_id": f"demo-{case.name}-{n}",
				}
			).insert()
		frappe.get_doc(
			{
				"doctype": "Portal Message",
				"matter": matter.name,
				"sender": "Administrator",
				"from_client": 0,
				"message": "We received the title report. Nothing unusual so far.",
			}
		).insert()
	frappe.db.commit()  # nosemgrep: CLI seed
	return "Demo data created"


def clear():
	for email in [row[2] for row in LEADS + DEALS]:
		for lead in frappe.get_all("CRM Lead", filters={"email": email}, pluck="name"):
			for deal in frappe.get_all("CRM Deal", filters={"lead": lead}, pluck="name"):
				matter = frappe.db.get_value("Legal Matter", {"deal": deal})
				if matter:
					for dt in ("Legal Deadline", "Matter Document", "Docket Entry", "Court Case", "Portal Message"):
						for n in frappe.get_all(dt, filters={"matter": matter}, pluck="name"):
							frappe.delete_doc(dt, n, force=True)
					frappe.delete_doc("Legal Matter", matter, force=True)
			for dt, field in (
				("Conflict Check", "reference_name"),
				("Nurture Enrollment", "reference_name"),
				("Consultation", "lead"),
			):
				for n in frappe.get_all(dt, filters={field: lead}, pluck="name"):
					frappe.delete_doc(dt, n, force=True, ignore_permissions=True)
	frappe.db.commit()  # nosemgrep: CLI
	return "Demo matters and checks removed; leads and deals stay so CRM history is intact"


# ---------------------------------------------------------------- a fuller, busier firm
# (first, last, practice area, other party, state, source, phone, what they said, estimated value, stage or None)
MORE = [
	(
		"Helena",
		"Brandt",
		"Personal Injury",
		"Coastline Freight LLC",
		"California",
		"Google Ads",
		"+1 415 555 0131",
		"Rear-ended by a delivery truck on I-80 in March. Two surgeries so far and still off work. The insurer has offered to settle and she wants advice before answering.",
		85000,
		None,
	),
	(
		"Devon",
		"Ellis",
		"Employment",
		"Kestrel Analytics",
		"New York",
		"Referral",
		"+1 212 555 0144",
		"Let go two weeks after reporting his manager to HR. Has the emails and his last three reviews, all positive.",
		40000,
		None,
	),
	(
		"Mei",
		"Tanaka",
		"Immigration",
		"",
		"Texas",
		"Website booking",
		"+1 713 555 0158",
		"H-1B expires in four months and the employer has not started the extension. Wants to know her options.",
		6500,
		None,
	),
	(
		"Arjun",
		"Mehta",
		"Intellectual Property",
		"Pixelforge Studios",
		"California",
		"Avvo",
		"+1 650 555 0162",
		"A former contractor is selling a game built on his studio's code. Needs a cease and desist quickly.",
		30000,
		None,
	),
	(
		"Carla",
		"Mendes",
		"Family Law",
		"Paulo Mendes",
		"Florida",
		"Intake form",
		"+1 305 555 0170",
		"Filing for divorce after 11 years. Two children, a house and a small business owned jointly.",
		22500,
		None,
	),
	("Unknown", "Caller", "", "", "", "Phone call", "+1 702 555 0188", "", 0, None),
	(
		"Walter",
		"Odum",
		"Estate Planning",
		"",
		"Illinois",
		"Existing client",
		"+1 312 555 0113",
		"Wants a trust for two grandchildren and to update a 2009 will.",
		4200,
		"Qualification",
	),
	(
		"Naomi",
		"Feld",
		"Real Estate",
		"Greyrock Holdings",
		"New York",
		"Referral",
		"+1 646 555 0121",
		"Buying a mixed-use building; seller's title has an unreleased lien.",
		18500,
		"Consultation scheduled",
	),
	(
		"Luis",
		"Ortega",
		"Personal Injury",
		"Summit Grocers",
		"California",
		"Google Ads",
		"+1 213 555 0127",
		"Slipped on an unmarked wet floor. Fractured wrist, six weeks off work.",
		60000,
		"Consultation scheduled",
	),
	(
		"Irene",
		"Kowalski",
		"Commercial Litigation",
		"Delmar Supply Co",
		"Illinois",
		"Referral",
		"+1 312 555 0135",
		"Supplier stopped deliveries mid-contract; lost a season of sales.",
		145000,
		"Conflict check",
	),
	(
		"Jonah",
		"Whitlock",
		"Corporate",
		"",
		"Texas",
		"LegalZoom",
		"+1 512 555 0139",
		"Seed round closing next month; needs the financing documents reviewed.",
		15000,
		"Engagement sent",
	),
	(
		"Sofia",
		"Reyes",
		"Employment",
		"Aldgate Retail Group",
		"California",
		"Intake form",
		"+1 619 555 0147",
		"Unpaid overtime for a team of nine over two years.",
		95000,
		"Engagement sent",
	),
	(
		"Peter",
		"Lindqvist",
		"Intellectual Property",
		"Norvale Labs",
		"New York",
		"Avvo",
		"+1 917 555 0151",
		"Trademark opposition filed against his brand.",
		38000,
		"Engaged",
	),
	(
		"Amara",
		"Okoye",
		"Family Law",
		"Chidi Okoye",
		"Florida",
		"Referral",
		"+1 407 555 0166",
		"Custody modification after a move out of state.",
		12500,
		"Engaged",
	),
	(
		"Brian",
		"Castellano",
		"Criminal Defense",
		"",
		"New York",
		"Phone call",
		"+1 718 555 0173",
		"Chose another firm after the consultation.",
		9000,
		"Declined",
	),
]
PEOPLE = [
	(
		"Rebecca",
		"Stone",
		"rebecca.stone@hallandstone.example",
		"+1 415 555 0201",
		"Hall & Stone LLP",
		"Opposing counsel",
	),
	("Dr. Alan", "Voss", "avoss@bayortho.example", "+1 415 555 0214", "Bay Orthopedic Group", "Expert"),
	(
		"Monica",
		"Duarte",
		"mduarte@pacificmutual.example",
		"+1 800 555 0222",
		"Pacific Mutual Insurance",
		"Related party",
	),
	("Thomas", "Greer", "tgreer@greerlaw.example", "+1 212 555 0235", "Greer Law Offices", "Co-counsel"),
	("Yusuf", "Rahman", "yusuf.rahman@example.com", "+1 646 555 0247", "", "Witness"),
	(
		"Clerk",
		"Dept. 14",
		"dept14@superiorcourt.example",
		"+1 213 555 0259",
		"Superior Court of California",
		"Related party",
	),
	("Dana", "Whitfield", "dana@whitfieldlegal.example", "+1 312 555 0263", "Whitfield Legal", "Related party"),
	("Kestrel", "Analytics HR", "hr@kestrel.example", "+1 212 555 0271", "Kestrel Analytics", "Adverse party"),
	("Laura", "Benitez", "laura.benitez@example.com", "+1 305 555 0284", "", "Client"),
]
FEES = {"Personal Injury": "Contingency", "Employment": "Contingency", "Estate Planning": "Flat Fee"}


def seed_more():
	"""Synthetic inquiries, deals with amounts in every stage, contacts, tasks and time. Fictional people; safe to run twice."""
	from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

	from vouchstone_legalcrm.services.conflicts import run_check

	frappe.flags.vouchstone_legalcrm_sync_jobs = True
	settings = frappe.get_single("Vouchstone LegalCRM Settings")
	if not settings.get("firm_jurisdictions"):
		settings.firm_jurisdictions = "CA, NY, IL"
		settings.save()
	sources = set(frappe.get_all("CRM Lead Source", pluck="name"))
	made = 0
	for i, (first, last, area, adverse, state, source, phone, summary, value, stage) in enumerate(MORE):
		email = f"{first}.{last}@example.com".lower().replace(" ", "")
		if frappe.db.exists("CRM Lead", {"email": email}):
			continue
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": first,
				"last_name": last,
				"email": None if first == "Unknown" else email,
				"mobile_no": phone,
				"vl_practice_area": area or None,
				"vl_adverse_parties": adverse,
				"vl_jurisdiction": state,
				"vl_intake_summary": summary,
				"vl_estimated_value": value,
				"source": source if source in sources else None,
				"lead_owner": "Administrator",
				"_user_tags": DEMO_TAG,
			}
		).insert()
		made += 1
		frappe.db.set_value(
			"CRM Lead", lead.name, "creation", add_to_date(now_datetime(), hours=-(2 + i * 7)), update_modified=False
		)
		if not stage:
			continue
		deal_name = convert_to_deal(lead=lead.name)
		fee = FEES.get(area, "Hourly")
		frappe.db.set_value(
			"CRM Deal",
			deal_name,
			{
				"deal_value": value,
				"deal_owner": "Administrator",
				"vl_practice_area": area,
				"vl_adverse_parties": adverse,
			},
		)
		deal = frappe.get_doc("CRM Deal", deal_name)
		if fee in (deal.meta.get_field("vl_fee_arrangement").options or "").split("\n"):
			deal.vl_fee_arrangement = fee
		check = frappe.get_doc("Conflict Check", run_check("CRM Deal", deal_name))
		if stage != "Conflict check":
			for hit in check.hits:
				hit.disposition = "Not a conflict"
			check.status = "Clear"
			check.save()
			check.submit()
		deal.reload()
		if stage == "Declined":
			if not frappe.db.exists("CRM Lost Reason", "Chose another firm"):
				frappe.get_doc({"doctype": "CRM Lost Reason", "lost_reason": "Chose another firm"}).insert()
			deal.lost_reason = "Chose another firm"
		deal.status = stage
		deal.save()

	for first, last, email, phone, company, role in PEOPLE:
		if frappe.db.exists("Contact", {"email_id": email}):
			continue
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": first,
				"last_name": last,
				"company_name": company,
				"vl_party_role": role,
			}
		)
		contact.add_email(email, is_primary=True)
		contact.add_phone(phone, is_primary_mobile_no=True)
		contact.insert()

	if made:
		matters = frappe.get_all("Legal Matter", filters={"status": "Open"}, fields=["name", "matter_title"], limit=4)
		work = [
			"Draft demand letter",
			"Review medical records",
			"Call with client",
			"Research statute of limitations",
			"Prepare discovery requests",
			"Court filing",
		]
		for i, m in enumerate(matters):
			frappe.get_doc(
				{
					"doctype": "CRM Task",
					"title": ["Request records", "Send engagement packet", "Calendar the hearing", "Draft the answer"][
						i % 4
					],
					"status": "Todo",
					"priority": ["High", "Medium", "Low"][i % 3],
					"due_date": add_to_date(now_datetime(), days=i + 1, hours=2),
					"assigned_to": "Administrator",
					"reference_doctype": "Legal Matter",
					"reference_docname": m.name,
				}
			).insert()
			for j in range(3):
				frappe.get_doc(
					{
						"doctype": "Time Entry",
						"user": "Administrator",
						"status": "Logged",
						"title": work[(i * 3 + j) % len(work)],
						"minutes": [36, 72, 18, 90, 48, 24][(i + j * 2) % 6],
						"entry_date": add_days(nowdate(), -(i + j * 2)),
						"billable": 1,
						"reference_doctype": "Legal Matter",
						"reference_name": m.name,
						"reference_title": m.matter_title,
					}
				).insert()
	frappe.db.commit()  # nosemgrep: CLI seed
	return f"{made} inquiries and deals added"


def seed_conversations():
	"""A few fictional text and call threads on the demo inquiries."""
	if frappe.db.count("Communication Log", {"provider_id": ["like", "DEMO-%"]}):
		return "Already there"
	script = {
		"helena.brandt@example.com": [
			("Text", "Inbound", "Hi, I filled in your form about my accident. Is someone able to call me today?", -180),
			(
				"Text",
				"Outbound",
				"Hi Helena, yes. An attorney will call you at 3pm. Please have the insurer's letter to hand.",
				-170,
			),
			("Call", "Outbound", "Went through the offer; she will send the medical bills.", -60),
			("Text", "Inbound", "Thank you! Sending the bills tonight.", -20),
		],
		"devon.ellis@example.com": [
			(
				"Text",
				"Outbound",
				"Hi Devon, this is Vouchstone Law. When is a good time to talk about your inquiry?",
				-300,
			),
			("Text", "Inbound", "Tomorrow after 10 works. Do you need my reviews beforehand?", -95),
		],
		"mei.tanaka@example.com": [
			("Call", "Inbound", "", -400),
			("Text", "Outbound", "Sorry we missed your call. You can book a time here or reply to this text.", -399),
		],
		"carla.mendes@example.com": [("Text", "Inbound", "Do you offer payment plans for the retainer?", -45)],
		"unknown.caller@example.com": [],
	}
	n = 0
	for email, items in script.items():
		lead = frappe.db.get_value("CRM Lead", {"email": email}, ["name", "mobile_no"], as_dict=True)
		for i, (channel, direction, body, minutes) in enumerate(items if lead else []):
			inbound = direction == "Inbound"
			frappe.get_doc(
				{
					"doctype": "Communication Log",
					"title": f"{channel} {direction}",
					"channel": channel,
					"direction": direction,
					"status": "no-answer"
					if channel == "Call" and inbound
					else "completed"
					if channel == "Call"
					else "received"
					if inbound
					else "delivered",
					"from_number": lead.mobile_no if inbound else "+14155550100",
					"to_number": "+14155550100" if inbound else lead.mobile_no,
					"body": body,
					"duration_seconds": 420 if channel == "Call" and not inbound else 0,
					"occurred_on": add_to_date(now_datetime(), minutes=minutes),
					"reference_doctype": "CRM Lead",
					"reference_name": lead.name,
					"provider_id": f"DEMO-{lead.name}-{i}",
					"sent_by": None if inbound else "Administrator",
				}
			).insert(ignore_permissions=True)
			n += 1
	lead = frappe.db.get_value("CRM Lead", {"mobile_no": "+1 702 555 0188"}, "name")
	if lead:
		frappe.get_doc(
			{
				"doctype": "Communication Log",
				"title": "Call Inbound",
				"channel": "Call",
				"direction": "Inbound",
				"status": "no-answer",
				"from_number": "+17025550188",
				"to_number": "+14155550100",
				"occurred_on": add_to_date(now_datetime(), minutes=-12),
				"reference_doctype": "CRM Lead",
				"reference_name": lead,
				"provider_id": f"DEMO-{lead}-0",
			}
		).insert(ignore_permissions=True)
		n += 1
	frappe.db.commit()  # nosemgrep: CLI seed
	return f"{n} messages and calls added"
