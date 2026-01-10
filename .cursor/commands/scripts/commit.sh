#!/usr/bin/env bash
set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Project root
PROJECT_ROOT="/Users/assafcohen/work/pipeline-metrics"
VENV_PATH="$PROJECT_ROOT/venv"

# Commit message from argument or prompt
COMMIT_MSG="${1:-}"

echo -e "${BLUE}=== Git Commit with Pre-commit Hooks ===${NC}\n"

# Phase 1: Environment Setup
echo -e "${BLUE}Phase 1: Environment Setup${NC}"

# Check if we're in the project directory
if [[ ! -d "$PROJECT_ROOT/.git" ]] && [[ ! -f "$PROJECT_ROOT/.git" ]]; then
    echo -e "${RED}Error: Not in a git repository${NC}"
    exit 1
fi

cd "$PROJECT_ROOT"

# Activate venv
if [[ ! -d "$VENV_PATH" ]]; then
    echo -e "${RED}Error: venv not found at $VENV_PATH${NC}"
    exit 1
fi

echo "Activating venv..."
source "$VENV_PATH/bin/activate"

# Verify Python version
PYTHON_VERSION=$(python --version 2>&1 | awk '{print $2}')
echo -e "${GREEN}✓ Using Python $PYTHON_VERSION from venv${NC}"

# Check if in a worktree
IS_WORKTREE=false
WORKTREE_BRANCH=""
if [[ -f ".git" ]]; then
    # This is a worktree (has .git file instead of directory)
    IS_WORKTREE=true
    WORKTREE_BRANCH=$(git branch --show-current)
    echo -e "${YELLOW}⚠ Working in git worktree on branch: $WORKTREE_BRANCH${NC}"
else
    CURRENT_BRANCH=$(git branch --show-current)
    echo -e "${GREEN}✓ Working on branch: $CURRENT_BRANCH${NC}"
fi

# Check git status
if git diff-index --quiet HEAD -- 2>/dev/null && [[ -z $(git ls-files --others --exclude-standard) ]]; then
    echo -e "${YELLOW}No changes to commit${NC}"
    exit 0
fi

echo ""

# Phase 2: Pre-commit Hooks
echo -e "${BLUE}Phase 2: Running Pre-commit Hooks${NC}"

# Check if pre-commit is installed
if ! command -v pre-commit &> /dev/null; then
    echo -e "${YELLOW}⚠ pre-commit not found, installing...${NC}"
    pip install pre-commit
    pre-commit install
fi

# Run pre-commit hooks
echo "Running pre-commit hooks..."
if pre-commit run --all-files; then
    echo -e "${GREEN}✓ All pre-commit hooks passed${NC}"
else
    echo -e "${YELLOW}⚠ Pre-commit hooks made changes or failed${NC}"
    echo "Staging any changes made by hooks..."
    git add -u

    # Check if there are still failures
    if ! pre-commit run --all-files; then
        echo -e "${RED}Error: Pre-commit hooks still failing after auto-fixes${NC}"
        echo "Please review the errors above and fix manually"
        exit 1
    fi
    echo -e "${GREEN}✓ Pre-commit hooks passed after auto-fixes${NC}"
fi

echo ""

# Phase 3: Stage Changes
echo -e "${BLUE}Phase 3: Staging Changes${NC}"

# Show status before staging
echo "Current status:"
git status --short

# Stage all changes
echo ""
echo "Staging all changes..."
git add -A

# Show what will be committed
echo ""
echo "Changes to be committed:"
git status --short

# Count changes
MODIFIED=$(git diff --cached --name-only --diff-filter=M | wc -l | tr -d ' ')
ADDED=$(git diff --cached --name-only --diff-filter=A | wc -l | tr -d ' ')
DELETED=$(git diff --cached --name-only --diff-filter=D | wc -l | tr -d ' ')

echo ""
echo -e "${GREEN}Summary: $MODIFIED modified, $ADDED added, $DELETED deleted${NC}"

echo ""

# Phase 4: Commit
echo -e "${BLUE}Phase 4: Committing Changes${NC}"

# Get commit message if not provided
if [[ -z "$COMMIT_MSG" ]]; then
    echo "Enter commit message (Ctrl+D when done, Ctrl+C to cancel):"
    COMMIT_MSG=$(cat)

    if [[ -z "$COMMIT_MSG" ]]; then
        echo -e "${RED}Error: Commit message cannot be empty${NC}"
        exit 1
    fi
fi

# Commit
echo "Committing with message:"
echo "---"
echo "$COMMIT_MSG"
echo "---"
echo ""

if git commit -m "$COMMIT_MSG"; then
    COMMIT_HASH=$(git rev-parse --short HEAD)
    echo -e "${GREEN}✓ Committed successfully: $COMMIT_HASH${NC}"
else
    echo -e "${RED}Error: Commit failed${NC}"
    exit 1
fi

echo ""

# Phase 5: Summary
echo -e "${BLUE}Phase 5: Summary${NC}"

# Show commit details
echo "Commit details:"
git show --stat --oneline HEAD

echo ""

if [[ "$IS_WORKTREE" == "true" ]]; then
    echo -e "${GREEN}✓ Changes committed to worktree branch: $WORKTREE_BRANCH${NC}"
else
    CURRENT_BRANCH=$(git branch --show-current)
    echo -e "${GREEN}✓ Changes committed to branch: $CURRENT_BRANCH${NC}"
fi

# Show current status
echo ""
echo "Current status:"
git status --short

if [[ -z $(git status --short) ]]; then
    echo -e "${GREEN}✓ Working directory clean${NC}"
fi

echo ""
echo -e "${GREEN}=== Commit Complete ===${NC}"
