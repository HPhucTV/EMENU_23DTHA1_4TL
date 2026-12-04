"""Module trợ lý AI Chatbot (Ollama + RAG + Prompts) — phân vùng sở hữu của AI Dev."""

from app.ai.config import AISettings, get_ai_settings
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
    "OllamaChatResult",
    "OllamaClient",
    "OllamaError",
    "OllamaHealthStatus",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "RagContext",
    "RagRetriever",
    "RetrievedDish",
    "RetrievedDoc",
    "build_chat_messages",
    "build_fallback_reply",
    "build_rag_context_text",
    "build_system_prompt",
    "extract_budget_vnd",
    "get_ai_settings",
    "normalize_vi_text",
]
