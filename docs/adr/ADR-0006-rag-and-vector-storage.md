# ADR-0006: pgvector with HNSW cosine; langchain-text-splitters only

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
RAG needs loading, splitting, embedding, storage, retrieval and citations, using maintained libraries rather than custom infrastructure.

## Problem
Which vector store and which RAG framework?

## Decision
pgvector with an HNSW index (`vector_cosine_ops`). Use `langchain-text-splitters` for chunking; call `pypdf`, `python-docx` and the OpenAI SDK directly. No LlamaIndex or full LangChain retrieval stack: SQLAlchemy already expresses tenant-filtered vector queries in a few lines, and a second framework would duplicate the ORM and LangGraph.

| Option | Type | Strengths | Why not chosen |
|---|---|---|---|
| **pgvector** | OSS extension | Same transactions, backup and tenant filter as business data | chosen |
| Qdrant | OSS / managed | Strong filtered search, scales well | Second datastore |
| Weaviate | OSS / managed | Built-in hybrid search | Second datastore |
| Milvus | OSS / managed | Very large scale | Operationally heavy for this size |
| Pinecone | Managed | No operations | External data processor, cost, no local mode |

| Framework | Use it for | Verdict |
|---|---|---|
| LlamaIndex | Many connectors, advanced retrieval strategies | Not needed for four formats and one store |
| LangChain full stack | Provider wrappers, retrievers | Only splitters used; LangGraph uses langchain-core |
| Haystack | Pipeline-centric RAG | Overlaps with LangGraph |

## Alternatives considered
See table.

## Consequences
Small dependency surface. Optional hybrid retrieval uses PostgreSQL full-text search with reciprocal rank fusion.

## Risks
HNSW with a selective tenant filter can return fewer than K rows. pgvector 0.8+ iterative scans are enabled when available; partition by tenant if this bites.

## References
https://github.com/pgvector/pgvector , https://docs.langchain.com/oss/python/integrations/splitters
