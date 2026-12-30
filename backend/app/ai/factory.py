from functools import lru_cache

from app.ai.base import ChatProvider, EmbeddingProvider
from app.ai.mock import MockChat, MockEmbeddings
from app.ai.openai_provider import OpenAIChat, OpenAIEmbeddings
from app.core.config import get_settings


@lru_cache
def get_chat() -> ChatProvider:
    settings = get_settings()
    return OpenAIChat(settings) if settings.provider_name == "openai" else MockChat()


@lru_cache
def get_embeddings() -> EmbeddingProvider:
    settings = get_settings()
    if settings.provider_name == "openai":
        return OpenAIEmbeddings(settings)
    return MockEmbeddings(settings.embedding_dimensions)
