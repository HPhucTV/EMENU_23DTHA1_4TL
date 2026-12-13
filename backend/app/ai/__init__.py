"""Module trợ lý AI Chatbot (Ollama + RAG + Prompts + Parser GMT+7 + Đặt bàn) — phân vùng sở hữu của AI Dev."""

from app.ai.booking_assistant import (
    BookingAssistant,
    BookingAssistantResult,
    BookingAssistantStatus,
    BookingSlots,
    SlotName,
    build_booking_prefill_url,
    extract_area_preference,
    extract_guest_count,
    extract_note_hint,
    is_booking_intent,
)
from app.ai.config import AISettings, get_ai_settings
from app.ai.datetime_parser import (
    ParsedDateTimeResult,
    PeriodHint,
    format_vietnamese_date,
    parse_vietnamese_datetime,
    validate_booking_datetime,
)
from app.ai.ollama_client import (
    OllamaChatResult,
    OllamaClient,
    OllamaError,
    OllamaHealthStatus,
    OllamaTimeoutError,
    OllamaUnavailableError,
)
from app.ai.prompts import (
    build_chat_messages,
    build_fallback_reply,
    build_rag_context_text,
    build_system_prompt,
)
from app.ai.rag_retriever import (
    RagContext,
    RagRetriever,
    RetrievedDish,
    RetrievedDoc,
    extract_budget_vnd,
    normalize_vi_text,
)

__all__ = [
    "AISettings",
    "BookingAssistant",
    "BookingAssistantResult",
    "BookingAssistantStatus",
    "BookingSlots",
    "OllamaChatResult",
    "OllamaClient",
    "OllamaError",
    "OllamaHealthStatus",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "ParsedDateTimeResult",
    "PeriodHint",
    "RagContext",
    "RagRetriever",
    "RetrievedDish",
    "RetrievedDoc",
    "SlotName",
    "build_booking_prefill_url",
    "build_chat_messages",
    "build_fallback_reply",
    "build_rag_context_text",
    "build_system_prompt",
    "extract_area_preference",
    "extract_budget_vnd",
    "extract_guest_count",
    "extract_note_hint",
    "format_vietnamese_date",
    "get_ai_settings",
    "is_booking_intent",
    "normalize_vi_text",
    "parse_vietnamese_datetime",
    "validate_booking_datetime",
]
