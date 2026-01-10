# Code Review - For Reviewers

## Code Review Workflow

**Important**: Reviewers review code locally and provide feedback. Reviewers do NOT push code or merge. Authors are responsible for pushing fixes and merging after approval.

1. **Receive Assignment**: Get notified of GitLab MR assignment
2. **Check JIRA**: Review RNEW ticket for context, requirements, acceptance criteria
3. **Checkout Branch Locally**: Pull the author's branch to review locally

   ```bash
   git fetch origin
   git checkout {branch-name}
   # Or create local branch tracking remote:
   git checkout -b {branch-name} origin/{branch-name}
   ```

4. **Run Tests Locally**: Verify changes work

   ```bash
   make test
   make lint
   make typecheck
   ```

5. **Review Code**: Follow checklist below (read code in IDE or GitLab UI)
6. **Provide Feedback**: Add comments in GitLab MR (do NOT push any changes)
7. **Approve or Request Changes**: Use GitLab MR approval system
8. **Follow Up**: Check that feedback is addressed before final approval

## Code Review Checklist

### Architecture & Design

- [ ] Changes align with system architecture
- [ ] SOLID principles applied (Single Responsibility, Dependency Injection)
- [ ] Appropriate design patterns used
- [ ] No tight coupling or god classes
- [ ] Interfaces defined with Protocols where appropriate
- [ ] Dependencies properly injected, not hardcoded

### Code Quality

- [ ] Type hints complete and accurate (mypy strict mode)
- [ ] Pydantic models for data validation at boundaries
- [ ] Clear, descriptive naming (variables, functions, classes)
- [ ] Functions are focused (single responsibility)
- [ ] No code duplication (DRY principle)
- [ ] Complex logic is well-commented
- [ ] No dead code or commented-out code
- [ ] Proper logging at decision points

### Error Handling & Reliability

- [ ] Exceptions handled explicitly (no bare `except:`)
- [ ] Error messages are clear and actionable
- [ ] Proper use of context managers for resources
- [ ] Database transactions with rollback on error
- [ ] Idempotent operations (safe to retry)
- [ ] Graceful degradation for failures

### Testing

- [ ] ≥90% test coverage for new/modified code
- [ ] Unit tests for business logic
- [ ] Integration tests for database/external APIs
- [ ] Edge cases tested (empty, null, boundary values)
- [ ] Error paths tested
- [ ] Mocks used appropriately for external dependencies
- [ ] Test names are descriptive
- [ ] Fixtures for reusable test data

### Security

- [ ] No secrets, API keys, or passwords in code
- [ ] SQL queries use parameterization (no injection risks)
- [ ] User input validated with Pydantic
- [ ] Authentication/authorization checks in place
- [ ] Sensitive data not logged
- [ ] Dependencies are up-to-date (no known vulnerabilities)

### Performance

- [ ] No obvious bottlenecks (inefficient queries, etc.)
- [ ] Efficient DuckDB queries with proper indexes
- [ ] Streamlit caching used appropriately (@st.cache_data, @st.cache_resource)
- [ ] Large datasets handled with Polars lazy evaluation
- [ ] No memory leaks (proper cleanup)
- [ ] DataFrames optimized (select only needed columns)

### Pipeline Metrics Patterns

- [ ] DuckDB connections managed with context managers
- [ ] Pydantic models used for data validation at boundaries
- [ ] Polars operations use lazy evaluation where possible
- [ ] Streamlit session state managed properly
- [ ] Metrics ingestion is idempotent (handles retries)
- [ ] Time-series aggregations are correct and efficient

### Documentation

- [ ] Docstrings (Google style) on all public functions/classes
- [ ] README updated with new features/changes
- [ ] API changes documented
- [ ] Breaking changes noted with migration guide
- [ ] Runbook updated if operational changes
- [ ] Complex algorithms explained

### CI/CD & DevOps

- [ ] All GitLab CI/CD pipeline jobs pass
- [ ] Linting passes (pylint, ruff)
- [ ] Type checking passes (mypy strict)
- [ ] Tests pass with ≥90% coverage
- [ ] Docker images build successfully
- [ ] Environment variables documented
- [ ] Database migrations included (Alembic)

### Git Hygiene

- [ ] Commit messages follow format: `RNEW-{id}: {description}`
- [ ] Branch name follows format: `{type}/RNEW-{id}-{desc}`
- [ ] No merge commits (rebased on main)
- [ ] Logical commit organization
- [ ] No accidentally committed files (.env, .pyc, etc.)

