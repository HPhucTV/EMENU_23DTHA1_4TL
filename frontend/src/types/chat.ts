export type ChatFeedbackValue = 'helpful' | 'unhelpful';
export type ChatGuardrailStatus = 'passed' | 'warned' | 'blocked';

export interface LoadedModelMemory {
  name: string;
  size_mb: number;
  size_vram_mb: number;
  processor: string;
}

export interface ChatHealthResponse {
  status: 'ok' | 'degraded' | 'unavailable';
  service: string;
  ollama_reachable: boolean;
  ollama_base_url: string;
  ollama_version: string | null;
  configured_model: string;
  fallback_model: string;
  active_model: string | null;
  model_ready: boolean;
  fallback_model_ready: boolean;
  is_fallback: boolean;
  available_models: string[];
  loaded_models: LoadedModelMemory[];
  latency_ms: number;
  timestamp: string;
  detail: string;
}

export interface ChatDishCard {
  id: number;
  code: string | null;
  name: string;
  category: string;
  price: number;
  price_formatted: string;
  currency: 'VND';
  image_url: string | null;
  tags: string[];
  status: 'available';
}

export interface ChatKnowledgeSource {
  id: number;
  category: string;
  title: string;
}

export interface ChatSessionCreateRequest {
  user_id?: number | null;
  channel?: 'web' | 'mobile';
  locale?: string;
}

export interface ChatSessionCreateResponse {
  session_id: string;
  user_id: number | null;
  created_at: string;
  expires_at: string;
}

export interface ChatSessionDetailResponse {
  session_id: string;
  user_id: number | null;
  channel: string;
  locale: string;
  booking_slots: Record<string, unknown> | null;
  message_count: number;
  is_expired: boolean;
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface ChatMessageHistoryItem {
  id: number;
  sender: 'user' | 'assistant';
  content: string;
  feedback: ChatFeedbackValue | null;
  feedback_note: string | null;
  is_fallback: boolean;
  fallback_reason: string | null;
  pii_masked: boolean;
  guardrail_status: ChatGuardrailStatus | null;
  guardrail_category: string | null;
  dish_cards: ChatDishCard[];
  knowledge_sources: ChatKnowledgeSource[];
  booking_prefill_url: string | null;
  suggested_actions: string[];
  has_sufficient_data?: boolean;
  needs_staff_contact?: boolean;
  model: string | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ChatSessionMessagesResponse {
  session_id: string;
  user_id: number | null;
  is_expired: boolean;
  booking_slots: Record<string, unknown> | null;
  created_at: string;
  expires_at: string;
  total_messages: number;
  messages: ChatMessageHistoryItem[];
}

export interface ChatMessageRequest {
  session_id?: string | null;
  message: string;
  max_dishes?: number;
  max_docs?: number;
}

export interface ChatMessageResponse {
  session_id: string;
  message_id: number;
  reply: string;
  is_ai_assistant: boolean;
  is_fallback: boolean;
  fallback_reason: string | null;
  pii_masked: boolean;
  guardrail_status: ChatGuardrailStatus;
  guardrail_category: string | null;
  dish_cards: ChatDishCard[];
  knowledge_sources: ChatKnowledgeSource[];
  booking_prefill_url: string | null;
  suggested_actions: string[];
  has_sufficient_data?: boolean;
  needs_staff_contact?: boolean;
  model: string;
  latency_ms: number;
  timestamp: string;
}

export interface ChatFeedbackRequest {
  feedback: ChatFeedbackValue;
  session_id?: string | null;
  note?: string | null;
}

export interface ChatFeedbackResponse {
  message_id: number;
  session_id: string;
  feedback: ChatFeedbackValue;
  note: string | null;
  updated_at: string;
}
