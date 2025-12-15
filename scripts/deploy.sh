#!/bin/bash
# =============================================================================
# DEPLOYMENT SCRIPT - {{PROJECT_NAME_UPPER}}
# =============================================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
DEPLOY_DIR="$PROJECT_ROOT/deploy/cloudformation"

ENV=$1

if [ -z "$ENV" ] || [[ ! "$ENV" =~ ^(dev|staging|prod)$ ]]; then
    echo "Usage: $0 <dev|staging|prod>"
    exit 1
fi

if [ "$ENV" = "prod" ]; then
    echo -e "${YELLOW}⚠ Deploying to PRODUCTION!${NC}"
    read -p "Are you sure? (yes/no): " confirm
    [ "$confirm" != "yes" ] && exit 0
fi

STACK_NAME="{{PROJECT_NAME}}-${ENV}"

echo -e "${BLUE}Deploying $STACK_NAME...${NC}"

aws sts get-caller-identity &>/dev/null || { echo -e "${RED}Not authenticated${NC}"; exit 1; }

aws cloudformation deploy \
    --stack-name "$STACK_NAME" \
    --template-file "$DEPLOY_DIR/00-master-stack.yaml" \
    --parameter-overrides file://"$DEPLOY_DIR/params-${ENV}.json" \
    --capabilities CAPABILITY_NAMED_IAM CAPABILITY_AUTO_EXPAND \
    --no-fail-on-empty-changeset \
    --tags Environment="$ENV" Project={{PROJECT_NAME}}

echo -e "${GREEN}✓ Deployment complete!${NC}"
