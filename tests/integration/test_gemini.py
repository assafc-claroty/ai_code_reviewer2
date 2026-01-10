"""Integration tests for Gemini client.

These tests require a real Gemini API key.
Set GEMINI_API_KEY environment variable to run.
"""

import os

import pytest

# Skip all tests if Gemini API key not available
pytestmark = pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set",
)


class TestGeminiClientIntegration:
    """Integration tests for Gemini client."""

    @pytest.fixture
    def gemini_client(self):
        """Create Gemini client for integration tests."""
        from ai_code_reviewer.llm.gemini import GeminiClient
        
        return GeminiClient(
            api_key=os.getenv("GEMINI_API_KEY", ""),
            model_name="gemini-1.5-flash",
        )

    @pytest.mark.asyncio
    async def test_generate_text(self, gemini_client) -> None:
        """Test basic text generation."""
        from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptParameters
        
        prompt = AssembledPrompt(
            system_prompt="You are a helpful assistant.",
            user_prompt="Say hello in exactly 3 words.",
            parameters=PromptParameters(temperature=0.1, max_output_tokens=100),
            prompt_versions={},
        )
        
        result = await gemini_client.generate_text(prompt)
        
        assert len(result.content) > 0
        assert result.usage.total_tokens > 0
        assert result.latency_ms > 0

    @pytest.mark.asyncio
    async def test_generate_structured(self, gemini_client) -> None:
        """Test structured JSON generation."""
        from pydantic import BaseModel
        from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptParameters
        
        class SimpleResponse(BaseModel):
            greeting: str
            word_count: int
        
        prompt = AssembledPrompt(
            system_prompt="You are a helpful assistant. Respond with JSON only.",
            user_prompt='Generate a greeting with exactly 3 words. Return {"greeting": "...", "word_count": 3}',
            parameters=PromptParameters(temperature=0.1, max_output_tokens=100),
            prompt_versions={},
        )
        
        result = await gemini_client.generate(prompt, SimpleResponse)
        
        assert isinstance(result.content, SimpleResponse)
        assert len(result.content.greeting) > 0

    @pytest.mark.asyncio
    async def test_count_tokens(self, gemini_client) -> None:
        """Test token counting."""
        text = "Hello, world! This is a test of token counting."
        
        count = await gemini_client.count_tokens(text)
        
        assert count > 0
        assert count < 100  # Should be a small number for this text
