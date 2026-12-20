"""Bộ truy xuất tri thức RAG realtime từ PostgreSQL (món Đang bán + `knowledge_docs`) — WBS 1.5.5.2."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re
from typing import Any
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.timezone import format_vnd, now_gmt7
from app.models.ai_models import KnowledgeDoc
from app.models.core_models import Category, Dish

_STOPWORDS = {
    "nha",
    "hang",
    "vuon",
    "pho",
    "co",
    "khong",
    "ko",
    "k",
    "nao",
    "cho",
    "minh",
    "toi",
    "em",
    "anh",
    "chi",
    "la",
    "va",
    "voi",
    "cua",
    "gi",
    "bao",
    "nhieu",
    "duoc",
    "dc",
    "thi",
    "nhung",
    "cac",
    "mot",
    "vai",
    "muon",
    "can",
    "hoi",
    "tu",
    "van",
    "goi",
    "y",
    "mon",
    "an",
    "uong",
    "hay",
    "giup",
    "liet",
    "ke",
}

_MENU_INTENT_KEYWORDS = (
    "mon an",
    "mon chay",
    "mon chinh",
    "thuc don",
    "menu",
    "khai vi",
    "hai san",
    "lau ga",
    "lau thai",
    "lau bo",
    "lau nam",
    "lau hai san",
    "canh chua",
    "canh kho qua",
    "trang mieng",
    "do uong",
    "tra dao",
    "tra sen",
    "che hat sen",
    "che khuc bach",
    "nuoc ep",
    "khong cay",
    "it cay",
    "tre em",
    "cho be",
    "dac san",
    "goi y mon",
    "tu van mon",
    "di ung",
    "an gi",
    "mon gi",
    "ngan sach",
    "bo cuon",
    "bo luc lac",
    "bo bop thau",
    "goi ngo sen",
    "goi buoi",
    "goi cuon",
    "cha gio",
    "ca hoi",
    "ca loc",
    "ca kho to",
    "dau hu",
    "com chien",
    "suon non",
    "thit kho",
    "ga ta",
    "tom cang",
    "muc la",
    "cua ca mau",
    "nam kho",
)

_OUT_OF_SCOPE_PHRASES = (
    "gia vang",
    "chung khoan",
    "bitcoin",
    "thoi tiet",
    "viet tho",
    "code python",
    "bong da",
)

_SEAFOOD_KEYWORDS = (
    "hai san",
    "tom",
    "muc la",
    "muc ong",
    "cua ca mau",
    "ngheu",
    "ca loc",
    "ca hoi",
    "ca thu",
    "ca bong lau",
    "ca basa",
    "mam nem",
)

_NON_SPICY_PHRASES = (
    "khong cay",
    "ko cay",
    "k cay",
    "khong an cay",
    "ko an cay",
    "k an cay",
    "an khong cay",
    "khong an duoc cay",
    "khong an cay duoc",
    "khong chiu duoc cay",
    "khong thich cay",
    "kieng cay",
    "tranh cay",
    "dung cay",
    "mien cay",
    "so cay",
    "ngai cay",
    "khong ot",
    "khong an ot",
    "di ung ot",
    "cho be",
    "tre em",
    "be 5 tuoi",
    "nho tuoi",
    "em be",
)

_NON_SPICY_REGEX = re.compile(
    r"(?<![a-z0-9])(?:khong|ko|k|chua|tranh|kieng|dung|mien|so|ngai)"
    r"(?:\s+(?:the|thich|muon|an|uong|chiu|dung|bo|them|duoc|dc|noi|do|mon|vi|qua|nhieu|bi)){0,4}"
    r"\s+(?:cay|ot)(?![a-z0-9])"
)

_NEGATED_SEAFOOD_REGEX = re.compile(
    r"(?<![a-z0-9])(?:khong|ko|k|tranh|kieng|dung|mien)"
    r"(?:\s+(?:the|thich|muon|an|dung|duoc|dc|do|mon)){0,3}"
    r"\s+(?:hai san|tom|cua|muc|ca)(?![a-z0-9])"
)

_SPICY_TAGS_STRICT = frozenset(
    {
        "cay",
        "cay nhe",
        "cay nong",
        "chua cay",
        "sot cay",
        "sa te",
        "muoi ot",
        "ot hiem",
    }
)

_SPICY_TEXT_TERMS = (
    "cay",
    "cay nhe",
    "cay nong",
    "cay thom",
    "sot cay",
    "chua cay",
    "sa te",
    "muoi ot",
    "ot xiem",
    "ot hiem",
    "ot tuoi",
    "tuong ot",
)

_STRONG_SPICY_NAME_TERMS = (
    "sot cay",
    "chua cay",
    "sa te",
    "muoi ot",
)


def normalize_vi_text(value: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt về chữ thường không dấu để đối chiếu từ khóa."""
    lowered = value.strip().lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return " ".join(without_marks.split())


