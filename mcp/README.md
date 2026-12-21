# Vouchstone LegalCRM MCP server

Lets Claude (or any MCP client) search and work with your Vouchstone LegalCRM site: leads, deals, conflict checks, matters, deadlines and intake metrics. Calls run as the API user, so permissions and ethical walls apply.

It deliberately cannot sign off conflict checks, send engagement letters or message clients: those stay with a person in Vouchstone LegalCRM.

## Setup

1. In Vouchstone LegalCRM's desk, open your user (`/app/user/<you>`), then **API Access → Generate Keys**. Copy the key and secret.
2. Install: `uv tool install ./mcp` (or `pip install ./mcp`) from the repo root.
3. Add it to your MCP client. Claude Desktop (`claude_desktop_config.json`) or Claude Code (`claude mcp add`):

```json
{
  "mcpServers": {
    "vouchstone-legalcrm": {
      "command": "vouchstone-legalcrm-mcp",
      "env": {
        "VOUCHSTONE_LEGALCRM_URL": "http://legalcrm.localhost:8000",
        "VOUCHSTONE_LEGALCRM_API_KEY": "<key>",
        "VOUCHSTONE_LEGALCRM_API_SECRET": "<secret>"
      }
    }
  }
}
```

## Tools

`search`, `lead_inbox`, `get_lead`, `get_deal`, `intake_pipeline`, `run_conflict_check`, `conflict_queue`, `list_matters`, `get_matter`, `add_deadline`, `add_note`, `intake_metrics`.
