# AI Release Gate

Self-hosted release control for private LLM systems. CI/CD-style gate that decides whether an AI model change is safe to promote to production.

## What it does

When your team wants to update a model, prompt, RAG config, or fine-tuned checkpoint:

1. **Register** baseline (current production) and candidate (proposed change)
2. **Run** domain-specific regression suites against both
3. **Compare** pass/fail deltas to detect regressions
4. **Block** release if policy thresholds fail
5. **Generate** a shareable release report with full audit trail

## Install

```bash
pip install -e .
```

## Quick start

```bash
# Run the passing example
release-gate evaluate examples/document_extraction.yaml

# Run the failing example (exits with code 1)
release-gate evaluate examples/regression_detected.yaml

# Generate a markdown report
release-gate evaluate examples/document_extraction.yaml --format markdown -o report.md

# View release history
release-gate history
```

## Define a regression suite

Create a YAML config file:

```yaml
name: my-gate
baseline:
  name: production-v1
  responses:
    "What is 2+2?": "4"
candidate:
  name: candidate-v2
  responses:
    "What is 2+2?": "4"
suites:
  - name: math-tests
    tests:
      - name: addition
        input: "What is 2+2?"
        expected: "4"
        method: exact
policy:
  min_pass_rate: 0.95
  max_regression_delta: 0.05
```

## Test methods

- `exact` — output must match expected exactly (after strip)
- `contains` — expected must appear in output (case-insensitive)
- `regex` — expected is a regex pattern matched against output
- `score` — output is parsed as float, compared against threshold

## Plugging in real models

The `DummyBackend` uses static response mappings for testing. To integrate with real models, implement the `ModelBackend` protocol:

```python
from release_gate.core.runner import ModelBackend

class MyModelBackend:
    def generate(self, input_text: str, config: dict) -> str:
        # Call your model API here
        return my_model.predict(input_text, **config)
```

## Architecture

```
release_gate/
├── cli.py          # Click CLI
├── config.py       # YAML config loading
├── models.py       # Pydantic domain models
├── store.py        # SQLite audit trail
└── core/
    ├── registry.py   # Baseline/candidate management
    ├── runner.py      # Regression suite execution
    ├── comparator.py  # Baseline vs candidate comparison
    ├── gate.py        # Pass/fail decision engine
    └── report.py      # Report generation (text + markdown)
```

## License

Apache 2.0
