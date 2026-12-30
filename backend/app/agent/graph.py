from functools import lru_cache
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.agent import nodes
from app.agent.state import AgentState
from app.db.session import psycopg_dsn

ROUTES = {
    "search_knowledge_base": "retrieve_knowledge",
    "get_customer_details": "check_customer",
    "get_order_status": "check_order",
    "get_order_history": "check_order",
    "create_support_ticket": "create_ticket",
    "get_ticket_status": "check_ticket",
    "check_refund_eligibility": "check_refund_eligibility",
    "request_refund": "check_refund_eligibility",
    "request_order_cancellation": "prepare_action",
    "request_account_update": "prepare_action",
    "request_human_support": "human_handoff",
    "respond_smalltalk": "generate_response",
    "invalid_arguments": "generate_response",
}


def _route(state: AgentState) -> str:
    return ROUTES[state["tool"]]


def _needs_approval(state: AgentState) -> str:
    # A reply at this point means validation already ended the request.
    return "generate_response" if state.get("reply") else "request_approval"


def _after_request(state: AgentState) -> str:
    return "persist_pending" if state.get("approval_id") else "generate_response"


def build(checkpointer: Any) -> Any:
    graph = StateGraph(AgentState)
    read_retry = RetryPolicy(max_attempts=2, initial_interval=0.2)  # read-only nodes only
    for name in ("retrieve_knowledge", "check_customer", "check_order", "check_ticket"):
        graph.add_node(name, getattr(nodes, name), retry_policy=read_retry)
    for name in (
        "classify_intent",
        "create_ticket",
        "check_refund_eligibility",
        "prepare_action",
        "request_approval",
        "persist_pending",
        "await_approval",
        "execute_action",
        "human_handoff",
        "generate_response",
        "persist_conversation",
    ):
        graph.add_node(name, getattr(nodes, name))

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", _route, sorted(set(ROUTES.values())))
    for name in (
        "retrieve_knowledge",
        "check_customer",
        "check_order",
        "create_ticket",
        "check_ticket",
        "human_handoff",
        "execute_action",
    ):
        graph.add_edge(name, "generate_response" if name != "execute_action" else "persist_conversation")
    for name in ("check_refund_eligibility", "prepare_action"):
        graph.add_conditional_edges(name, _needs_approval, ["generate_response", "request_approval"])
    graph.add_conditional_edges("request_approval", _after_request, ["persist_pending", "generate_response"])
    graph.add_edge("persist_pending", "await_approval")
    graph.add_edge("await_approval", "execute_action")
    graph.add_edge("generate_response", "persist_conversation")
    graph.add_edge("persist_conversation", END)
    return graph.compile(checkpointer=checkpointer)


@lru_cache
def checkpoint_pool() -> ConnectionPool[Any]:
    return ConnectionPool(
        psycopg_dsn(),
        min_size=1,
        max_size=10,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )


@lru_cache
def get_graph() -> Any:
    return build(PostgresSaver(checkpoint_pool()))


def close() -> None:
    if checkpoint_pool.cache_info().currsize:
        checkpoint_pool().close()
    get_graph.cache_clear()
    checkpoint_pool.cache_clear()
