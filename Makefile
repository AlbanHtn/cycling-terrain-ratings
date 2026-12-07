.PHONY: setup lint test data audit

setup:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

data:
	uv run python -m cycling_ratings.ingest.uci

audit:
	uv run python -m cycling_ratings.ingest.report
