.PHONY: install install-ml test test-all lint format eval eval-full eval-multiturn ablations serve docs demo ui eval-moderation

install:
	uv sync

install-ml:
	uv sync --extra ml

test:
	uv run pytest -q -m "not slow and not live"

test-all:
	uv run pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

eval:
	uv run python eval/run_eval.py --mode fast
	uv run python eval/run_multiturn.py

eval-multiturn:
	uv run python eval/run_multiturn.py

eval-moderation:
	uv run --extra ml python eval/run_moderation.py --backend qwen3guard

eval-full:
	uv run --extra ml python eval/run_eval.py --mode full

ablations:
	uv run --extra ml python eval/run_ablations.py --mode full

demo:
	uv run python scripts/demo.py

ui:
	uv run --extra ui streamlit run src/guardbank/ui_app.py

serve:
	uv run uvicorn --factory guardbank.api:serve_app --port 8000

docs:
	dot -Tpng -Gdpi=150 docs/architecture.dot -o docs/architecture.png
	dot -Tsvg docs/architecture.dot -o docs/architecture.svg
	uv run python scripts/report_tables.py
	uv run --group docs python scripts/build_report.py
