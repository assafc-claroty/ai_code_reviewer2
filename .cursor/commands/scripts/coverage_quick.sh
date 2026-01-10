#!/usr/bin/env bash
set -euo pipefail

# Test Coverage Quick - Fast coverage check for changed files
# Usage: bash .cursor/commands/scripts/coverage_quick.sh [--verbose] [--html]

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Parse arguments
VERBOSE=false
GENERATE_HTML=false
for arg in "$@"; do
    case $arg in
        --verbose) VERBOSE=true ;;
        --html) GENERATE_HTML=true ;;
    esac
done

# Ensure we're in the repository root
REPO_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || echo ".")
cd "$REPO_ROOT"

echo -e "${BLUE}🔍 Detecting changed modules...${NC}"

# Get changed files (both staged and unstaged)
CHANGED_FILES=$(git diff --name-only HEAD 2>/dev/null || git diff --name-only --cached 2>/dev/null || echo "")

if [ -z "$CHANGED_FILES" ]; then
    echo -e "${YELLOW}ℹ️  No changes detected. Coverage is at baseline.${NC}"
    echo ""

    # Show current baselines
    if [ -f "coverage_percent.txt" ]; then
        PYTHON_BASELINE=$(cat coverage_percent.txt)
        echo -e "${BLUE}Current baselines:${NC}"
        echo -e "  Python:  ${PYTHON_BASELINE}%"
    fi

    if [ -f "frontend_coverage_percent.txt" ]; then
        REACT_BASELINE=$(cat frontend_coverage_percent.txt)
        echo -e "  React:   ${REACT_BASELINE}%"
    fi

    exit 0
fi

# Extract Python modules from changed files
PYTHON_MODULES=""
REACT_MODULES=""

while IFS= read -r file; do
    if [ -z "$file" ]; then
        continue
    fi

    # Python files in src/
    if [[ "$file" == src/pipeline_metrics/*.py ]] || [[ "$file" == src/pipeline_analyzer/*.py ]]; then
        PYTHON_MODULES="$PYTHON_MODULES $file"
        [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} Python module: $file"
    fi

    # React/TypeScript files
    if [[ "$file" == frontend-react/src/**/*.tsx ]] || [[ "$file" == frontend-react/src/**/*.ts ]]; then
        if [[ "$file" != frontend-react/src/**/*.test.* ]]; then
            REACT_MODULES="$REACT_MODULES $file"
            [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} React module: $file"
        fi
    fi
done <<< "$CHANGED_FILES"

# Remove duplicates and trim whitespace
PYTHON_MODULES=$(echo "$PYTHON_MODULES" | tr ' ' '\n' | sort -u | tr '\n' ' ' | xargs)
REACT_MODULES=$(echo "$REACT_MODULES" | tr ' ' '\n' | sort -u | tr '\n' ' ' | xargs)

# Count modules
NUM_PYTHON=$(echo "$PYTHON_MODULES" | wc -w | tr -d ' ')
NUM_REACT=$(echo "$REACT_MODULES" | wc -w | tr -d ' ')

if [ "$NUM_PYTHON" -eq 0 ] && [ "$NUM_REACT" -eq 0 ]; then
    echo -e "${YELLOW}⚠️  No source modules changed (only tests or docs)${NC}"
    exit 0
fi

echo -e "${GREEN}✓ Found $NUM_PYTHON Python module(s) and $NUM_REACT React module(s)${NC}"
echo ""

# Read baselines
PYTHON_BASELINE=93
REACT_BASELINE=21

if [ -f "coverage_percent.txt" ]; then
    PYTHON_BASELINE=$(cat coverage_percent.txt | tr -d '%' | tr -d ' ')
fi

if [ -f "frontend_coverage_percent.txt" ]; then
    REACT_BASELINE=$(cat frontend_coverage_percent.txt | tr -d '%' | tr -d ' ')
fi

