.PHONY: run test build-frontend benchmark seed

run:
	docker compose up --build

test:
	pytest

seed:
	python scripts/seed_sample_data.py

benchmark:
	python benchmarks/benchmark.py

build-frontend:
	cd frontend && npm ci && npm run build
