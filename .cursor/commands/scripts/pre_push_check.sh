#!/usr/bin/env bash
set -euo pipefail

# Pre-Push Check - Mirror GitLab CI checks locally
# Usage: bash .cursor/commands/scripts/pre_push_check.sh [--verbose] [--dry-run]

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# Parse arguments
VERBOSE=false
DRY_RUN=false
SKIP_TESTS=${SKIP_TESTS:-false}
SKIP_REACT=${SKIP_REACT:-false}

for arg in "$@"; do
    case $arg in
        --verbose) VERBOSE=true ;;
        --dry-run) DRY_RUN=true ;;
    esac
done

# Ensure we're in the repository root
REPO_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || echo ".")
cd "$REPO_ROOT"

echo -e "${BLUE}🔍 Detecting changes...${NC}"

# Detect changes (similar to GitLab CI detect:changes)
PYTHON_CHANGED=false
REACT_CHANGED=false
BACKEND_CHANGED=false
DOCS_ONLY=true

# Get changed files since last push
CHANGED_FILES=$(git diff --name-only origin/main...HEAD 2>/dev/null || git diff --name-only HEAD~1...HEAD 2>/dev/null || echo "")

if [ -z "$CHANGED_FILES" ]; then
    echo -e "${YELLOW}ℹ️  No changes detected since last push${NC}"
    exit 0
fi

while IFS= read -r file; do
    [ -z "$file" ] && continue

    # Check file patterns
    if [[ "$file" =~ ^(src/|tests/|tools/|backend/.*\.py|pyproject\.toml|requirements\.txt) ]]; then
        PYTHON_CHANGED=true
        DOCS_ONLY=false
    fi

    if [[ "$file" =~ ^frontend-react/ ]]; then
        REACT_CHANGED=true
        DOCS_ONLY=false
    fi

    if [[ "$file" =~ ^backend/ ]]; then
        BACKEND_CHANGED=true
        DOCS_ONLY=false
    fi
done <<< "$CHANGED_FILES"

# Show detected changes
[ "$PYTHON_CHANGED" = true ] && echo -e "${GREEN}✓ Python files changed${NC}"
[ "$REACT_CHANGED" = true ] && echo -e "${GREEN}✓ React files changed${NC}"
[ "$BACKEND_CHANGED" = true ] && echo -e "${GREEN}✓ Backend files changed${NC}"
[ "$DOCS_ONLY" = true ] && echo -e "${BLUE}ℹ️  Only documentation changed${NC}"

if [ "$DOCS_ONLY" = true ]; then
    echo -e "${GREEN}✅ Documentation-only changes. Skipping tests.${NC}"
    exit 0
fi

if [ "$DRY_RUN" = true ]; then
    echo -e "${BLUE}Dry run mode - would run the following checks:${NC}"
    [ "$PYTHON_CHANGED" = true ] && echo "  - Python linting, type checking, tests"
    [ "$REACT_CHANGED" = true ] && echo "  - React linting, type checking, tests"
    echo "  - Commit message validation"
    echo "  - Security checks"
    exit 0
fi

echo ""
echo -e "${BLUE}🔬 Running checks...${NC}"

CHECKS_PASSED=0
CHECKS_FAILED=0
START_TIME=$(date +%s)

