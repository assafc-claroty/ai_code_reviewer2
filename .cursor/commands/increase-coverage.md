# Increase Test Coverage Command

This command helps increase test coverage for the Pipeline Metrics project, covering both Python backend and React frontend code.

## Usage

Run this command when you want to improve test coverage for specific modules or the entire codebase.

## Process

### Python Backend Coverage

1. **Analyze Current Coverage**
   - Run: `pytest --cov=src/pipeline_analyzer --cov=src/pipeline_metrics --cov-report=term --cov-report=json tests/ -k "not e2e" -q`
   - Identify modules with coverage below target (90%)
   - Parse `coverage.json` to find specific missing lines

### Frontend Coverage

1. **Analyze Current Frontend Coverage**
   - Run: `cd frontend-react && npm run test:coverage`
   - Identify components/files with coverage below target (70%)
   - Check `frontend-react/coverage/coverage-summary.json` for detailed metrics
   - Review `frontend-react/coverage/index.html` for visual coverage report

2. **Prioritize Modules**
   - Focus on modules with lowest coverage first
   - Calculate impact: (target_coverage - current_coverage) * lines_in_module
   - Prioritize high-impact modules

3. **Create Comprehensive Tests**
   - For each low-coverage module:
     - Read the source file to understand functionality
     - Check existing tests to avoid duplication
     - Create new test file or enhance existing one
     - Focus on:
       - Error paths and edge cases
       - Validation logic
       - Helper/utility functions
       - Configuration validation
       - SQL translation (for database adapters)
       - Pagination and API logic (for clients)

4. **Test Patterns to Follow**
   - Use pytest fixtures for setup/teardown
   - Mock external dependencies (databases, HTTP calls, file I/O)
   - Use `@pytest.mark.skipif` for optional dependencies
   - Test both success and failure paths
   - Use parametrized tests for multiple scenarios
   - Keep tests focused and independent

5. **Verify Coverage Improvement**
   - Run coverage again after adding tests
   - Verify target coverage is reached
   - Update `coverage_percent.txt` with new percentage
   - Update `docs/COVERAGE.md` with new statistics

6. **Quality Checks**
   - Run linter: `ruff check --fix <test_files>`
   - Run all tests: `pytest tests/ -k "not e2e" -q`
   - Ensure no tests are flaky or failing

## Example Test Structure

```python
"""Comprehensive tests for ModuleName.

Tests cover edge cases, error paths, and validation logic.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
import pytest

from module_name import ClassName


class TestClassName:
    """Test ClassName functionality."""

    @pytest.fixture
    def instance(self):
        """Create instance for testing."""
        return ClassName()

    def test_success_path(self, instance):
        """Test normal operation."""
        result = instance.method()
        assert result is not None

    def test_error_path(self, instance):
        """Test error handling."""
        with pytest.raises(ValueError, match="expected error"):
            instance.method(invalid_input)

    def test_edge_case(self, instance):
        """Test edge case."""
        result = instance.method(edge_case_input)
        assert result == expected_output
```

## Coverage Targets

### Python Backend

- **Overall**: 90%+ (current: 90%)
- **Critical modules**: 95%+
- **Utility modules**: 100%
- **Optional modules** (e.g., PostgreSQL): 80%+

### Frontend (React/TypeScript)

- **Lines**: 70%+ (enforced in CI)
- **Functions**: 70%+
- **Branches**: 65%+
- **Statements**: 70%+
- **Goal**: 80%+ overall

## Files to Update

### After Improving Python Coverage

1. `coverage_percent.txt` - Update with new percentage
2. `docs/COVERAGE.md` - Update statistics and module breakdown
3. `coverage.xml` - Generated automatically by pytest
4. `coverage.json` - Generated automatically by pytest

### After Improving Frontend Coverage

1. `frontend_coverage_percent.txt` - Update with new percentage
2. `docs/FRONTEND_COVERAGE.md` - Update statistics and component breakdown
3. `frontend-react/coverage/cobertura-coverage.xml` - Generated automatically by vitest
4. `frontend-react/coverage/coverage-summary.json` - Generated automatically by vitest

