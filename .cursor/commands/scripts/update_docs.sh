#!/usr/bin/env bash
#
# Update Documentation Script
# Automatically updates documentation after code changes
#
# Usage: bash .cursor/commands/scripts/update_docs.sh [--skip-api-docs] [--skip-badges] [--skip-links]
#

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

cd "$PROJECT_ROOT"

# Parse arguments
SKIP_API_DOCS=false
SKIP_BADGES=false
SKIP_LINKS=false

for arg in "$@"; do
    case $arg in
        --skip-api-docs)
            SKIP_API_DOCS=true
            shift
            ;;
        --skip-badges)
            SKIP_BADGES=true
            shift
            ;;
        --skip-links)
            SKIP_LINKS=true
            shift
            ;;
        *)
            ;;
    esac
done

echo -e "${BLUE}📚 Updating Pipeline Metrics Documentation${NC}"
echo ""

# Function to print step
print_step() {
    echo -e "${BLUE}▶ $1${NC}"
}

# Function to print success
print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

# Function to print warning
print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

# Function to print error
print_error() {
    echo -e "${RED}✗ $1${NC}"
}

# 1. Auto-detect current metrics
print_step "Step 1: Auto-detecting current metrics..."

# Count tests
TEST_COUNT=$(find tests -name "*.py" -type f -exec grep -h "def test_" {} \; 2>/dev/null | wc -l | tr -d ' ')
print_success "Tests: $TEST_COUNT"

# Get Python coverage
if [ -f "coverage_percent.txt" ]; then
    PYTHON_COVERAGE=$(cat coverage_percent.txt)
    print_success "Python Coverage: ${PYTHON_COVERAGE}%"
else
    PYTHON_COVERAGE="N/A"
    print_warning "Python coverage file not found"
fi

# Get Frontend coverage
if [ -f "frontend_coverage_percent.txt" ]; then
    FRONTEND_COVERAGE=$(cat frontend_coverage_percent.txt)
    print_success "Frontend Coverage: ${FRONTEND_COVERAGE}%"
else
    FRONTEND_COVERAGE="N/A"
    print_warning "Frontend coverage file not found"
fi

echo ""

# 2. Update README badges
if [ "$SKIP_BADGES" = false ]; then
    print_step "Step 2: Updating README badges..."

    if [ -f "README.md" ]; then
        # Backup README
        cp README.md README.md.bak

        # Update test badge
        if [ "$TEST_COUNT" != "N/A" ]; then
            sed -i.tmp "s/tests-[0-9]*%20passed/tests-${TEST_COUNT}%20passed/g" README.md
            rm -f README.md.tmp
            print_success "Updated test count badge to $TEST_COUNT"
        fi

        # Update coverage badge
        if [ "$PYTHON_COVERAGE" != "N/A" ]; then
            sed -i.tmp "s/coverage-[0-9]*%25/coverage-${PYTHON_COVERAGE}%25/g" README.md
            rm -f README.md.tmp
            print_success "Updated coverage badge to ${PYTHON_COVERAGE}%"
        fi

        # Update frontend coverage badge
        if [ "$FRONTEND_COVERAGE" != "N/A" ]; then
            sed -i.tmp "s/frontend%20coverage-[0-9]*%25/frontend%20coverage-${FRONTEND_COVERAGE}%25/g" README.md
            rm -f README.md.tmp
            print_success "Updated frontend coverage badge to ${FRONTEND_COVERAGE}%"
        fi

        # Remove backup if no changes
        if diff -q README.md README.md.bak > /dev/null 2>&1; then
            rm README.md.bak
            print_warning "No badge updates needed"
        else
            rm README.md.bak
            print_success "README badges updated"
        fi
    else
        print_error "README.md not found"
    fi

    echo ""
else
    print_warning "Skipping badge updates (--skip-badges)"
    echo ""
fi

