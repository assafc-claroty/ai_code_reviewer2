#!/usr/bin/env bash
set -euo pipefail

# Fix CI Failures - Auto-fix common CI issues
# Usage: bash .cursor/commands/scripts/fix_ci.sh

# Source common utilities
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

REPO_ROOT=$(get_repo_root)
cd "$REPO_ROOT"

print_info "🔧 Fixing CI failures..."

# Activate venv
source_venv || true

# Fix Python linting
echo -n "  Fixing Python linting... "
if make lint > /dev/null 2>&1; then
    print_success "✓"
else
    print_warning "⚠️"
fi

# Format Python code
echo -n "  Formatting Python code... "
if make format > /dev/null 2>&1; then
    print_success "✓"
else
    print_warning "⚠️"
fi

# Fix React linting
if command_exists pnpm && [ -d "frontend-react" ]; then
    echo -n "  Fixing React linting... "
    if cd frontend-react && pnpm run lint > /dev/null 2>&1; then
        print_success "✓"
    else
        print_warning "⚠️"
    fi
    cd "$REPO_ROOT"

    echo -n "  Formatting React code... "
    if cd frontend-react && pnpm run format > /dev/null 2>&1; then
        print_success "✓"
    else
        print_warning "⚠️"
    fi
    cd "$REPO_ROOT"
fi

echo ""
print_success "✅ CI fixes applied! Run pre-push-check to verify."
