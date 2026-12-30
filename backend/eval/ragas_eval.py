"""Scores the samples exported by run_eval.py with RAGAS.

    python -m venv .venv-ragas && .venv-ragas/bin/pip install -r eval/requirements-ragas.txt
    .venv-ragas/bin/python eval/ragas_eval.py

Offline (no API key): NonLLMContextPrecisionWithReference and NonLLMContextRecall compare retrieved passages
with the stored reference passages by string similarity.
With OPENAI_API_KEY set: also Faithfulness (LLM judge) over the answers.
This file does not import the application, so RAGAS' dependency pins stay isolated.
"""

import asyncio
import json
import os
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
from ragas.dataset_schema import SingleTurnSample  # noqa: E402
from ragas.metrics import NonLLMContextPrecisionWithReference, NonLLMContextRecall  # noqa: E402

RESULTS = Path(__file__).parent / "results"


async def score(metric, sample):
    return await metric.single_turn_ascore(sample)


async def main() -> None:
    rows = json.loads((RESULTS / "ragas_samples.json").read_text())
    rows = [r for r in rows if r["reference_contexts"]]
    precision, recall = NonLLMContextPrecisionWithReference(), NonLLMContextRecall()
    out = {"samples": len(rows), "metrics": {}}
    p, r = [], []
    for row in rows:
        sample = SingleTurnSample(
            user_input=row["user_input"],
            retrieved_contexts=row["retrieved_contexts"],
            reference_contexts=row["reference_contexts"],
        )
        p.append(await score(precision, sample))
        r.append(await score(recall, sample))
    out["metrics"]["non_llm_context_precision"] = round(sum(p) / len(p), 3)
    out["metrics"]["non_llm_context_recall"] = round(sum(r) / len(r), 3)

    if os.environ.get("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics import Faithfulness

        judge = LangchainLLMWrapper(ChatOpenAI(model=os.environ.get("RAGAS_JUDGE_MODEL", "gpt-6-luna")))
        faithfulness = Faithfulness(llm=judge)
        scores = [
            await score(
                faithfulness,
                SingleTurnSample(
                    user_input=x["user_input"], response=x["response"], retrieved_contexts=x["retrieved_contexts"]
                ),
            )
            for x in rows
        ]
        out["metrics"]["faithfulness_llm_judged"] = round(sum(scores) / len(scores), 3)
    else:
        out["note"] = "OPENAI_API_KEY not set: LLM-judged metrics (faithfulness) were not run."
    (RESULTS / "ragas.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


asyncio.run(main())
