from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

INSUFFICIENT = "INSUFFICIENT_CONTEXT"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class Source:
    index: int
    title: str
    content: str


class ChatProvider(Protocol):
    name: str
    model: str

    def select_tool(
        self,
        message: str,
        history: list[dict[str, str]],
        tools: list[ToolSpec],
        context: dict[str, Any],
        usage: Usage,
    ) -> ToolCall: ...

    def stream_answer(
        self, question: str, sources: list[Source], history: list[dict[str, str]], usage: Usage
    ) -> Iterator[str]: ...


class EmbeddingProvider(Protocol):
    model: str
    default_min_score: float

    def embed(self, texts: list[str]) -> list[list[float]]: ...