## Feedback Guidelines

### Providing Constructive Feedback

**DO:**

- Be specific: "This function does too much, consider splitting validation and storage"
- Explain why: "Using bare `except:` can hide bugs. Specify `except ValueError:`"
- Suggest alternatives: "Consider using dependency injection here for better testability"
- Ask questions: "What happens if this API call fails?"
- Acknowledge good work: "Great use of Pydantic validation here!"

**DON'T:**

- Be vague: "This doesn't look right"
- Be dismissive: "This is wrong, rewrite it"
- Nitpick formatting: (CI/CD should catch this)
- Make it personal: Focus on code, not the person

### Review Comment Levels

- **🔴 BLOCKING**: Must fix before merge (security, correctness, major bugs)
- **🟡 IMPORTANT**: Should fix, but can be in follow-up ticket if agreed
- **🟢 NITPICK**: Suggestion for improvement, author decides
- **💡 THOUGHT**: Questions or ideas for future consideration

## Approval Process

**Note**: Reviewers only approve, they do NOT merge. Merging is the author's responsibility after approval.

1. **First Pass**: Review code locally and in GitLab UI, leave comments
2. **Discussion**: Author addresses feedback locally and pushes updates
3. **Re-review**: Pull updated branch locally, verify fixes
4. **Approve**: Click "Approve" in GitLab MR when satisfied
5. **Author Merges**: Author (not reviewer) merges after all approvals + CI/CD passes

## Time Expectations

- **Small MR** (<100 lines): Review within 4 hours
- **Medium MR** (100-500 lines): Review within 1 day
- **Large MR** (500+ lines): Review within 2 days or request split

If MR is too large, suggest splitting into smaller, focused changes.

---

## Systematic Code Review Process

For comprehensive code reviews, use this systematic 4-phase approach:

### Phase 1: Correctness (Critical Priority)

Focus on bugs, security issues, and data integrity problems:

- [ ] **Transaction Safety**: Database operations properly wrapped in transactions with commit/rollback
- [ ] **Path Validation**: File paths validated before use (no traversal attacks, existence checks)
- [ ] **Error Handling**: Exceptions caught with proper error messages and cleanup
- [ ] **Function Naming**: Function names accurately describe what they do (no misleading names)
- [ ] **Atomic Operations**: File writes use temp files + atomic rename to prevent corruption
- [ ] **Schema Validation**: Data structures validated before processing
- [ ] **Null/None Handling**: Proper checks for null/None values before use

**Action**: Fix all correctness issues immediately before proceeding.

### Phase 2: SRP & DRY Principles

Focus on code organization and reusability:

- [ ] **Single Responsibility**: Each function/class does one thing well
- [ ] **No God Functions**: Functions under 50 lines, classes under 300 lines
- [ ] **DRY Violations**: No duplicate code patterns (extract to shared utilities)
- [ ] **Separation of Concerns**: Business logic separated from I/O, UI, and infrastructure
- [ ] **Extract Methods**: Complex logic broken into smaller, named functions
- [ ] **Shared Utilities**: Common patterns extracted to reusable helpers

**Action**: Refactor to improve maintainability and reduce duplication.

### Phase 3: Function Decomposition

Focus on breaking down complex functions:

- [ ] **God Functions**: Identify functions >100 lines doing multiple things
- [ ] **Extract Helpers**: Break into focused helper functions with clear names
- [ ] **Clear Responsibilities**: Each function has a single, clear purpose
- [ ] **Testability**: Smaller functions are easier to test in isolation
- [ ] **Readability**: Code reads like well-written prose

**Example Decomposition**:

```python
# Before: God function (200+ lines)
def process_data(data):
    # Load data
    # Validate data
    # Transform data
    # Aggregate data
    # Write output
    pass

# After: Decomposed into focused functions
def process_data(data):
    loaded = _load_and_validate(data)
    transformed = _transform_data(loaded)
    aggregated = _aggregate_results(transformed)
    _write_output(aggregated)
```

**Action**: Decompose complex functions into smaller, focused units.

### Phase 4: Testability & Coverage

Focus on test quality and coverage:

- [ ] **Missing Tests**: Identify untested code paths
- [ ] **Edge Cases**: Tests for empty inputs, null values, boundary conditions
- [ ] **Error Paths**: Tests for exception handling and error cases
- [ ] **Integration Tests**: Tests for database operations and external APIs
- [ ] **Test Coverage**: Aim for ≥90% coverage on new/modified code
- [ ] **Test Naming**: Descriptive test names that explain what's being tested
- [ ] **Test Isolation**: Tests don't depend on each other or external state

