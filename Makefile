.PHONY: fetch recountry validate build check review release-check propose new-id test format record
fetch recountry validate build check review release-check propose new-id:
	uv run --frozen nature $@ $(ARGS)
test:
	uv run --frozen pytest
format:
	uv run --frozen ruff check --fix .
	uv run --frozen ruff format .
record:
	uv run --frozen python scripts/record_fixtures.py
