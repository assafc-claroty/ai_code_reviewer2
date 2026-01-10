#!/usr/bin/env bash
# Common utilities for Cursor workflow commands
# Source this file in other scripts: source "$(dirname "$0")/common.sh"

# Strict error handling
set -euo pipefail

# Color definitions
export RED='\033[0;31m'
export GREEN='\033[0;32m'
export YELLOW='\033[1;33m'
export BLUE='\033[0;34m'
export CYAN='\033[0;36m'
export NC='\033[0m' # No Color

# Activate virtual environment if not already activated
source_venv() {
    if [ -z "${VIRTUAL_ENV:-}" ]; then
        if [ -f "venv/bin/activate" ]; then
            source venv/bin/activate
            return 0
        elif [ -f ".venv/bin/activate" ]; then
            source .venv/bin/activate
            return 0
        else
            echo -e "${YELLOW}⚠️  No virtual environment found${NC}" >&2
            return 1
        fi
    fi
    return 0
}

# Get repository root
get_repo_root() {
    git rev-parse --show-toplevel 2>/dev/null || echo "."
}

# Check if command exists
command_exists() {
    command -v "$1" &> /dev/null
}

# Print colored message
print_info() {
    echo -e "${BLUE}$1${NC}"
}

print_success() {
    echo -e "${GREEN}$1${NC}"
}

print_warning() {
    echo -e "${YELLOW}$1${NC}"
}

print_error() {
    echo -e "${RED}$1${NC}"
}

print_section() {
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

# Get changed files since last push
get_changed_files() {
    git diff --name-only HEAD 2>/dev/null || \
    git diff --name-only --cached 2>/dev/null || \
    echo ""
}

# Get changed files compared to origin/main
get_changed_files_vs_main() {
    git diff --name-only origin/main...HEAD 2>/dev/null || \
    git diff --name-only HEAD~1...HEAD 2>/dev/null || \
    echo ""
}

# Check if file is a Python source file
is_python_source() {
    local file="$1"
    [[ "$file" =~ ^(src/pipeline_metrics|src/pipeline_analyzer)/.*\.py$ ]]
}

# Check if file is a Python test file
is_python_test() {
    local file="$1"
    [[ "$file" =~ ^tests/.*\.py$ ]] && [[ "$file" != tests/e2e/* ]]
}

# Check if file is a React source file
is_react_source() {
    local file="$1"
    [[ "$file" =~ ^frontend-react/src/.*\.(tsx|ts)$ ]] && [[ "$file" != *".test."* ]]
}

# Check if file is a React test file
is_react_test() {
    local file="$1"
    [[ "$file" =~ ^frontend-react/src/.*\.test\.(tsx|ts)$ ]]
}

# Map Python source file to test file
get_python_test_file() {
    local source_file="$1"
    local module_name
    module_name=$(basename "$source_file" .py)

    # Check for direct test file
    local test_file="tests/test_${module_name}.py"
    if [ -f "$test_file" ]; then
        echo "$test_file"
        return 0
    fi

    # Check for analyzer-specific test
    if [[ "$source_file" == src/pipeline_analyzer/*.py ]]; then
        local analyzer_test="tests/pipeline_analyzer/test_${module_name}.py"
        if [ -f "$analyzer_test" ]; then
            echo "$analyzer_test"
            return 0
        fi
    fi

    return 1
}

# Map React source file to test file
get_react_test_file() {
    local source_file="$1"
    local base_path="${source_file%.tsx}"
    base_path="${base_path%.ts}"

    # Check for __tests__ directory pattern
    local dir_name
    local file_name
    dir_name=$(dirname "$source_file")
    file_name=$(basename "$base_path")
    local test_file="${dir_name}/__tests__/${file_name}.test.tsx"

    if [ -f "$test_file" ]; then
        echo "$test_file"
        return 0
    fi

    # Check for co-located test
    test_file="${base_path}.test.tsx"
    if [ -f "$test_file" ]; then
        echo "$test_file"
        return 0
    fi

    return 1
}

# Run command with timing
run_timed() {
    local description="$1"
    shift

    echo -n "  ${description}... "
    local start_time
    start_time=$(date +%s)

    if "$@" > /tmp/cursor_cmd_output.log 2>&1; then
        local end_time
        end_time=$(date +%s)
        local duration=$((end_time - start_time))
        print_success "✓ (${duration}s)"
        return 0
    else
        local end_time
        end_time=$(date +%s)
        local duration=$((end_time - start_time))
        print_error "❌ (${duration}s)"
        return 1
    fi
}

# Check if pnpm is available and install if needed
ensure_pnpm() {
    if ! command_exists pnpm; then
        print_warning "⚠️  pnpm not found"
        return 1
    fi

    if [ -d "frontend-react" ] && [ ! -d "frontend-react/node_modules" ]; then
        print_info "Installing React dependencies..."
        cd frontend-react && pnpm install --frozen-lockfile && cd ..
    fi

    return 0
}

# Cleanup temporary files
cleanup_temp_files() {
    rm -f /tmp/cursor_cmd_output.log
    rm -f /tmp/pre_push_*.log
    rm -f /tmp/coverage_quick.txt
    rm -f /tmp/react_coverage_quick.txt
}

# Validate conventional commit message
validate_commit_message() {
    local msg="$1"
    echo "$msg" | grep -qE '^(feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert)(\(.+\))?: .+'
}

# Get baseline coverage percentage
get_baseline_coverage() {
    local type="${1:-python}"

    if [ "$type" = "python" ]; then
        if [ -f "coverage_percent.txt" ]; then
            cat coverage_percent.txt | tr -d '%' | tr -d ' '
        else
            echo "93"
        fi
    elif [ "$type" = "react" ]; then
        if [ -f "frontend_coverage_percent.txt" ]; then
            cat frontend_coverage_percent.txt | tr -d '%' | tr -d ' '
        else
            echo "21"
        fi
    fi
}

# Export functions for use in other scripts
export -f source_venv
export -f get_repo_root
export -f command_exists
export -f print_info
export -f print_success
export -f print_warning
export -f print_error
export -f print_section
export -f get_changed_files
export -f get_changed_files_vs_main
export -f is_python_source
export -f is_python_test
export -f is_react_source
export -f is_react_test
export -f get_python_test_file
export -f get_react_test_file
export -f run_timed
export -f ensure_pnpm
export -f cleanup_temp_files
export -f validate_commit_message
export -f get_baseline_coverage
