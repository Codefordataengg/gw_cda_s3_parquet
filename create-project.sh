#!/bin/bash
# =============================================================================
# PROJECT GENERATOR - CREATE NEW DATA ENGINEERING PROJECT
# =============================================================================
#
# This script creates a new data engineering project from the template
# with all CI/CD, dev environment, and AWS infrastructure pre-configured.
#
# Usage:
#   ./create-project.sh my-etl-job
#   ./create-project.sh customer-data-pipeline
#
# What it does:
#   1. Copies template files to new project directory
#   2. Replaces placeholder variables with your project name
#   3. Sets up directory structure
#   4. Initializes git repository
#
# =============================================================================

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# =============================================================================
# CONFIGURATION
# =============================================================================

# Template directory (where this script lives)
TEMPLATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# =============================================================================
# FUNCTIONS
# =============================================================================

print_header() {
    echo -e "${BLUE}"
    echo "╔═══════════════════════════════════════════════════════════════════╗"
    echo "║  $1"
    echo "╚═══════════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

usage() {
    echo "Usage: $0 <project-name> [options]"
    echo ""
    echo "Arguments:"
    echo "  project-name    Name of your project (lowercase, hyphens allowed)"
    echo "                  Example: my-etl-job, customer-pipeline"
    echo ""
    echo "Options:"
    echo "  --output-dir    Directory to create project in (default: current directory)"
    echo "  --aws-region    AWS region (default: us-east-1)"
    echo "  --org-name      Organization/team name for namespacing"
    echo "  --help          Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 my-etl-job"
    echo "  $0 customer-pipeline --aws-region eu-west-1 --org-name analytics"
    echo ""
    exit 1
}

validate_project_name() {
    local name=$1
    
    # Check if empty
    if [ -z "$name" ]; then
        print_error "Project name cannot be empty"
        exit 1
    fi
    
    # Check format (lowercase, hyphens, numbers only)
    if ! [[ "$name" =~ ^[a-z][a-z0-9-]*$ ]]; then
        print_error "Project name must start with a letter and contain only lowercase letters, numbers, and hyphens"
        exit 1
    fi
    
    # Check length
    if [ ${#name} -gt 50 ]; then
        print_error "Project name must be 50 characters or less"
        exit 1
    fi
}

# =============================================================================
# PARSE ARGUMENTS
# =============================================================================

PROJECT_NAME=""
OUTPUT_DIR="."
AWS_REGION="us-east-1"
ORG_NAME="data"

while [[ $# -gt 0 ]]; do
    case $1 in
        --output-dir)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --aws-region)
            AWS_REGION="$2"
            shift 2
            ;;
        --org-name)
            ORG_NAME="$2"
            shift 2
            ;;
        --help)
            usage
            ;;
        -*)
            print_error "Unknown option: $1"
            usage
            ;;
        *)
            if [ -z "$PROJECT_NAME" ]; then
                PROJECT_NAME="$1"
            else
                print_error "Unexpected argument: $1"
                usage
            fi
            shift
            ;;
    esac
done

if [ -z "$PROJECT_NAME" ]; then
    usage
fi

validate_project_name "$PROJECT_NAME"

# =============================================================================
# DERIVED VARIABLES
# =============================================================================

# Convert project name to different formats
PROJECT_NAME_UNDERSCORE="${PROJECT_NAME//-/_}"
PROJECT_NAME_UPPER="${PROJECT_NAME^^}"
PROJECT_NAME_UPPER_UNDERSCORE="${PROJECT_NAME_UPPER//-/_}"
PROJECT_NAME_CAMEL=$(echo "$PROJECT_NAME" | sed -r 's/(^|-)(\w)/\U\2/g')

PROJECT_DIR="${OUTPUT_DIR}/${PROJECT_NAME}"

# =============================================================================
# MAIN
# =============================================================================

print_header "Data Engineering Project Generator"

echo "Project Configuration:"
echo "  Name:        $PROJECT_NAME"
echo "  Directory:   $PROJECT_DIR"
echo "  AWS Region:  $AWS_REGION"
echo "  Org Name:    $ORG_NAME"
echo ""

# Check if directory exists
if [ -d "$PROJECT_DIR" ]; then
    print_error "Directory already exists: $PROJECT_DIR"
    exit 1
fi

# Create project directory
print_info "Creating project directory..."
mkdir -p "$PROJECT_DIR"

# Copy template files
print_info "Copying template files..."
cp -r "$TEMPLATE_DIR"/* "$PROJECT_DIR/" 2>/dev/null || true
cp "$TEMPLATE_DIR"/.* "$PROJECT_DIR/" 2>/dev/null || true

# Remove the generator script from the new project
rm -f "$PROJECT_DIR/create-project.sh"

# Replace placeholders in all files
print_info "Customizing project files..."

# List of file extensions to process
FILE_EXTENSIONS="yaml yml json sh py toml cfg md txt Makefile Dockerfile"

find "$PROJECT_DIR" -type f \( \
    -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o \
    -name "*.sh" -o -name "*.py" -o -name "*.toml" -o \
    -name "*.cfg" -o -name "*.md" -o -name "*.txt" -o \
    -name "Makefile" -o -name "Dockerfile*" -o -name ".flake8" -o \
    -name ".env*" -o -name ".pre-commit*" \
\) -exec sed -i \
    -e "s/{{PROJECT_NAME}}/${PROJECT_NAME}/g" \
    -e "s/{{PROJECT_NAME_UNDERSCORE}}/${PROJECT_NAME_UNDERSCORE}/g" \
    -e "s/{{PROJECT_NAME_UPPER}}/${PROJECT_NAME_UPPER}/g" \
    -e "s/{{PROJECT_NAME_UPPER_UNDERSCORE}}/${PROJECT_NAME_UPPER_UNDERSCORE}/g" \
    -e "s/{{PROJECT_NAME_CAMEL}}/${PROJECT_NAME_CAMEL}/g" \
    -e "s/{{AWS_REGION}}/${AWS_REGION}/g" \
    -e "s/{{ORG_NAME}}/${ORG_NAME}/g" \
    {} \;

# Make scripts executable
chmod +x "$PROJECT_DIR/scripts/"*.sh 2>/dev/null || true

# Initialize git repository
print_info "Initializing git repository..."
cd "$PROJECT_DIR"
git init -q
git add -A
git commit -q -m "chore: initial project setup from template"

# Create .secrets.baseline for detect-secrets
echo "{}" > .secrets.baseline

# Create VERSION file
echo "0.1.0" > VERSION

print_success "Project created successfully!"

echo ""
print_header "Next Steps"
echo ""
echo "1. Navigate to your project:"
echo "   cd $PROJECT_DIR"
echo ""
echo "2. Set up development environment:"
echo "   make setup"
echo ""
echo "3. Configure AWS authentication:"
echo "   # Edit scripts/aws-auth.sh with your SSO URL and account IDs"
echo "   ./scripts/aws-auth.sh configure"
echo ""
echo "4. Configure Bitbucket repository variables:"
echo "   AWS_ROLE_ARN_DEV, AWS_ROLE_ARN_STAGING, AWS_ROLE_ARN_PROD"
echo "   AWS_REGION, SLACK_WEBHOOK_URL (optional)"
echo ""
echo "5. Update CloudFormation parameters:"
echo "   # Edit deploy/cloudformation/params-*.json with your values"
echo ""
echo "6. Start coding!"
echo "   # Your source code goes in src/"
echo "   # Tests go in tests/"
echo ""

print_success "Happy coding! 🚀"