## Common Patterns

### Python Backend Patterns

#### Mocking Database Connections

```python
with patch("module.ConnectionPool") as mock_pool:
    mock_conn = MagicMock()
    mock_pool.return_value.getconn.return_value = mock_conn
    # Test code here
```

#### Mocking HTTP Requests

```python
with patch("urllib.request.urlopen") as mock_urlopen:
    mock_response = MagicMock()
    mock_response.read.return_value = b"response data"
    mock_urlopen.return_value.__enter__.return_value = mock_response
    # Test code here
```

#### Testing Validation Logic

```python
def test_validation_rejects_invalid_input():
    """Test that validation rejects invalid input."""
    config = Config(invalid_param=-1)

    with pytest.raises(ValueError, match="param must be positive"):
        config.validate()
```

### Frontend (React) Patterns

#### Testing Components with React Testing Library

```typescript
import { render, screen } from '@testing-library/react';
import { MyComponent } from './MyComponent';

describe('MyComponent', () => {
  it('renders correctly', () => {
    render(<MyComponent title="Test" />);
    expect(screen.getByText('Test')).toBeInTheDocument();
  });

  it('handles user interaction', async () => {
    const { user } = render(<MyComponent />);
    await user.click(screen.getByRole('button', { name: 'Submit' }));
    expect(screen.getByText('Success')).toBeInTheDocument();
  });
});
```

#### Testing Hooks

```typescript
import { renderHook, waitFor } from '@testing-library/react';
import { useMyHook } from './useMyHook';

describe('useMyHook', () => {
  it('returns expected data', async () => {
    const { result } = renderHook(() => useMyHook());

    await waitFor(() => {
      expect(result.current.data).toBeDefined();
    });
  });
});
```

#### Mocking API Calls

```typescript
import { vi } from 'vitest';
import axios from 'axios';

vi.mock('axios');
const mockedAxios = axios as jest.Mocked<typeof axios>;

describe('API Service', () => {
  it('fetches data successfully', async () => {
    mockedAxios.get.mockResolvedValue({ data: { id: 1 } });
    const result = await fetchData();
    expect(result).toEqual({ id: 1 });
  });
});
```

## Tips

### Python Backend Tips

- Start with SQL translation and helper functions (easy wins)
- Mock external dependencies to avoid integration test complexity
- Test error paths (they're often uncovered)
- Use parametrized tests for multiple similar scenarios
- Keep tests fast and independent
- Add docstrings explaining what each test validates

### Frontend Tips

- Start with utility functions and simple components (easy wins)
- Mock API calls and external dependencies
- Test user interactions and state changes
- Use data-testid attributes for stable selectors
- Test error states and loading states
- Keep tests focused on user behavior, not implementation details
- Use React Testing Library's queries (getByRole, getByText) for accessible tests

## Impact Calculation

### Python Backend Impact

To find highest-impact modules:

```python
import json
data = json.load(open('coverage.json'))
files = data['files']
low_cov = [
    (f, files[f]['summary']['percent_covered'], files[f]['summary']['num_statements'])
    for f in files
    if files[f]['summary']['percent_covered'] < 90
]
# Sort by impact: (90 - current) * num_statements
low_cov.sort(key=lambda x: (90 - x[1]) * x[2], reverse=True)
```

### Frontend Impact

To find highest-impact files:

```javascript
const fs = require('fs');
const data = JSON.parse(fs.readFileSync('frontend-react/coverage/coverage-summary.json'));
const files = Object.entries(data).filter(([k]) => k !== 'total');
const lowCov = files
  .map(([path, metrics]) => ({
    path,
    coverage: metrics.lines.pct,
    lines: metrics.lines.total
  }))
  .filter(f => f.coverage < 70)
  .sort((a, b) => (70 - a.coverage) * a.lines - (70 - b.coverage) * b.lines)
  .reverse();
```

This gives you the modules/files where adding tests will have the biggest coverage impact.
