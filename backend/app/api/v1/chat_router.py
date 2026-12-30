"""Router API Chatbot AI (`/api/v1/chat/*`) — phân vùng sở hữu của AI Dev."""

from __future__ import annotations

from time import perf_counter
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Path, Query, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.booking_assistant import BookingAssistant
from app.ai.config import get_ai_settings
from app.ai.guardrails import (
    OUT_OF_SCOPE_TOPIC_REPLY,
    ChatGuardrails,
    SlidingWindowRateLimiter,
)
from app.ai.ollama_client import OllamaClient
from app.ai.pii_masker import PIIMasker
from app.ai.prompts import (
    build_chat_messages,
    build_fallback_reply,
    build_missing_data_reply,
    build_system_prompt,
)
from app.ai.rag_retriever import RagContext, RagRetriever
from app.ai.schemas import (
    ChatFeedbackRequest,
    ChatFeedbackResponse,
    ChatHealthResponse,
    ChatMessageHistoryItem,
    ChatMessageRequest,
    ChatMessageResponse,
    ChatSessionCreateRequest,
    ChatSessionCreateResponse,
    ChatSessionDetailResponse,
    ChatSessionMessagesResponse,
    DishCard,
    KnowledgeSourceItem,
    LoadedModelMemory,
    RagPreviewResponse,
)
from app.core.database import get_db
from app.core.deps import _is_token_revoked, bearer_scheme
from app.core.security import TokenAuthenticationError, decode_access_token
from app.core.timezone import VN_TZ, now_gmt7
from app.models.ai_models import ChatMessage, ChatSession
from app.models.core_models import User

# router.py tự động gắn prefix="/api/v1" khi router này có prefix="/chat"
router = APIRouter(prefix="/chat")

_ai_settings = get_ai_settings()
_default_rate_limiter = SlidingWindowRateLimiter(
    max_requests=_ai_settings.chat_rate_limit_max_requests,
    window_seconds=_ai_settings.chat_rate_limit_window_seconds,
)
_default_client_rate_limiter = SlidingWindowRateLimiter(
    max_requests=_ai_settings.chat_client_rate_limit_max_requests,
    window_seconds=_ai_settings.chat_client_rate_limit_window_seconds,
)


