.PHONY: setup lint test data audit staging marts ratings ratings-plackett-luce check-plackett-luce eval figure app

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

marts:
	uv run python -m cycling_ratings.marts
	uv run python -m cycling_ratings.places

ratings:
	uv run python -m cycling_ratings.tuning

ratings-plackett-luce:
	uv run python -m cycling_ratings.tuning_plackett_luce

check-plackett-luce:
	uv run python -m cycling_ratings.plackett_luce_check

eval:
	uv run python -m cycling_ratings.eval_report
	uv run python -m cycling_ratings.eval_2019

figure:
	uv run python -m cycling_ratings.plotting.class_gain

app:
	uv run streamlit run app/streamlit_app.py
