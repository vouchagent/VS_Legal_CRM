---
description: Pre-release checklist
---

1. `ruff check . && ruff format --check .`
2. `python -m pytest`
3. `cd frontend && yarn build`
4. `bench --site <test site> run-tests --app vouchstone_legalcrm`
5. Bump `vouchstone_legalcrm/__init__.py` `__version__` and add a dated entry to `CHANGELOG.md`.
6. Confirm `docs/connectors/README.md` lists every connector in `registry.py` with its verification level.
Report pass/fail for each step.
