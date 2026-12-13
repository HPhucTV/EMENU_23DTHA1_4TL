"""Router API Chatbot AI (`/api/v1/chat/*`) — phân vùng sở hữu của AI Dev."""

from __future__ import annotations

from time import perf_counter

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.booking_assistant import BookingAssistant
from app.ai.guardrails import ChatGuardrails, OUT_OF_SCOPE_TOPIC_REPLY
from app.ai.ollama_client import OllamaClient, OllamaError
from app.ai.pii_masker import PIIMasker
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
    return ChatGuardrails()


def get_booking_assistant() -> BookingAssistant:
    """Dependency cung cấp BookingAssistant slot-filling & tra cứu bàn trống read-only FR-05."""
    return BookingAssistant()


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
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
    retriever: RagRetriever = Depends(get_rag_retriever),
    pii_masker: PIIMasker = Depends(get_pii_masker),
    guardrails: ChatGuardrails = Depends(get_guardrails),
    booking_assistant: BookingAssistant = Depends(get_booking_assistant),
) -> ChatMessageResponse | JSONResponse:
    """Che PII, lọc Guardrails, điều phối đặt bàn FR-05, truy xuất RAG realtime & gọi Ollama."""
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

    is_fallback = False
    used_model = client.settings.ollama_model
    try:
        llm_result = await client.chat(messages_for_llm)
        used_model = llm_result.model
        if llm_result.content:
            raw_reply_text = llm_result.content
            latency_ms = int(round(llm_result.latency_ms))
        else:
            raw_reply_text = build_fallback_reply(rag_context)
            is_fallback = True
            latency_ms = int(round((perf_counter() - started) * 1000.0))
    except OllamaError:
        raw_reply_text = build_fallback_reply(rag_context)
        is_fallback = True
        latency_ms = int(round((perf_counter() - started) * 1000.0))

    # 5. Hậu kiểm đầu ra LLM (chống cam kết y tế, bịa xác nhận đặt bàn, CJK, PII sót)
    output_check = guardrails.enforce_output(
        raw_reply_text,
        input_decision=guardrail_decision,
        pii_masker=pii_masker,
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
        pii_masked=any_pii_masked,
        guardrail_status=guardrail_status,
        guardrail_category=guardrail_category,
        dish_cards=dish_cards,
        knowledge_sources=knowledge_sources,
        booking_prefill_url=None,
        suggested_actions=suggested_actions,
        model=used_model,
        latency_ms=latency_ms,
        timestamp=now_gmt7(),
    )