def _extract_client_key(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_hop = forwarded_for.split(",", 1)[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_ollama_client() -> OllamaClient:
    """Dependency cung cấp OllamaClient cho các endpoint `/api/v1/chat/*`."""
    return OllamaClient()


def get_rag_retriever() -> RagRetriever:
    """Dependency cung cấp RagRetriever truy xuất PostgreSQL realtime."""
    return RagRetriever()


def get_pii_masker() -> PIIMasker:
    """Dependency cung cấp PIIMasker che tên/SĐT/email trước khi gửi LLM & lưu DB."""
    return PIIMasker()


def get_guardrails() -> ChatGuardrails:
    """Dependency cung cấp ChatGuardrails lọc câu hỏi y tế/dị ứng, ngoài phạm vi & prompt injection."""
    return ChatGuardrails(max_message_length=get_ai_settings().chat_max_message_length)


def get_booking_assistant() -> BookingAssistant:
    """Dependency cung cấp BookingAssistant slot-filling & tra cứu bàn trống read-only FR-05."""
    return BookingAssistant()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    """Dependency giới hạn tần suất gửi tin nhắn `/api/v1/chat/messages` theo phiên."""
    return _default_rate_limiter


def get_client_rate_limiter() -> SlidingWindowRateLimiter:
    """Dependency giới hạn tần suất gửi tin nhắn `/api/v1/chat/messages` theo client/IP (chống spam tạo phiên ẩn danh)."""
    return _default_client_rate_limiter


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Xác thực Bearer JWT tùy chọn — lỗi token hoặc chưa đăng nhập vẫn cho phép khách vãng lai chat (không trả 401)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        decoded = decode_access_token(credentials.credentials)
    except TokenAuthenticationError:
        return None
    if _is_token_revoked(db, decoded.user_id, decoded.jti, decoded.expires_at):
        return None
    user = db.get(User, decoded.user_id)
    if user is None or not user.is_active:
        return None
    return user


def _is_session_expired(session: ChatSession) -> bool:
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=VN_TZ)
    else:
        expires_at = expires_at.astimezone(VN_TZ)
    return expires_at <= now_gmt7()


def _serialize_history_item(row: ChatMessage) -> ChatMessageHistoryItem:
    meta = row.response_meta_json if isinstance(row.response_meta_json, dict) else {}

    dish_cards: list[DishCard] = []
    for raw_card in meta.get("dish_cards") or []:
        if isinstance(raw_card, dict):
            try:
                dish_cards.append(DishCard(**raw_card))
            except (TypeError, ValueError, ValidationError):
                continue

    knowledge_sources: list[KnowledgeSourceItem] = []
    for raw_doc in meta.get("knowledge_sources") or []:
        if isinstance(raw_doc, dict):
            try:
                knowledge_sources.append(KnowledgeSourceItem(**raw_doc))
            except (TypeError, ValueError, ValidationError):
                continue

    guardrail_meta = meta.get("guardrail") if isinstance(meta.get("guardrail"), dict) else {}
    action = guardrail_meta.get("action")
    guardrail_status: Literal["passed", "warned", "blocked"] | None = None
    if action == "block":
        guardrail_status = "blocked"
    elif action == "warn":
        guardrail_status = "warned"
    elif action == "allow":
        guardrail_status = "passed"

    guardrail_category = (
        guardrail_meta.get("category")
        if action in ("warn", "block") and isinstance(guardrail_meta.get("category"), str)
        else None
    )

    feedback_value: Literal["helpful", "unhelpful"] | None = (
        row.feedback if row.feedback in ("helpful", "unhelpful") else None
    )

    return ChatMessageHistoryItem(
        id=row.id,
        sender="user" if row.sender == "user" else "assistant",
        content=row.masked_content,
        feedback=feedback_value,
        feedback_note=(
            meta.get("feedback_note") if isinstance(meta.get("feedback_note"), str) else None
        ),
        is_fallback=bool(row.is_fallback),
        fallback_reason=(
            meta.get("fallback_reason")
            if isinstance(meta.get("fallback_reason"), str)
            else None
        ),
        pii_masked=bool(meta.get("pii_masked", False)),
        guardrail_status=guardrail_status,
        guardrail_category=guardrail_category,
        dish_cards=dish_cards,
        knowledge_sources=knowledge_sources,
        booking_prefill_url=(
            meta.get("booking_prefill_url")
            if isinstance(meta.get("booking_prefill_url"), str)
            else None
        ),
        suggested_actions=[
            str(item) for item in (meta.get("suggested_actions") or []) if item
        ],
        has_sufficient_data=bool(meta.get("has_sufficient_data", True)),
        needs_staff_contact=bool(meta.get("needs_staff_contact", False)),
        model=meta.get("model") if isinstance(meta.get("model"), str) else None,
        latency_ms=row.latency_ms,
        created_at=row.created_at,
    )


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
    current_user: User | None = Depends(get_optional_current_user),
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

    resolved_user_id = (
        payload.user_id
        if payload.user_id is not None
        else (current_user.id if current_user is not None else None)
    )
    session = ChatSession(
        user_id=resolved_user_id,
        context_json={"channel": payload.channel, "locale": payload.locale},
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionCreateResponse(
        session_id=session.id,
        user_id=session.user_id,
        created_at=session.created_at,
        expires_at=session.expires_at,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
    summary="Lấy thông tin chi tiết phiên hội thoại Chatbot AI",
)
def get_chat_session_detail(
    session_id: UUID,
    db: Session = Depends(get_db),
) -> ChatSessionDetailResponse | JSONResponse:
    """Trả về siêu dữ liệu phiên chat (`expires_at`, `booking_slots`, số tin nhắn)."""
    session = db.get(ChatSession, session_id)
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

    message_count = int(
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.session_id == session.id
            )
        )
        or 0
    )
    ctx = session.context_json if isinstance(session.context_json, dict) else {}
    return ChatSessionDetailResponse(
        session_id=session.id,
        user_id=session.user_id,
        channel=str(ctx.get("channel") or "web"),
        locale=str(ctx.get("locale") or "vi-VN"),
        booking_slots=(
            ctx.get("booking_slots")
            if isinstance(ctx.get("booking_slots"), dict)
            else None
        ),
        message_count=message_count,
        is_expired=_is_session_expired(session),
        created_at=session.created_at,
        updated_at=session.updated_at,
        expires_at=session.expires_at,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=ChatSessionMessagesResponse,
    summary="Lấy lịch sử tin nhắn đã che PII của một phiên hội thoại",
)
def get_chat_session_messages(
    session_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ChatSessionMessagesResponse | JSONResponse:
    """Khôi phục lịch sử hội thoại trên Web/Mobile kèm `dish_cards[]`, `booking_prefill_url` & `feedback`."""
    session = db.get(ChatSession, session_id)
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

    total_messages = int(
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.session_id == session.id
            )
        )
        or 0
    )
    recent_desc = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        ).all()
    )
    ordered_rows = list(reversed(recent_desc))
    ctx = session.context_json if isinstance(session.context_json, dict) else {}

    return ChatSessionMessagesResponse(
        session_id=session.id,
        user_id=session.user_id,
        is_expired=_is_session_expired(session),
        booking_slots=(
            ctx.get("booking_slots")
            if isinstance(ctx.get("booking_slots"), dict)
            else None
        ),
        created_at=session.created_at,
        expires_at=session.expires_at,
        total_messages=total_messages,
        messages=[_serialize_history_item(row) for row in ordered_rows],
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
    pii_masker: PIIMasker = Depends(get_pii_masker),
) -> RagPreviewResponse:
    """Endpoint phục vụ QA/Swagger kiểm tra RAG realtime không cần gọi tới LLM."""
    masked_query = pii_masker.mask_text(q).masked_text
    rag_context = retriever.retrieve(
        db, masked_query, max_dishes=max_dishes, max_docs=max_docs
    )
    cards = [DishCard(**card) for card in retriever.build_dish_cards(rag_context.dishes)]
    docs = [
        KnowledgeSourceItem(id=doc.id, category=doc.category, title=doc.title)
        for doc in rag_context.knowledge_docs
    ]
    return RagPreviewResponse(
        query=masked_query,
        has_menu_intent=rag_context.has_menu_intent,
        budget_min_vnd=rag_context.budget_min_vnd,
        budget_max_vnd=rag_context.budget_max_vnd,
        guest_count=rag_context.guest_count,
        budget_per_person=rag_context.budget_per_person,
        group_total_budget_vnd=rag_context.group_total_budget_vnd,
        suggested_total_vnd=rag_context.suggested_total_vnd,
        requested_tags=list(rag_context.requested_tags),
        has_sufficient_data=not rag_context.missing_data,
        needs_staff_contact=rag_context.missing_data,
        unavailable_mentioned_dishes=list(rag_context.unavailable_mentioned_dishes),
        dish_cards=cards,
        knowledge_docs=docs,
        system_prompt_preview=build_system_prompt(rag_context),
    )


