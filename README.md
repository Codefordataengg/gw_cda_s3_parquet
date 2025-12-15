# {{PROJECT_NAME_CAMEL}}

## Overview

{{PROJECT_NAME_CAMEL}} is a data engineering project created from the generic CI/CD template.

## Quick Start

```bash
# 1. Clone repository
git clone git@bitbucket.org:your-org/{{PROJECT_NAME}}.git
cd {{PROJECT_NAME}}

# 2. Set up development environment
make setup

# 3. Configure AWS authentication
./scripts/aws-auth.sh configure
./scripts/aws-auth.sh login dev
export AWS_PROFILE={{PROJECT_NAME}}-dev

# 4. Run tests
make test

# 5. Deploy
make deploy ENV=dev
```

## Project Structure

```
{{PROJECT_NAME}}/
├── src/                    # Source code
├── tests/                  # Test files
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── config/                 # Configuration files
├── deploy/                 # CloudFormation templates
│   └── cloudformation/
├── scripts/                # Utility scripts
├── docs/                   # Documentation
├── bitbucket-pipelines.yml # CI/CD pipeline
├── Makefile                # Build commands
├── docker-compose.yml      # Local development
└── pyproject.toml          # Python configuration
```

## Commands

| Command | Description |
|---------|-------------|
| `make setup` | Initial project setup |
| `make lint` | Run linters |
| `make test` | Run all tests |
| `make test-local` | Run tests against LocalStack |
| `make build` | Build deployable package |
| `make deploy ENV=dev` | Deploy to environment |
| `make aws-login` | Login to AWS SSO |

## CI/CD Pipeline

| Branch | Action |
|--------|--------|
| `feature/*` | Lint + Test |
| `develop` | Lint + Test + Deploy to DEV |
| `release/*` | Lint + Test + Deploy to STAGING |
| `main` | Lint + Test + Deploy to PROD (manual) |

## Configuration

### Bitbucket Repository Variables

Set these in Bitbucket Settings:

- `AWS_ROLE_ARN_DEV` - IAM role for dev
- `AWS_ROLE_ARN_STAGING` - IAM role for staging
- `AWS_ROLE_ARN_PROD` - IAM role for prod
- `AWS_REGION` - AWS region
- `GLUE_SCRIPTS_BUCKET` - S3 bucket for scripts
- `TEMPLATES_BUCKET` - S3 bucket for CloudFormation

### Local Configuration

Edit `.env.local` with your settings (copy from `.env.example`).

## License

Proprietary - {{ORG_NAME}}
