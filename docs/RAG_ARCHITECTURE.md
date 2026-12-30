# RAG architecture

Built from maintained libraries; nothing here reimplements tokenization, splitting, embedding or vector search (ADR-0006, ADR-0011).

| Concern | Choice |
|---|---|
| Tokenizer | `tiktoken` `cl100k_base` |
| Splitter | LangChain `RecursiveCharacterTextSplitter.from_tiktoken_encoder` (size 400, overlap 60 tokens; configurable) |
| Embeddings | OpenAI `text-embedding-3-small`, 1536 dimensions, behind `EmbeddingProvider` |
| Vector store | PostgreSQL + pgvector, HNSW (`m=16`, `ef_construction=64`), cosine |
| Keyword leg (optional) | PostgreSQL full text (`tsvector` generated column, GIN) fused with vector rank by reciprocal rank fusion |
| Reranking | `Reranker` interface; `none` by default, `bge` = `BAAI/bge-reranker-base` cross-encoder |
| Parsing | `pypdf`, `python-docx`, UTF-8 text |
| Evaluation | custom metrics + RAGAS |

## Ingestion
```mermaid
flowchart LR
  U[Upload] --> V[validate type, size, signature]
  V --> D{duplicate sha256 in tenant?}
  D -->|yes| X[409]
  D -->|no| F[store file under server-generated name]
  F --> R[row: PENDING]
  R --> P[claim: PROCESSING]
  P --> T[extract + normalize text]
  T --> K[split to token-bounded chunks]
  K --> E[embed in batches of 100]
  E --> W[replace chunks atomically: READY]
  P -. any error .-> FL[FAILED with a safe message]
```
Validation checks the extension allow-list, 10 MB limit, magic bytes (`%PDF-`, DOCX must contain `word/document.xml` and expand to under 50 MB), UTF-8 for text, no NUL bytes, and PDF page limit (500). Scanned PDFs yield no text and are rejected with a clear message. Re-indexing re-runs the same code and replaces chunks in one transaction.

## Retrieval
`retrieve(db, tenant_id, query)`:
1. Embed the query.
2. Top 20 by cosine distance **filtered by `tenant_id`, document `READY` and the current embedding model**, with `hnsw.ef_search=100` (and iterative scan on pgvector ≥ 0.8, so a selective tenant filter still fills the candidate list).
3. If hybrid: top 20 by full-text rank (any query term), fused with reciprocal rank (k=60).
4. Drop candidates below the similarity threshold (provider-specific default: 0.30 OpenAI, 0.09 mock; `RAG_MIN_SCORE` overrides; keyword hits may pass at 70 % of it).
5. Optional rerank, then take top K (default 4).

Short follow-up questions (≤5 words) are prefixed with the previous customer question before retrieval.

## Answering and citations
Retrieved text is numbered and passed to the model inside `<source>` tags with an instruction to answer only from them and cite `[n]`. The call exposes no tools. After generation, `citations.finalize` removes markers that do not refer to a retrieved passage, renumbers the rest in order of appearance and attaches title, page, score and snippet **from the database rows**. No grounded citation (or the model's `INSUFFICIENT_CONTEXT` sentinel) → fixed fallback reply plus escalation offer.

## Tenant isolation
Retrieval always joins on `tenant_id`; documents and chunks of another tenant are unreachable even if their IDs are known (tests: `test_retrieval_never_crosses_tenants`, `test_tenants_are_isolated`). Changing the embedding model hides old chunks until re-indexed (the filter on `embedding_model`).

## Scaling notes
Measured numbers are in `EVALUATION_STRATEGY.md`. If a very large tenant's filtered HNSW search degrades, partition `document_chunks` by tenant or add a partial index per tenant.
