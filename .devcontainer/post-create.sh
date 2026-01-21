#!/bin/bash
# Post-create setup script for GitHub Codespaces
# Runs after the container is created

set -e

echo "🚀 Setting up AI Code Reviewer development environment..."

# Install Python dependencies with PDM
echo "📦 Installing dependencies..."
pdm install --dev

# Create .env file from example if it doesn't exist
if [ ! -f .env ]; then
    echo "📝 Creating .env file from env.example..."
    cp env.example .env
    echo "⚠️  Note: Environment variables are set via Codespaces Secrets"
fi

# Install pre-commit hooks
echo "🔧 Installing pre-commit hooks..."
pdm run pre-commit install

# Wait for PostgreSQL to be ready
echo "⏳ Waiting for PostgreSQL..."
until pg_isready -h db -U postgres -q; do
    sleep 1
done
echo "✅ PostgreSQL is ready"

# Wait for Redis to be ready
echo "⏳ Waiting for Redis..."
until redis-cli -h redis ping > /dev/null 2>&1; do
    sleep 1
done
echo "✅ Redis is ready"

# Run database migrations (uncomment when migrations are set up)
# echo "🗄️ Running database migrations..."
# pdm run alembic upgrade head

echo ""
echo "✨ Development environment is ready!"
echo ""
echo "📚 Quick Commands:"
echo "   pdm run ai-code-reviewer server     - Start the API server"
echo "   pdm run pytest                      - Run tests"
echo "   pdm run pytest --cov                - Run tests with coverage"
echo "   pdm run pre-commit run --all-files  - Run all linters"
echo "   pdm run mypy src/ai_code_reviewer   - Type check"
echo ""
echo "🌐 The API will be available at http://localhost:8000"
echo "📖 API docs at http://localhost:8000/docs"
echo ""
