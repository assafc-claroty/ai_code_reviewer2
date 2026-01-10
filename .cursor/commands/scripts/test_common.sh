#!/usr/bin/env bash
# Test suite for common.sh utilities
# Run with: bash .cursor/commands/scripts/test_common.sh

set -euo pipefail

# Source the common utilities
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Test counter
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

# Test helper functions
assert_equals() {
    local expected="$1"
    local actual="$2"
    local test_name="$3"

    ((TESTS_RUN++))

    if [ "$expected" = "$actual" ]; then
        ((TESTS_PASSED++))
        echo "✓ $test_name"
    else
        ((TESTS_FAILED++))
        echo "✗ $test_name"
        echo "  Expected: $expected"
        echo "  Actual: $actual"
    fi
}

assert_true() {
    local condition="$1"
    local test_name="$2"

    ((TESTS_RUN++))

    if eval "$condition"; then
        ((TESTS_PASSED++))
        echo "✓ $test_name"
    else
        ((TESTS_FAILED++))
        echo "✗ $test_name"
        echo "  Condition failed: $condition"
    fi
}

assert_false() {
    local condition="$1"
    local test_name="$2"

    ((TESTS_RUN++))

    if ! eval "$condition"; then
        ((TESTS_PASSED++))
        echo "✓ $test_name"
    else
        ((TESTS_FAILED++))
        echo "✗ $test_name"
        echo "  Condition should have failed: $condition"
    fi
}

# Run tests
echo "Running common.sh tests..."
echo ""

# Test is_python_source
assert_true 'is_python_source "src/pipeline_metrics/collector.py"' \
    "is_python_source: detects pipeline_metrics source"

assert_true 'is_python_source "src/pipeline_analyzer/storage.py"' \
    "is_python_source: detects pipeline_analyzer source"

assert_false 'is_python_source "tests/test_collector.py"' \
    "is_python_source: rejects test files"

assert_false 'is_python_source "README.md"' \
    "is_python_source: rejects non-Python files"

# Test is_python_test
assert_true 'is_python_test "tests/test_collector.py"' \
    "is_python_test: detects test files"

assert_false 'is_python_test "tests/e2e/test_app.py"' \
    "is_python_test: rejects e2e tests"

assert_false 'is_python_test "src/pipeline_metrics/collector.py"' \
    "is_python_test: rejects source files"

# Test is_react_source
assert_true 'is_react_source "frontend-react/src/components/TestList.tsx"' \
    "is_react_source: detects React components"

assert_true 'is_react_source "frontend-react/src/utils/formatter.ts"' \
    "is_react_source: detects TypeScript files"

assert_false 'is_react_source "frontend-react/src/components/TestList.test.tsx"' \
    "is_react_source: rejects test files"

# Test is_react_test
assert_true 'is_react_test "frontend-react/src/components/TestList.test.tsx"' \
    "is_react_test: detects React test files"

assert_false 'is_react_test "frontend-react/src/components/TestList.tsx"' \
    "is_react_test: rejects source files"

# Test validate_commit_message
assert_true 'validate_commit_message "feat(cursor): add new command"' \
    "validate_commit_message: accepts valid feat message"

assert_true 'validate_commit_message "fix: resolve bug"' \
    "validate_commit_message: accepts valid fix message without scope"

assert_false 'validate_commit_message "fixed bug"' \
    "validate_commit_message: rejects invalid format"

assert_false 'validate_commit_message "feat:"' \
    "validate_commit_message: rejects empty description"

# Test command_exists
assert_true 'command_exists "bash"' \
    "command_exists: detects existing command"

assert_false 'command_exists "nonexistent_command_xyz"' \
    "command_exists: rejects non-existent command"

# Test get_baseline_coverage
assert_true '[ -n "$(get_baseline_coverage python)" ]' \
    "get_baseline_coverage: returns Python baseline"

assert_true '[ -n "$(get_baseline_coverage react)" ]' \
    "get_baseline_coverage: returns React baseline"

# Print summary
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Test Summary:"
echo "  Total: $TESTS_RUN"
echo "  Passed: $TESTS_PASSED"
echo "  Failed: $TESTS_FAILED"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if [ $TESTS_FAILED -eq 0 ]; then
    echo "✅ All tests passed!"
    exit 0
else
    echo "❌ Some tests failed!"
    exit 1
fi
