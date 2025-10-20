.PHONY: init lint test run-watch run-post

init:
poetry install
poetry run pre-commit install || true

lint:
poetry run ruff check src tests
poetry run black --check src tests
poetry run mypy src

test:
poetry run pytest

run-watch:
poetry run python -m src.main watch --channel $$CHANNEL

run-post:
poetry run python -m src.main post --channel $$CHANNEL