# Activate venv if needed
if [ -z "${VIRTUAL_ENV:-}" ]; then
    if [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
    elif [ -f ".venv/bin/activate" ]; then
        source .venv/bin/activate
    fi
fi

# Python checks
if [ "$PYTHON_CHANGED" = true ]; then
    # Linting
    echo -n "  Linting Python... "
    LINT_START=$(date +%s)
    if make lint > /tmp/pre_push_lint.log 2>&1; then
        LINT_END=$(date +%s)
        LINT_DURATION=$((LINT_END - LINT_START))
        echo -e "${GREEN}✓ (${LINT_DURATION}s)${NC}"
        ((CHECKS_PASSED++))
    else
        LINT_END=$(date +%s)
        LINT_DURATION=$((LINT_END - LINT_START))
        echo -e "${RED}❌ (${LINT_DURATION}s)${NC}"
        ((CHECKS_FAILED++))
        [ "$VERBOSE" = true ] && cat /tmp/pre_push_lint.log
        echo -e "${YELLOW}💡 Fix with: make lint${NC}"
    fi

    # Type checking
    echo -n "  Type checking Python... "
    TYPE_START=$(date +%s)
    if make typecheck > /tmp/pre_push_type.log 2>&1; then
        TYPE_END=$(date +%s)
        TYPE_DURATION=$((TYPE_END - TYPE_START))
        echo -e "${GREEN}✓ (${TYPE_DURATION}s)${NC}"
        ((CHECKS_PASSED++))
    else
        TYPE_END=$(date +%s)
        TYPE_DURATION=$((TYPE_END - TYPE_START))
        echo -e "${RED}❌ (${TYPE_DURATION}s)${NC}"
        ((CHECKS_FAILED++))
        [ "$VERBOSE" = true ] && cat /tmp/pre_push_type.log
        echo -e "${YELLOW}💡 Fix type errors and run: make typecheck${NC}"
    fi

    # Tests
    if [ "$SKIP_TESTS" != "true" ]; then
        echo -n "  Running Python tests... "
        TEST_START=$(date +%s)
        if make test > /tmp/pre_push_test.log 2>&1; then
            TEST_END=$(date +%s)
            TEST_DURATION=$((TEST_END - TEST_START))
            echo -e "${GREEN}✓ (${TEST_DURATION}s)${NC}"
            ((CHECKS_PASSED++))
        else
            TEST_END=$(date +%s)
            TEST_DURATION=$((TEST_END - TEST_START))
            echo -e "${RED}❌ (${TEST_DURATION}s)${NC}"
            ((CHECKS_FAILED++))
            [ "$VERBOSE" = true ] && tail -20 /tmp/pre_push_test.log
            echo -e "${YELLOW}💡 Run tests: make test${NC}"
        fi
    fi
fi

# React checks
if [ "$REACT_CHANGED" = true ] && [ "$SKIP_REACT" != "true" ]; then
    if command -v pnpm &> /dev/null; then
        cd frontend-react

        # Linting
        echo -n "  Linting React... "
        REACT_LINT_START=$(date +%s)
        if pnpm run lint > /tmp/pre_push_react_lint.log 2>&1; then
            REACT_LINT_END=$(date +%s)
            REACT_LINT_DURATION=$((REACT_LINT_END - REACT_LINT_START))
            echo -e "${GREEN}✓ (${REACT_LINT_DURATION}s)${NC}"
            ((CHECKS_PASSED++))
        else
            REACT_LINT_END=$(date +%s)
            REACT_LINT_DURATION=$((REACT_LINT_END - REACT_LINT_START))
            echo -e "${RED}❌ (${REACT_LINT_DURATION}s)${NC}"
            ((CHECKS_FAILED++))
            [ "$VERBOSE" = true ] && cat /tmp/pre_push_react_lint.log
            echo -e "${YELLOW}💡 Fix with: cd frontend-react && pnpm run lint${NC}"
        fi

        # Type checking
        echo -n "  Type checking React... "
        REACT_TYPE_START=$(date +%s)
        if pnpm exec tsc --noEmit > /tmp/pre_push_react_type.log 2>&1; then
            REACT_TYPE_END=$(date +%s)
            REACT_TYPE_DURATION=$((REACT_TYPE_END - REACT_TYPE_START))
            echo -e "${GREEN}✓ (${REACT_TYPE_DURATION}s)${NC}"
            ((CHECKS_PASSED++))
        else
            REACT_TYPE_END=$(date +%s)
            REACT_TYPE_DURATION=$((REACT_TYPE_END - REACT_TYPE_START))
            echo -e "${RED}❌ (${REACT_TYPE_DURATION}s)${NC}"
            ((CHECKS_FAILED++))
            [ "$VERBOSE" = true ] && cat /tmp/pre_push_react_type.log
        fi

        # Tests
        if [ "$SKIP_TESTS" != "true" ]; then
            echo -n "  Running React tests... "
            REACT_TEST_START=$(date +%s)
            if pnpm test > /tmp/pre_push_react_test.log 2>&1; then
                REACT_TEST_END=$(date +%s)
                REACT_TEST_DURATION=$((REACT_TEST_END - REACT_TEST_START))
                echo -e "${GREEN}✓ (${REACT_TEST_DURATION}s)${NC}"
                ((CHECKS_PASSED++))
            else
                REACT_TEST_END=$(date +%s)
                REACT_TEST_DURATION=$((REACT_TEST_END - REACT_TEST_START))
                echo -e "${RED}❌ (${REACT_TEST_DURATION}s)${NC}"
                ((CHECKS_FAILED++))
                [ "$VERBOSE" = true ] && tail -20 /tmp/pre_push_react_test.log
            fi
        fi

        cd "$REPO_ROOT"
    else
        echo -e "${YELLOW}⚠️  pnpm not found. Skipping React checks.${NC}"
    fi
fi

# Commit message validation
echo -n "  Validating commit messages... "
INVALID_COMMITS=""
while IFS= read -r commit; do
    [ -z "$commit" ] && continue
    msg=$(git log --format=%s -n 1 "$commit")

    # Check conventional commit format: type(scope): description
    if ! echo "$msg" | grep -qE '^(feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert)(\(.+\))?: .+'; then
        INVALID_COMMITS="$INVALID_COMMITS\n  $commit: $msg"
    fi
done <<< "$(git log origin/main..HEAD --format=%H 2>/dev/null || git log HEAD~1..HEAD --format=%H 2>/dev/null)"

if [ -z "$INVALID_COMMITS" ]; then
    echo -e "${GREEN}✓${NC}"
    ((CHECKS_PASSED++))
else
    echo -e "${RED}❌${NC}"
    ((CHECKS_FAILED++))
    echo -e "${YELLOW}Invalid commit messages:${NC}"
    echo -e "$INVALID_COMMITS"
    echo -e "${BLUE}💡 Use format: type(scope): description${NC}"
    echo -e "${BLUE}   Example: feat(collector): add retry logic${NC}"
fi

# Security checks
if command -v detect-secrets &> /dev/null; then
    echo -n "  Checking for secrets... "
    if detect-secrets scan --baseline .secrets.baseline > /tmp/pre_push_secrets.log 2>&1; then
        echo -e "${GREEN}✓${NC}"
        ((CHECKS_PASSED++))
    else
        echo -e "${RED}❌${NC}"
        ((CHECKS_FAILED++))
        echo -e "${YELLOW}⚠️  Potential secrets detected!${NC}"
        [ "$VERBOSE" = true ] && cat /tmp/pre_push_secrets.log
    fi
else
    echo -e "${YELLOW}⚠️  detect-secrets not installed. Skipping secret scan.${NC}"
fi

# Large files check
echo -n "  Checking for large files... "
LARGE_FILES=$(find . -type f -size +1M -not -path "*/node_modules/*" -not -path "*/.git/*" -not -path "*/venv/*" -not -path "*/__pycache__/*" 2>/dev/null || echo "")
if [ -z "$LARGE_FILES" ]; then
    echo -e "${GREEN}✓${NC}"
    ((CHECKS_PASSED++))
else
    echo -e "${YELLOW}⚠️${NC}"
    echo -e "${YELLOW}Large files found (>1MB):${NC}"
    echo "$LARGE_FILES" | while read -r file; do
        size=$(du -h "$file" | cut -f1)
        echo -e "  $file ($size)"
    done
fi

END_TIME=$(date +%s)
TOTAL_DURATION=$((END_TIME - START_TIME))

# Summary
echo ""
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
if [ $CHECKS_FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ All checks passed! Safe to push.${NC}"
else
    echo -e "${RED}❌ Pre-push check failed!${NC}"
fi
echo ""
echo -e "${BLUE}Summary:${NC}"
echo -e "  Duration: ${TOTAL_DURATION}s"
echo -e "  Checks: ${CHECKS_PASSED}/${CHECKS_PASSED + CHECKS_FAILED} passed"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

# Cleanup
rm -f /tmp/pre_push_*.log

exit $CHECKS_FAILED
