# AI Code Reviewer Agent

An AI-powered code review agent that uses Google Gemini to automatically review merge requests (GitLab) and pull requests (GitHub). It performs **project-wide analysis** across multiple languages, providing structured feedback with inline comments and summary reports.

## Features

- **Multi-Platform Support**: GitLab (Phase 1 ✅), GitHub (Phase 4)
- **Multi-Language Analysis**: Python, JavaScript/TypeScript, Bash, C++, Rust, CI configs
- **Project-Wide Review**: Cross-file analysis, architecture awareness, dependency checking
- **Hierarchical Prompt System**: Global → Project → Language → Path-specific rules
- **Structured Output**: JSON schema-validated findings with severity levels
- **Smart Deduplication**: Avoids posting duplicate comments on re-reviews
- **Dual LLM Backend**: Google AI Studio (dev) and Vertex AI (production)
- **Observability**: Structured logging, Prometheus metrics, cost tracking

## Quick Start

### Prerequisites

- Python 3.13+
- [PDM](https://pdm-project.org/) (Python package manager)
- PostgreSQL (for production)
- Redis (for task queue)
- Google Gemini API key ([Get one here](https://aistudio.google.com/app/apikey))

### Installation

```bash
# Clone the repository
git clone https://github.com/org/ai-code-reviewer.git
cd ai-code-reviewer

# Install PDM if needed
pip install pdm

# Install dependencies
pdm install

# Copy environment configuration
cp env.example .env
# Edit .env with your API keys and settings
```

### Configuration

Edit `.env` with your settings:

```bash
# Required
GITLAB_TOKEN=glpat-xxxxx              # GitLab personal access token
GEMINI_API_KEY=xxxxx                  # Google AI Studio API key

# Optional
GITLAB_URL=https://gitlab.com         # GitLab instance URL
GITLAB_WEBHOOK_SECRET=xxxxx           # Webhook verification secret
GEMINI_MODEL=gemini-1.5-flash         # Model to use (flash or pro)
```

### Running Locally

```bash
# Start the server
pdm run ai-code-reviewer server

# Or with uvicorn directly
pdm run uvicorn ai_code_reviewer.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`. API docs at `http://localhost:8000/docs`.

### Running with Docker

```bash
# Set environment variables
export GITLAB_TOKEN=your-token
export GEMINI_API_KEY=your-api-key

# Start the stack
cd docker
docker-compose up -d

# View logs
docker-compose logs -f app
```

## Usage

### Webhook Integration (GitLab)

1. In your GitLab project, go to **Settings → Webhooks**
2. Add webhook URL: `https://your-server.com/webhooks/gitlab`
3. Set secret token (matches `GITLAB_WEBHOOK_SECRET`)
4. Select events: **Merge request events**
5. Save and test

When a merge request is opened, updated, or reopened, the agent will automatically:
1. Fetch the MR diff and changed files
2. Build context from the repository
3. Review each file with language-specific prompts
4. Synthesize findings across files
5. Post inline comments and a summary

### Manual Review (CLI)

```bash
# Trigger a review manually
pdm run ai-code-reviewer review trigger \
  --project-id 123 \
  --mr-iid 456

# List available prompts
pdm run ai-code-reviewer prompts list

# Test a prompt with a local file
pdm run ai-code-reviewer prompts test lang_python --file src/example.py

# Check application health
pdm run ai-code-reviewer health
```

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Application info |
| `/webhooks/gitlab` | POST | GitLab webhook receiver |
| `/webhooks/github` | POST | GitHub webhook receiver (Phase 4) |
| `/api/v1/health` | GET | Health check |
| `/api/v1/review` | POST | Manual review trigger |
| `/api/v1/runs/{run_id}` | GET | Get review run status |
| `/api/v1/prompts` | GET | List available prompts |

#### Example: Manual Review Request

```bash
curl -X POST http://localhost:8000/api/v1/review \
  -H "Content-Type: application/json" \
  -d '{
    "platform": "gitlab",
    "project_id": 123,
    "mr_iid": 456,
    "force": false
  }'
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Webhook Receiver                            │
│                    (GitLab / GitHub)                             │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Review Orchestrator                           │
│         (Coordinates the entire review pipeline)                 │
└────────┬────────────────┬────────────────┬────────────────┬─────┘
         │                │                │                │
         ▼                ▼                ▼                ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
│   Context   │   │   Prompt    │   │   Model     │   │   Review    │
│   Builder   │   │  Assembler  │   │   Client    │   │ Synthesizer │
└─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘
         │                │                │                │
         ▼                ▼                ▼                ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
│   GitLab    │   │   Prompt    │   │  Gemini     │   │  Comment    │
│   Client    │   │   Store     │   │   API       │   │  Publisher  │
└─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘
```

### Data Flow

1. **Webhook** receives MR event → creates `ReviewRequest`
2. **Orchestrator** fetches MR details and diff from GitLab
3. **ContextBuilder** assembles diff + repo context (README, imports)
4. **PromptAssembler** composes prompt: global + project + language rules
5. **ModelClient** sends to Gemini, receives structured JSON findings
6. **Synthesizer** merges per-file findings, identifies cross-file issues
7. **Publisher** posts inline comments + summary to GitLab MR

## Prompt Configuration

Prompts are YAML files organized hierarchically:

```
prompts/
├── global/
│   ├── base.yaml           # Global review principles
│   └── synthesis.yaml      # Cross-file synthesis rules
├── languages/
│   ├── python.yaml         # Python-specific checks
│   ├── typescript.yaml     # TypeScript/JS checks
│   ├── javascript.yaml     # JavaScript checks  
│   ├── bash.yaml           # Shell script checks
│   ├── ci_config.yaml      # CI/CD config checks
│   ├── cpp.yaml            # C++ checks
│   └── rust.yaml           # Rust checks
└── projects/
    └── example-project.yaml # Project-specific rules
```

### Prompt Hierarchy

```
┌─────────────────────────────────────────────────────┐
│                  GLOBAL BASE PROMPT                 │
│  (Organization standards, universal rules, tone)    │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│                  PROJECT PROMPT                     │
│  (Repo conventions, architecture, banned patterns)  │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│                 LANGUAGE PROMPT                     │
│  (Python/JS/C++/Rust specific checks, idioms)       │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│              PATH/TEAM OVERRIDES (optional)         │
│  (/backend, /infra, /ml - specific rules)           │
└─────────────────────────────────────────────────────┘
```

### Example Language Prompt

```yaml
version: "1.0"
id: lang_python
type: language
language: python
extends: global_base

context_injection: |
  ## Python-Specific Review Checklist
  - All functions must have type hints
  - No bare except clauses
  - Use structured logging instead of print()

checks:
  - id: no_bare_except
    pattern: "except:"
    severity: high
    message: "Bare except catches SystemExit and KeyboardInterrupt"
  
  - id: no_eval
    pattern: "eval\\("
    severity: critical
    message: "eval() is a security risk"

file_patterns:
  - "*.py"
  - "*.pyi"
```

### Creating a Project Prompt

Create `prompts/projects/your-project.yaml`:

```yaml
version: "1.0"
id: project_your_project
type: project
extends: global_base

context_injection: |
  ## Project: your-project
  
  ### Architecture
  - Monorepo with backend (Python) and frontend (React)
  - PostgreSQL database, Redis cache
  
  ### Conventions
  - All functions require docstrings
  - No print() in production code
  - Feature flags for new features

path_overrides:
  "/backend/":
    path_prefix: "/backend/"
    extra_rules: |
      - Use dependency injection
      - All endpoints need rate limiting
```

## Development

### Running Tests

```bash
# Run all tests
pdm run pytest

# With coverage report
pdm run pytest --cov=ai_code_reviewer --cov-report=html

# Run specific test file
pdm run pytest tests/unit/test_prompts.py -v

# Run integration tests (requires API keys)
GITLAB_TOKEN=xxx GEMINI_API_KEY=xxx pdm run pytest tests/integration/ -v
```

### Code Quality

```bash
# Formatting
pdm run black src/ tests/
pdm run ruff format src/ tests/

# Linting
pdm run ruff check src/ tests/
pdm run pylint src/ai_code_reviewer

# Type checking
pdm run mypy src/ai_code_reviewer

# Security scan
pdm run bandit -r src/ai_code_reviewer

# Dead code detection
pdm run vulture src/ai_code_reviewer
```

### Project Structure

```
ai-code-reviewer/
├── src/ai_code_reviewer/
│   ├── api/              # FastAPI routes and webhooks
│   ├── cli/              # CLI commands (Click)
│   ├── context/          # Context building and token management
│   ├── llm/              # LLM client abstraction (Gemini, Vertex AI)
│   ├── observability/    # Structured logging, Prometheus metrics
│   ├── platforms/        # GitLab/GitHub integrations
│   │   ├── gitlab/       # GitLab client, webhook parser, publisher
│   │   └── github/       # GitHub integration (Phase 4)
│   ├── prompts/          # Prompt store and Jinja2 assembler
│   ├── review/           # Review orchestration, synthesis
│   ├── schemas/          # Pydantic models (strict mode)
│   ├── security/         # Secret redaction
│   └── storage/          # Database layer (future)
├── prompts/              # Prompt YAML configurations
├── tests/                # Test suite
│   ├── unit/             # Unit tests
│   ├── integration/      # Integration tests
│   └── fixtures/         # Test data
└── docker/               # Docker configuration
```

## Configuration Reference

| Variable | Description | Default |
|----------|-------------|---------|
| `APP_ENV` | Environment (development/production) | `development` |
| `DEBUG` | Enable debug mode | `false` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `HOST` | Server host | `0.0.0.0` |
| `PORT` | Server port | `8000` |
| `GITLAB_URL` | GitLab instance URL | `https://gitlab.com` |
| `GITLAB_TOKEN` | GitLab API token | *required* |
| `GITLAB_WEBHOOK_SECRET` | Webhook verification secret | - |
| `GEMINI_API_KEY` | Google AI API key | *required* |
| `GEMINI_MODEL` | Model for fast reviews | `gemini-1.5-flash` |
| `GEMINI_MODEL_THOROUGH` | Model for thorough reviews | `gemini-1.5-pro` |
| `USE_VERTEX_AI` | Use Vertex AI instead of AI Studio | `false` |
| `VERTEX_PROJECT` | GCP project for Vertex AI | - |
| `VERTEX_LOCATION` | GCP region | `us-central1` |
| `MAX_CONTEXT_TOKENS` | Max context size | `100000` |
| `MAX_RELATED_FILES` | Max related files to include | `20` |
| `REVIEW_TIMEOUT_SECONDS` | Review timeout | `300` |
| `MAX_RETRIES` | Max API retries | `3` |
| `DATABASE_URL` | PostgreSQL connection URL | - |
| `REDIS_URL` | Redis connection URL | - |

## Troubleshooting

### Common Issues

**"GEMINI_API_KEY not configured"**
- Ensure `GEMINI_API_KEY` is set in your `.env` file
- Verify the key is valid at [AI Studio](https://aistudio.google.com/)

**"GitLab API error: 401"**
- Check that `GITLAB_TOKEN` has `api` scope
- Verify the token hasn't expired

**"Rate limit exceeded"**
- The agent automatically retries with exponential backoff
- Consider using Vertex AI for higher rate limits

**Webhook not triggering reviews**
- Verify webhook URL is accessible from GitLab
- Check `GITLAB_WEBHOOK_SECRET` matches
- Ensure "Merge request events" is selected

### Debug Mode

Enable verbose logging:

```bash
DEBUG=true LOG_LEVEL=DEBUG pdm run ai-code-reviewer server
```

## Roadmap

- [x] **Phase 0**: Foundation (schemas, LLM client, prompt system)
- [x] **Phase 1**: GitLab MVP (webhook, review, comments)
- [x] **Phase 2**: Hardening (Vertex AI, rate limiting, observability)
- [ ] **Phase 3**: Advanced features (RAG, architecture analysis)
- [ ] **Phase 4**: GitHub support

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

We welcome contributions! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Quick Contributing Guide

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make changes with tests
4. Run quality checks: `pdm run pytest && pdm run mypy src/`
5. Submit a pull request
