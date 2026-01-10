#!/usr/bin/env bash
set -euo pipefail

# Quick Test - Run only tests affected by current changes
# Usage: bash .cursor/commands/scripts/quick_test.sh [--verbose] [--include-e2e]

# Source common utilities
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Parse arguments
VERBOSE=false
for arg in "$@"; do
    case $arg in
        --verbose) VERBOSE=true ;;
        --include-e2e)
            # Note: E2E test inclusion not yet implemented
            echo "Note: --include-e2e flag recognized but not yet implemented"
            ;;
    esac
done

# Ensure we're in the repository root
REPO_ROOT=$(get_repo_root)
cd "$REPO_ROOT"

print_info "🔍 Detecting changed files..."

# Get changed files (both staged and unstaged)
CHANGED_FILES=$(get_changed_files)

if [ -z "$CHANGED_FILES" ]; then
    print_warning "ℹ️  No changes detected. All tests would pass."
    print_info "💡 Tip: Make changes to files and run again for targeted testing."
    exit 0
fi

# Count changed files
NUM_CHANGED=$(echo "$CHANGED_FILES" | wc -l | tr -d ' ')
print_success "✓ Found $NUM_CHANGED changed file(s)"

# Map source files to test files
PYTHON_TEST_FILES=""
REACT_TEST_FILES=""

while IFS= read -r file; do
    [ -z "$file" ] && continue

    # Python source files
    if is_python_source "$file"; then
        if test_file=$(get_python_test_file "$file"); then
            PYTHON_TEST_FILES="$PYTHON_TEST_FILES $test_file"
            [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} $file ${BLUE}→${NC} $test_file"
        fi
    fi

    # Python test files directly modified
    if is_python_test "$file"; then
        PYTHON_TEST_FILES="$PYTHON_TEST_FILES $file"
        [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} $file (direct test file)"
    fi

    # React source files
    if is_react_source "$file"; then
        if test_file=$(get_react_test_file "$file"); then
            REACT_TEST_FILES="$REACT_TEST_FILES $test_file"
            [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} $file ${BLUE}→${NC} $test_file"
        fi
    fi

    # React test files directly modified
    if is_react_test "$file"; then
        REACT_TEST_FILES="$REACT_TEST_FILES $file"
        [ "$VERBOSE" = true ] && echo -e "  ${BLUE}→${NC} $file (direct test file)"
    fi
done <<< "$CHANGED_FILES"

# Remove duplicates and trim whitespace
PYTHON_TEST_FILES=$(echo "$PYTHON_TEST_FILES" | tr ' ' '\n' | sort -u | tr '\n' ' ' | xargs)
REACT_TEST_FILES=$(echo "$REACT_TEST_FILES" | tr ' ' '\n' | sort -u | tr '\n' ' ' | xargs)

# Run Python tests if any found
if [ -n "$PYTHON_TEST_FILES" ]; then
    NUM_PYTHON_TESTS=$(echo "$PYTHON_TEST_FILES" | wc -w | tr -d ' ')
    print_info "🎯 Running $NUM_PYTHON_TESTS Python test file(s)..."

    # Activate venv
    if ! source_venv; then
        print_error "❌ Failed to activate virtual environment"
        exit 1
    fi

    # Run pytest with coverage
    START_TIME=$(date +%s)
    if [ "$VERBOSE" = true ]; then
        python -m pytest $PYTHON_TEST_FILES -v --cov=src/pipeline_metrics --cov=src/pipeline_analyzer --cov-report=term-missing --ignore=tests/e2e
    else
        python -m pytest $PYTHON_TEST_FILES -q --cov=src/pipeline_metrics --cov=src/pipeline_analyzer --cov-report=term --ignore=tests/e2e
    fi
    PYTEST_EXIT=$?
    END_TIME=$(date +%s)
    DURATION=$((END_TIME - START_TIME))

    if [ $PYTEST_EXIT -eq 0 ]; then
        print_success "✓ Python tests passed in ${DURATION}s"
    else
        print_error "❌ Python tests failed"
        exit $PYTEST_EXIT
    fi
fi

# Run React tests if any found
if [ -n "$REACT_TEST_FILES" ]; then
    NUM_REACT_TESTS=$(echo "$REACT_TEST_FILES" | wc -w | tr -d ' ')
    print_info "🎯 Running $NUM_REACT_TESTS React test file(s)..."

    # Check if pnpm is available
    if ! ensure_pnpm; then
        print_warning "⚠️  pnpm not found. Skipping React tests."
        print_info "💡 Install pnpm: npm install -g pnpm"
    else
        cd frontend-react

        START_TIME=$(date +%s)
        # Run vitest on specific files
        if [ "$VERBOSE" = true ]; then
            pnpm test -- $REACT_TEST_FILES --reporter=verbose
        else
            pnpm test -- $REACT_TEST_FILES
        fi
        VITEST_EXIT=$?
        END_TIME=$(date +%s)
        DURATION=$((END_TIME - START_TIME))

        cd "$REPO_ROOT"

        if [ $VITEST_EXIT -eq 0 ]; then
            print_success "✓ React tests passed in ${DURATION}s"
        else
            print_error "❌ React tests failed"
            exit $VITEST_EXIT
        fi
    fi
fi

# If no tests were found
if [ -z "$PYTHON_TEST_FILES" ] && [ -z "$REACT_TEST_FILES" ]; then
    print_warning "⚠️  No test files found for changed files"
    print_info "💡 Tips:"
    echo -e "  - Ensure test files follow naming convention (test_*.py or *.test.tsx)"
    echo -e "  - Create tests for new modules"
    echo -e "  - Run full test suite: make test"
    exit 0
fi

print_success "✅ Quick test completed successfully!"
