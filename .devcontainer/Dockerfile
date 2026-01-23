# AI Code Reviewer - Development Container
# Uses Python 3.13 with PDM for dependency management

FROM mcr.microsoft.com/devcontainers/python:1-3.13-bookworm

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    PDM_CHECK_UPDATE=false \
    PDM_USE_VENV=in-project

# Install system dependencies
# Remove Yarn repo with expired GPG key (not needed for this Python project)
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    postgresql-client \
    redis-tools \
    shellcheck \
    && rm -rf /var/lib/apt/lists/*

# Install PDM
RUN pip install --upgrade pip && pip install pdm

# Create workspace directory
WORKDIR /workspace

# Set up vscode user permissions
USER vscode
