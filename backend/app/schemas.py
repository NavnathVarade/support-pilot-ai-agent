import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.db import models as m

T = TypeVar("T")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


# Auth
class RegisterIn(In):
    email: EmailStr
    password: Password
    full_name: Name
    tenant_slug: str | None = Field(None, max_length=64)


class LoginIn(In):
    email: EmailStr
    password: Password


class ResetRequestIn(In):
    email: EmailStr


class ResetConfirmIn(In):
    token: str = Field(max_length=200)
    password: Password


class ProfileIn(In):
    full_name: Name | None = None
    phone: str | None = Field(None, max_length=40)
    company: str | None = Field(None, max_length=200)


class UserOut(Out):
    id: uuid.UUID
    email: str
    full_name: str
    role: m.Role
    is_active: bool = True
    created_at: datetime


class MeOut(UserOut):
    phone: str | None = None
    company: str | None = None
    tenant_name: str = ""


class SessionOut(BaseModel):
    user: MeOut
    csrf_token: str


class StaffIn(In):
    email: EmailStr
    password: Password
    full_name: Name
    role: Literal["SUPPORT_AGENT", "ADMIN"]


class UserUpdateIn(In):
    is_active: bool


# Customers and orders
class CustomerOut(Out):
    id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    company: str | None
    created_at: datetime


class OrderItemOut(Out):
    product_name: str
    sku: str
    quantity: int
    unit_price: Decimal


class OrderOut(Out):
    id: uuid.UUID
    customer_id: uuid.UUID
    number: str
    status: m.OrderStatus
    total: Decimal
    currency: str
    tracking_number: str | None
    placed_at: datetime
    delivered_at: datetime | None
    items: list[OrderItemOut]


class CustomerDetailOut(CustomerOut):
    orders: list[OrderOut]
    ticket_count: int
    conversation_count: int


# Tickets
class TicketIn(In):
    subject: Name
    description: Body
    priority: m.TicketPriority = m.TicketPriority.MEDIUM
    customer_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None


class TicketPatch(In):
    status: m.TicketStatus | None = None
    priority: m.TicketPriority | None = None
    assignee_id: uuid.UUID | None = None
    escalated: bool | None = None


class NoteIn(In):
    body: Body


class NoteOut(Out):
    id: uuid.UUID
    body: str
    author_name: str
    created_at: datetime


class TicketOut(Out):
    id: uuid.UUID
    number: str
    subject: str
    description: str
    status: m.TicketStatus
    priority: m.TicketPriority
    escalated: bool
    customer_id: uuid.UUID
    customer_name: str
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    conversation_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TicketDetailOut(TicketOut):
    notes: list[NoteOut] = []  # staff only


# Conversations
class ConversationIn(In):
    title: Name | None = None


class ConversationOut(Out):
    id: uuid.UUID
    title: str
    status: m.ConversationStatus
    customer_id: uuid.UUID
    customer_name: str = ""
    created_at: datetime
    updated_at: datetime


class MessageIn(In):
    content: Body
    client_message_id: uuid.UUID | None = None


class MessageOut(Out):
    id: uuid.UUID
    role: m.MessageRole
    content: str
    citations: list[Any]
    meta: dict[str, Any]
    created_at: datetime


class SendResult(BaseModel):
    user_message: MessageOut
    reply: MessageOut | None


class HandoffIn(In):
    reason: str = Field("Customer asked for a human", max_length=500)


class ConversationStatusIn(In):
    status: Literal["ACTIVE", "CLOSED"]


# Knowledge
class DocumentOut(Out):
    id: uuid.UUID
    title: str
    filename: str
    extension: str
    size_bytes: int
    status: m.DocumentStatus
    error: str | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class ChunkOut(Out):
    id: uuid.UUID
    position: int
    page: int | None
    content: str
    token_count: int


class DocumentDetailOut(DocumentOut):
    chunks: list[ChunkOut]


class SearchIn(In):
    query: Body
    top_k: int = Field(4, ge=1, le=20)


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    page: int | None
    score: float
    snippet: str


# Approvals
class ApprovalOut(Out):
    id: uuid.UUID
    number: str
    action: m.ActionType
    target: str
    payload: dict[str, Any]
    status: m.ApprovalStatus
    customer_id: uuid.UUID
    customer_name: str
    conversation_id: uuid.UUID
    approver_id: uuid.UUID | None
    approver_name: str | None = None
    decided_at: datetime | None
    rejection_reason: str | None
    expires_at: datetime
    executed_at: datetime | None
    completed_at: datetime | None
    result: str | None
    created_at: datetime


class RejectIn(In):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


# Admin
class SettingsOut(BaseModel):
    assistant_name: str = "SupportPilot"
    refund_window_days: int = 30
    approval_expiry_hours: int = 72


class SettingsIn(In):
    assistant_name: Name | None = None
    refund_window_days: int | None = Field(None, ge=0, le=365)
    approval_expiry_hours: int | None = Field(None, ge=1, le=720)


class AgentEventOut(Out):
    id: uuid.UUID
    conversation_id: uuid.UUID | None
    run_id: str
    kind: str
    name: str
    status: str
    latency_ms: int
    data: dict[str, Any]
    created_at: datetime


class AuditOut(Out):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str
    data: dict[str, Any]
    created_at: datetime
