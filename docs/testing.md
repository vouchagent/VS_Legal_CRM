# Testing

| Suite | Where | Needs | Run |
| --- | --- | --- | --- |
| Unit | `tests/unit` | Python + `pytest responses requests cryptography` | `python -m pytest` |
| Integration | `vouchstone_legalcrm/tests` | A site with crm + vouchstone_legalcrm and `allow_tests` | `bench --site test.localhost run-tests --app vouchstone_legalcrm` |
| UI | manual / screenshots | Running bench | `make dev-ui` |

Use a separate site for integration tests (`bench new-site test.localhost --install-app crm --install-app vouchstone_legalcrm`) so test data never mixes with real or demo data.

Vendor APIs are always mocked with [`responses`](https://github.com/getsentry/responses). To try a connector against a real sandbox, create a Connector Account with sandbox credentials and use **Test** and **Sync now** on its page.

Background jobs run inline in tests (`vouchstone_legalcrm.jobs.enqueue`), and `vouchstone_legalcrm.jobs.commit()` is a no-op there, so each test's data rolls back.
