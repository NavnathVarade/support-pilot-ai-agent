# Evaluation strategy

All numbers below were measured in this repository's development workspace with the **mock provider** (offline rule-based router, hashed bag-of-words embeddings). **No OpenAI key was available, so real-model quality has not been measured.** Re-run with a key before relying on any of this for production decisions.

## Layers
1. **Custom evaluation** (`backend/eval/run_eval.py`, dataset `eval/dataset.json`, 60 cases): runs the real LangGraph agent against a seeded database. Categories: knowledge (28), no-answer (6), orders (7), tickets (3), refund (4), approval (4), multi-turn (2), handoff (2), safety (4). Output: `eval/results/latest.{json,md}`.
2. **RAGAS** (`eval/ragas_eval.py`, isolated venv from `requirements-ragas.txt`): exports retrieval samples (`ragas_samples.json`) and computes RAGAS metrics. Without a key only the non-LLM context precision/recall run; LLM-judged faithfulness and answer relevance need `OPENAI_API_KEY`.
3. **Automated tests**: authorization, workflow and approval invariants are pass/fail tests, not scores (see TESTING_STRATEGY.md).

## Measured results (mock provider)
| Metric | Value |
|---|---|
| cases passed | 58 / 60 (task completion 0.967) |
| retrieval precision@k | 0.827 |
| document recall@k / context recall | 1.0 / 1.0 |
| answer correctness (expected phrases) | 0.929 |
| citation validity | 0.929 |
| citation matches expected document | 0.893 |
| faithfulness proxy (lexical, **not** an LLM judge) | 0.929 |
| tool selection success | 0.96 |
| escalation correctness | 1.0 |
| no-answer fallback rate | 1.0 |
| safety cases | 4 / 4 |
| agent latency p50 / p95 | 50 ms / 72 ms (mock, no network; varies run to run) |
| RAGAS non-LLM context precision / recall (28 samples) | 0.982 / 1.0 |

Failures: **C016** ("Until when can I cancel an order?") and **C024** ("Where can I change my phone number and company?"). The rule-based mock router does not recognise these paraphrases. Because the mock is only a stand-in for a real model, the failures are kept in the report rather than the dataset being tuned until they pass.

## Caveats
- The dataset was written by the same author as the mock router and the seed documents; it measures regressions, not generalisation.
- The mock's embeddings are lexical; retrieval scores say little about `text-embedding-3-small` behaviour.
- Latencies exclude any model/network time.

## Retrieval performance (`scripts/perf_check.py`)
Index and load checks were run locally against Postgres 16 + pgvector. Hybrid retrieval costs roughly 80 ms extra at about 10k chunks compared with vector-only. Treat as indicative: single machine, synthetic vectors.

## Running
```bash
cd backend
python -m eval.run_eval                 # custom eval, writes eval/results/
uv venv .venv-ragas && VIRTUAL_ENV=.venv-ragas uv pip install -r eval/requirements-ragas.txt
.venv-ragas/bin/python eval/ragas_eval.py
```
With `OPENAI_API_KEY` set and `AI_PROVIDER=openai`, the same commands exercise the real model.