@router.post(
    "/messages",
    response_model=ChatMessageResponse,
    summary="Gửi tin nhắn Chatbot AI (PII Masker + Guardrails + Đặt bàn FR-05 + RAG + Ollama)",
)
async def send_chat_message(
    payload: ChatMessageRequest,
    request: Request,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
    retriever: RagRetriever = Depends(get_rag_retriever),
    pii_masker: PIIMasker = Depends(get_pii_masker),
    guardrails: ChatGuardrails = Depends(get_guardrails),
    booking_assistant: BookingAssistant = Depends(get_booking_assistant),
    rate_limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    client_rate_limiter: SlidingWindowRateLimiter = Depends(get_client_rate_limiter),
    current_user: User | None = Depends(get_optional_current_user),
) -> ChatMessageResponse | JSONResponse:
    """Che PII, lọc Guardrails, điều phối đặt bàn FR-05, truy xuất RAG realtime & gọi Ollama."""
    started = perf_counter()

    client_key = f"client:{_extract_client_key(request)}"
    if not client_rate_limiter.allow(client_key):
        retry_after = client_rate_limiter.retry_after_seconds(client_key)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            content={
                "error": {
                    "code": "RATE_LIMITED",
                    "message": "Bạn gửi tin nhắn quá nhanh. Vui lòng chờ một lát rồi thử lại nhé.",
                    "retryable": True,
                    "retry_after_seconds": retry_after,
                }
            },
        )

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
        if _is_session_expired(session):
            return JSONResponse(
                status_code=status.HTTP_410_GONE,
                content={
                    "error": {
                        "code": "SESSION_EXPIRED",
                        "message": "Phiên hội thoại đã hết hạn. Vui lòng tạo phiên trò chuyện mới.",
                        "retryable": False,
                    }
                },
            )
        if session.user_id is None and current_user is not None:
            session.user_id = current_user.id
    else:
        session = ChatSession(
            user_id=(current_user.id if current_user is not None else None),
            context_json={"channel": "web", "locale": "vi-VN"},
        )
        db.add(session)
        db.flush()

    session_rate_key = f"session:{session.id}"
    if not rate_limiter.allow(session_rate_key):
        retry_after = rate_limiter.retry_after_seconds(session_rate_key)
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            content={
                "error": {
                    "code": "RATE_LIMITED",
                    "message": "Bạn gửi tin nhắn quá nhanh. Vui lòng chờ một lát rồi thử lại nhé.",
                    "retryable": True,
                    "retry_after_seconds": retry_after,
                }
            },
        )

    known_names: list[str] | None = None
    if session.user_id is not None:
        session_user = db.get(User, session.user_id)
        if session_user and session_user.full_name:
            known_names = [session_user.full_name]

    # 1. Che sạch PII (Tên, SĐT 0x/+84, Email) TRƯỚC khi xử lý tiếp & lưu DB
    raw_user_text = payload.message.strip()
    pii_result = pii_masker.mask_text(raw_user_text, known_names=known_names)
    masked_user_text = pii_result.masked_text

    # 2. Đánh giá Guardrails đầu vào (y tế/dị ứng, ngoài phạm vi, prompt injection)
    guardrail_decision = guardrails.evaluate_input(
        masked_user_text,
        raw_length=len(payload.message),
    )

    if guardrail_decision.action == "block":
        reply_text = guardrail_decision.safe_reply or OUT_OF_SCOPE_TOPIC_REPLY
        suggested_actions = list(
            guardrail_decision.suggested_actions or ("Xem thực đơn", "Đặt bàn ngay")
        )
        latency_ms = int(round((perf_counter() - started) * 1000.0))
        used_model = "guardrails-v1"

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
                "dish_cards": [],
                "knowledge_sources": [],
                "suggested_actions": suggested_actions,
                "needs_staff_contact": guardrail_decision.requires_medical_disclaimer,
                "model": used_model,
                "pii_masked": pii_result.has_pii,
                "pii_types": list(pii_result.detected_types),
                "guardrail": {
                    "action": guardrail_decision.action,
                    "category": guardrail_decision.category,
                    "reasons": list(guardrail_decision.reasons),
                    "matched_terms": list(guardrail_decision.matched_terms),
                    "violations": [],
                },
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
            reply=reply_text,
            is_ai_assistant=True,
            is_fallback=False,
            pii_masked=pii_result.has_pii,
            guardrail_status="blocked",
            guardrail_category=guardrail_decision.category,
            dish_cards=[],
            knowledge_sources=[],
            booking_prefill_url=None,
            suggested_actions=suggested_actions,
            needs_staff_contact=guardrail_decision.requires_medical_disclaimer,
            model=used_model,
            latency_ms=latency_ms,
            timestamp=now_gmt7(),
        )

    # 3. Kiểm tra & xử lý luồng đặt bàn qua chat (`FR-14`, gọi read-only `FR-05`)
    booking_result = booking_assistant.handle_turn(
        db,
        masked_user_text,
        session_context=session.context_json,
        is_authenticated=(session.user_id is not None),
        pii_was_masked=pii_result.has_pii,
    )
    if booking_result.handled:
        session.context_json = {
            **(session.context_json or {}),
            "booking_slots": booking_result.slots.to_dict(),
        }
        output_check = guardrails.enforce_output(
            booking_result.reply,
            input_decision=guardrail_decision,
            pii_masker=pii_masker,
        )
        reply_text = output_check.reply
        any_pii_masked = pii_result.has_pii or output_check.pii_masked
        guardrail_status = "warned" if guardrail_decision.action == "warn" else "passed"
        guardrail_category = (
            guardrail_decision.category if guardrail_decision.action == "warn" else None
        )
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
            masked_content=reply_text,
            response_meta_json={
                "dish_cards": [],
                "knowledge_sources": [],
                "booking_prefill_url": booking_result.booking_prefill_url,
                "booking_status": booking_result.status,
                "booking_slots": booking_result.slots.to_dict(),
                "suggested_actions": suggested_actions,
                "needs_staff_contact": guardrail_decision.requires_medical_disclaimer,
                "model": used_model,
                "pii_masked": any_pii_masked,
                "pii_types": list(pii_result.detected_types),
                "guardrail": {
                    "action": guardrail_decision.action,
                    "category": guardrail_decision.category,
                    "reasons": list(guardrail_decision.reasons),
                    "matched_terms": list(guardrail_decision.matched_terms),
                    "violations": list(output_check.violations),
                },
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
            reply=reply_text,
            is_ai_assistant=True,
            is_fallback=False,
            pii_masked=any_pii_masked,
            guardrail_status=guardrail_status,
            guardrail_category=guardrail_category,
            dish_cards=[],
            knowledge_sources=[],
            booking_prefill_url=booking_result.booking_prefill_url,
            suggested_actions=suggested_actions,
            needs_staff_contact=guardrail_decision.requires_medical_disclaimer,
            model=used_model,
            latency_ms=latency_ms,
            timestamp=now_gmt7(),
        )

    # 4. Nạp tối đa 6 tin nhắn gần nhất (đã che PII) trong phiên cho RAG + Ollama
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
    suggested_actions = (
        list(guardrail_decision.suggested_actions)
        if guardrail_decision.suggested_actions
        else _suggested_actions_for_context(rag_context)
    )

    # 4b. Khi hệ thống thiếu dữ liệu (tiện ích chưa xác thực / không có món khớp) -> không gọi LLM để tránh bịa tin (US-30 AC 3)
    if rag_context.missing_data:
        reply_text = build_missing_data_reply(rag_context)
        if guardrail_decision.requires_medical_disclaimer:
            output_check = guardrails.enforce_output(
                reply_text,
                input_decision=guardrail_decision,
                pii_masker=pii_masker,
            )
            reply_text = output_check.reply
        hotline = rag_context.staff_hotline or "028-0000-1988"
        missing_actions = [
            f"Liên hệ nhân viên ({hotline})",
            "Xem thực đơn",
            "Đặt bàn ngay",
        ]
        latency_ms = int(round((perf_counter() - started) * 1000.0))
        used_model = "rag-missing-data-v1"
        guardrail_status = "warned" if guardrail_decision.action == "warn" else "passed"
        guardrail_category = (
            guardrail_decision.category if guardrail_decision.action == "warn" else None
        )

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
                "dish_cards": [],
                "knowledge_sources": [s.model_dump() for s in knowledge_sources],
                "suggested_actions": missing_actions,
                "has_sufficient_data": False,
                "needs_staff_contact": True,
                "missing_data_reason": rag_context.missing_data_reason,
                "model": used_model,
                "pii_masked": pii_result.has_pii,
                "pii_types": list(pii_result.detected_types),
                "guardrail": {
                    "action": guardrail_decision.action,
                    "category": guardrail_decision.category,
                    "reasons": list(guardrail_decision.reasons),
                    "matched_terms": list(guardrail_decision.matched_terms),
                    "violations": [],
                },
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
            reply=reply_text,
            is_ai_assistant=True,
            is_fallback=False,
            pii_masked=pii_result.has_pii,
            guardrail_status=guardrail_status,
            guardrail_category=guardrail_category,
            dish_cards=[],
            knowledge_sources=knowledge_sources,
            booking_prefill_url=None,
            suggested_actions=missing_actions,
            has_sufficient_data=False,
            needs_staff_contact=True,
            model=used_model,
            latency_ms=latency_ms,
            timestamp=now_gmt7(),
        )

    extra_instruction = (
        "Khách có đề cập dị ứng thực phẩm hoặc tình trạng sức khỏe; "
        "tuyệt đối không cam kết an toàn y tế và luôn nhắc khách trao đổi trực tiếp với nhân viên nhà hàng."
        if guardrail_decision.requires_medical_disclaimer
        else None
    )

    messages_for_llm = build_chat_messages(
        masked_user_text,
        rag_context,
        history=history,
        extra_instruction=extra_instruction,
    )
    messages_for_llm, extra_pii_found = pii_masker.mask_messages(
        messages_for_llm,
        known_names=known_names,
    )

    safe_res = await client.chat_with_fallback(
        messages_for_llm,
        fallback_reply=build_fallback_reply(rag_context),
    )
    used_model = safe_res.model
    is_fallback = safe_res.is_fallback
    fallback_reason = safe_res.fallback_reason
    raw_reply_text = (
        build_fallback_reply(rag_context, fallback_reason=fallback_reason)
        if is_fallback
        else safe_res.content
    )
    latency_ms = int(round(safe_res.latency_ms))

    # 5. Hậu kiểm đầu ra LLM (chống cam kết y tế, bịa xác nhận đặt bàn, mã món, sai giá/ngân sách, CJK, PII sót)
    output_check = guardrails.enforce_output(
        raw_reply_text,
        input_decision=guardrail_decision,
        pii_masker=pii_masker,
        rag_context=None if is_fallback else rag_context,
    )
    reply_text = output_check.reply
    any_pii_masked = pii_result.has_pii or extra_pii_found or output_check.pii_masked
    guardrail_status = "warned" if guardrail_decision.action == "warn" else "passed"
    guardrail_category = (
        guardrail_decision.category if guardrail_decision.action == "warn" else None
    )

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
            "has_sufficient_data": True,
            "needs_staff_contact": guardrail_decision.requires_medical_disclaimer,
            "model": used_model,
            "fallback_reason": fallback_reason,
            "pii_masked": any_pii_masked,
            "pii_types": list(pii_result.detected_types),
            "guardrail": {
                "action": guardrail_decision.action,
                "category": guardrail_decision.category,
                "reasons": list(guardrail_decision.reasons),
                "matched_terms": list(guardrail_decision.matched_terms),
                "violations": list(output_check.violations),
            },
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
        fallback_reason=fallback_reason,
        pii_masked=any_pii_masked,
        guardrail_status=guardrail_status,
        guardrail_category=guardrail_category,
        dish_cards=dish_cards,
        knowledge_sources=knowledge_sources,
        booking_prefill_url=None,
        suggested_actions=suggested_actions,
        has_sufficient_data=True,
        needs_staff_contact=guardrail_decision.requires_medical_disclaimer,
        model=used_model,
        latency_ms=latency_ms,
        timestamp=now_gmt7(),
    )


