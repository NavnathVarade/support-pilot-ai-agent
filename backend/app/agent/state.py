from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # Identity is set by the server from the authenticated session; no node reads it from the model.
    tenant_id: str
    customer_id: str
    user_id: str
    conversation_id: str
    message_id: str
    run_id: str

    message: str
    history: list[dict[str, str]]
    context: dict[str, Any]

    tool: str
    arguments: dict[str, Any]
    sources: list[dict[str, Any]]

    reply: str
    citations: list[dict[str, Any]]
    meta: dict[str, Any]
    approval_id: str
    input_tokens: int
    output_tokens: int
