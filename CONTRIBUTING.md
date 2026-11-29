# Contributing

Thanks for your interest in improving the Amitime Heat Pump (local) integration! Contributions of any size are welcome:

- reporting a bug
- reporting whether the integration works with **your heat pump** (only one ES monobloc is tested so far)
- mapping more values (cooling mode, the settings frame, unknown live fields)
- improving the documentation or translations
- submitting a fix or a new feature

## Questions and ideas

For setup help (Wi-Fi module, network) use [Discussions → Q&A](https://github.com/Barracuda1984/ha-es-heatpump-local/discussions/categories/q-a).
Feature ideas go to [Discussions → Ideas](https://github.com/Barracuda1984/ha-es-heatpump-local/discussions/categories/ideas).

## Reporting bugs and compatibility

Use the [issue forms](https://github.com/Barracuda1984/ha-es-heatpump-local/issues/new/choose) and attach the **diagnostics file** (device page → ⋮ → Download diagnostics). It contains the raw values by position, with the module's address and MAC removed.

Debug logging:

```yaml
logger:
  default: warning
  logs:
    custom_components.amitime_local: debug
```

**Privacy:** raw captures from Socket A and screenshots of the myheatpump.com portal header contain the module's MAC address (and the portal shows your name). Do not post them publicly; the diagnostics file is enough.

## Ground rules for code

- **Never send anything to Socket A.** Whatever a client writes there goes to the heat pump's panel. The tests assert that the fake module receives nothing.
- Do not change the raw state values or unique IDs of existing entities: automations and dashboards depend on them. Translate states instead.
- Value positions come from captures compared with the portal. Say in the pull request how you verified a new one (time, portal value, frame value).

## Pull requests

This project follows the [GitHub flow](https://docs.github.com/en/get-started/using-github/github-flow):

1. Fork the repository and create a branch from `master`.
2. Keep pull requests focused on one topic.
3. Add or update tests in `tests/` for changed behaviour.
4. Update `README.md` if entities or setup steps change, and add a line to the `[Unreleased]` section of `CHANGELOG.md`.
5. UI strings: edit `strings.json`, mirror it in `translations/en.json` and add it to the other languages (leave English text there if you cannot translate it).
6. Make sure the checks pass and open a pull request.

### Sign your commits (DCO)

Every commit must be signed off to certify the [Developer Certificate of Origin](https://developercertificate.org/):

```bash
git commit -s -m "fix: describe the change"
```

### Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/) prefixes: `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`.

## Development

```bash
scripts/setup              # .venv for the tests, .venv-dev with Home Assistant
.venv/bin/pytest --cov     # all tests; the protocol and client tests need no Home Assistant
scripts/simulator.py capture.bin --speed 10   # fake Socket A on 127.0.0.1:8899
scripts/develop            # Home Assistant on http://localhost:8124 with the integration linked in
```

CI runs HACS validation, hassfest and the tests. To run hassfest locally:

```bash
docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest
```
