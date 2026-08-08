# Contributing

This is a portfolio project by Sohag Gain, but issues and pull requests are welcome.

## Development setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m scripts.init_db
```

## Before submitting a PR

```bash
ruff check .
pytest -v
```

Both must pass. Please keep the LLM-scope-containment boundary intact: Claude
(`src/services/ai_processor.py`) should remain the only module that calls the
Anthropic API, and its output must continue to be validated through
`MeetingAnalysis` before use anywhere else in the pipeline.
