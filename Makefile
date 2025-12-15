# =============================================================================
# MAKEFILE - {{PROJECT_NAME_UPPER}}
# =============================================================================
#
# Build automation for {{PROJECT_NAME}}
# Run 'make help' to see available commands
#
# =============================================================================

SHELL := /bin/bash
PROJECT_NAME := {{PROJECT_NAME}}
PYTHON := python3.11
VENV := .venv
VENV_BIN := $(VENV)/bin
AWS_PROFILE ?= {{PROJECT_NAME}}-dev
AWS_REGION ?= {{AWS_REGION}}
ENV ?= dev

# Colors
BLUE := \033[0;34m
GREEN := \033[0;32m
YELLOW := \033[1;33m
NC := \033[0m

.PHONY: help
help: ## Show this help
	@echo ""
	@echo "$(BLUE){{PROJECT_NAME_UPPER}} - Build Commands$(NC)"
	@echo "========================================"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "$(GREEN)%-20s$(NC) %s\n", $$1, $$2}'

# =============================================================================
# SETUP
# =============================================================================
.PHONY: setup venv install-deps install-hooks verify

setup: venv install-deps install-hooks verify ## Complete initial setup
	@echo "$(GREEN)✓ Setup complete!$(NC)"

venv: ## Create virtual environment
	@$(PYTHON) -m venv $(VENV)
	@$(VENV_BIN)/pip install --upgrade pip wheel setuptools

install-deps: ## Install dependencies
	@$(VENV_BIN)/pip install -r requirements.txt -r requirements-dev.txt

install-hooks: ## Install pre-commit hooks
	@$(VENV_BIN)/pre-commit install

verify: ## Verify environment
	@echo "Python: $$($(VENV_BIN)/python --version)"
	@echo "AWS CLI: $$(aws --version 2>/dev/null || echo 'Not installed')"

# =============================================================================
# CODE QUALITY
# =============================================================================
.PHONY: lint format format-check type-check security pre-commit

lint: format-check type-check ## Run all linters
	@$(VENV_BIN)/flake8 src/ tests/
	@echo "$(GREEN)✓ Lint passed$(NC)"

format: ## Auto-format code
	@$(VENV_BIN)/black src/ tests/
	@$(VENV_BIN)/isort src/ tests/
	@echo "$(GREEN)✓ Code formatted$(NC)"

format-check: ## Check formatting
	@$(VENV_BIN)/black --check src/ tests/
	@$(VENV_BIN)/isort --check-only src/ tests/

type-check: ## Run type checker
	@$(VENV_BIN)/mypy src/

security: ## Security scan
	@$(VENV_BIN)/bandit -r src/ -ll

pre-commit: ## Run pre-commit hooks
	@$(VENV_BIN)/pre-commit run --all-files

# =============================================================================
# TESTING
# =============================================================================
.PHONY: test test-unit test-integration test-e2e test-coverage test-local

test: test-unit test-integration ## Run all tests

test-unit: ## Run unit tests
	@$(VENV_BIN)/pytest tests/unit/ -v --cov=src --cov-report=term-missing

test-integration: ## Run integration tests
	@$(VENV_BIN)/pytest tests/integration/ -v

test-e2e: ## Run E2E tests (requires AWS)
	@AWS_PROFILE=$(AWS_PROFILE) $(VENV_BIN)/pytest tests/e2e/ -v

test-coverage: ## Run with coverage report
	@$(VENV_BIN)/pytest tests/ --cov=src --cov-report=html:htmlcov --cov-fail-under=80

test-local: docker-localstack ## Run against LocalStack
	@AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test \
		$(VENV_BIN)/pytest tests/integration/ -v

# =============================================================================
# BUILD
# =============================================================================
.PHONY: build build-package build-glue clean

build: clean build-package build-glue ## Build all artifacts

build-package: ## Build Python package
	@$(VENV_BIN)/python -m build

build-glue: ## Build Glue package
	@mkdir -p dist/glue
	@cp src/*.py dist/glue/
	@cp -r config/ dist/glue/ 2>/dev/null || true
	@cd dist/glue && zip -r ../{{PROJECT_NAME_UNDERSCORE}}_package.zip .
	@echo "$(GREEN)✓ Package: dist/{{PROJECT_NAME_UNDERSCORE}}_package.zip$(NC)"

clean: ## Clean artifacts
	@rm -rf dist/ build/ *.egg-info/ htmlcov/ .coverage .pytest_cache/ .mypy_cache/
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# =============================================================================
# DOCKER
# =============================================================================
.PHONY: docker-build docker-run docker-compose-up docker-compose-down docker-localstack

docker-build: ## Build Docker image
	@docker build -t {{PROJECT_NAME}}:latest .

docker-run: ## Run Docker container
	@docker run --rm -it -v $(PWD):/app {{PROJECT_NAME}}:latest bash

docker-compose-up: ## Start all services
	@docker-compose up -d

docker-compose-down: ## Stop all services
	@docker-compose down

docker-localstack: ## Start LocalStack
	@docker-compose up -d localstack
	@./scripts/wait-for-localstack.sh

# =============================================================================
# DEPLOYMENT
# =============================================================================
.PHONY: deploy deploy-dev deploy-staging deploy-prod

deploy: deploy-$(ENV) ## Deploy to ENV (default: dev)

deploy-dev: build ## Deploy to dev
	@./scripts/deploy.sh dev

deploy-staging: build ## Deploy to staging
	@./scripts/deploy.sh staging

deploy-prod: build ## Deploy to prod
	@./scripts/deploy.sh prod

# =============================================================================
# AWS AUTH
# =============================================================================
.PHONY: aws-login aws-status

aws-login: ## Login to AWS SSO
	@./scripts/aws-auth.sh login $(ENV)

aws-status: ## Check AWS status
	@./scripts/aws-auth.sh status

# =============================================================================
# LOCAL DEV
# =============================================================================
.PHONY: run-local shell

run-local: ## Run locally
	@$(VENV_BIN)/python -m src.main --LOG_LEVEL DEBUG

shell: ## Python shell
	@$(VENV_BIN)/python -i -c "from src import *; print('Modules loaded')"