def _tokenize_vi(value: str) -> list[str]:
    norm = normalize_vi_text(value)
    tokens = re.findall(r"[a-z0-9]+", norm)
    return [tok for tok in tokens if len(tok) >= 2 and tok not in _STOPWORDS]


def _parse_money_amount(raw_num: str, unit: str | None) -> int:
    cleaned = raw_num.replace(",", ".").strip()
    # Nếu dạng "150.000" (3 chữ số sau dấu chấm) -> bỏ dấu phân cách nghìn
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", cleaned):
        value = float(cleaned.replace(".", ""))
    else:
        value = float(cleaned)

    unit_norm = normalize_vi_text(unit or "")
    if unit_norm in {"tr", "trieu"}:
        value *= 1_000_000
    elif unit_norm in {"k", "nghin", "ngan"}:
        value *= 1_000
    elif value < 1000 and unit_norm in {"", "d", "dong", "vnd"}:
        # Người Việt hay nói "150" khi hiểu ngầm "150k" nếu đi kèm "duoi/khoang"
        value *= 1_000
    return int(round(value))


def extract_budget_vnd(query: str) -> tuple[int | None, int | None]:
    """Trích xuất khoảng ngân sách VNĐ từ câu tiếng Việt tự nhiên."""
    norm = normalize_vi_text(query)
    unit_regex = r"(k|nghin|ngan|tr|trieu|d|dong|vnd)?"
    num_regex = r"(\d+(?:[.,]\d+)?)"

    range_match = re.search(
        rf"(?:tu|khoang)\s*{num_regex}\s*{unit_regex}\s*(?:den|toi|-)\s*{num_regex}\s*{unit_regex}",
        norm,
    )
    if range_match:
        low = _parse_money_amount(range_match.group(1), range_match.group(2))
        high = _parse_money_amount(range_match.group(3), range_match.group(4))
        if low <= high:
            return (low, high)
        return (high, low)

    max_match = re.search(
        rf"(?:duoi|toi da|khong qua|tam|khoang|ngan sach(?:\s+khoang)?)\s*{num_regex}\s*{unit_regex}",
        norm,
    )
    if max_match:
        amount = _parse_money_amount(max_match.group(1), max_match.group(2))
        return (None, amount)

    min_match = re.search(
        rf"(?:tren|tu)\s*{num_regex}\s*{unit_regex}(?:\s*tro len)?",
        norm,
    )
    if min_match:
        amount = _parse_money_amount(min_match.group(1), min_match.group(2))
        return (amount, None)

    return (None, None)


@dataclass(slots=True)
class RetrievedDish:
    """Thông tin món Đang bán (`available`) lấy realtime từ PostgreSQL."""

    id: int
    code: str | None
    name: str
    category: str
    description: str | None
    price: int
    price_formatted: str
    image_url: str | None
    tags: list[str] = field(default_factory=list)
    status: str = "available"
    score: float = 0.0

    def to_dish_card(self) -> dict[str, Any]:
        """Chuyển đổi sang cấu trúc JSON `dish_cards[]` chuẩn Chat API Contract."""
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "category": self.category,
            "price": self.price,
            "price_formatted": self.price_formatted,
            "currency": "VND",
            "image_url": self.image_url,
            "tags": list(self.tags),
            "status": self.status,
        }


@dataclass(slots=True)
class RetrievedDoc:
    """Tài liệu tri thức RAG (`knowledge_docs`) lấy realtime từ PostgreSQL."""

    id: int
    category: str
    title: str
    content: str
    score: float = 0.0


@dataclass(slots=True)
class RagContext:
    """Ngữ cảnh truy xuất đầy đủ cho 1 lượt hỏi Chatbot AI."""

    query: str
    has_menu_intent: bool
    budget_min_vnd: int | None
    budget_max_vnd: int | None
    dishes: list[RetrievedDish]
    knowledge_docs: list[RetrievedDoc]
    retrieved_at: datetime


def _contains_phrase(norm_text: str, phrase: str) -> bool:
    """Kiểm tra cụm từ khóa theo ranh giới từ để tránh khớp nhầm từ ghép tiếng Việt."""
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(phrase.strip())}(?![a-z0-9])", norm_text))


