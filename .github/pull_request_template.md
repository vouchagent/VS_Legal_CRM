## What changed

<!-- One or two sentences. Link the issue. -->

## How it was tested

- [ ] `make lint` and `make test-unit` pass
- [ ] `make test-server` passes (or explain why not)
- [ ] New connector code has unit tests with mocked HTTP (`responses`)
- [ ] DocType JSON changes were exported with `bench migrate`, not hand-edited only

## Risk

- [ ] Touches conflict checks, ethical walls, webhooks or credentials (needs a second reviewer)
- [ ] Changes data written to an external system
