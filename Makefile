# The same commands the pipeline runs, so "it passes locally" means something.
IMAGE ?= anomaly-api:ci
SHA   := $(shell git rev-parse HEAD 2>/dev/null || echo unknown)

.PHONY: help install fmt lint test audit check build run smoke e2e clean

help: ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install locked dependencies
	uv sync --locked

fmt: ## Format and auto-fix
	uv run ruff format .
	uv run ruff check --fix .

lint: ## Lint, format check, type-check
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy

test: ## Tests with coverage gate
	uv run pytest --cov --cov-report=term --cov-report=html

audit: ## Known-vulnerability audit of runtime dependencies
	uv export --locked --no-dev --no-emit-project --format requirements-txt -o requirements.txt
	uvx pip-audit@2.10.1 --strict --disable-pip --requirement requirements.txt
	rm -f requirements.txt

check: lint test audit ## Everything CI checks before building

build: ## Build the container image
	docker build --build-arg GIT_SHA=$(SHA) -t $(IMAGE) .

run: build ## Run the image on http://localhost:8000
	docker run --rm --read-only -p 8000:8000 $(IMAGE)

smoke: build ## Run the image and smoke-test it
	docker rm -f anomaly-smoke >/dev/null 2>&1 || true
	docker run -d --name anomaly-smoke --read-only -p 8000:8000 $(IMAGE)
	EXPECTED_SHA=$(SHA) ./e2e/smoke.sh http://localhost:8000; status=$$?; \
	  docker rm -f anomaly-smoke >/dev/null; exit $$status

e2e: build ## Deploy to a local kind cluster and test it (needs kind + kubectl)
	kind get clusters | grep -qx anomaly || kind create cluster --name anomaly
	kind load docker-image $(IMAGE) --name anomaly
	kubectl --context kind-anomaly apply -k k8s/
	kubectl --context kind-anomaly rollout status deployment/anomaly-api --timeout=120s
	kubectl --context kind-anomaly port-forward service/anomaly-api 8080:80 >/dev/null & \
	  pf=$$!; EXPECTED_SHA=$(SHA) ./e2e/smoke.sh http://localhost:8080; status=$$?; \
	  kill $$pf; exit $$status

clean: ## Remove caches and build output
	rm -rf .venv .mypy_cache .ruff_cache .pytest_cache .hypothesis htmlcov site .coverage coverage.xml junit.xml
