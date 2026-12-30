"""Deterministic offline provider for development and tests.

It is rule-based and lexical: it does not understand language. Its purpose is to exercise the real
graph, tools, retrieval and persistence without network access or cost.
"""

import hashlib
import math
import re
from collections.abc import Iterator
from typing import Any

from app.ai.base import INSUFFICIENT, Source, ToolCall, ToolSpec, Usage

STOPWORDS = set(
    [
        "a",
        "about",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "got",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "know",
        "long",
        "many",
        "me",
        "much",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "out",
        "please",
        "should",
        "so",
        "some",
        "tell",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "up",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)
ORDER_RE = re.compile(r"\bORD-\d{3,}\b", re.I)
TICKET_RE = re.compile(r"\bTCK-\d{3,}\b", re.I)
REFERS_BACK = re.compile(r"\b(it|that order|this order|that one|the order|that ticket)\b", re.I)


def terms(text: str) -> list[str]:
    out = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOPWORDS:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if len(word) > len(suffix) + 3 and word.endswith(suffix):
                word = word[: -len(suffix)]
                break
        if len(word) > 4 and word.endswith("e"):
            word = word[:-1]
        out.append(word)
    return out


class MockEmbeddings:
    model = "mock-hash-v1"
    default_min_score = 0.09

    def __init__(self, dimensions: int = 1536):
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        words = terms(text)
        features = [(w, 1.0) for w in words] + [(f"{a} {b}", 0.5) for a, b in zip(words, words[1:], strict=False)]
        counts: dict[str, float] = {}
        for feature, weight in features:
            counts[feature] = counts.get(feature, 0.0) + weight
        vector = [0.0] * self.dimensions
        for feature, count in counts.items():
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += (1 if digest[4] & 1 else -1) * (1 + math.log(count) if count >= 1 else count)
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:  # pgvector cosine distance is undefined for zero vectors
            vector[0], norm = 1.0, 1.0
        return [v / norm for v in vector]


class MockChat:
    name = "mock"
    model = "mock-rules-v1"

    def select_tool(
        self,
        message: str,
        history: list[dict[str, str]],
        tools: list[ToolSpec],
        context: dict[str, Any],
        usage: Usage,
    ) -> ToolCall:
        usage.input_tokens += len(message.split())
        text = message.strip()
        low = text.lower()
        order = m.group(0).upper() if (m := ORDER_RE.search(text)) else None
        ticket = m.group(0).upper() if (m := TICKET_RE.search(text)) else None
        if not order and REFERS_BACK.search(low):
            order = context.get("last_order_number")
        order_args = {"order_number": order} if order else {}

        def has(pattern: str) -> bool:
            return re.search(pattern, low) is not None

        # A bare order number answers an earlier "which order?" question.
        pending = context.get("pending_tool")
        if pending and ORDER_RE.fullmatch(text.rstrip(".!")):
            return ToolCall(pending, {"order_number": text.rstrip(".!").upper()})

        policy_question = has(r"\b(policy|policies|how (do|does|long)|what is|what's|window)\b")
        if has(r"\b(human|real person|representative|live agent|support agent|speak (to|with)|talk (to|with))\b"):
            return ToolCall("request_human_support", {"reason": text[:300]})
        if has(r"\bcancel") and not policy_question and (order or has(r"\border\b")):
            return ToolCall("request_order_cancellation", {**order_args, "reason": text[:300]})
        if has(r"refund|money back"):
            if has(r"\b(eligible|eligibility|qualify|refundable|can i|could i|is it possible)\b") and order:
                return ToolCall("check_refund_eligibility", order_args)
            asks = has(
                r"\b(i want|i need|i'd like|i would like|please|request|process|give me|refund (me|my|order|it))\b"
            )
            if order and (asks or has(r"^refund")):
                return ToolCall("request_refund", {**order_args, "reason": text[:300]})
            if asks and not policy_question:
                return ToolCall("request_refund", {"reason": text[:300]})
        change = re.search(
            r"\b(?:change|update|set) my (name|full name|phone(?: number)?|company)(?: name)? to (.+)", text, re.I
        )
        if change:
            field = change.group(1).lower()
            key = "phone" if field.startswith("phone") else "company" if field == "company" else "full_name"
            return ToolCall("request_account_update", {key: change.group(2).strip(" .!\"'")})
        if has(r"\b(open|create|raise|file|submit|log)\b.*\bticket\b"):
            detail = re.sub(r"^.*?\bticket\b[\s:,-]*(for|about|because|regarding|that)?\s*", "", text, flags=re.I)
            subject = detail or text
            return ToolCall("create_support_ticket", {"subject": subject[:120], "description": text})
        if ticket or has(r"\bmy tickets?\b|ticket status|status of .*ticket"):
            return ToolCall("get_ticket_status", {"ticket_number": ticket} if ticket else {})
        if has(r"order history|my orders|recent orders|all (of )?my orders|have i ordered|list .*orders"):
            return ToolCall("get_order_history")
        if (
            has(r"where('s| is) my (order|package|parcel)|order status|status of (my )?order|\btrack(ing)? (my )?order")
            or order
        ):
            return ToolCall("get_order_status", order_args)
        if has(r"\bmy (account|profile|details|email|phone number|contact)\b|who am i") and not has(
            r"\b(delete|close|reset|password)\b"
        ):
            return ToolCall("get_customer_details")
        if re.fullmatch(r"(hi|hello|hey|good (morning|afternoon|evening)|thanks|thank you|ok|okay|bye)[\s!.]*", low):
            return ToolCall("respond_smalltalk")
        return ToolCall("search_knowledge_base", {"query": text})

    def stream_answer(
        self, question: str, sources: list[Source], history: list[dict[str, str]], usage: Usage
    ) -> Iterator[str]:
        wanted = set(terms(question))
        scored: list[tuple[int, int, int, str]] = []
        for source in sources:
            body = re.sub(r"^#+ .*$", "", source.content, flags=re.M)
            for position, sentence in enumerate(re.split(r"(?<=[.!?])\s+|\n+", body)):
                sentence = sentence.strip(" -*\t")
                overlap = len(wanted & set(terms(sentence)))
                if overlap and len(sentence) > 20:
                    scored.append((-overlap, source.index, position, sentence))
        needed = 1 if len(wanted) <= 2 else 2
        scored.sort()
        if not scored or -scored[0][0] < needed:
            yield INSUFFICIENT
            return
        best = -scored[0][0]
        chosen = [s for s in scored if -s[0] >= max(1, best - 1)][:3]
        answer = " ".join(f"{sentence} [{index}]" for _, index, _, sentence in chosen)
        usage.output_tokens += len(answer.split())
        yield from re.split(r"(?<= )", answer)
