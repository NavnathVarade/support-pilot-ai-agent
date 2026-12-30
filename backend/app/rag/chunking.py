"""Token-aware recursive splitting: LangChain splitter measured with tiktoken."""

from dataclasses import dataclass
from functools import lru_cache

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter

ENCODING = "cl100k_base"  # the tokenizer used by text-embedding-3-*


@dataclass(frozen=True)
class Chunk:
    content: str
    page: int | None
    tokens: int


@lru_cache
def _encoder() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING)


def split(segments: list[tuple[int | None, str]], size: int, overlap: int) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name=ENCODING,
        chunk_size=size,
        chunk_overlap=overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
        keep_separator="end",
        disallowed_special=(),  # documents may legitimately contain "<|endoftext|>"
    )
    return [
        Chunk(piece, page, len(_encoder().encode(piece, disallowed_special=())))
        for page, text in segments
        for piece in splitter.split_text(text)
        if piece.strip()
    ]