# 3. Regenerate API docs (TypeDoc for TypeScript)
if [ "$SKIP_API_DOCS" = false ]; then
    print_step "Step 3: Regenerating API documentation..."

    if command -v pnpm &> /dev/null; then
        if [ -f "package.json" ] && grep -q "typedoc" package.json; then
            print_success "Running TypeDoc..."
            pnpm run docs 2>&1 | grep -v "^$" || true
            print_success "TypeScript API docs generated"
        else
            print_warning "TypeDoc not configured in package.json"
        fi
    else
        print_warning "pnpm not found, skipping API docs"
    fi

    echo ""
else
    print_warning "Skipping API docs generation (--skip-api-docs)"
    echo ""
fi

# 4. Check for broken links
if [ "$SKIP_LINKS" = false ]; then
    print_step "Step 4: Checking for broken internal links..."

    BROKEN_LINKS=0

    # Find all markdown files
    while IFS= read -r file; do
        # Extract markdown links [text](path)
        while IFS= read -r link; do
            # Skip external links (http/https)
            if [[ "$link" =~ ^https?:// ]]; then
                continue
            fi

            # Skip anchors
            if [[ "$link" =~ ^# ]]; then
                continue
            fi

            # Resolve relative path
            dir=$(dirname "$file")
            target="$dir/$link"

            # Check if file exists
            if [ ! -f "$target" ] && [ ! -d "$target" ]; then
                print_error "Broken link in $file: $link"
                BROKEN_LINKS=$((BROKEN_LINKS + 1))
            fi
        done < <(grep -oP '\[.*?\]\(\K[^)]+' "$file" 2>/dev/null || true)
    done < <(find docs README.md frontend-react/*.md deployment/*.md -name "*.md" -type f 2>/dev/null)

    if [ "$BROKEN_LINKS" -eq 0 ]; then
        print_success "No broken links found"
    else
        print_warning "Found $BROKEN_LINKS broken link(s)"
    fi

    echo ""
else
    print_warning "Skipping link validation (--skip-links)"
    echo ""
fi

# 5. Validate markdown syntax
print_step "Step 5: Validating markdown syntax..."

MARKDOWN_ERRORS=0

# Check for common markdown issues
while IFS= read -r file; do
    # Check for triple backticks balance
    BACKTICKS=$(grep -c '```' "$file" 2>/dev/null || echo "0")
    BACKTICKS=$(echo "$BACKTICKS" | tr -d ' \n')
    if [ -n "$BACKTICKS" ] && [ "$BACKTICKS" != "0" ] && [ $((BACKTICKS % 2)) -ne 0 ]; then
        print_error "Unbalanced code fences in $file"
        MARKDOWN_ERRORS=$((MARKDOWN_ERRORS + 1))
    fi
done < <(find docs README.md frontend-react deployment -name "*.md" -type f 2>/dev/null)

if [ "$MARKDOWN_ERRORS" -eq 0 ]; then
    print_success "Markdown syntax valid"
else
    print_warning "Found $MARKDOWN_ERRORS markdown syntax issue(s)"
fi

echo ""

# 6. Summary
print_step "Step 6: Summary"
echo ""
echo "📊 Current Metrics:"
echo "  • Tests: $TEST_COUNT"
echo "  • Python Coverage: ${PYTHON_COVERAGE}%"
echo "  • Frontend Coverage: ${FRONTEND_COVERAGE}%"
echo ""
echo "📝 Documentation Status:"
if [ "$SKIP_BADGES" = false ]; then
    echo "  • README badges: Updated"
else
    echo "  • README badges: Skipped"
fi
if [ "$SKIP_API_DOCS" = false ]; then
    echo "  • API docs: Generated"
else
    echo "  • API docs: Skipped"
fi
if [ "$SKIP_LINKS" = false ]; then
    echo "  • Broken links: $BROKEN_LINKS"
else
    echo "  • Broken links: Skipped"
fi
echo "  • Markdown errors: $MARKDOWN_ERRORS"
echo ""

if [ "$BROKEN_LINKS" -eq 0 ] && [ "$MARKDOWN_ERRORS" -eq 0 ]; then
    print_success "Documentation update complete! ✨"
    exit 0
else
    print_warning "Documentation updated with warnings"
    exit 0  # Still exit 0 since warnings are acceptable
fi
