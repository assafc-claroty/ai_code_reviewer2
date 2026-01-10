# Commit Changes

Commit all changes with pre-commit hooks, handling git worktree scenarios.

## What This Command Does

This command safely commits all changes in the repository:

1. **Activates venv** - Uses Python 3.13 virtual environment
2. **Runs pre-commit** - Executes all pre-commit hooks (linting, formatting, etc.)
3. **Detects worktree** - Checks if working in a git worktree
4. **Commits changes** - Commits to the appropriate branch/worktree
5. **Provides summary** - Shows what was committed

## How to Run

```bash
.cursor/commands/scripts/commit.sh
```

Or use this command directly in Cursor.

## What It Does

### Phase 1: Environment Setup

- Activate Python venv at `/Users/assafcohen/work/pipeline-metrics/venv`
- Verify git repository status
- Detect if working in a git worktree

### Phase 2: Pre-commit Hooks

- Run `pre-commit run --all-files`
- If hooks make changes, stage those changes
- Report any hook failures

### Phase 3: Stage Changes

- Stage all modified and untracked files
- Show summary of what will be committed

### Phase 4: Commit

- Prompt for commit message (or use provided message)
- Commit to current branch
- Handle worktree-specific paths if applicable

### Phase 5: Summary

- Show commit hash and message
- Display files committed
- Show current branch status

## Usage Examples

### Interactive (prompts for message)

```bash
.cursor/commands/scripts/commit.sh
```

### With commit message

```bash
.cursor/commands/scripts/commit.sh "feat: add new feature"
```

### With multi-line message

```bash
.cursor/commands/scripts/commit.sh "feat: add new feature

- Added component X
- Fixed bug Y
- Updated docs"
```

## Expected Outcome

- ✅ Pre-commit hooks pass
- ✅ All changes staged and committed
- ✅ Works correctly in worktrees
- ✅ Clear summary of what was committed

## Notes

- **Requires venv**: Uses Python 3.13 in venv
- **Pre-commit required**: Install with `pip install pre-commit`
- **Worktree aware**: Detects and handles git worktrees
- **Safe**: Shows what will be committed before committing
- **Interactive**: Prompts for commit message if not provided

## Troubleshooting

### Pre-commit not found

```bash
source venv/bin/activate
pip install pre-commit
pre-commit install
```

### Pre-commit hooks fail

- Review the output for specific failures
- Fix issues manually or let hooks auto-fix
- Re-run the command

### Worktree issues

- Ensure you're in the correct worktree directory
- Check `git worktree list` to see all worktrees
- Commit will be made to the current worktree's branch
