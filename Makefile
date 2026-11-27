.PHONY: install test demo serve lint

install:
	pip install -e ".[dev]"

test:
	pytest -q

demo:
	python scripts/build_demo.py

serve:
	python -m audiofx_copilot.cli serve --port 8000

lint:
	python -m compileall -q audiofx_copilot tests
