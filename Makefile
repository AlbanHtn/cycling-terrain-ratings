.PHONY: setup lint test data audit staging eval

setup:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

data:
	uv run python -m cycling_ratings.ingest.uci
	uv run python -m cycling_ratings.ingest.editions

audit:
	uv run python -m cycling_ratings.ingest.report
	uv run python -m cycling_ratings.ingest.calendar_audit

staging:
	uv run python -m cycling_ratings.staging
	uv run python -m cycling_ratings.signature

eval:
	uv run python -m cycling_ratings.eval_report
