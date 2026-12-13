"""Router API Chatbot AI (`/api/v1/chat/*`) — phân vùng sở hữu của AI Dev."""

from __future__ import annotations

import re
from time import perf_counter

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.booking_assistant import BookingAssistant
from app.ai.ollama_client import OllamaClient, OllamaError
from app.ai.prompts import (
    build_chat_messages,
    build_fallback_reply,
    build_system_prompt,
)
from app.ai.rag_retriever import RagContext, RagRetriever
from app.ai.schemas import (
    ChatHealthResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    ChatSessionCreateRequest,
    ChatSessionCreateResponse,
    DishCard,
    KnowledgeSourceItem,
    LoadedModelMemory,
    RagPreviewResponse,
)
from app.core.database import get_db
from app.core.timezone import now_gmt7
from app.models.ai_models import ChatMessage, ChatSession
from app.models.core_models import User

# router.py tự động gắn prefix="/api/v1" khi router này có prefix="/chat"
router = APIRouter(prefix="/chat")

_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.-]*\d){8,10}(?!\d)")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def get_ollama_client() -> OllamaClient:
    """Dependency cung cấp OllamaClient cho các endpoint `/api/v1/chat/*`."""
    return OllamaClient()


def get_rag_retriever() -> RagRetriever:
    """Dependency cung cấp RagRetriever truy xuất PostgreSQL realtime."""
    return RagRetriever()


def get_booking_assistant() -> BookingAssistant:
    """Dependency cung cấp BookingAssistant slot-filling & tra cứu bàn trống read-only FR-05."""
    return BookingAssistant()


def _mask_basic_pii(text: str) -> str:
    """Che SĐT và email trước khi gửi Ollama và lưu `chat_messages.masked_content`."""
    masked = _EMAIL_PATTERN.sub("[MASKED_EMAIL]", text)
    return _PHONE_PATTERN.sub("[MASKED_PHONE]", masked)


def _suggested_actions_for_context(rag_context: RagContext) -> list[str]:
    if rag_context.dishes:
        return ["Xem thực đơn", "Đặt bàn ngay"]
    return ["Xem thực đơn", "Đặt bàn theo khung giờ"]


@router.get(
    "/health",
    response_model=ChatHealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ChatHealthResponse,
            "description": "Ollama chưa kết nối được hoặc chưa sẵn sàng model",
        }
    },
    summary="Kiểm tra kết nối máy chủ Ollama và model AI sẵn sàng",
)
async def chat_health_check(
    client: OllamaClient = Depends(get_ollama_client),
) -> ChatHealthResponse | JSONResponse:
    """Trả về HTTP 200 khi Ollama sẵn sàng phục vụ, hoặc 503 kèm `is_fallback=true` khi gián đoạn."""
    health = await client.check_health()
    payload = ChatHealthResponse(
        status=health.status,  # type: ignore[arg-type]
        ollama_reachable=health.ollama_reachable,
        ollama_base_url=health.ollama_base_url,
        ollama_version=health.ollama_version,
        configured_model=health.configured_model,
        fallback_model=health.fallback_model,
        active_model=health.active_model,
        model_ready=health.model_ready,
        fallback_model_ready=health.fallback_model_ready,
        is_fallback=health.is_fallback,
        available_models=health.available_models,
        loaded_models=[LoadedModelMemory(**item) for item in health.loaded_models],
        latency_ms=health.latency_ms,
        timestamp=now_gmt7(),
        detail=health.detail,
    )
    if health.status != "ok":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )
    return payload


