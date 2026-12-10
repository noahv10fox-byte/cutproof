# AGENTS.md

Short commands for this repository.

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m pytest --cov=cutproof --cov-fail-under=85
python -m ruff check .
python -m ruff format --check .
python -m mypy
python cutproof.py solve examples/posture.json --allow-residual
python cutproof.py verify examples/posture.json plan.json
```

Rules:

- Runtime code uses the standard library only.
- `src/cutproof/certify.py` must not import `solver` or run solver code.
- If an API or plan field changes, update the tests and `README.md`.
- Do not commit generated plans, feeds with real data, or credentials.
- Do not push or publish without an explicit request.
