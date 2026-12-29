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
from app.models.core_models import Area, Category, Dish
from app.services.config_service import get_public_business_configs

DEFAULT_STAFF_HOTLINE = "028-0000-1988"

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
    "ban chay",
    "thanh dam",
    "thanh mat",
    "it dau mo",
    "dua com",
    "truyen thong",
    "gia dinh",
    "nhom",
    "combo",
    "mon cay",
    "an cay",
    "gia bao nhieu",
    "bao nhieu tien",
    "gia mon",
    "thuc uong",
    "nuoc uong",
)

_TAG_SYNONYMS: dict[str, tuple[str, ...]] = {
    "dac san": ("dac san", "mon ngon", "noi tieng", "signature"),
    "ban chay": ("ban chay", "best seller", "pho bien", "duoc chon nhieu"),
    "thanh dam": ("thanh dam", "nhe bung", "de an"),
    "thanh mat": ("thanh mat", "giai nhiet"),
    "it dau mo": ("it dau mo", "khong ngam dau", "healthy", "giam can", "it beo"),
    "tre em thich": ("tre em", "cho be", "be 5 tuoi", "nho tuoi", "em be"),
    "gia dinh": ("gia dinh", "ca nha"),
    "nhom 4 nguoi": ("nhom", "nhom ban", "di nhom", "4 nguoi", "ban be"),
    "truyen thong": ("truyen thong", "dan da", "com nha"),
    "dua com": ("dua com", "an voi com", "mon man"),
    "hai san": ("hai san", "tom", "muc", "cua", "ca"),
    "chay": ("mon chay", "an chay", "chay"),
    "khong cay": ("khong cay", "khong an cay"),
    "it cay": ("it cay",),
    "cay": ("mon cay", "an cay", "cay"),
    "khai vi": ("khai vi", "goi", "cha gio"),
    "trang mieng": ("trang mieng", "che"),
    "do uong": ("do uong", "thuc uong", "nuoc uong", "tra", "nuoc ep"),
}

_UNVERIFIED_FACILITY_PHRASES: tuple[str, ...] = (
    "karaoke",
    "hat karaoke",
    "dau xe",
    "do xe",
    "bai xe",
    "gui xe",
    "o to",
    "trang tri tiec",
    "trang tri sinh nhat",
    "wifi",
    "wi-fi",
    "thu cung",
    "cho meo",
    "mang cho",
    "mang meo",
    "hut thuoc",
    "phong hut thuoc",
    "mang ruou",
    "phi mo nut chai",
    "mang do an ngoai",
    "halal",
    "cho choi tre em",
    "khu vui choi",
    "xe lan",
    "thanh toan the",
    "quet the",
    "tra gop",
    "chuyen khoan tai ban",
    "uu dai sinh nhat",
    "khuyen mai thang",
    "chuong trinh thanh vien",
    "tich diem",
    "chi nhanh",
    "co so 2",
    "nhac song",
    "ban nhac",
    "may chieu",
    "man hinh led",
    "phong hop",
    "ho boi",
    "sanh cuoi",
    "dat tiec cuoi",
    "giam gia sinh nhat",
    "tang banh kem",
    "mien phi gui xe",
)

_NON_EXISTENT_MENU_ITEMS: tuple[str, ...] = (
    "sushi",
    "sashimi",
    "pizza",
    "hamburger",
    "burger",
    "ga ran",
    "kfc",
    "pho bo",
    "bun bo hue",
    "bun cha",
    "banh mi",
    "tra sua",
    "steak",
    "bit tet",
    "wagyu",
    "dimsum",
    "tokbokki",
    "kim chi",
    "mi y",
    "spaghetti",
    "com tam",
    "hu tieu",
    "tom hum",
    "cua hoang de",
    "bao ngu",
    "vi ca",
    "ca ngu dai duong",
    "bo kobe",
    "bo wagyu",
    "mi quang",
    "banh xeo",
    "com ga hai nam",
    "cha ca la vong",
    "oc huong",
    "hau nuong",
    "buffet",
)
NON_EXISTENT_MENU_ITEMS: tuple[str, ...] = _NON_EXISTENT_MENU_ITEMS

