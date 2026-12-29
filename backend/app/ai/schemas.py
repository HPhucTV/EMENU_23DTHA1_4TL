"""Pydantic v2 schemas cho Chatbot AI: Health, Sessions, RAG Preview & Messages (`/api/v1/chat/*`)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class LoadedModelMemory(BaseModel):
    """Thông tin model đang nạp trên bộ nhớ từ endpoint `/api/ps` của Ollama."""

    name: str = Field(examples=["gemma3:4b"])
    size_mb: float = Field(ge=0, examples=[2754.96])
    size_vram_mb: float = Field(ge=0, examples=[0.0])
    processor: str = Field(examples=["CPU"])


class ChatHealthResponse(BaseModel):
    """Schema phản hồi cho `GET /api/v1/chat/health`."""

    status: Literal["ok", "degraded", "unavailable"] = Field(
        description="ok khi Ollama sẵn sàng và có ít nhất model chính hoặc dự phòng"
    )
    service: str = "emenu-ai-chatbot"
    ollama_reachable: bool
    ollama_base_url: str = Field(examples=["http://localhost:11434"])
    ollama_version: str | None = Field(default=None, examples=["0.40.18"])
    configured_model: str = Field(examples=["gemma3:4b"])
    fallback_model: str = Field(examples=["llama3.1:8b"])
    active_model: str | None = Field(default=None, examples=["gemma3:4b"])
    model_ready: bool
    fallback_model_ready: bool
    is_fallback: bool = Field(
        description="True khi AI chưa sẵn sàng để Front-end kích hoạt fallback UI"
    )
    available_models: list[str] = Field(default_factory=list)
    loaded_models: list[LoadedModelMemory] = Field(default_factory=list)
    latency_ms: float = Field(ge=0, examples=[12.4])
    timestamp: datetime
    detail: str


class DishCard(BaseModel):
    """Thẻ món ăn trả về kèm câu trả lời Chatbot AI để gắn nút `Thêm vào đơn`."""

    id: int
    code: str | None = None
    name: str
    category: str
    price: int = Field(gt=0, description="Đơn giá niêm yết VNĐ")
    price_formatted: str = Field(examples=["185.000 ₫"])
    currency: Literal["VND"] = "VND"
    image_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    status: Literal["available"] = "available"


class KnowledgeSourceItem(BaseModel):
    """Tài liệu tri thức RAG (`knowledge_docs`) được truy xuất cho lượt hỏi."""

    id: int
    category: str
    title: str


class ChatSessionCreateRequest(BaseModel):
    """Payload khởi tạo phiên hội thoại Chatbot mới."""

    user_id: int | None = Field(default=None, ge=1)
    channel: Literal["web", "mobile"] = "web"
    locale: str = Field(default="vi-VN", max_length=20)


class ChatSessionCreateResponse(BaseModel):
    """Kết quả khởi tạo phiên hội thoại Chatbot (`chat_sessions`)."""

    session_id: UUID
    user_id: int | None = None
    created_at: datetime
    expires_at: datetime


class ChatSessionDetailResponse(BaseModel):
    """Thông tin chi tiết một phiên hội thoại Chatbot AI (`GET /api/v1/chat/sessions/{session_id}`)."""

    session_id: UUID
    user_id: int | None = None
    channel: str = "web"
    locale: str = "vi-VN"
    booking_slots: dict[str, Any] | None = None
    message_count: int = Field(ge=0)
    is_expired: bool = False
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class ChatMessageHistoryItem(BaseModel):
    """Một tin nhắn đã che PII trong lịch sử hội thoại (`GET /api/v1/chat/sessions/{session_id}/messages`)."""

    id: int
    sender: Literal["user", "assistant"]
    content: str
    feedback: Literal["helpful", "unhelpful"] | None = None
    feedback_note: str | None = None
    is_fallback: bool = False
    fallback_reason: str | None = None
    pii_masked: bool = False
    guardrail_status: Literal["passed", "warned", "blocked"] | None = None
    guardrail_category: str | None = None
    dish_cards: list[DishCard] = Field(default_factory=list)
    knowledge_sources: list[KnowledgeSourceItem] = Field(default_factory=list)
    booking_prefill_url: str | None = None
    suggested_actions: list[str] = Field(default_factory=list)
    has_sufficient_data: bool = True
    needs_staff_contact: bool = False
    model: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class ChatSessionMessagesResponse(BaseModel):
    """Danh sách lịch sử tin nhắn theo phiên để khôi phục khung chat Web/Mobile."""

    session_id: UUID
    user_id: int | None = None
    is_expired: bool = False
    booking_slots: dict[str, Any] | None = None
    created_at: datetime
    expires_at: datetime
    total_messages: int = Field(ge=0)
    messages: list[ChatMessageHistoryItem] = Field(default_factory=list)


class ChatFeedbackRequest(BaseModel):
    """Payload đánh giá phản hồi của Trợ lý AI (`POST /api/v1/chat/messages/{message_id}/feedback`)."""

    feedback: Literal["helpful", "unhelpful"]
    session_id: UUID | None = Field(
        default=None,
        description="Tùy chọn: xác thực tin nhắn thuộc phiên chat tương ứng",
    )
    note: str | None = Field(
        default=None,
        max_length=300,
        description="Góp ý ngắn tùy chọn (tự động che PII trước khi lưu)",
    )


class ChatFeedbackResponse(BaseModel):
    """Kết quả lưu đánh giá `helpful` / `unhelpful` vào bảng `chat_messages`."""

    message_id: int
    session_id: UUID
    feedback: Literal["helpful", "unhelpful"]
    note: str | None = None
    updated_at: datetime


class ChatMessageRequest(BaseModel):
    """Payload gửi tin nhắn tới `POST /api/v1/chat/messages`."""

    session_id: UUID | None = Field(
        default=None,
        description="Để null ở tin nhắn đầu tiên để hệ thống tự tạo session mới",
    )
    message: str = Field(
        examples=["Nhà hàng có món chay nào giá dưới 100 nghìn không?"],
        json_schema_extra={"minLength": 1, "maxLength": 1000},
    )
    max_dishes: int = Field(default=4, ge=1, le=8)
    max_docs: int = Field(default=4, ge=1, le=8)

    @field_validator("message")
    @classmethod
    def validate_message_length_and_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Vui lòng nhập nội dung tin nhắn.")
        if len(value) > 1000:
            raise ValueError("Tin nhắn không được vượt quá 1000 ký tự.")
        return value


class ChatMessageResponse(BaseModel):
    """Response JSON chuẩn Chat API Contract kèm `dish_cards[]` qua Swagger."""

    session_id: UUID
    message_id: int
    reply: str
    is_ai_assistant: bool = True
    is_fallback: bool = False
    fallback_reason: str | None = None
    pii_masked: bool = False
    guardrail_status: Literal["passed", "warned", "blocked"] = "passed"
    guardrail_category: str | None = None
    dish_cards: list[DishCard] = Field(default_factory=list)
    knowledge_sources: list[KnowledgeSourceItem] = Field(default_factory=list)
    booking_prefill_url: str | None = None
    suggested_actions: list[str] = Field(default_factory=list)
    has_sufficient_data: bool = True
    needs_staff_contact: bool = False
    model: str
    latency_ms: int = Field(ge=0)
    timestamp: datetime


class RagPreviewResponse(BaseModel):
    """Kết quả kiểm tra nhanh bộ truy xuất RAG realtime từ PostgreSQL."""

    query: str
    has_menu_intent: bool
    budget_min_vnd: int | None = None
    budget_max_vnd: int | None = None
    guest_count: int | None = None
    budget_per_person: bool = False
    group_total_budget_vnd: int | None = None
    suggested_total_vnd: int | None = None
    requested_tags: list[str] = Field(default_factory=list)
    has_sufficient_data: bool = True
    needs_staff_contact: bool = False
    unavailable_mentioned_dishes: list[str] = Field(default_factory=list)
    dish_cards: list[DishCard] = Field(default_factory=list)
    knowledge_docs: list[KnowledgeSourceItem] = Field(default_factory=list)
    system_prompt_preview: str
