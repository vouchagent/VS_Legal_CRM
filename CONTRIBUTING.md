# Contributing

1. Read [AGENTS.md](AGENTS.md); it holds the rules for humans and coding agents alike.
2. Set up with `make setup-mac` (or `make docker-up`), and install hooks: `pip install pre-commit && pre-commit install`.
3. Work on a branch. Keep core logic in `vouchstone_legalcrm/core` with unit tests, and Frappe glue in `integrations/` and `services/`.
4. Before opening a PR, run `make check` and `make test-server`.
5. Use [Conventional Commits](https://www.conventionalcommits.org/): `feat(connectors): add NetDocuments workspace sync`.
6. Changes to conflict checks, ethical walls, webhooks or credentials need a second reviewer.
