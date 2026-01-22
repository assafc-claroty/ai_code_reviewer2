"""Unit tests for GoogleGenAIClient."""

import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from pydantic import BaseModel

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    GenerationConfig,
    GenerationResult,
    ModelError,
    OutputTruncatedError,
    RateLimitError,
    TextGenerationResult,
)
from ai_code_reviewer.llm.client import GoogleGenAIClient
from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptParameters


class SampleOutput(BaseModel):
    message: str
    count: int


@pytest.fixture
def sample_prompt() -> AssembledPrompt:
    return AssembledPrompt(
        system_prompt="You are a helpful assistant.",
        user_prompt="What is 2 + 2?",
        parameters=PromptParameters(),
        prompt_versions={"base": "1.0"},
    )


@pytest.fixture
def mock_response() -> Mock:
    response = Mock()
    response.text = json.dumps({"message": "Hello", "count": 42})
    response.usage_metadata.prompt_token_count = 100
    response.usage_metadata.candidates_token_count = 50
    response.usage_metadata.total_token_count = 150
    candidate = Mock()
    candidate.finish_reason.name = "STOP"
    response.candidates = [candidate]
    return response


@pytest.fixture
def mock_genai_client() -> MagicMock:
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock()
    mock_client.aio.models.generate_content_stream = AsyncMock()
    mock_client.aio.models.count_tokens = AsyncMock()
    return mock_client


class TestGoogleGenAIClientInit:
    def test_google_ai_studio_requires_api_key(self) -> None:
        with pytest.raises(ValueError, match="api_key is required"):
            GoogleGenAIClient(model_name="gemini-2.5-flash")

    def test_vertex_ai_requires_project(self) -> None:
        with pytest.raises(ValueError, match="project is required"):
            GoogleGenAIClient(model_name="gemini-2.5-flash", vertexai=True)

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_google_ai_studio_initialization(self, mock_client_class: Mock) -> None:
        client = GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            api_key="test-api-key",
        )

        assert client.model_name == "gemini-2.5-flash"
        assert client._vertexai is False
        mock_client_class.assert_called_once_with(api_key="test-api-key")

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_vertex_ai_initialization(self, mock_client_class: Mock) -> None:
        client = GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            vertexai=True,
            project="test-project",
            location="us-east1",
        )

        assert client.model_name == "gemini-2.5-flash"
        assert client._vertexai is True
        mock_client_class.assert_called_once_with(
            vertexai=True, project="test-project", location="us-east1"
        )

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_default_location_for_vertex_ai(self, mock_client_class: Mock) -> None:
        GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            vertexai=True,
            project="test-project",
        )

        mock_client_class.assert_called_once_with(
            vertexai=True, project="test-project", location="us-central1"
        )

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_custom_default_config(self, _mock_client_class: Mock) -> None:
        custom_config = GenerationConfig(temperature=0.5, max_output_tokens=1000)
        client = GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            api_key="test-key",
            default_config=custom_config,
        )

        assert client._default_config == custom_config


class TestGoogleGenAIClientBuildContents:
    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_contents(self, _mock_client: Mock, sample_prompt: AssembledPrompt) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        contents = client._build_contents(sample_prompt)

        assert "You are a helpful assistant." in contents
        assert "What is 2 + 2?" in contents
        assert contents == "You are a helpful assistant.\n\nWhat is 2 + 2?"


