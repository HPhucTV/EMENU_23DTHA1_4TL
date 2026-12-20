"""Kiểm thử tự động độc lập cho MC-75: seed_ai, RagRetriever, prompts và JSON dish_cards[] qua Swagger."""

import json
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.config import AISettings
from app.ai.ollama_client import OllamaClient
from app.ai.prompts import build_chat_messages, build_fallback_reply, build_system_prompt
from app.ai.rag_retriever import RagRetriever, extract_budget_vnd
from app.api.v1.chat_router import get_ollama_client
from app.core.database import build_engine, get_db
from app.main import app
from app.models.ai_models import ChatMessage, ChatSession, KnowledgeDoc
from app.models.core_models import Dish
from scripts.seed_ai import SAMPLE_KNOWLEDGE_DOCS, seed_knowledge_docs
from scripts.seed_core import seed_menu_data

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(
    tmp_path: Path, db_name: str = "rag_mc75.db"
) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / db_name
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "heads")

    engine = build_engine(db_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app), session_factory


def test_seed_ai_knowledge_docs_is_idempotent(tmp_path: Path) -> None:
    _, session_factory = _setup_test_env(tmp_path, "seed_ai_mc75.db")
    try:
        with session_factory() as db:
            first = seed_knowledge_docs(db)
            second = seed_knowledge_docs(db)

            assert first.docs_created == len(SAMPLE_KNOWLEDGE_DOCS) == 10
            assert first.total_active_docs == 10
            assert second.docs_created == 0
            assert second.docs_updated == 10
            assert second.total_active_docs == 10

            categories = set(db.scalars(select(KnowledgeDoc.category)).all())
            assert categories == {"hours", "info", "policy", "faq"}
    finally:
        app.dependency_overrides.clear()


def test_rag_retriever_returns_only_available_dishes_and_realtime_updates(
    tmp_path: Path,
) -> None:
    _, session_factory = _setup_test_env(tmp_path, "rag_realtime_mc75.db")
    retriever = RagRetriever()
    try:
        assert extract_budget_vnd("Món chay dưới 100k") == (None, 100000)
        assert extract_budget_vnd("từ 100k đến 200k") == (100000, 200000)

        with session_factory() as db:
            seed_menu_data(db)
            seed_knowledge_docs(db)

            # 1. Truy vấn món chay dưới 100k: chỉ trả món available <= 100.000đ
            veg_ctx = retriever.retrieve(
                db, "Nhà hàng có món chay nào giá dưới 100 nghìn không?"
            )
            assert veg_ctx.has_menu_intent is True
            assert len(veg_ctx.dishes) >= 2
            assert all(
                d.status == "available" and d.price <= 100000
                for d in veg_ctx.dishes
            )
            assert all(
                "chay" in " ".join(d.tags).lower() for d in veg_ctx.dishes
            )

            # 2. Khách dị ứng hải sản: không gợi ý món có tôm/cá/mực
            allergy_ctx = retriever.retrieve(
                db, "Mình dị ứng tôm hải sản, gợi ý món không cay giúp mình"
            )
            assert len(allergy_ctx.dishes) >= 1
            for item in allergy_ctx.dishes:
                lowered = f"{item.name} {' '.join(item.tags)}".lower()
                assert "hải sản" not in lowered
                assert "tôm" not in lowered

            # 3. Realtime: khi Quản lý chuyển VP-CH01 sang Tạm hết -> RAG lập tức loại bỏ
            ch01 = db.scalar(select(Dish).where(Dish.code == "VP-CH01"))
            assert ch01 is not None
            ch01.status = "out_of_stock"
            db.commit()

            after_ctx = retriever.retrieve(
                db, "Nhà hàng có món chay nào giá dưới 100 nghìn không?"
            )
            codes_after = {d.code for d in after_ctx.dishes}
            assert "VP-CH01" not in codes_after
            assert "VP-OLD01" not in codes_after
            assert "VP-HS02" not in codes_after

            # 4. Câu hỏi chính sách không phải menu -> không đính kèm dish_cards thừa
            policy_ctx = retriever.retrieve(
                db, "Hủy đặt bàn trước bao lâu thì được hoàn cọc?"
            )
            assert policy_ctx.has_menu_intent is False
            assert policy_ctx.dishes == []
            assert any(
                doc.category == "policy" for doc in policy_ctx.knowledge_docs
            )

            # 5. Kiểm tra build_chat_messages nạp đủ dữ liệu thật vào System Prompt
            llm_msgs = build_chat_messages("Nấm hoặc đậu hũ chay?", after_ctx)
            assert llm_msgs[0]["role"] == "system"
            assert "[THỰC ĐƠN ĐANG BÁN]" in llm_msgs[0]["content"]
            assert "[TRI THỨC NHÀ HÀNG]" in llm_msgs[0]["content"]
    finally:
        app.dependency_overrides.clear()