@router.post(
    "/messages/{message_id}/feedback",
    response_model=ChatFeedbackResponse,
    summary="Gửi đánh giá Hữu ích / Không hữu ích cho phản hồi của Trợ lý AI",
)
def submit_chat_message_feedback(
    message_id: int = Path(..., ge=1),
    payload: ChatFeedbackRequest = Body(...),
    db: Session = Depends(get_db),
    pii_masker: PIIMasker = Depends(get_pii_masker),
) -> ChatFeedbackResponse | JSONResponse:
    """Lưu đánh giá `helpful` hoặc `unhelpful` vào bảng `chat_messages` (tự che PII nếu có `note`)."""
    msg = db.get(ChatMessage, message_id)
    if msg is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "error": {
                    "code": "MESSAGE_NOT_FOUND",
                    "message": "Không tìm thấy tin nhắn cần đánh giá.",
                    "retryable": False,
                }
            },
        )

    if payload.session_id is not None and msg.session_id != payload.session_id:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "error": {
                    "code": "MESSAGE_SESSION_MISMATCH",
                    "message": "Tin nhắn không thuộc phiên hội thoại đã cung cấp.",
                    "retryable": False,
                }
            },
        )

    if msg.sender != "assistant":
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": {
                    "code": "INVALID_FEEDBACK_TARGET",
                    "message": "Chỉ có thể đánh giá tin nhắn phản hồi từ trợ lý AI.",
                    "retryable": False,
                }
            },
        )

    masked_note: str | None = None
    if payload.note is not None:
        cleaned_note = payload.note.strip()
        if cleaned_note:
            masked_note = pii_masker.mask_text(cleaned_note).masked_text

    updated_at = now_gmt7()
    msg.feedback = payload.feedback
    meta = dict(msg.response_meta_json or {}) if isinstance(msg.response_meta_json, dict) else {}
    if masked_note is not None:
        meta["feedback_note"] = masked_note
    else:
        meta.pop("feedback_note", None)
    meta["feedback_updated_at"] = updated_at.isoformat()
    msg.response_meta_json = meta

    db.commit()
    db.refresh(msg)

    return ChatFeedbackResponse(
        message_id=msg.id,
        session_id=msg.session_id,
        feedback=payload.feedback,
        note=masked_note,
        updated_at=updated_at,
    )
