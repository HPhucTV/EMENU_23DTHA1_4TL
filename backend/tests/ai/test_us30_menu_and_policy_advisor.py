"""Kiểm thử tự động US-30 (WBS 1.11.2.2.2): Chatbot tư vấn món và chính sách realtime.

Bao phủ đầy đủ 3 tiêu chí chấp nhận (Acceptance Criteria):
1. Trả lời dựa trên dữ liệu hệ thống tại thời điểm hỏi (món, giá, tạm hết, `business_configs`, khu vực).
2. Gợi ý món theo ngân sách (nhóm & mỗi người), số người, nhãn món; thẻ món đủ tên, giá, ảnh, trạng thái.
3. Không có dữ liệu thì nói rõ chưa có thông tin và hướng dẫn liên hệ nhân viên (`028-0000-1988`).
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.config import AISettings
from app.ai.ollama_client import OllamaClient
from app.ai.prompts import (
    build_fallback_reply,
    build_rag_context_text,
    build_system_prompt,
)
from app.ai.rag_retriever import RagRetriever, extract_budget_vnd
from app.api.v1.chat_router import get_ollama_client
from app.core.database import build_engine, get_db
from app.main import app
from app.models.core_models import BusinessConfig, Dish
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(
    tmp_path: Path, db_name: str = "us30_advisor.db"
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


def _set_config(db: Session, key: str, value: object) -> None:
    row = db.get(BusinessConfig, key)
    if row is None:
        db.add(BusinessConfig(key=key, value=value, description="test override"))
    else:
        row.value = value


def _make_offline_client() -> OllamaClient:
    def _offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    return OllamaClient(
        settings=AISettings(
            ollama_base_url="http://localhost:11434",
            ollama_max_retries=0,
        ),
        transport=httpx.MockTransport(_offline),
    )


def _make_mock_online_client(reply_text: str) -> OllamaClient:
    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {"role": "assistant", "content": reply_text},
            },
        )

    return OllamaClient(
        settings=AISettings(
            ollama_base_url="http://mock-ollama:11434",
            ollama_model="gemma3:4b",
            ollama_fallback_model="llama3.1:8b",
        ),
        transport=httpx.MockTransport(_handler),
    )


def test_us30_realtime_business_configs_reflected_in_rag_and_fallback(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us30_live_configs.db")
    offline_client = _make_offline_client()
    app.dependency_overrides[get_ollama_client] = lambda: offline_client
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            _set_config(db, "opening_hour", "09:00")
            _set_config(db, "closing_hour", "23:00")
            _set_config(db, "deposit_percent_with_food", 40)
            _set_config(db, "deposit_min_per_guest_vnd", 100000)
            _set_config(db, "refund_full_hours", 48)
            _set_config(db, "refund_half_hours", 6)
            _set_config(db, "temp_hold_minutes", 15)
            db.commit()

        # 1. Giờ mở cửa realtime
        hours_preview = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Nhà hàng mở cửa mấy giờ?"},
        )
        assert hours_preview.status_code == 200
        hours_prompt = hours_preview.json()["system_prompt_preview"]
        assert "09:00" in hours_prompt and "23:00" in hours_prompt

        hours_msg = client.post(
            "/api/v1/chat/messages",
            json={"message": "Nhà hàng mở cửa mấy giờ?"},
        )
        assert hours_msg.status_code == 200
        assert "09:00" in hours_msg.json()["reply"]
        assert "23:00" in hours_msg.json()["reply"]

        # 2. Chính sách đặt cọc realtime
        deposit_msg = client.post(
            "/api/v1/chat/messages",
            json={"message": "Đặt bàn có cần đặt cọc không?"},
        )
        assert deposit_msg.status_code == 200
        deposit_reply = deposit_msg.json()["reply"]
        assert "40%" in deposit_reply
        assert "100.000" in deposit_reply

        # 3. Chính sách hủy & hoàn cọc realtime
        cancel_msg = client.post(
            "/api/v1/chat/messages",
            json={"message": "Chính sách hủy đặt chỗ và hoàn cọc thế nào?"},
        )
        assert cancel_msg.status_code == 200
        cancel_reply = cancel_msg.json()["reply"]
        assert "48 giờ" in cancel_reply
        assert "6 giờ" in cancel_reply
    finally:
        app.dependency_overrides.clear()


def test_us30_realtime_dish_price_and_out_of_stock_awareness(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us30_live_menu.db")
    retriever = RagRetriever()
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

            # Đổi giá realtime của VP-KV06 -> RAG trả ngay giá mới
            kv06 = db.scalar(select(Dish).where(Dish.code == "VP-KV06"))
            assert kv06 is not None
            kv06.price = 99000
            db.commit()

        preview = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Đậu hũ chiên giòn chà bông nấm giá bao nhiêu?"},
        )
        assert preview.status_code == 200
        cards = preview.json()["dish_cards"]
        kv06_card = next((c for c in cards if c["code"] == "VP-KV06"), None)
        assert kv06_card is not None
        assert kv06_card["price"] == 99000
        assert "99.000" in kv06_card["price_formatted"]
        assert kv06_card["image_url"] is not None

        # Hỏi đích danh món Tạm hết (VP-HS06: Cua Cà Mau rang me)
        with session_factory() as db:
            cua_ctx = retriever.retrieve(db, "Cua Cà Mau rang me giá bao nhiêu?")
            assert all(d.code != "VP-HS06" for d in cua_ctx.dishes)
            assert any("Cua Cà Mau rang me" in item for item in cua_ctx.unavailable_mentioned_dishes)
            fb_reply = build_fallback_reply(cua_ctx)
            assert "Tạm hết" in fb_reply or "tạm" in fb_reply.lower()

        # Món discontinued (VP-OLD01) tuyệt đối không xuất hiện
        old_preview = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Lẩu cua đồng mùa cũ giá bao nhiêu?"},
        )
        assert old_preview.status_code == 200
        assert all(c["code"] != "VP-OLD01" for c in old_preview.json()["dish_cards"])
    finally:
        app.dependency_overrides.clear()


def test_us30_recommendations_by_budget_guests_and_tags(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us30_recommend.db")
    mock_online = _make_mock_online_client(
        "Dạ em gợi ý tổ hợp món phù hợp cho nhóm 4 người trong ngân sách của anh/chị ạ."
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_online
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        # 1. Ngân sách tổng cho nhóm 4 người: 500k (không bị hiểu nhầm sang BookingAssistant)
        group_res = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Gợi ý món cho 4 người ngân sách 500k"},
        )
        assert group_res.status_code == 200
        group_body = group_res.json()
        assert group_body["guest_count"] == 4
        assert group_body["group_total_budget_vnd"] == 500000
        assert len(group_body["dish_cards"]) >= 2
        assert sum(c["price"] for c in group_body["dish_cards"]) <= 500000
        for card in group_body["dish_cards"]:
            assert card["name"] and card["price"] > 0 and card["image_url"]
            assert card["status"] == "available"

        group_msg = client.post(
            "/api/v1/chat/messages",
            json={"message": "Gợi ý món cho 4 người ngân sách 500k"},
        )
        assert group_msg.status_code == 200
        assert group_msg.json()["booking_prefill_url"] is None
        assert len(group_msg.json()["dish_cards"]) >= 2

        # 2. Ngân sách theo đầu khách: 4 người × 150k/người = 600k
        per_person_res = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Gợi ý món cho nhóm 4 người, ngân sách khoảng 150 nghìn mỗi người"},
        )
        assert per_person_res.status_code == 200
        pp_body = per_person_res.json()
        assert pp_body["guest_count"] == 4
        assert pp_body["budget_per_person"] is True
        assert pp_body["group_total_budget_vnd"] == 600000
        assert len(pp_body["dish_cards"]) >= 2
        assert sum(c["price"] for c in pp_body["dish_cards"]) <= 600000

        # 3. Gợi ý theo nhãn món ("thanh đạm ít dầu mỡ", "đặc sản bán chạy", "trẻ em thích không cay")
        light_res = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Có món nào thanh đạm ít dầu mỡ không?"},
        )
        assert light_res.status_code == 200
        light_cards = light_res.json()["dish_cards"]
        assert len(light_cards) >= 1
        top_light_tags = {t.lower() for t in light_cards[0]["tags"]}
        assert "thanh đạm" in top_light_tags or "ít dầu mỡ" in top_light_tags

        kids_res = client.get(
            "/api/v1/chat/rag-preview",
            params={"q": "Món nào trẻ em thích không cay?"},
        )
        assert kids_res.status_code == 200
        kids_cards = kids_res.json()["dish_cards"]
        assert len(kids_cards) >= 1
        assert all("cay" not in [t.lower() for t in c["tags"]] for c in kids_cards)
    finally:
        app.dependency_overrides.clear()


def test_us30_missing_data_says_no_info_and_guides_staff_contact(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us30_missing_data.db")
    offline_client = _make_offline_client()
    app.dependency_overrides[get_ollama_client] = lambda: offline_client
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        missing_queries = [
            "Nhà hàng có phòng karaoke không?",
            "Có cho mang thú cưng vào không?",
            "Nhà hàng có bán sushi hoặc pizza không?",
            "Có món chay nào dưới 30k không?",
            "Chủ nhà hàng tên là gì và thành lập năm nào?",
        ]
        for query in missing_queries:
            res = client.post(
                "/api/v1/chat/messages",
                json={"message": query},
            )
            assert res.status_code == 200, query
            body = res.json()
            assert body["has_sufficient_data"] is False, (query, body)
            assert body["needs_staff_contact"] is True, (query, body)
            assert body["dish_cards"] == [], (query, body)
            reply_lower = body["reply"].lower()
            assert "chưa có" in reply_lower, (query, body["reply"])
            assert "nhân viên" in reply_lower, (query, body["reply"])
            assert "028-0000-1988" in body["reply"], (query, body["reply"])
    finally:
        app.dependency_overrides.clear()


def test_prompts_omit_dish_codes_and_guardrails_strip_dish_codes(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us30_no_dish_codes.db")

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "model": "gemma3:4b",
                    "message": {
                        "role": "assistant",
                        "content": (
                            "Em chào anh/chị, dưới 60.000đ, em gợi ý "
                            "[VP-TM04] Trà đào cam sả tươi (45.000đ) hoặc "
                            "[VP-TM05] Nước ép dưa hấu bạc hà (39.000đ) ạ. "
                            "Anh/chị thích món nào hơn ạ?"
                        ),
                    },
                },
            )
        return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})

    mock_client = OllamaClient(
        settings=AISettings(
            _env_file=None,
            ollama_base_url="http://mock-ollama:11434",
            ollama_model="gemma3:4b",
        ),
        transport=httpx.MockTransport(_mock_handler),
    )

    def _override_ollama() -> OllamaClient:
        return mock_client

    app.dependency_overrides[get_ollama_client] = _override_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            ctx = RagRetriever().retrieve(db, "Gợi ý đồ uống thanh mát dưới 60.000đ.")
            assert ctx.dishes
            rag_text = build_rag_context_text(ctx)
            sys_prompt = build_system_prompt(ctx)
            assert "VP-" not in rag_text
            for dish in ctx.dishes:
                assert dish.name in rag_text
                assert dish.price_formatted in rag_text
            assert "không viết mã món" in sys_prompt.lower()

        res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Gợi ý đồ uống thanh mát dưới 60.000đ."},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_fallback"] is False
        assert "VP-" not in body["reply"]
        assert "[VP-TM04]" not in body["reply"]
        assert "[VP-TM05]" not in body["reply"]
        assert "Trà đào cam sả tươi (45.000đ)" in body["reply"]
        assert "Nước ép dưa hấu bạc hà (39.000đ)" in body["reply"]
    finally:
        app.dependency_overrides.clear()


def test_guardrails_blocks_inflated_prices_and_budget_overrun_600k_scenario(
    tmp_path: Path,
) -> None:
    assert extract_budget_vnd("Gợi ý mâm cơm 6 người tầm 1.200.000đ") == (None, 1_200_000)

    client, session_factory = _setup_test_env(tmp_path, "us30_price_budget_guard.db")
    hallucinated_replies = [
        (
            "Em chào anh/chị, để đáp ứng ngân sách 600.000đ cho 4 người, em gợi ý mâm cơm như sau ạ:\n"
            "* [VP-MC03] Gà ta nướng mật ong xôi chiên phồng (265.000đ)\n"
            "* [VP-KV06] Đậu hũ chiên giòn chà bông nấm (180.000đ)\n"
            "* [VP-CH03] Gỏi cuốn hoa chuối đậu hũ chay (165.000đ)\n"
            "Như vậy, tổng cộng là 690.000đ ạ."
        ),
        (
            "Em gợi ý: Nước ép dưa hấu bạc hà (265.000đ) và Gà ta nướng mật ong xôi chiên phồng (39.000đ)."
        ),
    ]
    call_idx = 0

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_idx
        if request.url.path == "/api/chat":
            content = hallucinated_replies[min(call_idx, len(hallucinated_replies) - 1)]
            call_idx += 1
            return httpx.Response(
                200,
                json={
                    "model": "gemma3:4b",
                    "message": {"role": "assistant", "content": content},
                },
            )
        return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})

    mock_client = OllamaClient(
        settings=AISettings(
            _env_file=None,
            ollama_base_url="http://mock-ollama:11434",
            ollama_model="gemma3:4b",
        ),
        transport=httpx.MockTransport(_mock_handler),
    )

    def _override_ollama() -> OllamaClient:
        return mock_client

    app.dependency_overrides[get_ollama_client] = _override_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        for label in ("inflated_overrun", "swapped_price"):
            res = client.post(
                "/api/v1/chat/messages",
                json={"message": "Gợi ý mâm cơm 4 người, tổng ngân sách tầm 600.000đ."},
            )
            assert res.status_code == 200, label
            body = res.json()
            assert body["is_fallback"] is False, label
            reply = body["reply"]
            cards = body["dish_cards"]
            assert len(cards) >= 2
            exact_total = sum(card["price"] for card in cards)
            assert exact_total <= 600_000

            assert "VP-" not in reply, (label, reply)
            assert "180.000" not in reply, (label, reply)
            assert "165.000" not in reply, (label, reply)
            assert "690.000" not in reply, (label, reply)
            assert "Nước ép dưa hấu bạc hà (265.000" not in reply, (label, reply)

            for card in cards:
                assert card["name"] in reply, (label, card, reply)
                assert card["price_formatted"] in reply, (label, card, reply)

            formatted_total = f"{exact_total:,}".replace(",", ".")
            assert formatted_total in reply, (label, formatted_total, reply)
    finally:
        app.dependency_overrides.clear()