class TestGoogleGenAIClientBuildGenerationConfig:
    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_generation_config_basic(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig(
            temperature=0.7,
            max_output_tokens=2000,
            top_p=0.9,
        )

        gen_config = client._build_generation_config(config)

        assert gen_config.temperature == 0.7
        assert gen_config.max_output_tokens == 2000
        assert gen_config.top_p == 0.9

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_generation_config_with_top_k(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig(top_k=40)

        gen_config = client._build_generation_config(config)

        assert gen_config.top_k == 40

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_generation_config_without_top_k(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig(top_k=None)

        gen_config = client._build_generation_config(config)

        assert not hasattr(gen_config, "top_k") or gen_config.top_k is None

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_generation_config_with_json_mime_type(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig()

        gen_config = client._build_generation_config(config, response_mime_type="application/json")

        assert gen_config.response_mime_type == "application/json"

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_build_generation_config_with_schema(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig()

        gen_config = client._build_generation_config(config, response_schema=SampleOutput)

        assert gen_config.response_schema == SampleOutput


class TestGoogleGenAIClientGenerate:
    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_success(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_response: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.return_value = mock_response

        client = GoogleGenAIClient(model_name="gemini-2.5-flash", api_key="test-key")
        result = await client.generate(sample_prompt, SampleOutput)

        assert isinstance(result, GenerationResult)
        assert result.content.message == "Hello"
        assert result.content.count == 42
        assert result.model == "gemini-2.5-flash"
        assert result.finish_reason == "STOP"
        assert result.usage.input_tokens == 100
        assert result.usage.output_tokens == 50

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_uses_prompt_parameters(
        self,
        mock_client_class: Mock,
        mock_response: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.return_value = mock_response

        prompt = AssembledPrompt(
            system_prompt="System",
            user_prompt="User",
            parameters=PromptParameters(temperature=0.8, max_output_tokens=5000),
            prompt_versions={},
        )

        client = GoogleGenAIClient(model_name="test", api_key="key")
        await client.generate(prompt, SampleOutput)

        call_args = mock_genai_client.aio.models.generate_content.call_args
        config = call_args.kwargs["config"]
        assert config.temperature == 0.8
        assert config.max_output_tokens == 5000

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_with_explicit_config(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_response: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.return_value = mock_response

        client = GoogleGenAIClient(model_name="test", api_key="key")
        explicit_config = GenerationConfig(temperature=0.3)
        await client.generate(sample_prompt, SampleOutput, config=explicit_config)

        call_args = mock_genai_client.aio.models.generate_content.call_args
        config = call_args.kwargs["config"]
        assert config.temperature == 0.3

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_handles_rate_limit_error(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.side_effect = Exception("Rate limit exceeded")

        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(RateLimitError):
            await client.generate(sample_prompt, SampleOutput)

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_handles_context_length_error(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.side_effect = Exception("Context too long")

        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(ContextLengthError):
            await client.generate(sample_prompt, SampleOutput)

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_handles_generic_error(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.side_effect = Exception("Unknown error")

        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(ModelError):
            await client.generate(sample_prompt, SampleOutput)


class TestGoogleGenAIClientCheckFinishReason:
    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_check_finish_reason_stop_is_ok(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        # Should not raise
        client._check_finish_reason("STOP", "some output")
        client._check_finish_reason("stop", "some output")
        client._check_finish_reason("end_turn", "some output")

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_check_finish_reason_max_tokens_raises(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(OutputTruncatedError) as exc_info:
            client._check_finish_reason("MAX_TOKENS", "truncated output")

        assert exc_info.value.finish_reason == "MAX_TOKENS"
        assert exc_info.value.raw_output == "truncated output"
        assert exc_info.value.model == "test"

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_check_finish_reason_length_raises(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(OutputTruncatedError):
            client._check_finish_reason("LENGTH", "truncated output")

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_check_finish_reason_lowercase_variants(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(OutputTruncatedError):
            client._check_finish_reason("max_tokens", "truncated output")

        with pytest.raises(OutputTruncatedError):
            client._check_finish_reason("length", "truncated output")

    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_check_finish_reason_unknown_logs_warning(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="test", api_key="key")
        # Should not raise, just log warning
        client._check_finish_reason("UNKNOWN_REASON", "some output")


class TestGoogleGenAIClientGenerateText:
    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_text_success(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_response = Mock()
        mock_response.text = "The answer is 4."
        mock_response.usage_metadata.prompt_token_count = 50
        mock_response.usage_metadata.candidates_token_count = 10
        mock_response.usage_metadata.total_token_count = 60
        candidate = Mock()
        candidate.finish_reason.name = "STOP"
        mock_response.candidates = [candidate]

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.return_value = mock_response

        client = GoogleGenAIClient(model_name="test", api_key="key")
        result = await client.generate_text(sample_prompt)

        assert isinstance(result, TextGenerationResult)
        assert result.content == "The answer is 4."
        assert result.raw_text == "The answer is 4."
        assert result.finish_reason == "STOP"

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_text_with_config(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_response = Mock()
        mock_response.text = "Output"
        mock_response.usage_metadata.prompt_token_count = 10
        mock_response.usage_metadata.candidates_token_count = 5
        mock_response.usage_metadata.total_token_count = 15
        candidate = Mock()
        candidate.finish_reason.name = "STOP"
        mock_response.candidates = [candidate]

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.return_value = mock_response

        client = GoogleGenAIClient(model_name="test", api_key="key")
        config = GenerationConfig(temperature=0.9)
        await client.generate_text(sample_prompt, config=config)

        call_args = mock_genai_client.aio.models.generate_content.call_args
        gen_config = call_args.kwargs["config"]
        assert gen_config.temperature == 0.9

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_text_handles_error(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content.side_effect = Exception("API error")

        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(ModelError):
            await client.generate_text(sample_prompt)


class TestGoogleGenAIClientGenerateStreaming:
    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_streaming_success(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        async def mock_stream() -> AsyncIterator[Mock]:
            chunks = [Mock(text="Hello"), Mock(text=" "), Mock(text="World")]
            for chunk in chunks:
                yield chunk

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content_stream.return_value = mock_stream()

        client = GoogleGenAIClient(model_name="test", api_key="key")

        chunks = []
        async for chunk in client.generate_streaming(sample_prompt):
            chunks.append(chunk)

        assert chunks == ["Hello", " ", "World"]

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_streaming_skips_empty_chunks(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        async def mock_stream() -> AsyncIterator[Mock]:
            chunks = [Mock(text="Hello"), Mock(text=""), Mock(text=None), Mock(text="World")]
            for chunk in chunks:
                yield chunk

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content_stream.return_value = mock_stream()

        client = GoogleGenAIClient(model_name="test", api_key="key")

        chunks = []
        async for chunk in client.generate_streaming(sample_prompt):
            chunks.append(chunk)

        assert chunks == ["Hello", "World"]

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_generate_streaming_handles_error(
        self,
        mock_client_class: Mock,
        sample_prompt: AssembledPrompt,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.generate_content_stream.side_effect = Exception("Stream error")

        client = GoogleGenAIClient(model_name="test", api_key="key")

        with pytest.raises(ModelError):
            async for _ in client.generate_streaming(sample_prompt):
                pass


class TestGoogleGenAIClientCountTokens:
    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_count_tokens_success(
        self,
        mock_client_class: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_result = Mock()
        mock_result.total_tokens = 42

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.count_tokens.return_value = mock_result

        client = GoogleGenAIClient(model_name="test", api_key="key")
        count = await client.count_tokens("Hello, world!")

        assert count == 42
        mock_genai_client.aio.models.count_tokens.assert_called_once_with(
            model="test", contents="Hello, world!"
        )

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_count_tokens_fallback_on_error(
        self,
        mock_client_class: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.count_tokens.side_effect = Exception("API error")

        client = GoogleGenAIClient(model_name="test", api_key="key")
        text = "Hello, world!"  # 13 characters -> 13 // 4 = 3
        count = await client.count_tokens(text)

        assert count == len(text) // 4

    @pytest.mark.asyncio
    @patch("ai_code_reviewer.llm.client.genai.Client")
    async def test_count_tokens_handles_none_result(
        self,
        mock_client_class: Mock,
        mock_genai_client: MagicMock,
    ) -> None:
        mock_result = Mock()
        mock_result.total_tokens = None

        mock_client_class.return_value = mock_genai_client
        mock_genai_client.aio.models.count_tokens.return_value = mock_result

        client = GoogleGenAIClient(model_name="test", api_key="key")
        count = await client.count_tokens("Hello")

        assert count == 0


class TestGoogleGenAIClientModelName:
    @patch("ai_code_reviewer.llm.client.genai.Client")
    def test_model_name_property(self, _mock_client: Mock) -> None:
        client = GoogleGenAIClient(model_name="gemini-2.5-pro", api_key="key")
        assert client.model_name == "gemini-2.5-pro"