@router.post(
    "/sessions",
    response_model=ChatSessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo phiên hội thoại Chatbot AI mới",
)
def create_chat_session(
    payload: ChatSessionCreateRequest = Body(
        default_factory=ChatSessionCreateRequest
    ),
    db: Session = Depends(get_db),
) -> ChatSessionCreateResponse | JSONResponse:
    """Tạo bản ghi `chat_sessions` (hỗ trợ cả khách vãng lai và khách đã đăng nhập)."""
    if payload.user_id is not None and db.get(User, payload.user_id) is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "error": {
                    "code": "USER_NOT_FOUND",
                    "message": "Tài khoản người dùng không tồn tại.",
                    "retryable": False,
                }
            },
        )

    session = ChatSession(
        user_id=payload.user_id,
        context_json={"channel": payload.channel, "locale": payload.locale},
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionCreateResponse(
        session_id=session.id,
        created_at=session.created_at,
        expires_at=session.expires_at,
    )


@router.get(
    "/rag-preview",
    response_model=RagPreviewResponse,
    summary="Xem trước dữ liệu RAG realtime (món Đang bán + knowledge_docs + System Prompt)",
)
def preview_rag_context(
    q: str = Query(
        ...,
        min_length=1,
        max_length=500,
        description="Câu hỏi tiếng Việt cần truy xuất thử từ PostgreSQL",
        examples=["Có món chay nào giá dưới 100k không?"],
    ),
    max_dishes: int = Query(default=4, ge=1, le=8),
    max_docs: int = Query(default=4, ge=1, le=8),
    db: Session = Depends(get_db),
    retriever: RagRetriever = Depends(get_rag_retriever),
) -> RagPreviewResponse:
    """Endpoint phục vụ QA/Swagger kiểm tra RAG realtime không cần gọi tới LLM."""
    rag_context = retriever.retrieve(
        db, q, max_dishes=max_dishes, max_docs=max_docs
    )
    cards = [DishCard(**card) for card in retriever.build_dish_cards(rag_context.dishes)]
    docs = [
        KnowledgeSourceItem(id=doc.id, category=doc.category, title=doc.title)
        for doc in rag_context.knowledge_docs
    ]
    return RagPreviewResponse(
        query=q,
        has_menu_intent=rag_context.has_menu_intent,
        budget_min_vnd=rag_context.budget_min_vnd,
        budget_max_vnd=rag_context.budget_max_vnd,
        dish_cards=cards,
        knowledge_docs=docs,
        system_prompt_preview=build_system_prompt(rag_context),
    )


@router.post(
    "/messages",
    response_model=ChatMessageResponse,
    summary="Gửi tin nhắn Chatbot AI (RAG realtime + Ollama + trả JSON kèm dish_cards[])",
)
async def send_chat_message(
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
    retriever: RagRetriever = Depends(get_rag_retriever),
    booking_assistant: BookingAssistant = Depends(get_booking_assistant),
) -> ChatMessageResponse | JSONResponse:
    """Truy xuất RAG realtime từ PostgreSQL, slot-filling đặt bàn FR-05, gọi Ollama và lưu log chat."""
    started = perf_counter()

    if payload.session_id is not None:
        session = db.get(ChatSession, payload.session_id)
        if session is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "error": {
                        "code": "SESSION_NOT_FOUND",
                        "message": "Phiên hội thoại không tồn tại hoặc đã hết hạn.",
                        "retryable": False,
                    }
                },
            )
    else:
        session = ChatSession(context_json={"channel": "web", "locale": "vi-VN"})
        db.add(session)
        db.flush()

    raw_user_text = payload.message.strip()
    masked_user_text = _mask_basic_pii(raw_user_text)

    # Kiểm tra & xử lý luồng đặt bàn qua chat (`FR-14`, gọi read-only `FR-05`)
    booking_result = booking_assistant.handle_turn(
        db,
        masked_user_text,
        session_context=session.context_json,
        is_authenticated=(session.user_id is not None),
        pii_was_masked=(masked_user_text != raw_user_text),
    )
    if booking_result.handled:
        session.context_json = {
            **(session.context_json or {}),
            "booking_slots": booking_result.slots.to_dict(),
        }
        latency_ms = int(round((perf_counter() - started) * 1000.0))
        used_model = "booking-assistant-v1"
        suggested_actions = list(booking_result.suggested_actions)

        user_msg = ChatMessage(
            session_id=session.id,
            sender="user",
            masked_content=masked_user_text,
            is_fallback=False,
        )
        assistant_msg = ChatMessage(
            session_id=session.id,
            sender="assistant",
            masked_content=booking_result.reply,
            response_meta_json={
                "dish_cards": [],
                "knowledge_sources": [],
                "booking_prefill_url": booking_result.booking_prefill_url,
                "booking_status": booking_result.status,
                "booking_slots": booking_result.slots.to_dict(),
                "suggested_actions": suggested_actions,
                "model": used_model,
            },
            is_fallback=False,
            latency_ms=latency_ms,
        )
        db.add_all([user_msg, assistant_msg])
        db.commit()
        db.refresh(assistant_msg)

        return ChatMessageResponse(
            session_id=session.id,
            message_id=assistant_msg.id,
            reply=booking_result.reply,
            is_ai_assistant=True,
            is_fallback=False,
            dish_cards=[],
            knowledge_sources=[],
            booking_prefill_url=booking_result.booking_prefill_url,
            suggested_actions=suggested_actions,
            model=used_model,
            latency_ms=latency_ms,
            timestamp=now_gmt7(),
        )

    # Nạp tối đa 6 tin nhắn gần nhất trong phiên trước khi thêm lượt mới
    previous_rows = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.id.desc())
            .limit(6)
        ).all()
    )
    history = [
        {"role": row.sender, "content": row.masked_content}
        for row in reversed(previous_rows)
    ]

    rag_context = retriever.retrieve(
        db,
        masked_user_text,
        max_dishes=payload.max_dishes,
        max_docs=payload.max_docs,
    )
    dish_cards_raw = retriever.build_dish_cards(rag_context.dishes)
    dish_cards = [DishCard(**card) for card in dish_cards_raw]
    knowledge_sources = [
        KnowledgeSourceItem(id=doc.id, category=doc.category, title=doc.title)
        for doc in rag_context.knowledge_docs
    ]
    suggested_actions = _suggested_actions_for_context(rag_context)

    messages_for_llm = build_chat_messages(
        masked_user_text,
        rag_context,
        history=history,
    )

    is_fallback = False
    used_model = client.settings.ollama_model
    try:
        llm_result = await client.chat(messages_for_llm)
        used_model = llm_result.model
        if llm_result.content:
            reply_text = llm_result.content
            latency_ms = int(round(llm_result.latency_ms))
        else:
            reply_text = build_fallback_reply(rag_context)
            is_fallback = True
            latency_ms = int(round((perf_counter() - started) * 1000.0))
    except OllamaError:
        reply_text = build_fallback_reply(rag_context)
        is_fallback = True
        latency_ms = int(round((perf_counter() - started) * 1000.0))

    user_msg = ChatMessage(
        session_id=session.id,
        sender="user",
        masked_content=masked_user_text,
        is_fallback=False,
    )
    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        masked_content=reply_text,
        response_meta_json={
            "dish_cards": dish_cards_raw,
            "knowledge_sources": [s.model_dump() for s in knowledge_sources],
            "suggested_actions": suggested_actions,
            "model": used_model,
        },
        is_fallback=is_fallback,
        latency_ms=latency_ms,
    )
    db.add_all([user_msg, assistant_msg])
    db.commit()
    db.refresh(assistant_msg)

    return ChatMessageResponse(
        session_id=session.id,
        message_id=assistant_msg.id,
        reply=reply_text,
        is_ai_assistant=True,
        is_fallback=is_fallback,
        dish_cards=dish_cards,
        knowledge_sources=knowledge_sources,
        booking_prefill_url=None,
        suggested_actions=suggested_actions,
        model=used_model,
        latency_ms=latency_ms,
        timestamp=now_gmt7(),
    )
