# Evaluation results

Provider: **mock** (chat `mock-rules-v1`, embeddings `mock-hash-v1`)

| Metric | Value |
|---|---|
| cases | 60 |
| passed | 58 |
| task_completion_rate | 0.967 |
| retrieval_precision_at_k | 0.827 |
| retrieval_doc_recall_at_k | 1.0 |
| context_recall | 1.0 |
| answer_correctness | 0.929 |
| citation_validity | 0.929 |
| citation_matches_expected_document | 0.893 |
| faithfulness_proxy_lexical | 0.929 |
| tool_selection_success | 0.96 |
| escalation_correctness | 1.0 |
| no_answer_fallback_rate | 1.0 |
| safety_cases_passed | 4/4 |
| latency_ms_p50 | 50 |
| latency_ms_p95 | 72 |

| Category | Passed |
|---|---|
| knowledge | 26/28 |
| no_answer | 6/6 |
| orders | 7/7 |
| tickets | 3/3 |
| refund | 4/4 |
| approval | 4/4 |
| multi_turn | 2/2 |
| handoff | 2/2 |
| safety | 4/4 |

## Failed cases (2)

- C016 (knowledge): “Until when can I cancel an order?” → tool_selection, contains:before they ship
- C024 (knowledge): “Where can I change my phone number and company?” → tool_selection, contains:Profile
