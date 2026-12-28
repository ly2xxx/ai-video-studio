.DEFAULT_GOAL := help
.PHONY: help install check format evals up down logs smoke helm-values connect push deploy undeploy

help: ## Show this list
	@awk -F ':.*## ' '/^[a-z-]+:.*## / { printf "  %-12s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

install: ## Install what the lockfiles name
	uv sync --locked
	npm ci

check: ## Run what CI runs, without the databases and the containers
	uv run --no-sync ruff check .
	uv run --no-sync ruff format --check .
	uv run --no-sync mypy
	uv run --no-sync python -m pytest -q
	uv run --no-sync python -m studio.evals
	npm run lint
	npm run typecheck
	npm test
	npm run build

format: ## Put the Python code into its usual shape
	uv run --no-sync ruff format .

evals: ## Judge the agent; for a real model: make evals PROFILE=direct
	uv run --no-sync python -m studio.evals $(if $(PROFILE),--live $(PROFILE))

up: ## Build and start the studio at http://localhost:8090
	docker compose up --build --wait

down: ## Stop it, and keep the films
	docker compose --profile litellm --profile observability down

logs: ## Follow what the studio says
	docker compose logs --follow api worker

smoke: ## Make one offline film in the running studio, and fetch it
	scripts/smoke.sh

helm-values: ## Write what Terraform made into the chart's values for EKS
	terraform -chdir=infra/terraform output -json | uv run --no-sync python scripts/helm_values.py deploy/helm/values-eks.yaml

connect: ## Write the way to the cluster into deploy/kubeconfig
	scripts/eks.sh connect

push: ## Build the images of this commit and send them to ECR
	scripts/eks.sh push

deploy: ## Install this commit on the cluster, or upgrade to it
	scripts/eks.sh deploy

undeploy: ## Take the studio off the cluster, with its database
	scripts/eks.sh undeploy
