# CI/CD Architecture Deep Dive - Generic Data Engineering Pattern

## Table of Contents

1. [Overview - What We're Building](#1-overview---what-were-building)
2. [Architecture Explained](#2-architecture-explained)
3. [Component Breakdown](#3-component-breakdown)
4. [How Everything Connects](#4-how-everything-connects)
5. [AWS Authentication Flow](#5-aws-authentication-flow)
6. [Pipeline Stages Explained](#6-pipeline-stages-explained)
7. [Making It Dynamic](#7-making-it-dynamic)
8. [Customizing for Your Project](#8-customizing-for-your-project)

---

## 1. Overview - What We're Building

### The Big Picture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     MODERN DATA ENGINEERING CI/CD PATTERN                        │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│   YOUR LAPTOP                   BITBUCKET                        AWS             │
│   ┌──────────────┐             ┌──────────────┐             ┌──────────────┐    │
│   │              │             │              │             │              │    │
│   │  Write Code  │────────────▶│   Pipeline   │────────────▶│   Deploy     │    │
│   │  Run Tests   │  git push   │   Validates  │   OIDC      │   Resources  │    │
│   │  Local Dev   │             │   Tests      │   (no keys) │              │    │
│   │              │             │   Deploys    │             │              │    │
│   └──────────────┘             └──────────────┘             └──────────────┘    │
│         │                                                          │            │
│         │ AWS SSO                                                  │            │
│         │ (browser login)                                          │            │
│         ▼                                                          ▼            │
│   ┌──────────────────────────────────────────────────────────────────────┐     │
│   │                    NO STATIC CREDENTIALS ANYWHERE                     │     │
│   │                                                                       │     │
│   │   Developer: AWS SSO → Temporary credentials (expires in hours)      │     │
│   │   Pipeline:  OIDC Token → AWS AssumeRole → Temporary credentials     │     │
│   │                                                                       │     │
│   └──────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### What Makes This "Modern"?

| Old Way (Bad) | Modern Way (What We're Doing) |
|---------------|-------------------------------|
| Static AWS Access Keys | Session-based credentials (AWS SSO + OIDC) |
| Manual deployments | Automated CI/CD pipelines |
| "Works on my machine" | Containerized dev environments |
| No code quality checks | Pre-commit hooks + linting + type checking |
| Manual testing | Automated test suites |
| Single environment | Multi-environment (dev/staging/prod) |
| No infrastructure as code | CloudFormation templates |

---

## 2. Architecture Explained

### Layer 1: Development Environment

```
┌─────────────────────────────────────────────────────────────────┐
│                    DEVELOPMENT ENVIRONMENT                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   OPTION A: WSL2 + Docker Desktop (Windows)                     │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  Windows 10/11                                          │   │
│   │  ┌───────────────────────────────────────────────────┐  │   │
│   │  │  WSL2 (Ubuntu)                                    │  │   │
│   │  │  ┌─────────────────────────────────────────────┐  │  │   │
│   │  │  │  Docker Container                           │  │  │   │
│   │  │  │  • Python 3.11                              │  │  │   │
│   │  │  │  • AWS CLI                                  │  │  │   │
│   │  │  │  • All dev tools                            │  │  │   │
│   │  │  └─────────────────────────────────────────────┘  │  │   │
│   │  └───────────────────────────────────────────────────┘  │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│   OPTION B: VS Code Dev Containers                              │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  VS Code connects to Docker container                   │   │
│   │  • Same environment for ALL developers                  │   │
│   │  • Config stored in .devcontainer/                      │   │
│   │  • One-click setup: "Reopen in Container"               │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│   OPTION C: Dedicated Linux Server                              │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  Team shared server with consistent environment         │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Layer 2: Code Quality Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                    CODE QUALITY PIPELINE                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   BEFORE COMMIT (Pre-commit hooks)                              │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                                                         │   │
│   │   git commit ──▶ Pre-commit hooks run automatically     │   │
│   │                          │                              │   │
│   │                          ▼                              │   │
│   │   ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐      │   │
│   │   │  Black  │ │  isort  │ │ Flake8  │ │ Bandit  │      │   │
│   │   │ Format  │ │ Imports │ │  Lint   │ │Security │      │   │
│   │   └─────────┘ └─────────┘ └─────────┘ └─────────┘      │   │
│   │        │           │           │           │            │   │
│   │        └───────────┴───────────┴───────────┘            │   │
│   │                          │                              │   │
│   │                          ▼                              │   │
│   │              All pass? ──▶ Commit allowed               │   │
│   │              Any fail? ──▶ Commit blocked               │   │
│   │                                                         │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│   AFTER PUSH (CI Pipeline)                                      │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                                                         │   │
│   │   git push ──▶ Bitbucket Pipeline triggers              │   │
│   │                          │                              │   │
│   │   ┌──────────────────────┼──────────────────────┐       │   │
│   │   │                      ▼                      │       │   │
│   │   │  ┌─────────┐ ┌─────────┐ ┌─────────┐       │       │   │
│   │   │  │  Lint   │ │  Type   │ │Security │       │       │   │
│   │   │  │  Check  │ │  Check  │ │  Scan   │       │       │   │
│   │   │  │ (flake8)│ │ (mypy)  │ │(bandit) │       │       │   │
│   │   │  └────┬────┘ └────┬────┘ └────┬────┘       │       │   │
│   │   │       └───────────┼───────────┘            │       │   │
│   │   │                   ▼                        │       │   │
│   │   │            ┌─────────────┐                 │       │   │
│   │   │            │    Tests    │                 │       │   │
│   │   │            │  (pytest)   │                 │       │   │
│   │   │            └─────────────┘                 │       │   │
│   │   │                                            │       │   │
│   │   └────────────────────────────────────────────┘       │   │
│   │                                                         │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Layer 3: Deployment Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                    DEPLOYMENT PIPELINE                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   BRANCH STRATEGY                                               │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                                                         │   │
│   │   main (protected) ◄──────────────────────────┐         │   │
│   │     │                                         │         │   │
│   │     │                                    PR + Review    │   │
│   │     ▼                                         │         │   │
│   │   release/1.0.0 ────────────────────────────►─┘         │   │
│   │     ▲                                                   │   │
│   │     │ PR + Review                                       │   │
│   │     │                                                   │   │
│   │   develop ◄─────────────────────────────────┐           │   │
│   │     ▲                                       │           │   │
│   │     │ PR + Review                      PR + Review      │   │
│   │     │                                       │           │   │
│   │   feature/add-retry-logic    feature/new-metric         │   │
│   │                                                         │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│   DEPLOYMENT FLOW                                               │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                                                         │   │
│   │   feature/* ──▶ Lint + Test only (no deploy)           │   │
│   │                                                         │   │
│   │   develop ──▶ Lint + Test + Build + Deploy to DEV      │   │
│   │                              │                          │   │
│   │                              ▼                          │   │
│   │                      ┌─────────────┐                    │   │
│   │                      │  DEV ENV    │                    │   │
│   │                      │  (auto)     │                    │   │
│   │                      └─────────────┘                    │   │
│   │                                                         │   │
│   │   release/* ──▶ Lint + Test + Build + Deploy to STAGING│   │
│   │                              │                          │   │
│   │                              ▼                          │   │
│   │                      ┌─────────────┐                    │   │
│   │                      │ STAGING ENV │                    │   │
│   │                      │  (auto)     │                    │   │
│   │                      └─────────────┘                    │   │
│   │                                                         │   │
│   │   main ──▶ Lint + Test + Build + [MANUAL GATE] + PROD  │   │
│   │                              │                          │   │
│   │                              ▼                          │   │
│   │                      ┌─────────────┐                    │   │
│   │                      │  PROD ENV   │                    │   │
│   │                      │ (manual     │                    │   │
│   │                      │  approval)  │                    │   │
│   │                      └─────────────┘                    │   │
│   │                                                         │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Breakdown

### What Each File Does

```
project/
│
├── .devcontainer/
│   └── devcontainer.json      # VS Code Dev Container config
│                               # → "Click to get identical dev environment"
│
├── .vscode/
│   └── settings.json          # VS Code settings (formatting, linting)
│                               # → "IDE knows how to format/lint your code"
│
├── scripts/
│   ├── aws-auth.sh            # AWS SSO login helper
│   │                           # → "Easy AWS authentication"
│   ├── deploy.sh              # Deployment script
│   │                           # → "Deploy to any environment"
│   └── wait-for-localstack.sh # Wait for LocalStack to start
│                               # → "Local AWS testing helper"
│
├── deploy/
│   └── cloudformation/        # Infrastructure as Code
│       ├── 00-master-stack.yaml    # Deploys everything
│       ├── 01-iam-*.yaml           # IAM roles/policies
│       ├── 02-glue-*.yaml          # Glue job
│       ├── 03-step-*.yaml          # Step Functions
│       ├── 04-glue-workflow.yaml   # Glue Workflow
│       ├── 05-eventbridge.yaml     # EventBridge rules
│       └── params-{env}.json       # Environment-specific values
│
├── bitbucket-pipelines.yml    # CI/CD Pipeline Definition
│                               # → "What runs when you push code"
│
├── Makefile                   # Build automation
│                               # → "make test", "make deploy", etc.
│
├── Dockerfile                 # Production container image
├── Dockerfile.dev             # Development container image
│
├── docker-compose.yml         # Local development services
│                               # → LocalStack, dev container
│
├── pyproject.toml             # Python project config
│                               # → All tool settings in one place
│
├── .pre-commit-config.yaml    # Pre-commit hooks
│                               # → "Run checks before every commit"
│
├── .flake8                    # Linting rules
├── .env.example               # Environment variables template
├── requirements.txt           # Production dependencies
└── requirements-dev.txt       # Development dependencies
```

### How Components Interact

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         COMPONENT INTERACTION MAP                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│                        DEVELOPER WORKSTATION                                 │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │                                                                     │   │
│   │   ┌──────────────┐         ┌──────────────┐         ┌────────────┐ │   │
│   │   │   VS Code    │────────▶│   Docker     │────────▶│ LocalStack │ │   │
│   │   │ (IDE)        │         │ (Container)  │         │ (Local AWS)│ │   │
│   │   └──────────────┘         └──────────────┘         └────────────┘ │   │
│   │         │                        │                                  │   │
│   │         │ reads                  │ uses                             │   │
│   │         ▼                        ▼                                  │   │
│   │   ┌──────────────┐         ┌──────────────┐                        │   │
│   │   │.vscode/      │         │Dockerfile.dev│                        │   │
│   │   │settings.json │         │docker-compose│                        │   │
│   │   └──────────────┘         └──────────────┘                        │   │
│   │                                                                     │   │
│   │   ┌──────────────┐         ┌──────────────┐         ┌────────────┐ │   │
│   │   │   Makefile   │────────▶│   Scripts    │────────▶│  AWS CLI   │ │   │
│   │   │ (commands)   │         │ (aws-auth.sh)│         │  (SSO)     │ │   │
│   │   └──────────────┘         └──────────────┘         └────────────┘ │   │
│   │                                                                     │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    │ git push                                │
│                                    ▼                                         │
│                           BITBUCKET PIPELINES                                │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │                                                                     │   │
│   │   ┌────────────────────┐                                            │   │
│   │   │bitbucket-pipelines │──────▶ Reads configuration                 │   │
│   │   │.yml                │                                            │   │
│   │   └────────────────────┘                                            │   │
│   │            │                                                        │   │
│   │            │ triggers steps                                         │   │
│   │            ▼                                                        │   │
│   │   ┌─────────────────────────────────────────────────────────────┐  │   │
│   │   │ STEP 1: Lint     │ STEP 2: Test    │ STEP 3: Build         │  │   │
│   │   │ ┌─────────────┐  │ ┌─────────────┐ │ ┌─────────────┐       │  │   │
│   │   │ │.pre-commit  │  │ │pytest       │ │ │Dockerfile   │       │  │   │
│   │   │ │pyproject.tom│  │ │pyproject.tom│ │ │Makefile     │       │  │   │
│   │   │ │.flake8      │  │ └─────────────┘ │ └─────────────┘       │  │   │
│   │   │ └─────────────┘  │                 │                       │  │   │
│   │   └─────────────────────────────────────────────────────────────┘  │   │
│   │            │                                                        │   │
│   │            │ OIDC authentication                                    │   │
│   │            ▼                                                        │   │
│   │   ┌────────────────────┐                                            │   │
│   │   │ STEP 4: Deploy     │                                            │   │
│   │   │ ┌────────────────┐ │                                            │   │
│   │   │ │CloudFormation  │ │                                            │   │
│   │   │ │templates       │ │                                            │   │
│   │   │ │params-{env}    │ │                                            │   │
│   │   │ └────────────────┘ │                                            │   │
│   │   └────────────────────┘                                            │   │
│   │                                                                     │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    │ deploys to                              │
│                                    ▼                                         │
│                              AWS ACCOUNT                                     │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │   ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐         │   │
│   │   │   S3    │    │  Glue   │    │  Step   │    │ Event   │         │   │
│   │   │ Buckets │    │  Jobs   │    │Functions│    │ Bridge  │         │   │
│   │   └─────────┘    └─────────┘    └─────────┘    └─────────┘         │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. How Everything Connects

### The Complete Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    COMPLETE DEVELOPMENT → PRODUCTION FLOW                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ①  DEVELOPER WRITES CODE                                                   │
│      │                                                                       │
│      ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  # Developer runs local tests                                       │    │
│  │  make test-local                                                    │    │
│  │                                                                     │    │
│  │  # This starts LocalStack (fake AWS) and runs tests against it     │    │
│  │  docker-compose up -d localstack                                   │    │
│  │  pytest tests/ -v                                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│      │                                                                       │
│      ▼                                                                       │
│  ②  DEVELOPER COMMITS CODE                                                  │
│      │                                                                       │
│      ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  git commit -m "feat: add retry logic"                             │    │
│  │                                                                     │    │
│  │  # Pre-commit hooks run AUTOMATICALLY:                             │    │
│  │  # ✓ Black (formats code)                                          │    │
│  │  # ✓ isort (sorts imports)                                         │    │
│  │  # ✓ Flake8 (checks style)                                         │    │
│  │  # ✓ MyPy (checks types)                                           │    │
│  │  # ✓ Bandit (security scan)                                        │    │
│  │                                                                     │    │
│  │  # If any fail → commit is BLOCKED                                 │    │
│  │  # If all pass → commit proceeds                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│      │                                                                       │
│      ▼                                                                       │
│  ③  DEVELOPER PUSHES CODE                                                   │
│      │                                                                       │
│      ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  git push origin feature/add-retry-logic                           │    │
│  │                                                                     │    │
│  │  # Bitbucket Pipeline triggers automatically                       │    │
│  │  # (defined in bitbucket-pipelines.yml)                            │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│      │                                                                       │
│      ▼                                                                       │
│  ④  BITBUCKET PIPELINE RUNS                                                 │
│      │                                                                       │
│      ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 1: Lint & Format Check                                      │    │
│  │  ┌─────────────────────────────────────────────────────────────┐   │    │
│  │  │ black --check src/                                          │   │    │
│  │  │ flake8 src/                                                 │   │    │
│  │  │ mypy src/                                                   │   │    │
│  │  └─────────────────────────────────────────────────────────────┘   │    │
│  │                           │                                        │    │
│  │                           ▼                                        │    │
│  │  STAGE 2: Security Scan                                           │    │
│  │  ┌─────────────────────────────────────────────────────────────┐   │    │
│  │  │ bandit -r src/                                              │   │    │
│  │  │ safety check                                                │   │    │
│  │  └─────────────────────────────────────────────────────────────┘   │    │
│  │                           │                                        │    │
│  │                           ▼                                        │    │
│  │  STAGE 3: Tests                                                   │    │
│  │  ┌─────────────────────────────────────────────────────────────┐   │    │
│  │  │ pytest tests/unit/ --cov=src                                │   │    │
│  │  │ pytest tests/integration/                                   │   │    │
│  │  └─────────────────────────────────────────────────────────────┘   │    │
│  │                           │                                        │    │
│  │                           ▼                                        │    │
│  │  STAGE 4: Build                                                   │    │
│  │  ┌─────────────────────────────────────────────────────────────┐   │    │
│  │  │ python -m build                                             │   │    │
│  │  │ zip -r package.zip src/                                     │   │    │
│  │  └─────────────────────────────────────────────────────────────┘   │    │
│  │                           │                                        │    │
│  │                           ▼                                        │    │
│  │  STAGE 5: Deploy (only on develop/release/main branches)         │    │
│  │  ┌─────────────────────────────────────────────────────────────┐   │    │
│  │  │ # OIDC authentication (no static keys!)                     │   │    │
│  │  │ pipe: atlassian/aws-oidc-connect                           │   │    │
│  │  │                                                             │   │    │
│  │  │ # Deploy CloudFormation                                     │   │    │
│  │  │ aws cloudformation deploy ...                               │   │    │
│  │  └─────────────────────────────────────────────────────────────┘   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│      │                                                                       │
│      ▼                                                                       │
│  ⑤  AWS RESOURCES DEPLOYED                                                  │
│      │                                                                       │
│      ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  CloudFormation creates/updates:                                   │    │
│  │  • IAM Roles                                                       │    │
│  │  • Glue Jobs                                                       │    │
│  │  • Step Functions                                                  │    │
│  │  • EventBridge Rules                                               │    │
│  │  • S3 Buckets                                                      │    │
│  │  • CloudWatch Dashboards                                           │    │
│  │  • SNS Topics                                                      │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 5. AWS Authentication Flow

### For Developers (AWS SSO)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    AWS SSO AUTHENTICATION FLOW                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  STEP 1: Developer runs login command                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  ./scripts/aws-auth.sh login dev                                   │    │
│  │  # OR                                                              │    │
│  │  aws sso login --profile myproject-dev                             │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                              │                                               │
│                              ▼                                               │
│  STEP 2: Browser opens for authentication                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  ┌─────────────────────────────────────────┐                       │    │
│  │  │         AWS SSO Login Page              │                       │    │
│  │  │                                         │                       │    │
│  │  │   Username: [_______________]           │                       │    │
│  │  │   Password: [_______________]           │                       │    │
│  │  │                                         │                       │    │
│  │  │   [  Sign In with Company SSO  ]        │                       │    │
│  │  │                                         │                       │    │
│  │  └─────────────────────────────────────────┘                       │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                              │                                               │
│                              ▼                                               │
│  STEP 3: AWS returns temporary credentials                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  ~/.aws/sso/cache/xxxxx.json contains:                             │    │
│  │  {                                                                 │    │
│  │    "accessToken": "eyJhbGciOiJS...",  ← Temporary token           │    │
│  │    "expiresAt": "2024-12-15T02:00:00Z" ← Expires in ~8 hours      │    │
│  │  }                                                                 │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                              │                                               │
│                              ▼                                               │
│  STEP 4: AWS CLI uses credentials automatically                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  export AWS_PROFILE=myproject-dev                                  │    │
│  │  aws s3 ls  # Works! Uses temporary credentials                    │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
│  SECURITY BENEFITS:                                                         │
│  ✓ No static access keys to leak                                           │
│  ✓ Credentials expire automatically                                        │
│  ✓ MFA enforced by company SSO                                             │
│  ✓ Audit trail in AWS CloudTrail                                           │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### For Pipelines (OIDC)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    OIDC AUTHENTICATION FLOW (PIPELINES)                      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  WHY OIDC?                                                                  │
│  • No static AWS keys stored in Bitbucket                                   │
│  • Pipeline gets temporary credentials for each run                         │
│  • Credentials expire after the pipeline completes                          │
│                                                                              │
│  HOW IT WORKS:                                                              │
│                                                                              │
│   BITBUCKET                          AWS                                    │
│   ┌─────────────┐                   ┌─────────────┐                         │
│   │             │   1. Request      │             │                         │
│   │  Pipeline   │──────────────────▶│  IAM OIDC   │                         │
│   │  (running)  │   OIDC Token      │  Provider   │                         │
│   │             │                   │             │                         │
│   └─────────────┘                   └──────┬──────┘                         │
│         ▲                                  │                                 │
│         │                                  │ 2. Verify token                │
│         │                                  │    is from Bitbucket           │
│         │                                  ▼                                 │
│         │                           ┌─────────────┐                         │
│         │  4. Temporary             │             │                         │
│         │     credentials           │    STS      │                         │
│         │     returned              │  (Security  │                         │
│         │                           │   Token     │                         │
│         └───────────────────────────│   Service)  │                         │
│                                     │             │                         │
│                                     └──────┬──────┘                         │
│                                            │                                 │
│                                            │ 3. AssumeRole                  │
│                                            ▼                                 │
│                                     ┌─────────────┐                         │
│                                     │             │                         │
│                                     │  IAM Role   │                         │
│                                     │ (Pipeline   │                         │
│                                     │  Role)      │                         │
│                                     │             │                         │
│                                     └─────────────┘                         │
│                                                                              │
│  IN BITBUCKET PIPELINE:                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  - step:                                                           │    │
│  │      name: Deploy                                                  │    │
│  │      oidc: true  # ← Enable OIDC                                  │    │
│  │      script:                                                       │    │
│  │        - pipe: atlassian/aws-oidc-connect:1.0.0                   │    │
│  │          variables:                                                │    │
│  │            AWS_ROLE_ARN: $AWS_ROLE_ARN_DEV  # ← Role to assume    │    │
│  │        - aws s3 ls  # ← Works! Has temporary credentials          │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Pipeline Stages Explained

### What Each Stage Does

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         PIPELINE STAGES BREAKDOWN                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 1: LINT & FORMAT                                               ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Ensure code follows style guidelines                        ║  │
│  ║                                                                       ║  │
│  ║  TOOLS:                                                               ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ Black         │ Auto-formats code to consistent style       │     ║  │
│  ║  │ isort         │ Sorts import statements                     │     ║  │
│  ║  │ Flake8        │ Checks for style violations                 │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ║  EXAMPLE OUTPUT:                                                      ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ $ black --check src/                                        │     ║  │
│  ║  │ would reformat src/main.py                                  │     ║  │
│  ║  │ Oh no! 💥 💔 💥                                              │     ║  │
│  ║  │ 1 file would be reformatted.                                │     ║  │
│  ║  │ ❌ FAILED - Run 'make format' to fix                        │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 2: TYPE CHECK                                                  ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Catch type errors before runtime                            ║  │
│  ║                                                                       ║  │
│  ║  TOOL: MyPy                                                          ║  │
│  ║                                                                       ║  │
│  ║  EXAMPLE:                                                             ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ # Your code:                                                │     ║  │
│  ║  │ def add(a: int, b: int) -> int:                            │     ║  │
│  ║  │     return a + b                                            │     ║  │
│  ║  │                                                             │     ║  │
│  ║  │ result = add("hello", "world")  # ← Bug!                   │     ║  │
│  ║  │                                                             │     ║  │
│  ║  │ # MyPy catches this:                                        │     ║  │
│  ║  │ error: Argument 1 has incompatible type "str"; expected "int"│    ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 3: SECURITY SCAN                                               ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Find security vulnerabilities                               ║  │
│  ║                                                                       ║  │
│  ║  TOOLS:                                                               ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ Bandit        │ Finds security issues in Python code        │     ║  │
│  ║  │ Safety        │ Checks dependencies for vulnerabilities     │     ║  │
│  ║  │ detect-secrets│ Finds accidentally committed secrets        │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ║  EXAMPLE:                                                             ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ # Your code:                                                │     ║  │
│  ║  │ password = "hardcoded_password_123"  # ← Security issue!   │     ║  │
│  ║  │                                                             │     ║  │
│  ║  │ # Bandit catches this:                                      │     ║  │
│  ║  │ >> Issue: [B105] Possible hardcoded password               │     ║  │
│  ║  │    Severity: Low   Confidence: Medium                      │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 4: TESTS                                                       ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Verify code works correctly                                 ║  │
│  ║                                                                       ║  │
│  ║  LEVELS:                                                              ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ Unit Tests        │ Test individual functions (fast)        │     ║  │
│  ║  │ Integration Tests │ Test components together (with mocks)   │     ║  │
│  ║  │ E2E Tests         │ Test full system (against real AWS)     │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ║  COVERAGE: Aim for 80%+ code coverage                                ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 5: BUILD                                                       ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Create deployable artifacts                                 ║  │
│  ║                                                                       ║  │
│  ║  OUTPUTS:                                                             ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ Python Package    │ dist/myproject-1.0.0.tar.gz             │     ║  │
│  ║  │ Glue Package      │ dist/glue_package.zip                   │     ║  │
│  ║  │ Docker Image      │ myproject:1.0.0                         │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
│  ╔═══════════════════════════════════════════════════════════════════════╗  │
│  ║  STAGE 6: DEPLOY                                                      ║  │
│  ╠═══════════════════════════════════════════════════════════════════════╣  │
│  ║                                                                       ║  │
│  ║  PURPOSE: Deploy to AWS environments                                  ║  │
│  ║                                                                       ║  │
│  ║  PROCESS:                                                             ║  │
│  ║  ┌─────────────────────────────────────────────────────────────┐     ║  │
│  ║  │ 1. OIDC authenticate with AWS                               │     ║  │
│  ║  │ 2. Upload artifacts to S3                                   │     ║  │
│  ║  │ 3. Deploy CloudFormation stack                              │     ║  │
│  ║  │ 4. Wait for stack completion                                │     ║  │
│  ║  │ 5. Run smoke tests                                          │     ║  │
│  ║  │ 6. Send notification                                        │     ║  │
│  ║  └─────────────────────────────────────────────────────────────┘     ║  │
│  ║                                                                       ║  │
│  ╚═══════════════════════════════════════════════════════════════════════╝  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Making It Dynamic

### Variables That Should Be Configurable

The setup uses variables at multiple levels:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CONFIGURATION HIERARCHY                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  LEVEL 1: Repository Variables (Bitbucket Settings)                         │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  AWS_ROLE_ARN_DEV      = arn:aws:iam::111...:role/PipelineRole     │    │
│  │  AWS_ROLE_ARN_STAGING  = arn:aws:iam::222...:role/PipelineRole     │    │
│  │  AWS_ROLE_ARN_PROD     = arn:aws:iam::333...:role/PipelineRole     │    │
│  │  AWS_REGION            = us-east-1                                  │    │
│  │  SLACK_WEBHOOK_URL     = https://hooks.slack.com/...               │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
│  LEVEL 2: Parameter Files (CloudFormation)                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  params-dev.json:                                                  │    │
│  │  {                                                                 │    │
│  │    "Environment": "dev",                                           │    │
│  │    "SourceBucket": "source-bucket-dev",                            │    │
│  │    "TargetBucket": "target-bucket-dev",                            │    │
│  │    "MaxRetries": "3"                                               │    │
│  │  }                                                                 │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
│  LEVEL 3: Environment Files (Local Development)                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  .env.local:                                                       │    │
│  │  AWS_PROFILE=myproject-dev                                         │    │
│  │  SOURCE_BUCKET=source-bucket-dev                                   │    │
│  │  LOG_LEVEL=DEBUG                                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
│  LEVEL 4: AWS Profile Configuration                                         │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  ~/.aws/config:                                                    │    │
│  │  [profile myproject-dev]                                           │    │
│  │  sso_account_id = 111111111111                                     │    │
│  │  sso_role_name = DeveloperAccess                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 8. Customizing for Your Project

### What to Change

| Component | What to Change | Where |
|-----------|----------------|-------|
| Project Name | `guidewire-s3-copy` → `your-project` | Everywhere |
| AWS Accounts | Account IDs | params-*.json, aws-auth.sh |
| S3 Buckets | Bucket names | params-*.json, .env |
| Profile Names | `guidewire-dev` → `yourproject-dev` | aws-auth.sh, Makefile |
| Stack Names | `guidewire-cda-pipeline` → `your-stack` | deploy scripts |
| Slack Webhook | Your team's webhook | Bitbucket variables |
| SSO URL | Your company's SSO URL | aws-auth.sh |

### Search and Replace Pattern

```bash
# In your project, run these to customize:
find . -type f -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o -name "*.sh" -o -name "*.md" | \
  xargs sed -i 's/guidewire/yourproject/g'

find . -type f -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o -name "*.sh" -o -name "*.md" | \
  xargs sed -i 's/GUIDEWIRE/YOURPROJECT/g'
```

---

## Summary

This architecture is:

✅ **Generic** - Works for any Python/Glue/AWS data engineering project
✅ **Secure** - No static credentials anywhere
✅ **Scalable** - Multi-environment support built-in
✅ **Maintainable** - Infrastructure as Code
✅ **Automated** - Full CI/CD pipeline
✅ **Consistent** - Containerized dev environment

You can copy this pattern to any new project by:
1. Copying the template files
2. Replacing project-specific values
3. Configuring Bitbucket repository variables
4. Setting up AWS IAM roles for OIDC
