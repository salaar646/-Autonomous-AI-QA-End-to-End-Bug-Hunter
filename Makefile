.PHONY: up test lint demo install
up:
	docker compose up -d --build --wait
install:
	python -m pip install -r backend/requirements.txt -c backend/requirements.lock -e .
	cd frontend && npm ci
test:
	python -m pytest backend/tests -q
lint:
	ruff check backend cli
	ruff format --check backend cli
	cd frontend && npm run check
demo:
	qasentinel run --url http://127.0.0.1:3100 --flow 'offline:click Start then see Ready' --export-playwright frontend/generated/demo
	cd frontend && node_modules/.bin/playwright test generated/demo/