_SIMPLE_GREETING_PHRASES: tuple[str, ...] = (
    "xin chao",
    "chao",
    "hello",
    "hi",
    "chao em",
    "chao shop",
    "chao nha hang",
    "cam on",
    "thanks",
    "thank you",
    "tam biet",
    "bye",
    "ok",
    "oke",
    "duoc roi",
)

_PER_PERSON_BUDGET_PHRASES: tuple[str, ...] = (
    "moi nguoi",
    "1 nguoi",
    "mot nguoi",
    "/nguoi",
    "dau nguoi",
    "nguoi/",
    "tren nguoi",
)

_GROUP_TOTAL_BUDGET_PHRASES: tuple[str, ...] = (
    "tong",
    "combo",
    "ca nhom",
    "ca ban",
    "mam com",
    "bua com",
    "set",
)

_DRINK_QUERY_KEYWORDS: tuple[str, ...] = (
    "do uong",
    "thuc uong",
    "nuoc uong",
    "nuoc ep",
    "tra",
    "che",
    "trang mieng",
    "uong gi",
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


def _tokenize_vi_exact(value: str) -> list[str]:
    """Tách từ giữ nguyên dấu tiếng Việt để tránh nhầm 'năm' ≠ 'nấm', 'thành' ≠ 'thanh'."""
    lowered = " ".join(value.strip().lower().split())
    tokens = [tok for tok in re.findall(r"[^\W_]+", lowered, flags=re.UNICODE) if len(tok) >= 2]
    return [tok for tok in tokens if normalize_vi_text(tok) not in _STOPWORDS]


def _is_unaccented_query(value: str) -> bool:
    cleaned = " ".join(value.strip().lower().split())
    return cleaned == normalize_vi_text(cleaned)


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
    num_regex = r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"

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


def extract_guest_count_for_menu(query: str) -> int | None:
    """Trích xuất số lượng khách từ câu tư vấn thực đơn/combo (1–30 người)."""
    norm = normalize_vi_text(query)
    match = re.search(
        r"(?<![a-z0-9])(\d{1,2})\s*(?:nguoi|ng|khach|thanh vien)(?![a-z0-9])",
        norm,
    )
    if match:
        count = int(match.group(1))
        if 1 <= count <= 30:
            return count
    return None


def extract_budget_info(query: str) -> tuple[int | None, int | None, bool]:
    """Trả về `(min_vnd, max_vnd, is_per_person)` từ câu tiếng Việt tự nhiên."""
    min_budget, max_budget = extract_budget_vnd(query)
    norm = normalize_vi_text(query)
    is_per_person = any(phrase in norm for phrase in _PER_PERSON_BUDGET_PHRASES)
    return (min_budget, max_budget, is_per_person)


@dataclass(frozen=True, slots=True)
class LiveSystemPolicy:
    """Ảnh chụp tham số nghiệp vụ & khu vực đang kích hoạt realtime từ PostgreSQL (`US-20`)."""

    opening_hour: str
    closing_hour: str
    slot_step_minutes: int
    serving_duration_minutes: int
    min_advance_hours: int
    max_advance_days: int
    temp_hold_minutes: int
    preorder_edit_cutoff_hours: int
    max_quantity_per_dish: int
    deposit_percent_with_food: int
    deposit_min_per_guest_vnd: int
    refund_full_hours: int
    refund_half_hours: int
    active_areas: tuple[str, ...] = ()
    hotline: str = DEFAULT_STAFF_HOTLINE


def load_live_system_policy(db: Session) -> LiveSystemPolicy:
    """Đọc cấu hình nghiệp vụ công khai (`business_configs`) & danh sách khu vực đang hoạt động."""
    cfg = get_public_business_configs(db)
    area_names = tuple(
        str(name).strip()
        for name in db.scalars(
            select(Area.name)
            .where(Area.is_active.is_(True))
            .order_by(Area.id.asc())
        ).all()
        if str(name).strip()
    )
    return LiveSystemPolicy(
        opening_hour=cfg.opening_hour,
        closing_hour=cfg.closing_hour,
        slot_step_minutes=cfg.slot_step_minutes,
        serving_duration_minutes=cfg.serving_duration_minutes,
        min_advance_hours=cfg.min_advance_hours,
        max_advance_days=cfg.max_advance_days,
        temp_hold_minutes=cfg.temp_hold_minutes,
        preorder_edit_cutoff_hours=cfg.preorder_edit_cutoff_hours,
        max_quantity_per_dish=cfg.max_quantity_per_dish,
        deposit_percent_with_food=cfg.deposit_percent_with_food,
        deposit_min_per_guest_vnd=cfg.deposit_min_per_guest_vnd,
        refund_full_hours=cfg.refund_full_hours,
        refund_half_hours=cfg.refund_half_hours,
        active_areas=area_names,
        hotline=DEFAULT_STAFF_HOTLINE,
    )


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
    guest_count: int | None = None
    budget_per_person: bool = False
    group_total_budget_vnd: int | None = None
    suggested_total_vnd: int | None = None
    requested_tags: tuple[str, ...] = ()
    policy_topics: tuple[str, ...] = ()
    live_policy: LiveSystemPolicy | None = None
    unavailable_mentioned_dishes: list[str] = field(default_factory=list)
    missing_data: bool = False
    missing_data_reason: str | None = None
    staff_hotline: str = DEFAULT_STAFF_HOTLINE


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
        # (giữ dấu tiếng Việt nếu câu hỏi có dấu để tránh "năm"/"thành" khớp nhầm "Lẩu nấm ... thanh ngọt")
        if db is not None:
            query_is_unaccented = _is_unaccented_query(query)
            cmp_tokens = set(
                _tokenize_vi(query) if query_is_unaccented else _tokenize_vi_exact(query)
            )
            if len(cmp_tokens) >= 2:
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
                    dish_tokens = set(
                        _tokenize_vi(dish_name)
                        if query_is_unaccented
                        else _tokenize_vi_exact(dish_name)
                    )
                    if len(cmp_tokens & dish_tokens) >= 2:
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
    def _detect_policy_intent(norm_query: str) -> tuple[str, ...]:
        topics: list[str] = []
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("gio mo cua", "mo cua", "dong cua", "may gio", "gio phuc vu", "gio lam viec", "cuoi tuan", "ngay le")
        ):
            topics.append("hours")
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("dat coc", "tien coc", "coc bao nhieu", "coc truoc", "ty le coc", "can coc", "muc coc", "coc")
        ):
            topics.append("deposit")
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("huy dat", "huy ban", "huy don", "huy cho", "hoan coc", "hoan tien", "khong den", "no-show", "no show", "doi lich", "doi ban")
        ):
            topics.append("cancellation")
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("giu ban", "dat truoc", "khung gio", "thoi luong", "toi da", "bao lau", "bao nhieu ngay")
        ):
            topics.append("booking_rules")
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("sua mon", "chinh sua mon", "them mon", "xoa mon", "dat mon truoc", "han chot", "bao nhieu phan")
        ):
            topics.append("preorder_rules")
        if any(
            _contains_phrase(norm_query, kw)
            for kw in ("dia chi", "o dau", "khu vuc", "san vuon", "tang tret", "vip", "phong rieng", "hotline", "so dien thoai", "lien he")
        ):
            topics.append("areas_info")
        return tuple(topics)

    @classmethod
    def _extract_requested_tags(
        cls,
        norm_query: str,
        *,
        want_non_spicy: bool,
        want_mild_spicy: bool,
    ) -> tuple[str, ...]:
        matched: list[str] = []
        for canonical_tag, synonyms in _TAG_SYNONYMS.items():
            if canonical_tag == "cay" and (want_non_spicy or want_mild_spicy):
                continue
            if canonical_tag == "it cay" and want_non_spicy:
                continue
            if any(_contains_phrase(norm_query, phrase) for phrase in synonyms):
                matched.append(canonical_tag)
        return tuple(matched)

    @staticmethod
    def _is_simple_greeting(norm_query: str) -> bool:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", norm_query)
        cleaned = " ".join(cleaned.split())
        if not cleaned:
            return True
        if cleaned in _SIMPLE_GREETING_PHRASES:
            return True
        tokens = cleaned.split()
        if len(tokens) <= 4 and any(
            _contains_phrase(cleaned, g) for g in _SIMPLE_GREETING_PHRASES
        ):
            return True
        return False

    @staticmethod
    def _resolve_group_total_budget(
        norm_query: str,
        *,
        guest_count: int | None,
        max_budget: int | None,
        is_per_person: bool,
    ) -> int | None:
        if guest_count is None or guest_count < 2 or max_budget is None:
            return None
        if is_per_person:
            return max_budget * guest_count
        if max_budget >= 200_000 or any(
            _contains_phrase(norm_query, kw) for kw in _GROUP_TOTAL_BUDGET_PHRASES
        ):
            return max_budget
        return None

    @staticmethod
    def _select_dishes_for_group_budget(
        scored: list[RetrievedDish],
        *,
        group_budget: int,
        max_dishes: int,
    ) -> list[RetrievedDish]:
        """Chọn tổ hợp món cân đối nhiều danh mục sao cho tổng giá <= `group_budget`."""
        selected: list[RetrievedDish] = []
        remaining = list(scored)
        running_total = 0
        category_counts: dict[str, int] = {}

        # Vòng 1: ưu tiên mỗi danh mục tối đa 1 món trước để bữa ăn cân đối
        while len(selected) < max_dishes and remaining:
            picked_idx: int | None = None
            for idx, dish in enumerate(remaining):
                if running_total + dish.price > group_budget:
                    continue
                if category_counts.get(dish.category, 0) == 0:
                    picked_idx = idx
                    break
            if picked_idx is None:
                break
            chosen = remaining.pop(picked_idx)
            selected.append(chosen)
            running_total += chosen.price
            category_counts[chosen.category] = category_counts.get(chosen.category, 0) + 1

        # Vòng 2: bổ sung thêm món có điểm cao nhất còn vừa ngân sách
        while len(selected) < max_dishes and remaining:
            picked_idx = None
            for idx, dish in enumerate(remaining):
                if running_total + dish.price <= group_budget:
                    picked_idx = idx
                    break
            if picked_idx is None:
                break
            chosen = remaining.pop(picked_idx)
            selected.append(chosen)
            running_total += chosen.price

        # Nếu chưa đủ món (VD ngân sách rất thấp) -> trả món rẻ nhất vừa ngân sách nếu có
        if not selected:
            affordable = [d for d in scored if d.price <= group_budget]
            affordable.sort(key=lambda item: (item.price, item.id))
            return affordable[:1]

        return selected

    @staticmethod
    def _find_out_of_stock_mentions(db: Session, query: str) -> list[str]:
        tokens = set(_tokenize_vi(query))
        if len(tokens) < 2:
            return []
        rows = list(
            db.scalars(
                select(Dish)
                .join(Category, Dish.category_id == Category.id)
                .where(
                    Dish.status == "out_of_stock",
                    Dish.is_deleted.is_(False),
                    Category.is_deleted.is_(False),
                )
                .order_by(Dish.id.asc())
            ).all()
        )
        mentions: list[str] = []
        for dish in rows:
            dish_tokens = set(_tokenize_vi(dish.name))
            if len(tokens & dish_tokens) >= 2:
                mentions.append(
                    f"{dish.name} ({format_vnd(dish.price)} — hiện Tạm hết)"
                )
        return mentions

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
        min_budget, max_budget, is_per_person = extract_budget_info(query)
        guest_count = extract_guest_count_for_menu(query)
        group_total_budget = self._resolve_group_total_budget(
            norm_query,
            guest_count=guest_count,
            max_budget=max_budget,
            is_per_person=is_per_person,
        )
        avoid_seafood = self._is_seafood_allergy_query(norm_query)
        want_non_spicy = self._is_non_spicy_query(norm_query)
        want_mild_spicy = self._is_mild_spicy_query(norm_query)
        requested_tags = self._extract_requested_tags(
            norm_query,
            want_non_spicy=want_non_spicy,
            want_mild_spicy=want_mild_spicy,
        )
        wants_drinks = any(
            _contains_phrase(norm_query, kw) for kw in _DRINK_QUERY_KEYWORDS
        )
        want_vegetarian = (
            _contains_phrase(norm_query, "mon chay")
            or _contains_phrase(norm_query, "an chay")
            or _contains_phrase(raw_lower_query, "chay")
        )

        # Kiểm tra câu hỏi nhắc món không tồn tại trong thực đơn nhà hàng (VD: sushi, pizza, tôm hùm, buffet...)
        matched_non_existent = [
            item for item in _NON_EXISTENT_MENU_ITEMS if _contains_phrase(norm_query, item)
        ]
        if matched_non_existent:
            has_real_name_match = any(
                _contains_phrase(normalize_vi_text(d.name), item)
                for d in available_dishes
                for item in matched_non_existent
            )
            if not has_real_name_match:
                return []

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

            if group_total_budget is not None:
                if dish.price > group_total_budget:
                    continue
            else:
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
            if want_mild_spicy and (
                "it cay" in tags_norm_list or "khong cay" in tags_norm_list
            ):
                score += 3.0
            if want_vegetarian and is_vegetarian_dish:
                score += 4.0

            for req_tag in requested_tags:
                if req_tag in ("khong cay", "it cay", "chay"):
                    continue
                if req_tag in tags_norm_list or _contains_phrase(cat_norm, req_tag):
                    score += 5.0
                elif req_tag == "cay" and is_spicy_strong:
                    score += 5.0
                elif req_tag == "hai san" and self._contains_seafood(dish):
                    score += 4.0

            if guest_count is not None and guest_count >= 3 and (
                "nhom 4 nguoi" in tags_norm_list or "gia dinh" in tags_norm_list
            ):
                score += 3.0
            elif any(kw in norm_query for kw in ("nhom", "gia dinh", "4 nguoi")) and (
                "nhom 4 nguoi" in tags_norm or "gia dinh" in tags_norm
            ):
                score += 2.5

            if (want_non_spicy or group_total_budget is not None or guest_count is not None) and (
                cat_norm == "trang mieng & do uong" and not wants_drinks
            ):
                score -= 2.0

            if "dac san" in tags_norm or "ban chay" in tags_norm:
                score += 0.5

            # Nếu người dùng hỏi chung ("gợi ý món ăn", "hôm nay có món gì") hoặc lọc không cay / theo nhóm -> giữ món phù hợp
            if (
                score > 0
                or not query_tokens
                or want_non_spicy
                or want_mild_spicy
                or group_total_budget is not None
                or guest_count is not None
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
        if group_total_budget is not None:
            return self._select_dishes_for_group_budget(
                scored,
                group_budget=group_total_budget,
                max_dishes=max_dishes,
            )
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
        query_is_unaccented = _is_unaccented_query(query)
        query_tokens = (
            _tokenize_vi(query) if query_is_unaccented else _tokenize_vi_exact(query)
        )
        scored: list[RetrievedDoc] = []

        for doc in active_docs:
            title_tokens = set(
                _tokenize_vi(doc.title)
                if query_is_unaccented
                else _tokenize_vi_exact(doc.title)
            )
            content_tokens = set(
                _tokenize_vi(doc.content)
                if query_is_unaccented
                else _tokenize_vi_exact(doc.content)
            )
            score = 0.0

            for tok in query_tokens:
                if tok in title_tokens:
                    score += 3.0
                if tok in content_tokens:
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
        """Truy xuất đồng thời thực đơn Đang bán, cấu hình động (`business_configs`) & tri thức RAG realtime."""
        norm_query = normalize_vi_text(query)
        min_budget, max_budget, is_per_person = extract_budget_info(query)
        guest_count = extract_guest_count_for_menu(query)
        group_total_budget = self._resolve_group_total_budget(
            norm_query,
            guest_count=guest_count,
            max_budget=max_budget,
            is_per_person=is_per_person,
        )
        want_non_spicy = self._is_non_spicy_query(norm_query)
        want_mild_spicy = self._is_mild_spicy_query(norm_query)
        requested_tags = self._extract_requested_tags(
            norm_query,
            want_non_spicy=want_non_spicy,
            want_mild_spicy=want_mild_spicy,
        )
        policy_topics = self._detect_policy_intent(norm_query)
        live_policy = load_live_system_policy(db)

        has_non_existent_item = any(
            _contains_phrase(norm_query, item) for item in _NON_EXISTENT_MENU_ITEMS
        )
        has_menu_intent = self.detect_menu_intent(query, db=db) or has_non_existent_item
        dishes = (
            self.retrieve_dishes(db, query, max_dishes=max_dishes)
            if has_menu_intent
            else []
        )
        unavailable_mentioned = (
            self._find_out_of_stock_mentions(db, query) if has_menu_intent else []
        )

        # Kiểm tra nếu tên món tồn tại thực tế trong DB dù có chứa từ khóa món lạ
        has_unverified_facility = any(
            _contains_phrase(norm_query, phrase)
            for phrase in _UNVERIFIED_FACILITY_PHRASES
        )

        all_docs = self.retrieve_knowledge_docs(db, query, max_docs=max_docs)
        matched_docs = [doc for doc in all_docs if doc.score > 0]
        strong_docs = [doc for doc in all_docs if doc.score >= 3.0]
        if has_menu_intent:
            docs = matched_docs[: min(max_docs, 2)] if matched_docs else all_docs[:1]
        else:
            docs = matched_docs if matched_docs else all_docs[: min(max_docs, 2)]

        # Phát hiện trường hợp thiếu dữ liệu để AI tuyệt đối không bịa thông tin (US-30 AC 3)
        missing_data = False
        missing_data_reason: str | None = None
        if has_non_existent_item and not dishes and not unavailable_mentioned:
            missing_data = True
            missing_data_reason = "no_matching_dish"
        elif has_menu_intent and not dishes and not unavailable_mentioned:
            missing_data = True
            missing_data_reason = "no_matching_dish"
        elif has_unverified_facility and not dishes:
            missing_data = True
            missing_data_reason = "unverified_facility_or_policy"
        elif (
            not has_menu_intent
            and not policy_topics
            and not strong_docs
            and not self._is_simple_greeting(norm_query)
        ):
            missing_data = True
            missing_data_reason = "no_knowledge_found"

        suggested_total = sum(d.price for d in dishes) if dishes else None
        return RagContext(
            query=query,
            has_menu_intent=has_menu_intent,
            budget_min_vnd=min_budget,
            budget_max_vnd=max_budget,
            dishes=dishes,
            knowledge_docs=docs,
            retrieved_at=now_gmt7(),
            guest_count=guest_count,
            budget_per_person=is_per_person,
            group_total_budget_vnd=group_total_budget,
            suggested_total_vnd=suggested_total,
            requested_tags=requested_tags,
            policy_topics=policy_topics,
            live_policy=live_policy,
            unavailable_mentioned_dishes=unavailable_mentioned,
            missing_data=missing_data,
            missing_data_reason=missing_data_reason,
            staff_hotline=live_policy.hotline,
        )

    @staticmethod
    def build_dish_cards(dishes: list[RetrievedDish]) -> list[dict[str, Any]]:
        """Xuất mảng `dish_cards[]` theo đúng hợp đồng Chat API Contract."""
        return [dish.to_dish_card() for dish in dishes]
