# Development — sweater-dalang

Sweater Dalang: a tacky personal bounty-hunting agent on a Fly.io Sprite, hunting via the Sprites GitHub connector. Fly.io Hack-mas 2026.

## Repository layout

Top-level entries in this repository:

- `.github`
- `AGENTS.md`
- `CHANGELOG.md`
- `CODE_OF_CONDUCT.md`
- `CONTRIBUTING.md`
- `FAQ.md`
- `README.md`
- `SECURITY.md`
- `app.py`
- `docs`
- `tests`

## Stack

- Python sources present

## Checks

CI runs the following commands (taken from the workflow files in this repo):

```bash
python3 -m py_compile app.py
python3 tests/smoke.py
```

Run the same checks locally before pushing. A pull request should only be merged when CI is green.

## Documentation

- [README](../README.md)
- [Architecture](ARCHITECTURE.md)
- [FAQ](../FAQ.md)
- [Agent guide](../AGENTS.md)
- [Changelog](../CHANGELOG.md)

## Safety

- Never commit secrets, tokens, private keys, or `.env` files.
- Keep changes small and describe how they were verified in the pull request.