class RagRetriever:
    """Truy xuất thực đơn Đang bán và kho tri thức `knowledge_docs` trực tiếp từ CSDL."""

    @classmethod
    def detect_menu_intent(cls, query: str, db: Session | None = None) -> bool:
        """Nhận diện câu hỏi có nhu cầu tư vấn/tra cứu thực đơn hay không."""
        raw_lower = query.strip().lower()
        norm = normalize_vi_text(query)
        if any(_contains_phrase(norm, phrase) for phrase in _OUT_OF_SCOPE_PHRASES):
            return False
        if cls._is_non_spicy_query(norm) or cls._is_mild_spicy_query(norm):
            return True
        if any(_contains_phrase(norm, keyword) for keyword in _MENU_INTENT_KEYWORDS):
            return True
        if _contains_phrase(raw_lower, "chay") or _contains_phrase(norm, "an chay"):
            return True
        if _contains_phrase(raw_lower, "lẩu"):
            return True

        # Nếu câu hỏi có chứa ngân sách kèm ngữ cảnh ăn uống
        min_b, max_b = extract_budget_vnd(query)
        if (min_b is not None or max_b is not None) and any(
            _contains_phrase(norm, w) for w in ("nguoi", "nhom", "an", "suat", "phan")
        ):
            return True

        # Kiểm tra nhanh xem câu hỏi có nhắc tên món đang bán trong DB không
        if db is not None:
            tokens = set(_tokenize_vi(query))
            if tokens:
                rows = db.execute(
                    select(Dish.name)
                    .join(Category, Dish.category_id == Category.id)
                    .where(
                        Dish.status == "available",
                        Dish.is_deleted.is_(False),
                        Category.is_deleted.is_(False),
                    )
                ).scalars()
                for dish_name in rows:
                    dish_tokens = set(_tokenize_vi(dish_name))
                    if len(tokens & dish_tokens) >= 2:
                        return True
        return False

    @staticmethod
    def _is_non_spicy_query(norm_query: str) -> bool:
        return any(
            _contains_phrase(norm_query, phrase) for phrase in _NON_SPICY_PHRASES
        ) or bool(_NON_SPICY_REGEX.search(norm_query))

    @classmethod
    def _is_mild_spicy_query(cls, norm_query: str) -> bool:
        return _contains_phrase(norm_query, "it cay") and not cls._is_non_spicy_query(
            norm_query
        )

    @staticmethod
    def _is_spicy_dish(dish: Dish, *, include_mild: bool = True) -> bool:
        tags = [str(t).strip() for t in (dish.tags or []) if str(t).strip()]
        tags_norm_list = [normalize_vi_text(t) for t in tags]

        spicy_tags = (
            (_SPICY_TAGS_STRICT | {"it cay"}) if include_mild else _SPICY_TAGS_STRICT
        )
        if any(tag in spicy_tags for tag in tags_norm_list):
            return True

        name_norm = normalize_vi_text(dish.name)
        desc_norm = normalize_vi_text(dish.description or "")
        cleaned_name = (
            name_norm.replace("khong cay", " ").replace("ot chuong", " ")
        )
        cleaned_desc = (
            desc_norm.replace("khong cay", " ").replace("ot chuong", " ")
        )
        cleaned_name_desc = f"{cleaned_name} {cleaned_desc}"

        if "khong cay" not in tags_norm_list:
            if any(_contains_phrase(cleaned_name_desc, term) for term in _SPICY_TEXT_TERMS):
                return True
        elif any(_contains_phrase(name_norm, term) for term in _STRONG_SPICY_NAME_TERMS):
            return True

        return False

    @staticmethod
    def _is_seafood_allergy_query(norm_query: str) -> bool:
        has_allergy = "di ung" in norm_query and any(
            kw in norm_query for kw in ("hai san", "tom", "cua", "muc", "ca")
        )
        return has_allergy or bool(_NEGATED_SEAFOOD_REGEX.search(norm_query))

    @staticmethod
    def _contains_seafood(dish: Dish) -> bool:
        tags_norm = normalize_vi_text(" ".join(dish.tags or []))
        body_norm = normalize_vi_text(f"{dish.name} {dish.description or ''}")
        combined = f"{tags_norm} {body_norm}"
        return any(kw in combined for kw in _SEAFOOD_KEYWORDS)

    def retrieve_dishes(
        self,
        db: Session,
        query: str,
        *,
        max_dishes: int = 4,
    ) -> list[RetrievedDish]:
        """Truy xuất tối đa `max_dishes` món `available` khớp nhu cầu nhất từ DB."""
        if max_dishes <= 0 or not self.detect_menu_intent(query, db=db):
            return []

        stmt = (
            select(Dish)
            .options(joinedload(Dish.category))
            .join(Category, Dish.category_id == Category.id)
            .where(
                Dish.status == "available",
                Dish.is_deleted.is_(False),
                Category.is_deleted.is_(False),
            )
            .order_by(Dish.id.asc())
        )
        available_dishes = list(db.scalars(stmt).all())
        if not available_dishes:
            return []

        raw_lower_query = query.strip().lower()
        norm_query = normalize_vi_text(query)
        query_tokens = _tokenize_vi(query)
        min_budget, max_budget = extract_budget_vnd(query)
        avoid_seafood = self._is_seafood_allergy_query(norm_query)
        want_non_spicy = self._is_non_spicy_query(norm_query)
        want_mild_spicy = self._is_mild_spicy_query(norm_query)
        want_vegetarian = (
            _contains_phrase(norm_query, "mon chay")
            or _contains_phrase(norm_query, "an chay")
            or _contains_phrase(raw_lower_query, "chay")
        )

        # Loại bỏ các token đã bị phủ định để chúng không cộng điểm ngược cho món bị kiêng
        negated_tokens: set[str] = set()
        if want_non_spicy or want_mild_spicy:
            negated_tokens.update({"cay", "ot"})
        if avoid_seafood:
            negated_tokens.update(
                {"hai", "san", "tom", "cua", "muc", "ca", "ngheu", "di", "ung"}
            )
        if negated_tokens:
            query_tokens = [tok for tok in query_tokens if tok not in negated_tokens]

        scored: list[RetrievedDish] = []
        for dish in available_dishes:
            tags = [str(t).strip() for t in (dish.tags or []) if str(t).strip()]
            tags_lower = [t.lower() for t in tags]
            tags_norm_list = [normalize_vi_text(t) for t in tags]
            tags_norm = " ".join(tags_norm_list)
            cat_name = dish.category.name if dish.category else ""
            cat_norm = normalize_vi_text(cat_name)
            name_norm = normalize_vi_text(dish.name)
            desc_norm = normalize_vi_text(dish.description or "")

            is_vegetarian_dish = (
                "chay" in tags_lower or "món chay" in cat_name.lower()
            )
            is_spicy_strict = self._is_spicy_dish(dish, include_mild=True)
            is_spicy_strong = self._is_spicy_dish(dish, include_mild=False)

            if min_budget is not None and dish.price < min_budget:
                continue
            if max_budget is not None and dish.price > max_budget:
                continue
            if avoid_seafood and self._contains_seafood(dish):
                continue
            if want_vegetarian and not is_vegetarian_dish:
                continue
            if want_non_spicy and is_spicy_strict:
                continue
            if want_mild_spicy and is_spicy_strong:
                continue

            score = 0.0
            for tok in query_tokens:
                if _contains_phrase(name_norm, tok):
                    score += 3.5
                if _contains_phrase(tags_norm, tok):
                    score += 3.0
                if _contains_phrase(cat_norm, tok):
                    score += 2.5
                if _contains_phrase(desc_norm, tok):
                    score += 1.2

            # Bonus ngữ nghĩa theo nhãn chuẩn của nhà hàng
            if want_non_spicy:
                score += 1.5
                if "khong cay" in tags_norm_list:
                    score += 5.0
                elif "tre em thich" in tags_norm_list:
                    score += 3.5
                if cat_norm == "trang mieng & do uong" and not any(
                    kw in norm_query for kw in ("nuoc", "do uong", "uong", "tra", "che", "trang mieng", "ep")
                ):
                    score -= 1.5
            if want_mild_spicy and (
                "it cay" in tags_norm_list or "khong cay" in tags_norm_list
            ):
                score += 3.0
            if want_vegetarian and is_vegetarian_dish:
                score += 4.0
            if any(kw in norm_query for kw in ("nhom", "gia dinh", "4 nguoi")) and (
                "nhom 4 nguoi" in tags_norm or "gia dinh" in tags_norm
            ):
                score += 2.5
            if "dac san" in tags_norm or "ban chay" in tags_norm:
                score += 0.5

            # Nếu người dùng hỏi chung ("gợi ý món ăn", "hôm nay có món gì") hoặc lọc không cay -> giữ món phù hợp
            if (
                score > 0
                or not query_tokens
                or want_non_spicy
                or want_mild_spicy
                or any(
                    kw in norm_query
                    for kw in ("thuc don", "menu", "mon gi", "goi y", "tu van")
                )
            ):
                scored.append(
                    RetrievedDish(
                        id=dish.id,
                        code=dish.code,
                        name=dish.name,
                        category=cat_name,
                        description=dish.description,
                        price=dish.price,
                        price_formatted=format_vnd(dish.price),
                        image_url=dish.image_url,
                        tags=tags,
                        status=dish.status,
                        score=round(score, 2),
                    )
                )

        scored.sort(key=lambda item: (-item.score, item.price, item.id))
        return scored[:max_dishes]

    def retrieve_knowledge_docs(
        self,
        db: Session,
        query: str,
        *,
        max_docs: int = 4,
    ) -> list[RetrievedDoc]:
        """Truy xuất tối đa `max_docs` tài liệu `knowledge_docs` đang bật (`is_active=True`)."""
        if max_docs <= 0:
            return []

        active_docs = list(
            db.scalars(
                select(KnowledgeDoc)
                .where(KnowledgeDoc.is_active.is_(True))
                .order_by(KnowledgeDoc.id.asc())
            ).all()
        )
        if not active_docs:
            return []

        norm_query = normalize_vi_text(query)
        query_tokens = _tokenize_vi(query)
        scored: list[RetrievedDoc] = []

        for doc in active_docs:
            title_norm = normalize_vi_text(doc.title)
            content_norm = normalize_vi_text(doc.content)
            score = 0.0

            for tok in query_tokens:
                if tok in title_norm:
                    score += 3.0
                if tok in content_norm:
                    score += 1.5

            # Boost theo nhóm ý định rõ ràng
            if doc.category == "hours" and any(
                kw in norm_query for kw in ("gio", "mo cua", "dong cua", "may gio", "sang", "toi")
            ):
                score += 4.5
            if doc.category == "info" and any(
                kw in norm_query for kw in ("dia chi", "o dau", "khu vuc", "san vuon", "vip", "tang tret", "hotline")
            ):
                score += 4.5
            if doc.category == "policy" and any(
                kw in norm_query for kw in ("coc", "hoan", "huy", "dat ban", "giu ban", "sua mon")
            ):
                score += 3.5
            if doc.category == "faq" and any(
                kw in norm_query
                for kw in ("di ung", "dau xe", "karaoke", "doi ban", "doi lich", "giao hang", "mang di", "giam gia")
            ):
                score += 4.0

            scored.append(
                RetrievedDoc(
                    id=doc.id,
                    category=doc.category,
                    title=doc.title,
                    content=doc.content,
                    score=round(score, 2),
                )
            )

        scored.sort(key=lambda item: (-item.score, item.id))
        return scored[:max_docs]

    def retrieve(
        self,
        db: Session,
        query: str,
        *,
        max_dishes: int = 4,
        max_docs: int = 4,
    ) -> RagContext:
        """Truy xuất đồng thời thực đơn Đang bán và tri thức RAG realtime từ DB."""
        min_budget, max_budget = extract_budget_vnd(query)
        has_menu_intent = self.detect_menu_intent(query, db=db)
        dishes = (
            self.retrieve_dishes(db, query, max_dishes=max_dishes)
            if has_menu_intent
            else []
        )
        all_docs = self.retrieve_knowledge_docs(db, query, max_docs=max_docs)
        matched_docs = [doc for doc in all_docs if doc.score > 0]
        if has_menu_intent:
            # Khi khách chỉ hỏi thực đơn, giảm tối đa tài liệu tri thức không liên quan để rút ngắn prompt CPU
            docs = matched_docs[: min(max_docs, 2)] if matched_docs else all_docs[:1]
        else:
            docs = matched_docs if matched_docs else all_docs[: min(max_docs, 2)]
        return RagContext(
            query=query,
            has_menu_intent=has_menu_intent,
            budget_min_vnd=min_budget,
            budget_max_vnd=max_budget,
            dishes=dishes,
            knowledge_docs=docs,
            retrieved_at=now_gmt7(),
        )

    @staticmethod
    def build_dish_cards(dishes: list[RetrievedDish]) -> list[dict[str, Any]]:
        """Xuất mảng `dish_cards[]` theo đúng hợp đồng Chat API Contract."""
        return [dish.to_dish_card() for dish in dishes]
