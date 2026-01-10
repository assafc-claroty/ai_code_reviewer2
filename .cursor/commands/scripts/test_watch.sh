#!/usr/bin/env bash
set -euo pipefail

# Test Watch - Continuous testing with file watching
# Usage: bash .cursor/commands/scripts/test_watch.sh

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Configuration
DEBOUNCE_DELAY=0.5  # seconds
WATCH_DIRS="src tests frontend-react/src"
LAST_RUN=0

# Ensure we're in the repository root
REPO_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || echo ".")
cd "$REPO_ROOT"

# Check if venv is activated
if [ -z "${VIRTUAL_ENV:-}" ]; then
    if [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
    elif [ -f ".venv/bin/activate" ]; then
        source .venv/bin/activate
    fi
fi

# Function to run tests for a changed file
run_tests_for_file() {
    local changed_file="$1"
    local current_time
    current_time=$(date +%s)

    # Debounce: skip if last run was too recent
    if [ $((current_time - LAST_RUN)) -lt 1 ]; then
        return
    fi
    LAST_RUN=$current_time

    # Clear terminal for clean output
    clear

    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}📝 File changed: ${changed_file}${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""

    # Determine test file
    TEST_FILE=""

    # Python files in src/
    if [[ "$changed_file" == src/pipeline_metrics/*.py ]] || [[ "$changed_file" == src/pipeline_analyzer/*.py ]]; then
        module_name=$(basename "$changed_file" .py)
        test_file="tests/test_${module_name}.py"

        if [ -f "$test_file" ]; then
            TEST_FILE="$test_file"
        fi

        # Check for analyzer-specific tests
        if [[ "$changed_file" == src/pipeline_analyzer/*.py ]]; then
            analyzer_test="tests/pipeline_analyzer/test_${module_name}.py"
            if [ -f "$analyzer_test" ]; then
                TEST_FILE="$analyzer_test"
            fi
        fi
    fi

    # Python test files directly
    if [[ "$changed_file" == tests/*.py ]] && [[ "$changed_file" != tests/e2e/* ]]; then
        TEST_FILE="$changed_file"
    fi

    # React/TypeScript files
    if [[ "$changed_file" == frontend-react/src/**/*.tsx ]] || [[ "$changed_file" == frontend-react/src/**/*.ts ]]; then
        base_path="${changed_file%.tsx}"
        base_path="${base_path%.ts}"

        # Check for __tests__ directory pattern
        dir_name=$(dirname "$changed_file")
        file_name=$(basename "$base_path")
        test_file="${dir_name}/__tests__/${file_name}.test.tsx"

        if [ -f "$test_file" ]; then
            TEST_FILE="$test_file"
        else
            # Check for co-located test
            test_file="${base_path}.test.tsx"
            if [ -f "$test_file" ]; then
                TEST_FILE="$test_file"
            fi
        fi
    fi

    # React test files directly
    if [[ "$changed_file" == frontend-react/src/**/*.test.tsx ]] || [[ "$changed_file" == frontend-react/src/**/*.test.ts ]]; then
        TEST_FILE="$changed_file"
    fi

    # Run tests if test file found
    if [ -n "$TEST_FILE" ]; then
        echo -e "${BLUE}🎯 Running tests: ${TEST_FILE}${NC}"
        echo ""

        START_TIME=$(date +%s)

        # Python tests
        if [[ "$TEST_FILE" == tests/*.py ]]; then
            if python -m pytest "$TEST_FILE" -q --tb=short --ignore=tests/e2e 2>&1; then
                END_TIME=$(date +%s)
                DURATION=$((END_TIME - START_TIME))
                echo ""
                echo -e "${GREEN}✓ Tests passed in ${DURATION}s${NC}"
            else
                END_TIME=$(date +%s)
                DURATION=$((END_TIME - START_TIME))
                echo ""
                echo -e "${RED}❌ Tests failed in ${DURATION}s${NC}"
            fi
        fi

        # React tests
        if [[ "$TEST_FILE" == frontend-react/src/**/*.test.tsx ]] || [[ "$TEST_FILE" == frontend-react/src/**/*.test.ts ]]; then
            if command -v pnpm &> /dev/null; then
                cd frontend-react
                if pnpm test -- "$TEST_FILE" --reporter=basic 2>&1; then
                    END_TIME=$(date +%s)
                    DURATION=$((END_TIME - START_TIME))
                    echo ""
                    echo -e "${GREEN}✓ Tests passed in ${DURATION}s${NC}"
                else
                    END_TIME=$(date +%s)
                    DURATION=$((END_TIME - START_TIME))
                    echo ""
                    echo -e "${RED}❌ Tests failed in ${DURATION}s${NC}"
                fi
                cd "$REPO_ROOT"
            else
                echo -e "${YELLOW}⚠️  pnpm not found. Skipping React tests.${NC}"
            fi
        fi
    else
        echo -e "${YELLOW}⚠️  No test file found for: ${changed_file}${NC}"
        echo -e "${BLUE}💡 Create a test file to enable watch mode for this file${NC}"
    fi

    echo ""
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}👀 Watching for changes... (Press Ctrl+C to stop)${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

# Detect OS and use appropriate file watcher
if command -v fswatch &> /dev/null; then
    # macOS with fswatch
    echo -e "${GREEN}✓ Using fswatch for file monitoring${NC}"
    echo -e "${BLUE}👀 Watching for changes in: ${WATCH_DIRS}${NC}"
    echo -e "${YELLOW}Press Ctrl+C to stop${NC}"
    echo ""

    fswatch -0 -r -e ".*" -i "\\.py$" -i "\\.tsx?$" $WATCH_DIRS | while read -d "" file; do
        # Skip if file is in __pycache__ or node_modules
        if [[ "$file" == *"__pycache__"* ]] || [[ "$file" == *"node_modules"* ]]; then
            continue
        fi

        # Convert absolute path to relative
        rel_file=$(realpath --relative-to="$REPO_ROOT" "$file" 2>/dev/null || echo "$file")

        # Debounce
        sleep $DEBOUNCE_DELAY

        run_tests_for_file "$rel_file"
    done

elif command -v inotifywait &> /dev/null; then
    # Linux with inotify
    echo -e "${GREEN}✓ Using inotifywait for file monitoring${NC}"
    echo -e "${BLUE}👀 Watching for changes in: ${WATCH_DIRS}${NC}"
    echo -e "${YELLOW}Press Ctrl+C to stop${NC}"
    echo ""

    inotifywait -m -r -e modify,create --format '%w%f' $WATCH_DIRS | while read file; do
        # Skip if file doesn't match patterns
        if [[ ! "$file" =~ \.(py|tsx?|ts)$ ]]; then
            continue
        fi

        # Skip if file is in __pycache__ or node_modules
        if [[ "$file" == *"__pycache__"* ]] || [[ "$file" == *"node_modules"* ]]; then
            continue
        fi

        # Convert absolute path to relative
        rel_file=$(realpath --relative-to="$REPO_ROOT" "$file" 2>/dev/null || echo "$file")

        # Debounce
        sleep $DEBOUNCE_DELAY

        run_tests_for_file "$rel_file"
    done

else
    # Fallback: poll for changes
    echo -e "${YELLOW}⚠️  No file watcher found (fswatch/inotifywait)${NC}"
    echo -e "${BLUE}💡 Install fswatch (macOS) or inotify-tools (Linux) for better performance${NC}"
    echo ""
    echo -e "${BLUE}Using fallback polling mode (checks every 2 seconds)${NC}"
    echo -e "${YELLOW}Press Ctrl+C to stop${NC}"
    echo ""

    LAST_MTIME=""
    while true; do
        # Find most recently modified file
        CURRENT_FILE=$(find $WATCH_DIRS -type f \( -name "*.py" -o -name "*.tsx" -o -name "*.ts" \) -not -path "*/node_modules/*" -not -path "*/__pycache__/*" -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1 | cut -d' ' -f2-)

        if [ -n "$CURRENT_FILE" ]; then
            CURRENT_MTIME=$(stat -f %m "$CURRENT_FILE" 2>/dev/null || stat -c %Y "$CURRENT_FILE" 2>/dev/null)

            if [ "$CURRENT_MTIME" != "$LAST_MTIME" ]; then
                LAST_MTIME="$CURRENT_MTIME"
                rel_file=$(realpath --relative-to="$REPO_ROOT" "$CURRENT_FILE" 2>/dev/null || echo "$CURRENT_FILE")
                run_tests_for_file "$rel_file"
            fi
        fi

        sleep 2
    done
fi
