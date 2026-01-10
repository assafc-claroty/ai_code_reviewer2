"""FastAPI dependencies for dependency injection."""

from collections.abc import AsyncGenerator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from ai_code_reviewer.config import Settings, get_settings
from ai_code_reviewer.llm.gemini import GeminiClient
from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.prompts.store import PromptStore


def get_config() -> Settings:
    """Get application configuration."""
    return get_settings()


ConfigDep = Annotated[Settings, Depends(get_config)]


async def get_gitlab_client(
    config: ConfigDep,
) -> AsyncGenerator[GitLabClient]:
    """Get GitLab API client."""
    client = GitLabClient(
        base_url=config.gitlab_url,
        token=config.gitlab_token.get_secret_value(),
    )
    try:
        yield client
    finally:
        await client.close()


GitLabClientDep = Annotated[GitLabClient, Depends(get_gitlab_client)]


async def get_model_client(
    config: ConfigDep,
) -> AsyncGenerator[GeminiClient]:
    """Get LLM model client."""
    if config.gemini_api_key is None:
        raise ValueError("GEMINI_API_KEY not configured")

    client = GeminiClient(
        api_key=config.gemini_api_key.get_secret_value(),
        model_name=config.gemini_model,
    )
    try:
        yield client
    finally:
        await client.close()


ModelClientDep = Annotated[GeminiClient, Depends(get_model_client)]


@lru_cache
def get_prompt_store(config: Settings | None = None) -> PromptStore:
    """Get prompt store (cached)."""
    if config is None:
        config = get_settings()
    store = PromptStore(config.prompts_dir)
    store.load_all()
    return store


def get_prompt_store_dep(config: ConfigDep) -> PromptStore:
    """Dependency for prompt store."""
    return get_prompt_store(config)


PromptStoreDep = Annotated[PromptStore, Depends(get_prompt_store_dep)]
