# CLAUDE.md

@AGENTS.md

## Claude Code notes

- Slash commands for this repo live in `.claude/commands/`: `/add-connector`, `/new-doctype`, `/review-security`, `/release-check`.
- `.claude/settings.json` pre-approves the read-only and test commands above. Anything that writes to a site (`migrate`, `execute`, `install-app`) still asks.
- Prefer small, verified steps: change core logic, run `python -m pytest`, then wire Frappe, then run the integration test for that area.
- When a vendor API detail is uncertain, search the vendor's docs before writing the request, and cite the docs URL in the connector's docstring.
- The MCP server in `mcp/` lets Claude query a running Vouchstone LegalCRM site (search, records, conflict checks, matters, metrics). See `mcp/README.md`.