**Action**: Add comprehensive tests to ensure code quality and prevent regressions.

---

## Automated Review Commands

Use these commands to automate parts of the review:

```bash
# Run all quality checks
make lint          # Check code style
make typecheck     # Check type annotations
make test          # Run test suite with coverage

# Run specific test files
./venv/bin/python -m pytest tests/test_<module>.py -v

# Check test coverage
./venv/bin/python -m pytest --cov=src --cov-report=html

# Run linter with auto-fix
./venv/bin/python -m ruff check --fix src/
```

---

## Common Anti-Patterns to Check

### 1. God Functions

```python
# ❌ BAD: 200+ line function doing everything
def process_pipeline_batch(pipelines):
    # Fetch jobs
    # Fetch logs
    # Recover durations
    # Process Docker metrics
    # Aggregate stats
    # Write chunks
    # Update checkpoints
    pass

# ✅ GOOD: Decomposed into focused functions
def process_pipeline_batch(pipelines):
    jobs = _fetch_pipeline_jobs(pipelines)
    _recover_missing_durations(pipelines)
    metrics = _process_docker_metrics(jobs)
    _write_batch_output(pipelines, jobs, metrics)
```

### 2. Missing Transaction Safety

```python
# ❌ BAD: No transaction management
def register_batch(batch_tag):
    result = conn.execute("SELECT * FROM batches WHERE tag = ?", [batch_tag])
    if not result.fetchone():
        conn.execute("INSERT INTO batches VALUES (?)", [batch_tag])
    # What if connection fails between SELECT and INSERT?

# ✅ GOOD: Proper transaction handling
def register_batch(batch_tag):
    try:
        with self.connect() as conn:
            result = conn.execute("SELECT * FROM batches WHERE tag = ?", [batch_tag])
            if not result.fetchone():
                conn.execute("INSERT INTO batches VALUES (?)", [batch_tag])
            # Connection context manager handles commit/rollback
    except Exception as e:
        logger.error(f"Failed to register batch: {e}")
        raise
```

### 3. Path Traversal Vulnerabilities

```python
# ❌ BAD: Path validation after resolution
def validate_path(path):
    resolved = path.resolve()
    if ".." in resolved.parts:  # Too late! Already resolved
        raise ValueError("Path traversal not allowed")

# ✅ GOOD: Validate before resolution
def validate_path(path):
    if ".." in path.parts:  # Check before resolving
        raise ValueError("Path traversal not allowed")
    resolved = path.resolve()
    if not resolved.exists():
        raise ValueError("Path does not exist")
```

### 4. Non-Atomic File Writes

```python
# ❌ BAD: Direct write (can corrupt on crash)
def write_output(data, output_path):
    with open(output_path, "w") as f:
        json.dump(data, f)

# ✅ GOOD: Atomic write with temp file
def write_output(data, output_path):
    temp_path = output_path.with_suffix(".tmp")
    try:
        with open(temp_path, "w") as f:
            json.dump(data, f)
        temp_path.replace(output_path)  # Atomic rename
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise
```

### 5. DRY Violations

```python
# ❌ BAD: Duplicate table creation logic
def list_batches():
    table = Table(title="Batches")
    table.add_column("Tag", style="cyan")
    table.add_column("Label", style="magenta")
    # ... more columns

def clean_batches():
    table = Table(title="Batches to Delete")
    table.add_column("Tag", style="cyan")
    table.add_column("Label", style="magenta")
    # ... same columns

# ✅ GOOD: Extract to shared utility
def _create_batch_table(title, include_details=False):
    table = Table(title=title)
    table.add_column("Tag", style="cyan")
    table.add_column("Label", style="magenta")
    if include_details:
        table.add_column("Pipelines", justify="right")
    return table
```

---

## Review Workflow Summary

1. **Phase 1**: Fix correctness issues (security, bugs, data integrity)
2. **Phase 2**: Refactor SRP & DRY violations
3. **Phase 3**: Decompose god functions
4. **Phase 4**: Add missing tests and improve coverage
5. **Verify**: Run all automated checks (lint, typecheck, test)
6. **Document**: Update this checklist with new patterns found

**Remember**: Code review is about improving code quality, not finding fault. Be constructive, specific, and helpful!