def test_chat_messages_endpoint_returns_json_with_dish_cards_and_saves_history(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "chat_messages_mc75.db")
    captured_user_prompts: list[str] = []

    def _mock_ollama(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_user_prompts.append(body["messages"][-1]["content"])
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {
                    "role": "assistant",
                    "content": (
                        "Dạ em gợi ý Chả giò rế hải sản Vườn Phố (135.000 ₫) "
                        "hoặc Bò cuốn lá lốt nướng than (185.000 ₫) phù hợp cho bé ạ."
                    ),
                },
                "done_reason": "stop",
                "total_duration": 1_200_000_000,
                "load_duration": 50_000_000,
                "prompt_eval_count": 320,
                "prompt_eval_duration": 300_000_000,
                "eval_count": 38,
                "eval_duration": 850_000_000,
            },
        )

    mock_client = OllamaClient(
        settings=AISettings(
            ollama_base_url="http://localhost:11434",
            ollama_model="gemma3:4b",
            ollama_fallback_model="llama3.1:8b",
        ),
        transport=httpx.MockTransport(_mock_ollama),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_client

    try:
        with session_factory() as db:
            seed_menu_data(db)
            seed_knowledge_docs(db)

        sess_res = client.post(
            "/api/v1/chat/sessions",
            json={"channel": "web", "locale": "vi-VN"},
        )
        assert sess_res.status_code == 201
        session_id = sess_res.json()["session_id"]

        preview_res = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Món chay dưới 100k"},
        )
        assert preview_res.status_code == 200
        preview_body = preview_res.json()
        assert preview_body["has_menu_intent"] is True
        assert preview_body["budget_max_vnd"] == 100000
        assert len(preview_body["dish_cards"]) >= 2

        msg_res = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": session_id,
                "message": "Có món nào không cay cho bé không? Liên hệ 0901234567 hoặc guest@example.com",
            },
        )
        assert msg_res.status_code == 200
        body = msg_res.json()
        assert body["session_id"] == session_id
        assert body["is_ai_assistant"] is True
        assert body["is_fallback"] is False
        assert body["model"] == "gemma3:4b"
        assert len(body["dish_cards"]) >= 1
        assert body["dish_cards"][0]["currency"] == "VND"
        assert body["dish_cards"][0]["status"] == "available"
        assert body["dish_cards"][0]["price_formatted"].endswith("₫")
        assert len(body["knowledge_sources"]) >= 1

        assert len(captured_user_prompts) == 1
        assert "0901234567" not in captured_user_prompts[0]
        assert "guest@example.com" not in captured_user_prompts[0]
        assert "[MASKED_PHONE]" in captured_user_prompts[0]
        assert "[MASKED_EMAIL]" in captured_user_prompts[0]

        with session_factory() as db:
            saved_sess = db.get(ChatSession, uuid.UUID(session_id))
            assert saved_sess is not None
            rows = list(
                db.scalars(
                    select(ChatMessage).order_by(ChatMessage.id.asc())
                ).all()
            )
            assert len(rows) == 2
            assert rows[0].sender == "user"
            assert "0901234567" not in rows[0].masked_content
            assert "guest@example.com" not in rows[0].masked_content
            assert rows[1].sender == "assistant"
            assert rows[1].response_meta_json is not None
            assert len(rows[1].response_meta_json["dish_cards"]) == len(
                body["dish_cards"]
            )
    finally:
        app.dependency_overrides.clear()