# Check if venv is activated
if [ -z "${VIRTUAL_ENV:-}" ]; then
    if [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
    elif [ -f ".venv/bin/activate" ]; then
        source .venv/bin/activate
    fi
fi

# Analyze Python modules
if [ -n "$PYTHON_MODULES" ]; then
    echo -e "${BLUE}📊 Running Python coverage analysis...${NC}"
    echo ""

    # Run coverage on changed modules
    COV_ARGS="--cov=src/pipeline_metrics --cov=src/pipeline_analyzer"
    if [ "$GENERATE_HTML" = true ]; then
        COV_ARGS="$COV_ARGS --cov-report=html --cov-report=term"
    else
        COV_ARGS="$COV_ARGS --cov-report=term-missing"
    fi

    # Run pytest with coverage
    if python -m pytest tests/ $COV_ARGS -q --ignore=tests/e2e > /tmp/coverage_quick.txt 2>&1; then
        PYTEST_SUCCESS=true
    else
        PYTEST_SUCCESS=false
    fi

    # Parse coverage output
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}Module Coverage Report:${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

    COVERAGE_DROPPED=false

    for module in $PYTHON_MODULES; do
        module_name=$(basename "$module" .py)

        # Extract coverage for this module from output
        if grep -q "$module_name" /tmp/coverage_quick.txt; then
            coverage_line=$(grep "$module_name" /tmp/coverage_quick.txt | head -1)
            coverage_pct=$(echo "$coverage_line" | awk '{print $NF}' | tr -d '%')

            # Calculate delta
            delta=$((coverage_pct - PYTHON_BASELINE))

            # Format output
            if [ "$delta" -gt 0 ]; then
                echo -e "${module_name}.py\t${GREEN}${coverage_pct}%  ↑ +${delta}%${NC}  (baseline: ${PYTHON_BASELINE}%)"
            elif [ "$delta" -lt 0 ]; then
                echo -e "${module_name}.py\t${RED}${coverage_pct}%  ↓ ${delta}%${NC}  (baseline: ${PYTHON_BASELINE}%)"
                COVERAGE_DROPPED=true
            else
                echo -e "${module_name}.py\t${BLUE}${coverage_pct}%  ═${NC}  (baseline: ${PYTHON_BASELINE}%)"
            fi
        else
            echo -e "${module_name}.py\t${YELLOW}N/A${NC}  (no tests found)"
        fi
    done

    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""

    if [ "$COVERAGE_DROPPED" = true ]; then
        echo -e "${RED}⚠️  Coverage dropped below baseline!${NC}"
        echo ""
        echo -e "${YELLOW}Uncovered lines:${NC}"
        grep "Missing" /tmp/coverage_quick.txt | head -5
        echo ""
        echo -e "${BLUE}💡 Add tests for these lines to improve coverage${NC}"
        echo ""
    elif [ "$PYTEST_SUCCESS" = true ]; then
        echo -e "${GREEN}✅ Coverage maintained or improved! Great work!${NC}"
        echo ""
    fi

    if [ "$GENERATE_HTML" = true ]; then
        echo -e "${BLUE}📄 HTML report generated: htmlcov/index.html${NC}"
        echo ""
    fi

    # Show verbose output if requested
    if [ "$VERBOSE" = true ]; then
        echo -e "${BLUE}Full coverage output:${NC}"
        cat /tmp/coverage_quick.txt
        echo ""
    fi
fi

# Analyze React modules
if [ -n "$REACT_MODULES" ] && command -v pnpm &> /dev/null; then
    echo -e "${BLUE}📊 Running React coverage analysis...${NC}"
    echo ""

    cd frontend-react

    # Check if node_modules exists
    if [ ! -d "node_modules" ]; then
        echo -e "${YELLOW}⚠️  Dependencies not installed. Installing...${NC}"
        pnpm install --frozen-lockfile
    fi

    # Run coverage
    if pnpm run test:coverage > /tmp/react_coverage_quick.txt 2>&1; then
        VITEST_SUCCESS=true
    else
        VITEST_SUCCESS=false
    fi

    cd "$REPO_ROOT"

    # Parse coverage output
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}React Module Coverage Report:${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

    REACT_COVERAGE_DROPPED=false

    for module in $REACT_MODULES; do
        module_name=$(basename "$module")

        # Extract coverage for this module
        if grep -q "$module_name" /tmp/react_coverage_quick.txt; then
            coverage_line=$(grep "$module_name" /tmp/react_coverage_quick.txt | head -1)
            coverage_pct=$(echo "$coverage_line" | awk '{print $(NF-3)}' | tr -d '%')

            # Calculate delta
            delta=$((coverage_pct - REACT_BASELINE))

            # Format output
            if [ "$delta" -gt 0 ]; then
                echo -e "${module_name}\t${GREEN}${coverage_pct}%  ↑ +${delta}%${NC}  (baseline: ${REACT_BASELINE}%)"
            elif [ "$delta" -lt 0 ]; then
                echo -e "${module_name}\t${RED}${coverage_pct}%  ↓ ${delta}%${NC}  (baseline: ${REACT_BASELINE}%)"
                REACT_COVERAGE_DROPPED=true
            else
                echo -e "${module_name}\t${BLUE}${coverage_pct}%  ═${NC}  (baseline: ${REACT_BASELINE}%)"
            fi
        else
            echo -e "${module_name}\t${YELLOW}N/A${NC}  (no tests found)"
        fi
    done

    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""

    if [ "$REACT_COVERAGE_DROPPED" = true ]; then
        echo -e "${RED}⚠️  React coverage dropped below baseline!${NC}"
        echo -e "${BLUE}💡 Add tests for uncovered components${NC}"
        echo ""
    elif [ "$VITEST_SUCCESS" = true ]; then
        echo -e "${GREEN}✅ React coverage maintained or improved!${NC}"
        echo ""
    fi

    if [ "$VERBOSE" = true ]; then
        echo -e "${BLUE}Full React coverage output:${NC}"
        cat /tmp/react_coverage_quick.txt
        echo ""
    fi
fi

# Cleanup
rm -f /tmp/coverage_quick.txt /tmp/react_coverage_quick.txt

# Exit with error if coverage dropped
if [ "$COVERAGE_DROPPED" = true ] || [ "$REACT_COVERAGE_DROPPED" = true ]; then
    exit 1
fi

echo -e "${GREEN}✅ Coverage check completed successfully!${NC}"
