"""The intake agent and the Ask Claude tool loop. The Claude API is faked; no network."""

from types import SimpleNamespace

import frappe

from vouchstone_legalcrm.services import agent, copilot
from vouchstone_legalcrm.tests import SiteTestCase
from vouchstone_legalcrm.tests.test_flows import ensure_outgoing_email, make_user


def make_lead(first_name, **values):
	return frappe.get_doc(
		{"doctype": "CRM Lead", "first_name": first_name, "email": f"{first_name.lower()}@legalcrm.test", **values}
	).insert(ignore_permissions=True)


def actions(lead, action_type):
	return frappe.get_all(
		"Agent Action",
		filters={"reference_name": lead, "action_type": action_type},
		fields=["name", "status", "assign_to", "message", "recipient", "automatic"],
	)


class TestAgent(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Vouchstone LegalCRM Settings", {"agent_enabled": 1, "agent_auto_assign": 0})
		self.owner = make_user("agent-owner@legalcrm.test", ["Sales User"])
		frappe.db.set_value("Practice Area", "Family Law", "intake_owner", self.owner)

	def test_new_lead_is_routed_and_gets_a_draft_reply(self):
		lead = make_lead("Nora", vl_practice_area="Family Law")
		assign = actions(lead.name, "Assign")
		self.assertEqual(len(assign), 1)
		self.assertEqual(assign[0].assign_to, self.owner)
		self.assertEqual(assign[0].status, "Proposed")
		reply = actions(lead.name, "Reply")[0]
		self.assertEqual(reply.recipient, "nora@legalcrm.test")
		self.assertIn("do not yet represent you", reply.message)
		# Nothing was sent and the owner is unchanged until a person approves.
		self.assertNotEqual(frappe.db.get_value("CRM Lead", lead.name, "lead_owner"), self.owner)
		# Running triage again does not duplicate proposals.
		self.assertEqual(agent.on_new_lead(lead.name), [])

	def test_approve_assigns_and_sends(self):
		ensure_outgoing_email()
		lead = make_lead("Omar", vl_practice_area="Family Law")
		agent.approve(actions(lead.name, "Assign")[0].name)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "lead_owner"), self.owner)
		reply = actions(lead.name, "Reply")[0]
		agent.approve(reply.name, subject="Hello", message="Edited by a person")
		queued = frappe.get_all("Email Queue", filters={"reference_name": lead.name}, fields=["message"])
		self.assertEqual(len(queued), 1)
		self.assertIn("Edited by a person", queued[0].message)
		self.assertTrue(frappe.db.get_value("CRM Lead", lead.name, "first_responded_on"))
		with self.assertRaises(frappe.ValidationError):
			agent.approve(reply.name)

	def test_auto_assign_and_dismiss(self):
		frappe.db.set_single_value("Vouchstone LegalCRM Settings", "agent_auto_assign", 1)
		lead = make_lead("Pia", vl_practice_area="Family Law")
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "lead_owner"), self.owner)
		self.assertEqual(actions(lead.name, "Assign")[0].automatic, 1)
		reply = actions(lead.name, "Reply")[0]
		agent.dismiss(reply.name)
		self.assertEqual(frappe.db.get_value("Agent Action", reply.name, "status"), "Dismissed")
		self.assertEqual(frappe.get_all("Email Queue", filters={"reference_name": lead.name}), [])

	def test_sweep_flags_near_deadlines_once(self):
		matter = frappe.get_doc(
			{"doctype": "Legal Matter", "matter_title": "Agent sweep matter", "status": "Open"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Legal Deadline",
				"title": "File answer",
				"matter": matter.name,
				"due_date": frappe.utils.nowdate(),
			}
		).insert(ignore_permissions=True)
		agent.sweep()
		agent.sweep()
		found = frappe.get_all("Agent Action", filters={"reference_name": matter.name, "action_type": "Review"})
		self.assertEqual(len(found), 1)

	def test_disabled_agent_does_nothing(self):
		frappe.db.set_single_value("Vouchstone LegalCRM Settings", "agent_enabled", 0)
		lead = make_lead("Quinn", vl_practice_area="Family Law")
		self.assertEqual(actions(lead.name, "Reply"), [])


class FakeMessages:
	"""Stands in for ``anthropic.Anthropic().messages``: one tool call, then an answer."""

	def __init__(self, tool_name, tool_input):
		self.calls = []
		self.tool = (tool_name, tool_input)

	def create(self, **kwargs):
		self.calls.append(kwargs)
		if len(self.calls) == 1:
			block = SimpleNamespace(type="tool_use", id="toolu_1", name=self.tool[0], input=self.tool[1])
			return SimpleNamespace(stop_reason="tool_use", content=[block])
		return SimpleNamespace(
			stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Here is the answer.")]
		)


class TestCopilot(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def ask(self, tool_name, tool_input):
		messages = FakeMessages(tool_name, tool_input)
		result = copilot.ask("question", api=SimpleNamespace(messages=messages), model="test-model")
		return result, messages

	def test_tool_result_goes_back_to_the_model(self):
		lead = make_lead("Rhea")
		result, messages = self.ask("search_records", {"query": "Rhea"})
		self.assertEqual(result["answer"], "Here is the answer.")
		self.assertEqual(result["steps"][0]["tool"], "search_records")
		tool_result = messages.calls[1]["messages"][-1]["content"][0]
		self.assertEqual(tool_result["tool_use_id"], "toolu_1")
		self.assertIn(lead.name, tool_result["content"])

	def test_tools_run_with_the_callers_permissions(self):
		matter = frappe.get_doc({"doctype": "Legal Matter", "matter_title": "Walled matter", "status": "Open"}).insert(
			ignore_permissions=True
		)
		insider = make_user("wall-insider@legalcrm.test", ["Sales User"])
		outsider = make_user("wall-outsider@legalcrm.test", ["Sales User"])
		matter.reload()
		matter.ethical_wall = 1
		matter.append("walled_users", {"user": insider})
		matter.save(ignore_permissions=True)
		frappe.set_user(outsider)
		_result, messages = self.ask("get_record", {"kind": "matter", "id": matter.name})
		tool_result = messages.calls[1]["messages"][-1]["content"][0]
		self.assertTrue(tool_result["is_error"])
		self.assertNotIn("Walled matter", tool_result["content"])

	def test_proposals_wait_for_approval(self):
		lead = make_lead("Sana")
		result, _messages = self.ask(
			"propose_action",
			{
				"action_type": "Reply",
				"kind": "lead",
				"id": lead.name,
				"title": "Reply to Sana",
				"reason": "Asked by a user",
				"recipient": "sana@legalcrm.test",
				"subject": "Hello",
				"message": "Draft text",
			},
		)
		self.assertEqual(len(result["proposals"]), 1)
		action = frappe.get_doc("Agent Action", result["proposals"][0])
		self.assertEqual((action.status, action.source), ("Proposed", "AI"))
		self.assertEqual(frappe.get_all("Email Queue", filters={"reference_name": lead.name}), [])
