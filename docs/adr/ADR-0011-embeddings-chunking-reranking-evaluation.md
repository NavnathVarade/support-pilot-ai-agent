# ADR-0011: Embeddings, tokenizer, chunking, reranking and evaluation

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
These choices determine retrieval quality and cost.

## Problem
Which libraries and services, and how are they kept replaceable?

## Decision
- **Embeddings:** OpenAI `text-embedding-3-small` (1536 dimensions) behind `EmbeddingProvider`; a hashed bag-of-words mock for offline use.
- **Tokenizer and chunking:** `tiktoken` (`cl100k_base`) with `RecursiveCharacterTextSplitter.from_tiktoken_encoder`; size and overlap configurable.
- **Reranking:** `Reranker` interface; default no-op; optional `CrossEncoderReranker` for `BAAI/bge-reranker-base` (extra install).
- **Evaluation:** custom metrics always; RAGAS in a separate requirements file (non-LLM context metrics offline, LLM metrics with a key).

## Alternatives considered
- Embeddings: `text-embedding-3-large` (higher cost, 3072 dimensions exceeds the pgvector HNSW `vector` limit of 2000); BGE/E5 local models (no external calls, needs model hosting); Cohere or Voyage (managed).
- Reranking: Cohere Rerank (managed).
- Evaluation: DeepEval, promptfoo, Langfuse evals.

## Consequences
Changing the embedding model requires re-indexing; chunks record the model and retrieval filters on it.

## Risks
RAGAS APIs change between releases; it is pinned and isolated from the application.

## References
https://platform.openai.com/docs/guides/embeddings , https://docs.ragas.io , https://huggingface.co/BAAI/bge-reranker-base
