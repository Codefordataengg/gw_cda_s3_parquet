# Complete Development & Deployment Guide
## Guidewire CDA S3 Copy Pipeline - From Zero to Production

---

## Table of Contents

1. [Understanding the Big Picture](#1-understanding-the-big-picture)
2. [Choosing Your Terminal](#2-choosing-your-terminal)
3. [One-Time Machine Setup](#3-one-time-machine-setup)
4. [Project Setup](#4-project-setup)
5. [AWS Authentication](#5-aws-authentication)
6. [Understanding the Folder Structure](#6-understanding-the-folder-structure)
7. [Daily Development Workflow](#7-daily-development-workflow)
8. [Git Workflow Explained](#8-git-workflow-explained)
9. [Build & Deploy Commands](#9-build--deploy-commands)
10. [Complete Example: Feature to Production](#10-complete-example-feature-to-production)
11. [Troubleshooting](#11-troubleshooting)
12. [Quick Reference Card](#12-quick-reference-card)

---

## 1. Understanding the Big Picture

### What Are We Doing?

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        YOUR DEVELOPMENT JOURNEY                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   STEP 1: SETUP              STEP 2: DEVELOP           STEP 3: DEPLOY       │
│   ┌─────────────┐            ┌─────────────┐           ┌─────────────┐      │
│   │             │            │             │           │             │      │
│   │  Install    │            │  Write      │           │  Push to    │      │
│   │  Tools      │───────────▶│  Code       │──────────▶│  AWS        │      │
│   │  (once)     │            │  (daily)    │           │  (auto)     │      │
│   │             │            │             │           │             │      │
│   └─────────────┘            └─────────────┘           └─────────────┘      │
│                                                                              │
│   • WSL2/Ubuntu              • Edit in VS Code         • Git push           │
│   • Docker                   • Run tests locally       • Pipeline runs      │
│   • Python                   • Use make commands       • CloudFormation     │
│   • AWS CLI                  • Commit changes          • Resources created  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Why Each Tool?

| Tool | Why You Need It |
|------|-----------------|
| **WSL2/Ubuntu** | Linux commands work better for DevOps; AWS/Docker designed for Linux |
| **Docker** | Run LocalStack (fake AWS) for testing without real AWS charges |
| **Python 3.11** | Our code is Python; Glue jobs run Python |
| **AWS CLI** | Talk to AWS from command line |
| **Git** | Version control; triggers CI/CD pipeline |
| **VS Code** | Code editor with excellent terminal integration |
| **Make** | Simplifies complex commands into `make test`, `make deploy` |

---

## 2. Choosing Your Terminal

### ❌ DON'T Use PowerShell for This Project

PowerShell is Windows-native and many commands won't work:
- `make` command doesn't exist natively
- Shell scripts (`.sh`) won't run
- Docker commands behave differently
- Path separators are different (`\` vs `/`)

### ✅ USE Ubuntu/WSL2 Terminal

WSL2 gives you a real Linux environment inside Windows.

### How to Open the RIGHT Terminal in VS Code

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  VS CODE TERMINAL SELECTION                                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  1. Open VS Code                                                            │
│  2. Press: Ctrl + ` (backtick key, below Esc) to open terminal             │
│  3. Click the dropdown arrow (▼) next to the + sign                        │
│  4. Select "Ubuntu (WSL)" or "Ubuntu-22.04"                                │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  TERMINAL                                                    + ▼ ×  │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │  PowerShell           ← DON'T use this                       │  │   │
│  │  │  Command Prompt       ← DON'T use this                       │  │   │
│  │  │  Git Bash             ← OK but not ideal                     │  │   │
│  │  │  ✓ Ubuntu (WSL)       ← USE THIS ONE!                        │  │   │
│  │  │  ✓ Ubuntu-22.04       ← Or this one                          │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
│  Your prompt should look like:                                              │
│  username@DESKTOP-XXXX:/mnt/c/Users/you$                                   │
│                                                                              │
│  NOT like:                                                                  │
│  PS C:\Users\you>                                                          │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Set WSL as Default Terminal in VS Code

1. Press `Ctrl + Shift + P`
2. Type: "Terminal: Select Default Profile"
3. Select "Ubuntu (WSL)"

Now every new terminal will be Ubuntu!

---

## 3. One-Time Machine Setup

### Step 3.1: Install WSL2 (Windows Users Only)

**Open PowerShell as Administrator** (right-click → Run as Administrator):

```powershell
# Install WSL2 with Ubuntu
wsl --install -d Ubuntu-22.04
```

**What this does:**
- Enables Windows Subsystem for Linux
- Downloads Ubuntu 22.04
- Sets up a Linux environment inside Windows

**After installation:**
1. Restart your computer
2. Ubuntu will open automatically
3. Create a username and password (remember these!)

---

### Step 3.2: Install Docker Desktop

**Download and install:**
1. Go to: https://www.docker.com/products/docker-desktop/
2. Download Docker Desktop for Windows
3. Run the installer
4. **Important:** During setup, check "Use WSL 2 based engine"

**After installation:**
1. Open Docker Desktop
2. Go to Settings → Resources → WSL Integration
3. Enable integration with Ubuntu-22.04
4. Click "Apply & Restart"

**Verify Docker works (in Ubuntu terminal):**

```bash
# Check Docker is running
docker --version
# Should show: Docker version 24.x.x

# Test Docker works
docker run hello-world
# Should show: "Hello from Docker!"
```

**Why Docker?**
- Runs LocalStack (fake AWS for testing)
- Provides consistent dev environment
- No "works on my machine" problems

---

### Step 3.3: Install Development Tools in Ubuntu

Open Ubuntu terminal (in VS Code or Windows Terminal):

```bash
# Update package lists
# (Like refreshing the app store)
sudo apt update

# Upgrade existing packages
# (Install latest security patches)
sudo apt upgrade -y

# Install Python 3.11
# (Our code runs on Python 3.11)
sudo apt install -y python3.11 python3.11-venv python3-pip

# Verify Python
python3.11 --version
# Should show: Python 3.11.x

# Install essential tools
sudo apt install -y git make jq unzip curl

# Verify Git
git --version
# Should show: git version 2.x.x

# Verify Make
make --version
# Should show: GNU Make 4.x
```

**What each tool does:**

| Command | What It Installs | Why |
|---------|------------------|-----|
| `python3.11` | Python interpreter | Run our code |
| `python3.11-venv` | Virtual environment support | Isolate project dependencies |
| `python3-pip` | Package installer | Install Python libraries |
| `git` | Version control | Track changes, trigger CI/CD |
| `make` | Build automation | Run `make test`, `make deploy` |
| `jq` | JSON processor | Parse AWS responses |
| `unzip` | Archive extractor | Unzip downloads |
| `curl` | HTTP client | Download files |

---

### Step 3.4: Install AWS CLI v2

```bash
# Download AWS CLI installer
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"

# Unzip the installer
unzip awscliv2.zip

# Run the installer
sudo ./aws/install

# Clean up
rm -rf awscliv2.zip aws/

# Verify installation
aws --version
# Should show: aws-cli/2.x.x Python/3.x.x Linux/...
```

**Why AWS CLI?**
- Deploy CloudFormation stacks
- Upload files to S3
- Check AWS resources
- Authenticate with AWS SSO

---

### Step 3.5: Configure Git

```bash
# Set your name (use your real name)
git config --global user.name "Your Name"

# Set your email (use your work email - same as Bitbucket)
git config --global user.email "your.email@company.com"

# Set default branch name to 'main'
git config --global init.defaultBranch main

# Enable colored output (easier to read)
git config --global color.ui auto

# Set VS Code as default editor
git config --global core.editor "code --wait"

# Verify settings
git config --list
```

**Why configure Git?**
- Your name appears in commit history
- Email links commits to your Bitbucket account
- Consistent settings across all projects

---

### Step 3.6: Setup SSH Key for Bitbucket

```bash
# Generate SSH key
# Press Enter for all prompts (use defaults)
ssh-keygen -t ed25519 -C "your.email@company.com"

# Start SSH agent
eval "$(ssh-agent -s)"

# Add your key to the agent
ssh-add ~/.ssh/id_ed25519

# Display your public key (COPY THIS OUTPUT)
cat ~/.ssh/id_ed25519.pub
```

**Now add this key to Bitbucket:**
1. Copy the output (starts with `ssh-ed25519`)
2. Go to Bitbucket → Personal Settings → SSH Keys
3. Click "Add key"
4. Paste the key and give it a name like "WSL2 Ubuntu"
5. Save

**Test the connection:**

```bash
ssh -T git@bitbucket.org
# Should show: "logged in as yourusername"
```

**Why SSH keys?**
- More secure than passwords
- No need to type password for every push
- Required for automated scripts

---

## 4. Project Setup

### Step 4.1: Create Your Workspace Directory

```bash
# Go to your home directory
cd ~

# Create a projects folder
mkdir -p projects

# Go into projects folder
cd projects

# Verify you're in the right place
pwd
# Should show: /home/yourusername/projects
```

**Directory structure explained:**

```
/home/yourusername/          ← Your Linux home directory
└── projects/                ← All your work projects go here
    ├── guidewire-s3-copy-job/   ← This project
    ├── another-project/         ← Future projects
    └── ...
```

---

### Step 4.2: Clone the Repository

```bash
# Clone from Bitbucket (using SSH)
git clone git@bitbucket.org:your-org/guidewire-s3-copy-job.git

# If SSH doesn't work, use HTTPS instead:
# git clone https://your-username@bitbucket.org/your-org/guidewire-s3-copy-job.git

# Go into the project directory
cd guidewire-s3-copy-job

# Verify you're in the project
pwd
# Should show: /home/yourusername/projects/guidewire-s3-copy-job

# List files
ls -la
# Should show: Makefile, bitbucket-pipelines.yml, src/, etc.
```

**What `git clone` does:**
- Downloads entire project from Bitbucket
- Creates local copy on your machine
- Sets up connection to remote repository
- Copies all history and branches

---

### Step 4.3: Open Project in VS Code

```bash
# Open VS Code in current directory
code .
```

**The `.` means "current directory"**

This opens VS Code with:
- All project files in the sidebar
- Terminal already in the right folder
- Git integration active

---

### Step 4.4: Run Initial Setup

In VS Code's **Ubuntu terminal** (NOT PowerShell!):

```bash
# Run the setup command
make setup
```

**What `make setup` does behind the scenes:**

```bash
# 1. Creates Python virtual environment
python3.11 -m venv .venv

# 2. Activates the virtual environment
source .venv/bin/activate

# 3. Upgrades pip
pip install --upgrade pip wheel setuptools

# 4. Installs production dependencies
pip install -r requirements.txt

# 5. Installs development dependencies
pip install -r requirements-dev.txt

# 6. Installs pre-commit hooks
pre-commit install
```

**Why virtual environment?**
- Isolates project dependencies
- Different projects can use different library versions
- Doesn't pollute system Python
- Easy to delete and recreate

---

### Step 4.5: Verify Setup

```bash
# Activate virtual environment (if not already active)
source .venv/bin/activate

# Your prompt should now show (.venv):
# (.venv) username@DESKTOP:~/projects/guidewire-s3-copy-job$

# Verify Python
python --version
# Should show: Python 3.11.x

# Verify dependencies installed
pip list | head -20
# Should show: boto3, pytest, black, etc.

# Run a quick test
make test-unit
# Should show: tests passing
```

---

## 5. AWS Authentication

### Understanding AWS SSO (No Static Keys!)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    HOW AWS SSO AUTHENTICATION WORKS                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   OLD WAY (Insecure - Don't Do This!):                                      │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  # Store keys in file (DANGEROUS!)                                  │   │
│   │  AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE                            │   │
│   │  AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY    │   │
│   │                                                                     │   │
│   │  Problems:                                                          │   │
│   │  ✗ Keys never expire                                               │   │
│   │  ✗ Can be stolen/leaked                                            │   │
│   │  ✗ Hard to revoke                                                  │   │
│   │  ✗ Anyone with keys has full access                                │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
│   NEW WAY (Secure - What We Use):                                           │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  1. Run: aws sso login                                             │   │
│   │  2. Browser opens → Login with company credentials + MFA           │   │
│   │  3. AWS gives TEMPORARY credentials (expire in ~8 hours)           │   │
│   │  4. Next day → Login again (fresh credentials)                     │   │
│   │                                                                     │   │
│   │  Benefits:                                                          │   │
│   │  ✓ Credentials expire automatically                                │   │
│   │  ✓ Uses your company's security (MFA, etc.)                        │   │
│   │  ✓ Easy to revoke access                                           │   │
│   │  ✓ Audit trail of who did what                                     │   │
│   │  ✓ No secrets to accidentally commit to git                        │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### Step 5.1: Configure AWS Profiles (One-Time Setup)

```bash
# Run the configuration helper script
./scripts/aws-auth.sh configure
```

**This will prompt you for:**
- SSO Start URL (get from your IT/DevOps team)
- Account IDs for dev/staging/prod
- Role name (usually "DeveloperAccess")

**Or manually create/edit `~/.aws/config`:**

```bash
# Open the AWS config file in nano editor
nano ~/.aws/config
```

**Add these profiles (replace with your actual values):**

```ini
# SSO Session Configuration
[sso-session guidewire]
sso_start_url = https://your-company.awsapps.com/start
sso_region = us-east-1
sso_registration_scopes = sso:account:access

# Development Account
[profile guidewire-dev]
sso_session = guidewire
sso_account_id = 111111111111
sso_role_name = DeveloperAccess
region = us-east-1
output = json

# Staging Account
[profile guidewire-staging]
sso_session = guidewire
sso_account_id = 222222222222
sso_role_name = DeveloperAccess
region = us-east-1
output = json

# Production Account (read-only for safety)
[profile guidewire-prod]
sso_session = guidewire
sso_account_id = 333333333333
sso_role_name = ReadOnlyAccess
region = us-east-1
output = json
```

**Save and exit nano:** `Ctrl+O` (save), `Enter`, `Ctrl+X` (exit)

---

### Step 5.2: Login to AWS SSO (Do This Daily)

```bash
# Login to development environment
./scripts/aws-auth.sh login dev

# Or use AWS CLI directly:
aws sso login --profile guidewire-dev
```

**What happens:**
1. Browser opens automatically
2. You see your company's login page
3. Enter your credentials (username, password, MFA)
4. Browser shows "Successfully logged in"
5. Return to terminal - you're authenticated!

**Set the profile for your terminal session:**

```bash
# Tell AWS CLI which profile to use
export AWS_PROFILE=guidewire-dev

# Verify you're authenticated
aws sts get-caller-identity
```

**Expected output:**

```json
{
    "UserId": "AROA...:your.email@company.com",
    "Account": "111111111111",
    "Arn": "arn:aws:sts::111111111111:assumed-role/DeveloperAccess/your.email@company.com"
}
```

If you see this, you're ready to work with AWS!

---

### Step 5.3: Check Authentication Status

```bash
# See all profiles and their status
./scripts/aws-auth.sh status

# Example output:
# dev (guidewire-dev): Authenticated ✓
# staging (guidewire-staging): Not authenticated
# prod (guidewire-prod): Not authenticated
```

---

## 6. Understanding the Folder Structure

```
guidewire-s3-copy-job/
│
├── 📁 src/                          # SOURCE CODE (your main code)
│   ├── __init__.py                  # Makes src a Python package
│   ├── main.py                      # Entry point - Glue job starts here
│   ├── config_loader.py             # Loads configuration
│   ├── event_parser.py              # Parses incoming S3 events
│   ├── s3_operations.py             # S3 copy/download operations
│   ├── cross_account_handler.py     # Assumes role in Guidewire account
│   ├── retry_handler.py             # Handles retries on failures
│   ├── metrics_publisher.py         # Sends metrics to CloudWatch
│   └── exceptions.py                # Custom error classes
│
├── 📁 tests/                        # TEST CODE
│   ├── 📁 unit/                     # Fast tests (no AWS needed)
│   │   ├── test_config_loader.py
│   │   ├── test_event_parser.py
│   │   └── test_retry_handler.py
│   ├── 📁 integration/              # Tests with mocked AWS
│   │   └── test_s3_operations.py
│   └── 📁 e2e/                      # End-to-end (real AWS)
│       └── test_full_pipeline.py
│
├── 📁 config/                       # CONFIGURATION FILES
│   ├── config.yaml                  # App settings
│   └── logging_config.yaml          # Logging settings
│
├── 📁 deploy/                       # DEPLOYMENT FILES
│   └── 📁 cloudformation/           # AWS Infrastructure as Code
│       ├── 00-master-stack.yaml     # Main template (deploys everything)
│       ├── 01-iam-roles.yaml        # IAM roles and policies
│       ├── 02-glue-job.yaml         # Glue job definition
│       ├── 03-step-functions.yaml   # Step Functions state machine
│       ├── 04-glue-workflow.yaml    # Glue workflow (alternative)
│       ├── 05-eventbridge.yaml      # Event rules
│       ├── params-dev.json          # Dev environment values
│       ├── params-staging.json      # Staging environment values
│       └── params-prod.json         # Prod environment values
│
├── 📁 scripts/                      # HELPER SCRIPTS
│   ├── aws-auth.sh                  # AWS login helper
│   ├── deploy.sh                    # Deployment script
│   └── wait-for-localstack.sh       # Wait for LocalStack to start
│
├── 📁 docs/                         # DOCUMENTATION
│   ├── DEVELOPMENT_SETUP.md         # Dev environment guide
│   └── CICD_ARCHITECTURE_EXPLAINED.md  # CI/CD explanation
│
├── 📁 .venv/                        # VIRTUAL ENVIRONMENT (auto-created)
│   └── ...                          # Python packages installed here
│
├── 📄 Makefile                      # BUILD COMMANDS (make test, make deploy)
├── 📄 bitbucket-pipelines.yml       # CI/CD PIPELINE DEFINITION
├── 📄 docker-compose.yml            # LOCAL DOCKER SERVICES
├── 📄 Dockerfile                    # Production container image
├── 📄 Dockerfile.dev                # Development container image
├── 📄 pyproject.toml                # Python project configuration
├── 📄 requirements.txt              # Production Python dependencies
├── 📄 requirements-dev.txt          # Dev Python dependencies
├── 📄 .pre-commit-config.yaml       # Pre-commit hook configuration
├── 📄 .gitignore                    # Files Git should ignore
├── 📄 .flake8                       # Linting rules
├── 📄 .env.example                  # Environment variables template
└── 📄 README.md                     # Project readme
```

---

## 7. Daily Development Workflow

### Morning Routine (Every Day)

```bash
# 1. Open VS Code terminal (make sure it's Ubuntu/WSL!)

# 2. Navigate to project (if not already there)
cd ~/projects/guidewire-s3-copy-job

# 3. Activate virtual environment
source .venv/bin/activate
# Prompt changes to: (.venv) username@DESKTOP:...$

# 4. Pull latest changes from team
git checkout develop
git pull origin develop

# 5. Login to AWS (credentials expire overnight)
./scripts/aws-auth.sh login dev
export AWS_PROFILE=guidewire-dev

# 6. Verify everything works
aws sts get-caller-identity
make test-unit

# 7. You're ready to code!
```

---

### Development Cycle (Throughout the Day)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      DAILY DEVELOPMENT CYCLE                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│        ┌───────────────┐                                                    │
│        │  START DAY    │                                                    │
│        └───────┬───────┘                                                    │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │  Create Feature Branch │  git checkout -b feature/my-feature            │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │     Write Code         │  Edit files in VS Code                         │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │     Run Tests          │  make test                                     │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│           Pass? ─────No──────┐                                              │
│                │              │                                              │
│               Yes             │ Fix bugs                                     │
│                │              │                                              │
│                ▼              │                                              │
│   ┌────────────────────────┐ │                                              │
│   │    Format Code         │◀┘  make format                                 │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │       Commit           │  git add -A && git commit -m "message"         │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │        Push            │  git push                                      │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│   ┌────────────────────────┐                                                │
│   │    Create PR           │  In Bitbucket web UI                           │
│   └───────────┬────────────┘                                                │
│                │                                                             │
│                ▼                                                             │
│        ┌───────────────┐                                                    │
│        │   END DAY     │                                                    │
│        └───────────────┘                                                    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 8. Git Workflow Explained

### Understanding Branches

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         GIT BRANCH STRATEGY                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   main ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━▶    │
│     │           PRODUCTION CODE (protected, deploys to PROD)                │
│     │           Only merged via approved PRs                                │
│     │                                                                        │
│   release/1.0 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━▶                 │
│     │               RELEASE CANDIDATE (deploys to STAGING)                  │
│     │               For final testing before production                     │
│     │                                                                        │
│   develop ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━▶     │
│     │           INTEGRATION BRANCH (deploys to DEV)                         │
│     │           All feature branches merge here first                       │
│     │                                                                        │
│     ├──── feature/add-retry ────────────┐                                   │
│     │                                   │                                   │
│     ├──── feature/improve-logging ──────┤  YOUR WORK BRANCHES               │
│     │                                   │  (no automatic deployment)        │
│     └──── bugfix/fix-timeout ───────────┘                                   │
│                                                                              │
│   GOLDEN RULES:                                                             │
│   ✗ Never commit directly to main, release/*, or develop                   │
│   ✓ Always create a feature branch for your work                           │
│   ✓ Always create Pull Request to merge your work                          │
│   ✓ Pipeline must pass before merge is allowed                             │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### Git Commands Step by Step

#### Step 8.1: Check Current Status

```bash
# See which branch you're on and what files changed
git status
```

**Example output explained:**

```
On branch develop                    ← You're on develop branch
Your branch is up to date with 'origin/develop'.

Changes not staged for commit:       ← Modified but not staged
  (use "git add <file>..." to update what will be committed)
        modified:   src/main.py

Untracked files:                     ← New files Git doesn't track yet
  (use "git add <file>..." to include in what will be committed)
        src/new_file.py
```

---

#### Step 8.2: Create a Feature Branch

```bash
# First, make sure you're on develop
git checkout develop

# Pull the latest changes (so you start with fresh code)
git pull origin develop

# Create AND switch to new branch in one command
git checkout -b feature/add-retry-logic
#            └─ means "create branch"
```

**Branch naming conventions:**
- `feature/description` - New functionality
- `bugfix/description` - Fixing bugs
- `hotfix/description` - Urgent production fixes
- `refactor/description` - Code cleanup/improvements

**Good examples:**
```bash
git checkout -b feature/add-cloudwatch-metrics
git checkout -b bugfix/fix-s3-timeout-error
git checkout -b hotfix/critical-auth-failure
git checkout -b refactor/simplify-retry-logic
```

---

#### Step 8.3: Make Changes and Check Differences

```bash
# Edit your files in VS Code...

# See summary of what changed
git status

# See detailed line-by-line changes
git diff

# See changes for a specific file
git diff src/main.py
```

---

#### Step 8.4: Stage Changes (Prepare for Commit)

**Staging = telling Git which changes to include in the next commit**

```bash
# Stage ALL changed files (most common)
git add -A

# Or stage specific files only
git add src/main.py
git add src/new_file.py

# Or stage all files matching a pattern
git add "*.py"

# Check what's staged vs not staged
git status
# Staged files appear in GREEN under "Changes to be committed"
# Unstaged files appear in RED
```

---

#### Step 8.5: Commit Changes

```bash
# Commit with a descriptive message
git commit -m "feat: add retry logic for S3 operations"
```

**Commit message format (Conventional Commits):**

```
<type>(<scope>): <short description>

Types:
  feat:     A new feature
  fix:      A bug fix
  docs:     Documentation only changes
  style:    Formatting, missing semicolons, etc (no code change)
  refactor: Code change that neither fixes a bug nor adds a feature
  test:     Adding missing tests
  chore:    Maintenance tasks, dependency updates
```

**Good commit message examples:**
```bash
git commit -m "feat(s3): add multipart upload support for large files"
git commit -m "fix(retry): handle throttling errors with exponential backoff"
git commit -m "docs(readme): update AWS authentication instructions"
git commit -m "test(s3): add unit tests for copy operations"
git commit -m "chore(deps): upgrade boto3 from 1.28.0 to 1.29.0"
```

**What happens when you commit:**
1. Pre-commit hooks run automatically
2. Black formats your code
3. isort sorts your imports
4. Flake8 checks for style issues
5. MyPy checks types
6. **If any check fails → commit is BLOCKED**
7. Fix the issues and try again

---

#### Step 8.6: Push to Remote Repository

```bash
# First time pushing this branch (sets up tracking)
git push -u origin feature/add-retry-logic
#        └─ "upstream" - links local to remote branch

# After first push, just use:
git push
```

---

#### Step 8.7: Create Pull Request (in Bitbucket Web UI)

1. Go to your Bitbucket repository in browser
2. You'll see a "Create pull request" banner for your branch
3. Click "Create pull request"
4. Fill in the form:
   - **Source branch:** `feature/add-retry-logic`
   - **Destination branch:** `develop`
   - **Title:** "feat: add retry logic for S3 operations"
   - **Description:** Explain what changed and why
5. Click "Create pull request"
6. **Pipeline runs automatically!** Wait for it to pass.
7. Request review from teammates
8. After approval, click "Merge"

---

#### Step 8.8: Clean Up After Merge

```bash
# Switch back to develop
git checkout develop

# Pull the merged changes (your code is now in develop!)
git pull origin develop

# Delete your local feature branch (keeps things tidy)
git branch -d feature/add-retry-logic

# List remaining branches
git branch
# Should show:
# * develop
#   main
```

---

## 9. Build & Deploy Commands

### Understanding `make` Commands

The `Makefile` contains shortcuts. Instead of typing long complex commands, you use `make <target>`.

**Example:** Instead of:
```bash
python3.11 -m pytest tests/unit/ -v --tb=short --cov=src --cov-report=term-missing
```

You just type:
```bash
make test-unit
```

---

### All Available Commands

```bash
# Show all available commands with descriptions
make help
```

**Output:**

```
Guidewire CDA S3 Copy Pipeline
================================
setup               Complete initial setup
lint                Run all linters
format              Auto-format code
test                Run all tests
test-unit           Run unit tests only (fast)
test-integration    Run integration tests
test-local          Run against LocalStack
test-coverage       Run with coverage report
build               Build all artifacts
deploy              Deploy to ENV (default: dev)
deploy-dev          Deploy to dev
deploy-staging      Deploy to staging
deploy-prod         Deploy to prod
aws-login           Login to AWS SSO
aws-status          Check AWS auth status
clean               Clean build artifacts
```

---

### Code Quality Commands

```bash
# CHECK code formatting and style (doesn't modify files)
make lint

# What it actually runs:
# 1. black --check src/ tests/      # Check format
# 2. isort --check-only src/ tests/ # Check import order
# 3. flake8 src/ tests/             # Check style rules
# 4. mypy src/                      # Check types
```

```bash
# FIX code formatting automatically (modifies files)
make format

# What it actually runs:
# 1. black src/ tests/              # Auto-format code
# 2. isort src/ tests/              # Auto-sort imports
```

**Typical workflow:**
1. Write code
2. Run `make format` to auto-fix formatting
3. Run `make lint` to check for remaining issues
4. Fix any lint errors manually
5. Commit

---

### Testing Commands

```bash
# Run ALL tests
make test

# Run ONLY unit tests (fast, no external deps)
make test-unit
# Takes: ~5 seconds

# Run ONLY integration tests (uses mocked AWS)
make test-integration
# Takes: ~30 seconds

# Run tests against LocalStack (local fake AWS)
make test-local
# Takes: ~1 minute (includes starting LocalStack)

# Run with HTML coverage report
make test-coverage
# Opens htmlcov/index.html showing which lines are tested
```

---

### Build Commands

```bash
# Build everything
make build

# What it does:
# 1. Cleans old builds (removes dist/)
# 2. Creates Python wheel package
# 3. Creates Glue job zip (dist/guidewire_s3_copy_package.zip)
```

```bash
# Clean up build artifacts
make clean

# Removes:
# - dist/           (built packages)
# - build/          (build temp files)
# - *.egg-info/     (package metadata)
# - __pycache__/    (Python bytecode)
# - .pytest_cache/  (test cache)
# - .coverage       (coverage data)
# - htmlcov/        (coverage report)
```

---

### Deployment Commands

```bash
# Deploy to dev (default environment)
make deploy
# Same as: make deploy ENV=dev

# Deploy to specific environment
make deploy ENV=dev      # Development
make deploy ENV=staging  # Staging
make deploy ENV=prod     # Production (requires confirmation)

# Or use specific shortcut targets
make deploy-dev
make deploy-staging
make deploy-prod
```

**What happens during deployment:**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    DEPLOYMENT PROCESS (make deploy)                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   $ make deploy ENV=dev                                                     │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  STEP 1: BUILD                                                      │   │
│   │  • Creates dist/guidewire_s3_copy_package.zip                      │   │
│   │  • Contains: main.py, config_loader.py, s3_operations.py, etc.    │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  STEP 2: CHECK AWS AUTH                                             │   │
│   │  • Verifies you're logged in to AWS                                │   │
│   │  • If not: stops and tells you to run aws-auth.sh login            │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  STEP 3: UPLOAD TO S3                                               │   │
│   │  • aws s3 cp package.zip s3://glue-scripts-bucket/...              │   │
│   │  • Uploads code package that Glue job will run                     │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  STEP 4: DEPLOY CLOUDFORMATION                                      │   │
│   │  • aws cloudformation deploy --stack-name guidewire-cda-dev ...    │   │
│   │  • Creates/updates: IAM roles, Glue job, Step Functions, etc.      │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  STEP 5: WAIT & VERIFY                                              │   │
│   │  • Waits for CloudFormation stack to complete                      │   │
│   │  • Shows outputs (Glue job name, Step Function ARN, etc.)          │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│         │                                                                    │
│         ▼                                                                    │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │  ✓ DEPLOYMENT COMPLETE!                                             │   │
│   │  Stack: guidewire-cda-pipeline-dev                                 │   │
│   │  Glue Job: guidewire-s3-copy-dev                                   │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### LocalStack Commands (Local Testing Without AWS)

```bash
# Start LocalStack (runs in background)
docker-compose up -d localstack

# Wait until it's ready
./scripts/wait-for-localstack.sh

# Run tests against LocalStack
make test-local

# Stop LocalStack when done
docker-compose down
```

**Why use LocalStack?**
- Free (no AWS charges)
- Fast (local, no network latency)
- Works offline
- Safe (can't break real resources)

---

## 10. Complete Example: Feature to Production

Let's walk through adding a new feature from start to finish.

**Scenario:** Add a CloudWatch metric that tracks file sizes.

---

### Step 10.1: Start Fresh

```bash
# Navigate to project
cd ~/projects/guidewire-s3-copy-job

# Activate virtual environment
source .venv/bin/activate

# Make sure you're on develop and have latest code
git checkout develop
git pull origin develop

# Check AWS authentication
./scripts/aws-auth.sh status

# If not logged in:
./scripts/aws-auth.sh login dev
export AWS_PROFILE=guidewire-dev

# Verify
aws sts get-caller-identity
```

---

### Step 10.2: Create Feature Branch

```bash
# Create and switch to new branch
git checkout -b feature/add-filesize-metric

# Verify you're on the new branch
git branch
# Output:
#   develop
# * feature/add-filesize-metric   ← asterisk shows current branch
#   main
```

---

### Step 10.3: Write Your Code

Open VS Code and edit `src/metrics_publisher.py`:

```python
def publish_file_size_metric(self, file_size_bytes: int) -> None:
    """Publish file size metric to CloudWatch.
    
    Args:
        file_size_bytes: Size of the file in bytes
    """
    self.cloudwatch.put_metric_data(
        Namespace='GuidewireCDA',
        MetricData=[{
            'MetricName': 'FileSizeBytes',
            'Value': file_size_bytes,
            'Unit': 'Bytes'
        }]
    )
```

---

### Step 10.4: Write Tests

Create new file `tests/unit/test_metrics_filesize.py`:

```python
"""Tests for file size metric publishing."""
import pytest
from unittest.mock import MagicMock
from src.metrics_publisher import MetricsPublisher


def test_publish_file_size_metric():
    """Test file size metric is published correctly."""
    # Arrange - set up test
    mock_cloudwatch = MagicMock()
    publisher = MetricsPublisher(cloudwatch_client=mock_cloudwatch)
    
    # Act - call the method
    publisher.publish_file_size_metric(1024)
    
    # Assert - verify it worked
    mock_cloudwatch.put_metric_data.assert_called_once()
    call_args = mock_cloudwatch.put_metric_data.call_args
    assert call_args[1]['MetricData'][0]['Value'] == 1024
    assert call_args[1]['MetricData'][0]['MetricName'] == 'FileSizeBytes'
```

---

### Step 10.5: Run Tests Locally

```bash
# Run unit tests
make test-unit

# Expected output:
# ========================= test session starts ==========================
# tests/unit/test_metrics_filesize.py::test_publish_file_size_metric PASSED
# ========================== 1 passed in 0.05s ===========================
```

If tests fail, fix the code and run again.

---

### Step 10.6: Format and Lint

```bash
# Auto-format your code
make format
# Output: reformatted src/metrics_publisher.py

# Check for any remaining issues
make lint
# Output: ✓ Lint passed
```

---

### Step 10.7: Check What Changed

```bash
# See status
git status

# Output:
# On branch feature/add-filesize-metric
# Changes not staged for commit:
#         modified:   src/metrics_publisher.py
# Untracked files:
#         tests/unit/test_metrics_filesize.py

# See the actual code changes
git diff src/metrics_publisher.py
```

---

### Step 10.8: Stage and Commit

```bash
# Stage all changes
git add -A

# Verify what will be committed
git status
# Shows files in GREEN under "Changes to be committed"

# Commit with a good message
git commit -m "feat(metrics): add file size metric to CloudWatch"

# Pre-commit hooks run:
# black........................Passed
# isort........................Passed
# flake8.......................Passed
# mypy.........................Passed
# 
# [feature/add-filesize-metric abc1234] feat(metrics): add file size metric
```

---

### Step 10.9: Push to Bitbucket

```bash
# Push and set upstream tracking
git push -u origin feature/add-filesize-metric

# Output:
# Enumerating objects: 10, done.
# ...
# To bitbucket.org:your-org/guidewire-s3-copy-job.git
#  * [new branch]      feature/add-filesize-metric -> feature/add-filesize-metric
```

---

### Step 10.10: Create Pull Request in Bitbucket

1. Go to Bitbucket in your browser
2. You'll see: "feature/add-filesize-metric has recent pushes - Create pull request"
3. Click "Create pull request"
4. Fill in:
   - **Source:** `feature/add-filesize-metric`
   - **Destination:** `develop`
   - **Title:** `feat(metrics): add file size metric to CloudWatch`
   - **Description:**
     ```markdown
     ## What
     Added new CloudWatch metric to track file sizes during S3 copy operations.
     
     ## Why
     - Monitor data volume over time
     - Detect anomalies (unusually large/small files)
     - Capacity planning
     
     ## Changes
     - Added `publish_file_size_metric()` method to MetricsPublisher
     - Added unit test
     
     ## Testing
     - [x] Unit tests pass locally
     - [x] Lint checks pass
     ```
5. Click "Create pull request"

**Pipeline runs automatically!** You'll see it in the PR page.

---

### Step 10.11: Wait for Pipeline & Review

1. Wait for pipeline to pass (green checkmark)
2. Request review from teammate
3. Address any feedback
4. Get approval
5. Click "Merge" button

**When merged:** Pipeline automatically deploys to DEV!

---

### Step 10.12: Clean Up Locally

```bash
# Switch back to develop
git checkout develop

# Pull the merged changes
git pull origin develop

# Delete your feature branch (it's merged, no longer needed)
git branch -d feature/add-filesize-metric

# Verify branch is gone
git branch
# * develop
#   main
```

---

### Step 10.13: Promote to Staging

When you're ready to test in staging environment:

```bash
# Make sure develop is up to date
git checkout develop
git pull origin develop

# Create release branch
git checkout -b release/1.1.0
git push -u origin release/1.1.0
```

**Pipeline automatically deploys to STAGING!**

---

### Step 10.14: Promote to Production

After testing in staging:

1. Go to Bitbucket
2. Create PR: `release/1.1.0` → `main`
3. Get approval from tech lead
4. Merge the PR

**Pipeline runs but WAITS for manual approval before prod deploy!**

5. Go to Bitbucket → Pipelines → Click on the running pipeline
6. You'll see "Deploy to PRODUCTION" step waiting
7. Click "Deploy" to approve

🎉 **Your feature is now in production!**

---

## 11. Troubleshooting

### Problem: "make: command not found"

**Cause:** You're using PowerShell instead of Ubuntu terminal

**Solution:**
1. In VS Code, click the dropdown (▼) next to + in terminal
2. Select "Ubuntu (WSL)" or "Ubuntu-22.04"
3. Now `make` will work

---

### Problem: "Permission denied" when running scripts

**Cause:** Script files not marked as executable

**Solution:**
```bash
chmod +x scripts/*.sh
```

---

### Problem: "AWS credentials expired" or "Token has expired"

**Cause:** SSO session timed out (usually after 8 hours)

**Solution:**
```bash
./scripts/aws-auth.sh login dev
export AWS_PROFILE=guidewire-dev
```

---

### Problem: Pre-commit hooks failing

**Cause:** Code has formatting or linting issues

**Solution:**
```bash
# Auto-fix formatting issues
make format

# See what's still wrong
make lint

# Fix remaining issues manually in VS Code

# Try committing again
git add -A
git commit -m "your message"
```

---

### Problem: Tests pass locally but fail in pipeline

**Cause:** Different Python version or missing dependency

**Solution:**
```bash
# Rebuild your virtual environment
rm -rf .venv
make setup
source .venv/bin/activate
make test
```

---

### Problem: "Cannot connect to Docker daemon"

**Cause:** Docker Desktop not running

**Solution:**
1. Open Docker Desktop application
2. Wait for it to start (whale icon in system tray becomes stable)
3. In terminal: `docker ps` should work

---

### Problem: Git push rejected

**Cause:** Remote repository has changes you don't have

**Solution:**
```bash
# Pull remote changes first
git pull origin your-branch-name

# If there are merge conflicts, VS Code will show them
# Resolve conflicts, then:
git add -A
git commit -m "merge: resolve conflicts"
git push
```

---

## 12. Quick Reference Card

### Daily Commands Cheat Sheet

```bash
# ============================================================
# 🌅 MORNING STARTUP
# ============================================================
cd ~/projects/guidewire-s3-copy-job    # Go to project
source .venv/bin/activate               # Activate Python env
git checkout develop                    # Switch to develop
git pull origin develop                 # Get latest code
./scripts/aws-auth.sh login dev         # Login to AWS
export AWS_PROFILE=guidewire-dev        # Set AWS profile

# ============================================================
# 💻 DEVELOPMENT CYCLE
# ============================================================
git checkout -b feature/my-feature      # Create branch
# ... edit code in VS Code ...
make test                               # Run tests
make format                             # Format code
make lint                               # Check code quality
git add -A                              # Stage changes
git commit -m "feat: description"       # Commit
git push -u origin feature/my-feature   # Push
# ... create PR in Bitbucket ...

# ============================================================
# 🧹 AFTER PR MERGED
# ============================================================
git checkout develop                    # Back to develop
git pull origin develop                 # Pull merged changes
git branch -d feature/my-feature        # Delete old branch

# ============================================================
# 🚀 DEPLOYMENT
# ============================================================
make deploy ENV=dev                     # Deploy to dev
make deploy ENV=staging                 # Deploy to staging
make deploy ENV=prod                    # Deploy to prod

# ============================================================
# 🔧 USEFUL COMMANDS
# ============================================================
make help                               # Show all make targets
make test-unit                          # Fast unit tests only
make test-local                         # Test with LocalStack
make clean                              # Clean build files
./scripts/aws-auth.sh status            # Check AWS login status
```

---

### Git Commands Reference

| What You Want | Command |
|---------------|---------|
| See current branch | `git branch` |
| See what changed | `git status` |
| See code differences | `git diff` |
| Create new branch | `git checkout -b feature/name` |
| Switch to existing branch | `git checkout branch-name` |
| Pull latest changes | `git pull origin branch-name` |
| Stage all changes | `git add -A` |
| Commit with message | `git commit -m "message"` |
| Push to remote | `git push` |
| See commit history | `git log --oneline` |
| Undo uncommitted changes | `git checkout -- filename` |
| Temporarily save work | `git stash` |
| Restore saved work | `git stash pop` |

---

### Terminal Keyboard Shortcuts

| Action | Shortcut |
|--------|----------|
| Clear screen | `Ctrl + L` |
| Cancel command | `Ctrl + C` |
| Previous command | `↑` (up arrow) |
| Search command history | `Ctrl + R` |
| Auto-complete file/folder | `Tab` |
| Go to start of line | `Ctrl + A` |
| Go to end of line | `Ctrl + E` |
| Delete word before cursor | `Ctrl + W` |

---

### VS Code Keyboard Shortcuts

| Action | Shortcut |
|--------|----------|
| Open/close terminal | `Ctrl + `` |
| Quick open file | `Ctrl + P` |
| Search in all files | `Ctrl + Shift + F` |
| Go to definition | `F12` |
| Format document | `Shift + Alt + F` |
| Toggle sidebar | `Ctrl + B` |
| Command palette | `Ctrl + Shift + P` |
| Save file | `Ctrl + S` |
| Save all files | `Ctrl + K, S` |

---

## Summary Checklist

### One-Time Setup ✅
- [ ] Install WSL2 with Ubuntu
- [ ] Install Docker Desktop
- [ ] Install Python 3.11, Git, Make in Ubuntu
- [ ] Install AWS CLI v2
- [ ] Configure Git username/email
- [ ] Generate and add SSH key to Bitbucket
- [ ] Configure AWS SSO profiles

### Each New Project ✅
- [ ] Clone repository
- [ ] Run `make setup`
- [ ] Verify with `make test-unit`

### Every Day ✅
- [ ] Activate virtual environment
- [ ] Pull latest from develop
- [ ] Login to AWS SSO

### Each Feature ✅
- [ ] Create feature branch from develop
- [ ] Write code
- [ ] Write tests
- [ ] Run `make test`
- [ ] Run `make format`
- [ ] Commit and push
- [ ] Create PR
- [ ] Wait for pipeline
- [ ] Merge after approval

---

**You're now ready to develop like a pro!** 🚀

*Questions? Ask in your team's Slack channel!*
