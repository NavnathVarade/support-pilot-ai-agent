export type Role = 'CUSTOMER' | 'SUPPORT_AGENT' | 'ADMIN'
export interface Me { id: string; email: string; full_name: string; role: Role; phone: string | null; company: string | null; tenant_name: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface OrderItem { product_name: string; sku: string; quantity: number; unit_price: string }
export interface Order { id: string; customer_id: string; number: string; status: string; total: string; currency: string; tracking_number: string | null; placed_at: string; delivered_at: string | null; items: OrderItem[] }
export interface Customer { id: string; full_name: string; email: string; phone: string | null; company: string | null; created_at: string }
export interface CustomerDetail extends Customer { orders: Order[]; ticket_count: number; conversation_count: number }
export interface Ticket { id: string; number: string; subject: string; description: string; status: string; priority: string; escalated: boolean; customer_id: string; customer_name: string; assignee_id: string | null; assignee_name: string | null; conversation_id: string | null; created_at: string; updated_at: string }
export interface Note { id: string; body: string; author_name: string; created_at: string }
export interface TicketDetail extends Ticket { notes: Note[] }
export interface Citation { index: number; document_id: string; chunk_id: string; title: string; page: number | null; score: number; snippet: string }
export interface Message { id: string; role: 'CUSTOMER' | 'ASSISTANT' | 'AGENT'; content: string; citations: Citation[]; meta: Record<string, unknown>; created_at: string }
export interface Conversation { id: string; title: string; status: 'ACTIVE' | 'HANDOFF' | 'CLOSED'; customer_id: string; customer_name: string; created_at: string; updated_at: string }
export interface Doc { id: string; title: string; filename: string; extension: string; size_bytes: number; status: 'PENDING' | 'PROCESSING' | 'READY' | 'FAILED'; error: string | null; chunk_count: number; created_at: string; updated_at: string }
export interface Approval { id: string; number: string; action: 'REFUND' | 'CANCEL_ORDER' | 'UPDATE_ACCOUNT'; target: string; payload: Record<string, unknown>; status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED'; customer_id: string; customer_name: string; conversation_id: string; approver_name: string | null; decided_at: string | null; rejection_reason: string | null; expires_at: string; executed_at: string | null; completed_at: string | null; result: string | null; created_at: string }
export interface AgentEvent { id: string; conversation_id: string | null; run_id: string; kind: string; name: string; status: string; latency_ms: number; data: Record<string, unknown>; created_at: string }
export interface AuditLog { id: string; actor_id: string | null; action: string; entity_type: string; entity_id: string; data: Record<string, unknown>; created_at: string }
export interface Staff { id: string; email: string; full_name: string; role: Role; is_active: boolean }
export interface Settings { assistant_name: string; refund_window_days: number; approval_expiry_hours: number }
export interface Overview { customers: number; open_tickets: number; conversations: number; handoffs: number; messages: number; pending_approvals: number; documents_ready: number; documents_failed: number }
export interface TicketStats { by_status: Record<string, number>; by_priority: Record<string, number>; created_per_day: { date: string; count: number }[]; avg_resolution_hours: number | null }
export interface AgentStats { runs: number; avg_latency_ms: number | null; p95_latency_ms: number | null; input_tokens: number; output_tokens: number; by_intent: Record<string, number>; by_status: Record<string, number>; tools: { name: string; ok: number; denied: number; error: number }[] }
export interface SystemStatus { environment: string; ai_provider: string; chat_model: string; embedding_model: string; hybrid_retrieval: boolean; reranker: string; langfuse: boolean; smtp: boolean; pgvector: string | null }