def test_chat_messages_endpoint_graceful_fallback_when_ollama_offline(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "chat_fb_mc75.db")

    def _offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    offline_client = OllamaClient(
        settings=AISettings(ollama_base_url="http://localhost:11434"),
        transport=httpx.MockTransport(_offline_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: offline_client

    try:
        with session_factory() as db:
            seed_menu_data(db)
            seed_knowledge_docs(db)

        res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Gợi ý món chay dưới 100k giúp mình"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_fallback"] is True
        assert len(body["dish_cards"]) >= 1
        assert "/menu" in body["reply"] or "/booking" in body["reply"]

        with session_factory() as db:
            ctx = RagRetriever().retrieve(db, "Giờ mở cửa nhà hàng")
            policy_fallback = build_fallback_reply(ctx)
            assert "10:00" in policy_fallback
    finally:
        app.dependency_overrides.clear()


def test_rag_retriever_excludes_all_spicy_dishes_for_natural_non_spicy_queries(
    tmp_path: Path,
) -> None:
    _, session_factory = _setup_test_env(tmp_path, "rag_non_spicy.db")
    retriever = RagRetriever()
    banned_spicy_codes = {
        "VP-HS05",  # Mì xào hải sản sốt cay
        "VP-LC03",  # Lẩu thái hải sản chua cay
        "VP-LC01",  # Lẩu gà lá é Phú Yên (Cay nhẹ)
        "VP-HS02",  # Tôm càng xanh nướng muối ớt (Cay nhẹ)
        "VP-KV01",  # Gỏi ngó sen tôm thịt (Ít cay)
        "VP-KV03",  # Gỏi bưởi năm roi tôm khô (Ít cay)
        "VP-CH01",  # Nấm kho tiêu xanh niêu đất (mô tả tiêu xanh cay thơm)
    }
    non_spicy_queries = [
        "nhà hàng có những món ăn gì phù hợp với tôi. Tôi không ăn cay được",
        "tôi không ăn cay được hãy cho liệt kê giúp tôi",
        "Mình k ăn được đồ cay, gợi ý món nhé",
        "Tôi kiêng cay và không ăn ớt, có món nào phù hợp?",
        "Gợi ý món không cay cho bé",
    ]
    try:
        with session_factory() as db:
            seed_menu_data(db)
            seed_knowledge_docs(db)

            for query in non_spicy_queries:
                ctx = retriever.retrieve(db, query, max_dishes=6)
                assert ctx.has_menu_intent is True, query
                assert len(ctx.dishes) >= 3, query
                for dish in ctx.dishes:
                    assert dish.code not in banned_spicy_codes, (query, dish.code, dish.name)
                    tags_lower = [t.lower() for t in dish.tags]
                    assert "cay" not in tags_lower, (query, dish.code, dish.tags)
                    assert "cay nhẹ" not in tags_lower, (query, dish.code, dish.tags)
                    assert "ít cay" not in tags_lower, (query, dish.code, dish.tags)
                    assert "sốt cay" not in dish.name.lower(), (query, dish.name)
                    assert "chua cay" not in dish.name.lower(), (query, dish.name)
                # Ưu tiên món có nhãn "Không cay" hoặc "Trẻ em thích" lên đầu
                top_tags_lower = [t.lower() for t in ctx.dishes[0].tags]
                assert "không cay" in top_tags_lower or "trẻ em thích" in top_tags_lower, (
                    query,
                    ctx.dishes[0].name,
                    ctx.dishes[0].tags,
                )

            # Kiểm tra "hãy" không khớp nhầm vào "chay" và prompt giữ gọn cho suy luận CPU
            hay_ctx = retriever.retrieve(
                db, "tôi không ăn cay được hãy cho liệt kê giúp tôi", max_dishes=4
            )
            assert any(
                "chay" not in [t.lower() for t in dish.tags] for dish in hay_ctx.dishes
            ), [(d.code, d.name, d.tags) for d in hay_ctx.dishes]
            assert len(build_system_prompt(hay_ctx)) < 1800

            # Đối chứng dương: khách hỏi món cay vẫn nhận được món cay bình thường
            spicy_ctx = retriever.retrieve(db, "Gợi ý món cay", max_dishes=4)
            spicy_codes = {dish.code for dish in spicy_ctx.dishes}
            assert "VP-HS05" in spicy_codes
    finally:
        app.dependency_overrides.clear()
