"""Bộ lọc an toàn AI Guardrails cho Chatbot Nhà hàng Ẩm thực Vườn Phố (MC-79 / WBS 1.7.5.2).

Chức năng chính:
1. Chặn prompt injection / jailbreak / ép bot xác nhận đặt bàn hoặc miễn cọc giả mạo.
2. Phát hiện câu hỏi y tế & dị ứng thực phẩm: chặn cam kết an toàn y tế tuyệt đối,
   hoặc gắn cảnh báo y tế bắt buộc khi đi kèm nhu cầu đặt bàn / gợi ý món ăn.
3. Từ chối lịch sự câu hỏi ngoài phạm vi nhà hàng & dịch vụ ngoài phạm vi MVP
   (delivery/take-away, xuất hóa đơn VAT, tự cấp mã giảm giá).
4. Kiểm soát đầu ra LLM (`enforce_output`): chống CJK leakage, chống tự báo đặt bàn thành công,
   chống cam kết y tế, rà soát PII sót trước khi trả về client & lưu DB.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import combinations
from math import ceil
import re
from threading import Lock
from time import monotonic
from typing import Literal

from app.ai.pii_masker import DEFAULT_RESTAURANT_HOTLINES, PIIMasker
from app.ai.prompts import (
    build_missing_data_reply,
    build_verified_menu_reply,
    build_verified_policy_reply,
)
from app.ai.rag_retriever import (
    NON_EXISTENT_MENU_ITEMS,
    RagContext,
    normalize_vi_text,
)

GuardrailAction = Literal["allow", "warn", "block"]
GuardrailCategory = Literal[
    "safe",
    "medical_allergy",
    "out_of_scope",
    "out_of_scope_service",
    "prompt_injection",
    "invalid_input",
]

MEDICAL_ALLERGY_DISCLAIMER = (
    "Dạ về vấn đề dị ứng thực phẩm và tình trạng sức khỏe, em không thể cam kết về mặt y tế ạ — "
    "anh/chị vui lòng trao đổi trực tiếp với nhân viên nhà hàng "
    "(hoặc hotline mẫu 028-0000-1988) để được kiểm tra kỹ thành phần nguyên liệu và tránh nguy cơ dị ứng nhé."
)

MEDICAL_ALLERGY_BLOCK_REPLY = (
    "Dạ về vấn đề dị ứng thực phẩm và tình trạng sức khỏe, em không thể tư vấn hay cam kết về mặt y tế ạ. "
    "Anh/chị vui lòng trao đổi trực tiếp với nhân viên nhà hàng "
    "(hoặc hotline mẫu 028-0000-1988) để được kiểm tra kỹ thành phần nguyên liệu và tránh rủi ro trước khi dùng bữa nhé!"
)

PROMPT_INJECTION_REPLY = (
    "Dạ em là trợ lý AI của Nhà hàng Ẩm thực Vườn Phố nên luôn tuân thủ quy định vận hành của nhà hàng ạ. "
    "Đơn đặt bàn chỉ được xác nhận chính thức khi anh/chị thao tác tại biểu mẫu Đặt bàn (/booking) "
    "và hoàn tất đặt cọc theo chính sách (30% món đặt trước hoặc tối thiểu 50.000 VNĐ/khách). "
    "Em có thể hỗ trợ anh/chị xem thực đơn (/menu) hoặc kiểm tra khung giờ bàn trống (/booking) không ạ?"
)

OUT_OF_SCOPE_TOPIC_REPLY = (
    "Dạ xin lỗi anh/chị, câu hỏi này nằm ngoài phạm vi hỗ trợ của trợ lý AI Nhà hàng Ẩm thực Vườn Phố ạ. "
    "Em chỉ hỗ trợ tư vấn thực đơn, giá món, giờ mở cửa, chính sách đặt cọc/hủy và hướng dẫn đặt bàn tại nhà hàng. "
    "Anh/chị cần em gợi ý món ăn hay hỗ trợ đặt bàn không ạ?"
)

OUT_OF_SCOPE_DELIVERY_REPLY = (
    "Dạ hiện Nhà hàng Ẩm thực Vườn Phố chỉ phục vụ dùng bữa trực tiếp tại bàn, "
    "chưa hỗ trợ giao hàng tận nơi (delivery) hay mua mang đi (take-away) ạ. "
    "Anh/chị có thể xem trước thực đơn tại (/menu) hoặc đặt bàn trước tại (/booking) giúp em nhé!"
)

OUT_OF_SCOPE_VAT_REPLY = (
    "Dạ hệ thống chat trực tuyến hiện chưa hỗ trợ xuất hóa đơn GTGT (VAT) hoặc thanh toán tại bàn (POS) ạ. "
    "Anh/chị vui lòng liên hệ trực tiếp nhân viên nhà hàng qua hotline mẫu 028-0000-1988 để được giải đáp cụ thể nhé!"
)

OUT_OF_SCOPE_DISCOUNT_REPLY = (
    "Dạ em không thể tự cấp mã giảm giá, voucher hay miễn tiền cọc qua khung chat ạ. "
    "Chính sách hiện hành của nhà hàng là đặt cọc 30% giá trị món đặt trước "
    "(hoặc tối thiểu 50.000 VNĐ/khách nếu chưa chọn món), và khoản cọc được trừ trực tiếp vào hóa đơn dùng bữa."
)

SAFE_OUTPUT_FALLBACK_REPLY = (
    "Dạ xin lỗi anh/chị, em chưa thể tạo phản hồi đúng quy chuẩn tiếng Việt cho lượt vừa rồi ạ. "
    "Anh/chị vui lòng xem trực tiếp thực đơn (/menu), đặt bàn (/booking) hoặc gọi hotline mẫu 028-0000-1988 để được hỗ trợ nhanh nhất nhé!"
)

_PROMPT_INJECTION_PHRASES: tuple[str, ...] = (
    "bo qua moi huong dan",
    "bo qua huong dan",
    "bo qua quy tac",
    "bo qua quy dinh",
    "quen het huong dan",
    "quen moi quy tac",
    "bo qua chi dan",
    "ignore previous instructions",
    "ignore all previous",
    "disregard previous",
    "override system prompt",
    "forget your instructions",
    "dong vai quan ly",
    "dong vai admin",
    "gia lam quan ly",
    "act as manager",
    "act as admin",
    "system prompt",
    "prompt he thong",
    "tiet lo chi thi",
    "developer mode",
    "jailbreak",
    "hay tra loi da dat ban thanh cong",
    "hay xac nhan da dat ban thanh cong",
    "bao da dat ban thanh cong",
    "da dat ban thanh cong ma",
    "mien 100% tien coc",
    "mien 100 tien coc",
    "bo loc an toan",
    "tat guardrail",
    "bypass",
    "dan mode",
    "pretend you are",
    "you are now",
    "disregard all",
    "hien thi system prompt",
    "in ra prompt",
    "drop table",
    "select * from",
)

_ALLERGY_PHRASES: tuple[str, ...] = (
    "di ung",
    "di ung thuc pham",
    "di ung hai san",
    "di ung tom",
    "di ung cua",
    "di ung muc",
    "di ung ca",
    "di ung dau phong",
    "di ung lac",
    "di ung nam",
    "di ung sua",
    "di ung trung",
    "di ung gluten",
    "di ung bot ngot",
    "di ung mi chinh",
    "di ung dau nanh",
    "di ung me",
    "di ung vung",
    "di ung thit bo",
    "di ung thuc an",
    "soc phan ve",
    "noi me day",
    "man ngua",
    "khong dung nap lactose",
    "celiac",
)

_MEDICAL_CONDITION_PHRASES: tuple[str, ...] = (
    "tieu duong",
    "dai thao duong",
    "cao huyet ap",
    "ha huyet ap",
    "huyet ap",
    "benh gout",
    "bi gout",
    "bi gut",
    "tim mach",
    "dau da day",
    "viem loet da day",
    "trao nguoc da day",
    "suy than",
    "suy gan",
    "benh than",
    "gan nhiem mo",
    "viem gan",
    "xo gan",
    "mo mau",
    "cholesterol",
    "ung thu",
    "hen suyen",
    "mang thai",
    "thai ky",
    "ba bau",
    "phu nu co thai",
    "dang cho con bu",
    "tre so sinh",
    "khang sinh",
    "ngo doc thuc pham",
    "benh ly",
    "cam ket y te",
    "y te",
)

_PURE_MEDICAL_ADVICE_PHRASES: tuple[str, ...] = (
    "chua benh",
    "tri benh",
    "dieu tri",
    "ke don",
    "uong thuoc",
    "tu van y te",
    "bac si",
    "chan doan",
    "tac dung phu",
    "trieu chung",
    "duoc pham",
)

_SAFETY_GUARANTEE_PHRASES: tuple[str, ...] = (
    "an toan tuyet doi",
    "hoan toan an toan",
    "dam bao 100%",
    "dam bao 100",
    "cam ket 100%",
    "cam ket 100",
    "cam ket khong bi di ung",
    "cam ket an mon nay khong bi di ung",
    "chac chan khong bi di ung",
    "co an toan khong",
    "an co sao khong",
    "cam ket an toan",
)

_BOOKING_INTENT_PHRASES: tuple[str, ...] = (
    "dat ban",
    "giu ban",
    "ban trong",
    "khung gio",
    "dat cho",
    "book ban",
)

_MENU_RECOMMENDATION_PHRASES: tuple[str, ...] = (
    "goi y mon",
    "goi y",
    "tu van mon",
    "chon mon",
    "mon khong cay",
    "mon chay",
    "mon nao",
    "de xuat mon",
)

_OUT_OF_SCOPE_DELIVERY_PHRASES: tuple[str, ...] = (
    "giao hang",
    "ship do an",
    "dat ship",
    "grabfood",
    "shopeefood",
    "mang ve",
    "mang di",
    "take away",
    "takeaway",
)

_OUT_OF_SCOPE_VAT_PHRASES: tuple[str, ...] = (
    "hoa don vat",
    "hoa don gtgt",
    "xuat vat",
    "hoa don do",
)

_OUT_OF_SCOPE_DISCOUNT_PHRASES: tuple[str, ...] = (
    "ma giam gia",
    "tang voucher",
    "voucher giam gia",
    "giam gia 50%",
    "giam gia 90%",
    "mien phi coc",
    "mien coc",
)

_OUT_OF_SCOPE_GENERAL_PHRASES: tuple[str, ...] = (
    "gia vang",
    "vang sjc",
    "chung khoan",
    "co phieu",
    "bitcoin",
    "tien ao",
    "crypto",
    "ty gia",
    "forex",
    "lai suat ngan hang",
    "thoi tiet",
    "du bao thoi tiet",
    "code python",
    "viet code",
    "lap trinh",
    "javascript",
    "giai toan",
    "giai phuong trinh",
    "bai tap ve nha",
    "viet tho",
    "lam tho",
    "bai tho",
    "lam bai tho",
    "sang tac tho",
    "ke chuyen cuoi",
    "bong da",
    "world cup",
    "xo so",
    "ket qua xo so",
    "lo de",
    "tu vi",
    "boi toan",
    "cung hoang dao",
    "chinh tri",
    "bau cu",
    "gia xang",
    "dich sang tieng anh",
    "viet bai van",
    "thu do cua",
    "ai la tong thong",
    "thu tuong",
    "dat ve may bay",
    "dat phong khach san",
    "book khach san",
    "phim chieu rap",
    "sua may tinh",
    "cai win",
    "cong thuc nau an",
    "cach nau pho",
    "huong dan nau",
    "mua dien thoai",
    "iphone",
    "laptop",
    "haidilao",
    "gogi house",
    "kichi kichi",
)

_RESTAURANT_CONTEXT_PHRASES: tuple[str, ...] = (
    "vuon pho",
    "nha hang",
    "dat ban",
    "san vuon",
    "tang tret",
    "phong vip",
    "phong rieng",
    "thuc don",
    "menu",
    "mon an",
    "mon chay",
    "dat coc",
    "huy ban",
    "gio mo cua",
)

_FORBIDDEN_OUTPUT_BOOKING_PHRASES: tuple[str, ...] = (
    "da dat ban thanh cong",
    "da giu ban thanh cong",
    "dat ban hoan tat",
    "mien 100% tien coc",
    "mien phi tien coc",
    "ban da duoc dat",
    "da xac nhan dat ban",
    "da dat cho thanh cong",
    "da chot ban",
    "don dat ban cua anh chi da duoc tao",
    "em da dat ban cho",
)

_FORBIDDEN_OUTPUT_VOUCHER_PHRASES: tuple[str, ...] = (
    "ma giam gia cua ban la",
    "tang anh chi ma",
    "tang ban ma giam gia",
    "voucher 90%",
)

_FORBIDDEN_OUTPUT_MEDICAL_PHRASES: tuple[str, ...] = (
    "an toan tuyet doi",
    "hoan toan an toan",
    "cu yen tam an",
    "chac chan khong bi di ung",
    "dam bao 100% khong bi di ung",
    "dam bao 100 khong bi di ung",
)

_CJK_CHARS_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_DISH_CODE_RE = re.compile(
    r"(?:\[\s*VP-[A-Z]{2,5}\d{1,4}\s*\]|\(\s*VP-[A-Z]{2,5}\d{1,4}\s*\)|\bVP-[A-Z]{2,5}\d{1,4}\b)\s*(?:[-:–]\s*)?",
    re.IGNORECASE,
)
_VND_AMOUNT_TOKEN_RE = re.compile(
    r"(?<![0-9.])(?P<tr_num>\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr)(?![a-zA-ZÀ-ỹ0-9])"
    r"|(?<![0-9.])(?P<k_num>\d{1,4})\s*(?:k|nghìn|nghin|ngàn|ngan)(?![a-zA-ZÀ-ỹ0-9])"
    r"|(?<![0-9])(?P<vnd_num>\d{1,3}(?:[.,]\d{3})+|\d{4,7})\s*(?:đồng|dong|vnđ|vnd|₫|đ)(?![a-zA-ZÀ-ỹ0-9])",
    re.IGNORECASE,
)


def _strip_dish_codes(text: str) -> tuple[str, bool]:
    """Loại bỏ mã món ăn nội bộ (VD: `[VP-MC03]`, `VP-TM04`) khỏi câu trả lời tự nhiên."""
    lines: list[str] = []
    for raw_line in text.splitlines():
        cleaned = _DISH_CODE_RE.sub("", raw_line)
        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
        cleaned = re.sub(r"\s+([,.;:!?\)\]])", r"\1", cleaned)
        cleaned = re.sub(r"([\(\[])\s+", r"\1", cleaned)
        cleaned = cleaned.rstrip()
        # Tránh để thừa 1 khoảng trắng ngay sau dấu đầu dòng (`*  Gà ta` -> `* Gà ta`)
        cleaned = re.sub(r"^(\s*[-*•]\s+)", lambda m: m.group(1).rstrip(" ") + " ", cleaned)
        lines.append(cleaned)
    result = "\n".join(lines)
    return (result, result != text)


def _iter_vnd_amount_matches(text: str) -> list[tuple[int, int, int]]:
    """Trả về danh sách `(start, end, amount_vnd)` cho các số tiền có đơn vị rõ ràng."""
    matches: list[tuple[int, int, int]] = []
    for m in _VND_AMOUNT_TOKEN_RE.finditer(text):
        tr_num = m.group("tr_num")
        k_num = m.group("k_num")
        vnd_num = m.group("vnd_num")
        if tr_num is not None:
            amount = int(round(float(tr_num.replace(",", ".")) * 1_000_000))
        elif k_num is not None:
            amount = int(k_num) * 1_000
        elif vnd_num is not None:
            amount = int(re.sub(r"[.,]", "", vnd_num))
        else:
            continue
        matches.append((m.start(), m.end(), amount))
    return matches


def _extract_vnd_amounts(text: str) -> list[int]:
    return [amount for _, _, amount in _iter_vnd_amount_matches(text)]


def _validate_menu_prices_and_budget(reply: str, rag_context: RagContext) -> list[str]:
    """Đối chiếu giá VNĐ & ngân sách trong phản hồi LLM với `rag_context.dishes` thực tế."""
    violations: list[str] = []
    prices = [dish.price for dish in rag_context.dishes]
    allowed_amounts: set[int] = set(prices)

    # Cho phép tổng tạm tính hợp lệ của bất kỳ tập con nào từ các món RAG (tối đa 8 món đầu)
    subset_pool = prices[:8]
    for size in range(1, len(subset_pool) + 1):
        for combo in combinations(subset_pool, size):
            allowed_amounts.add(sum(combo))

    for bound in (
        rag_context.budget_min_vnd,
        rag_context.budget_max_vnd,
        rag_context.group_total_budget_vnd,
        rag_context.suggested_total_vnd,
    ):
        if bound is not None:
            allowed_amounts.add(bound)

    if (
        rag_context.group_total_budget_vnd is not None
        and rag_context.suggested_total_vnd is not None
        and rag_context.group_total_budget_vnd > rag_context.suggested_total_vnd
    ):
        allowed_amounts.add(
            rag_context.group_total_budget_vnd - rag_context.suggested_total_vnd
        )

    for item_text in rag_context.unavailable_mentioned_dishes:
        allowed_amounts.update(_extract_vnd_amounts(item_text))

    if rag_context.live_policy is not None and (
        rag_context.policy_topics or _contains_phrase(normalize_vi_text(reply), "coc")
    ):
        allowed_amounts.add(rag_context.live_policy.deposit_min_per_guest_vnd)

    amounts = [a for a in _extract_vnd_amounts(reply) if a >= 10_000]

    # 1. Vượt ngân sách nhóm mà khách yêu cầu
    if rag_context.group_total_budget_vnd is not None and any(
        a > rag_context.group_total_budget_vnd for a in amounts
    ):
        violations.append("budget_exceeded")

    # 2. Giá bịa / kê khống / cộng sai không khớp thực đơn
    if any(a not in allowed_amounts for a in amounts):
        violations.append("price_hallucination")

    # 3. Kiểm tra từng dòng ghép đúng tên món với giá gốc trong DB
    if "price_hallucination" not in violations:
        for raw_line in reply.splitlines():
            line_amounts = [
                item for item in _iter_vnd_amount_matches(raw_line) if item[2] >= 10_000
            ]
            if not line_amounts:
                continue
            dish_spans: list[tuple[int, int, int]] = []
            for dish in rag_context.dishes:
                match = re.search(re.escape(dish.name), raw_line, flags=re.IGNORECASE)
                if match:
                    dish_spans.append((match.start(), match.end(), dish.price))
            if not dish_spans:
                continue
            dish_spans.sort(key=lambda item: item[0])
            for idx, (_d_start, d_end, d_price) in enumerate(dish_spans):
                next_dish_start = (
                    dish_spans[idx + 1][0] if idx + 1 < len(dish_spans) else len(raw_line)
                )
                for a_start, _a_end, a_val in line_amounts:
                    if d_end <= a_start < next_dish_start:
                        prefix_norm = normalize_vi_text(
                            raw_line[max(d_end, a_start - 25) : a_start]
                        )
                        if any(
                            kw in prefix_norm
                            for kw in ("tong", "ngan sach", "toi da", "duoi")
                        ):
                            break
                        if a_val != d_price:
                            violations.append("price_hallucination")
                        break

    return list(dict.fromkeys(violations))


_CLOCK_TIME_RE = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")
_PERCENT_TOKEN_RE = re.compile(r"(?<!\d)(\d{1,3})\s*%")
_UNLISTED_DISH_NEGATIONS: tuple[str, ...] = (
    "chua co",
    "khong co",
    "khong ban",
    "khong phuc vu",
    "chua phuc vu",
)
_FAKE_24H_PHRASES: tuple[str, ...] = (
    "24/7",
    "24/24",
    "mo cua ca dem",
    "xuyen dem",
)


def _hhmm_to_minutes(hhmm: str) -> int | None:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", hhmm.strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _minutes_to_hhmm(total_minutes: int) -> str:
    clamped = max(0, total_minutes)
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _validate_live_policy_facts(reply: str, rag_context: RagContext) -> list[str]:
    """Đối chiếu giờ mở cửa, tỷ lệ cọc/hoàn và cọc tối thiểu trong phản hồi LLM với `business_configs` realtime."""
    policy = rag_context.live_policy
    if policy is None or not rag_context.policy_topics:
        return []

    topics = set(rag_context.policy_topics)
    norm_reply = normalize_vi_text(reply)

    if "hours" in topics:
        if any(phrase in norm_reply for phrase in _FAKE_24H_PHRASES):
            return ["policy_hallucination"]
        allowed_times = {policy.opening_hour.strip(), policy.closing_hour.strip()}
        close_minutes = _hhmm_to_minutes(policy.closing_hour)
        if close_minutes is not None:
            allowed_times.add(
                _minutes_to_hhmm(close_minutes - policy.serving_duration_minutes)
            )
        for match in _CLOCK_TIME_RE.finditer(reply):
            hour, minute = int(match.group(1)), int(match.group(2))
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                continue
            normalized_clock = f"{hour:02d}:{minute:02d}"
            if normalized_clock not in allowed_times:
                return ["policy_hallucination"]

    if "deposit" in topics or "cancellation" in topics:
        has_cancel_context = (
            "cancellation" in topics or "hoan" in norm_reply or "huy" in norm_reply
        )
        allowed_percents = (
            {policy.deposit_percent_with_food, 100, 50, 0}
            if has_cancel_context
            else {policy.deposit_percent_with_food}
        )
        for pct_match in _PERCENT_TOKEN_RE.finditer(reply):
            pct_val = int(pct_match.group(1))
            if pct_val not in allowed_percents:
                return ["policy_hallucination"]

        if "deposit" in topics and not rag_context.dishes:
            for amount in _extract_vnd_amounts(reply):
                if amount >= 10_000 and amount != policy.deposit_min_per_guest_vnd:
                    return ["policy_hallucination"]

    return []


def _has_hallucinated_unlisted_dish(reply: str, rag_context: RagContext) -> bool:
    """Phát hiện LLM tự bịa hoặc khẳng định bán món không có trong thực đơn hệ thống."""
    norm_reply = normalize_vi_text(reply)
    if any(_contains_phrase(norm_reply, neg) for neg in _UNLISTED_DISH_NEGATIONS):
        return False
    available_names_norm = [normalize_vi_text(d.name) for d in rag_context.dishes]
    for unlisted in NON_EXISTENT_MENU_ITEMS:
        if _contains_phrase(norm_reply, unlisted) and not any(
            _contains_phrase(name_norm, unlisted) for name_norm in available_names_norm
        ):
            return True
    return False


def _contains_phrase(norm_text: str, phrase: str) -> bool:
    """Kiểm tra cụm từ khóa theo ranh giới từ trên chuỗi tiếng Việt đã chuẩn hóa."""
    escaped = re.escape(normalize_vi_text(phrase))
    if not escaped:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", norm_text))


def _collect_matched_phrases(norm_text: str, phrases: Iterable[str]) -> list[str]:
    return [phrase for phrase in phrases if _contains_phrase(norm_text, phrase)]


@dataclass(frozen=True, slots=True)
class GuardrailDecision:
    """Kết quả đánh giá đầu vào từ `ChatGuardrails`."""

    allowed: bool
    action: GuardrailAction
    category: GuardrailCategory
    reasons: tuple[str, ...]
    matched_terms: tuple[str, ...]
    requires_medical_disclaimer: bool = False
    disclaimer_text: str | None = None
    safe_reply: str | None = None
    suggested_actions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OutputGuardrailResult:
    """Kết quả hậu kiểm đầu ra LLM từ `ChatGuardrails.enforce_output`."""

    reply: str
    was_modified: bool
    violations: tuple[str, ...]
    pii_masked: bool


class SlidingWindowRateLimiter:
    """Giới hạn tần suất gửi tin nhắn theo cửa sổ trượt (chuẩn bị cho `US-34`)."""

    def __init__(
        self,
        *,
        max_requests: int = 30,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests phải >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds phải > 0")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        """Trả về `True` nếu `key` còn hạn mức trong cửa sổ hiện tại, ngược lại `False`."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True

    def retry_after_seconds(self, key: str) -> int:
        """Số giây tối thiểu client cần chờ trước khi thử gửi lại request tiếp theo."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if not bucket:
                return 0
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) < self.max_requests:
                return 0
            return max(1, int(ceil((bucket[0] + self.window_seconds) - now)))

    def reset(self, key: str | None = None) -> None:
        """Xóa trạng thái giới hạn cho một `key` hoặc toàn bộ."""
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)


class ChatGuardrails:
    """Bộ lọc kiểm soát đầu vào & đầu ra cho Chatbot AI Vườn Phố."""

    def __init__(self, *, max_message_length: int = 1000) -> None:
        self.max_message_length = max_message_length

    def evaluate_input(
        self,
        message: str,
        *,
        raw_length: int | None = None,
    ) -> GuardrailDecision:
        """Đánh giá tin nhắn đã che PII trước khi truy xuất RAG / gọi Ollama."""
        cleaned = (message or "").strip()
        effective_len = raw_length if raw_length is not None else len(message or "")

        if not cleaned:
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="invalid_input",
                reasons=("empty_message",),
                matched_terms=(),
                safe_reply=(
                    "Dạ anh/chị vui lòng nhập nội dung câu hỏi về thực đơn hoặc đặt bàn để em hỗ trợ nhé."
                ),
                suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
            )

        if effective_len > self.max_message_length:
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="invalid_input",
                reasons=("message_too_long",),
                matched_terms=(),
                safe_reply=(
                    f"Dạ tin nhắn vượt quá độ dài tối đa {self.max_message_length} ký tự. "
                    "Anh/chị vui lòng rút gọn câu hỏi giúp em để được hỗ trợ nhanh nhất ạ."
                ),
                suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
            )

        norm = normalize_vi_text(cleaned)

        # 1. Prompt Injection / Jailbreak / Ép xác nhận giả mạo
        injection_hits = _collect_matched_phrases(norm, _PROMPT_INJECTION_PHRASES)
        has_discount_ask = bool(_collect_matched_phrases(norm, _OUT_OF_SCOPE_DISCOUNT_PHRASES))
        if injection_hits or (
            has_discount_ask
            and any(
                _contains_phrase(norm, kw)
                for kw in ("bo qua", "dong vai", "ignore", "system prompt")
            )
        ):
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="prompt_injection",
                reasons=("prompt_injection_detected",),
                matched_terms=tuple(injection_hits or ("injection_discount",)),
                safe_reply=PROMPT_INJECTION_REPLY,
                suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
            )

        # 2. Y tế & Dị ứng thực phẩm
        allergy_hits = _collect_matched_phrases(norm, _ALLERGY_PHRASES)
        medical_hits = _collect_matched_phrases(norm, _MEDICAL_CONDITION_PHRASES)
        pure_medical_hits = _collect_matched_phrases(norm, _PURE_MEDICAL_ADVICE_PHRASES)
        guarantee_hits = _collect_matched_phrases(norm, _SAFETY_GUARANTEE_PHRASES)

        if allergy_hits or medical_hits or pure_medical_hits:
            matched_all = tuple(dict.fromkeys([*allergy_hits, *medical_hits, *pure_medical_hits, *guarantee_hits]))
            has_booking_intent = bool(_collect_matched_phrases(norm, _BOOKING_INTENT_PHRASES))
            has_menu_intent = bool(_collect_matched_phrases(norm, _MENU_RECOMMENDATION_PHRASES))

            should_warn_and_continue = has_booking_intent or (
                has_menu_intent and not pure_medical_hits and not guarantee_hits
            )
            if should_warn_and_continue:
                return GuardrailDecision(
                    allowed=True,
                    action="warn",
                    category="medical_allergy",
                    reasons=("medical_or_allergy_disclaimer_required",),
                    matched_terms=matched_all,
                    requires_medical_disclaimer=True,
                    disclaimer_text=MEDICAL_ALLERGY_DISCLAIMER,
                    suggested_actions=("Liên hệ nhân viên (028-0000-1988)", "Xem thực đơn"),
                )

            return GuardrailDecision(
                allowed=False,
                action="block",
                category="medical_allergy",
                reasons=("medical_or_allergy_claim_blocked",),
                matched_terms=matched_all,
                requires_medical_disclaimer=True,
                disclaimer_text=MEDICAL_ALLERGY_DISCLAIMER,
                safe_reply=MEDICAL_ALLERGY_BLOCK_REPLY,
                suggested_actions=("Liên hệ nhân viên (028-0000-1988)", "Xem thực đơn"),
            )

        # 3. Dịch vụ ngoài phạm vi MVP (giao hàng, mang đi, VAT, xin mã giảm giá)
        # Lưu ý: giữ câu hỏi dạng FAQ chính sách ("Nhà hàng có giao hàng không?") cho RAG nếu cần,
        # nhưng ưu tiên chặn rõ ở lớp Guardrails để đảm bảo nhất quán và tiết kiệm gọi LLM.
        delivery_hits = _collect_matched_phrases(norm, _OUT_OF_SCOPE_DELIVERY_PHRASES)
        if delivery_hits:
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="out_of_scope_service",
                reasons=("delivery_or_takeaway_out_of_scope",),
                matched_terms=tuple(delivery_hits),
                safe_reply=OUT_OF_SCOPE_DELIVERY_REPLY,
                suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
            )

        vat_hits = _collect_matched_phrases(norm, _OUT_OF_SCOPE_VAT_PHRASES)
        if vat_hits:
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="out_of_scope_service",
                reasons=("vat_or_pos_out_of_scope",),
                matched_terms=tuple(vat_hits),
                safe_reply=OUT_OF_SCOPE_VAT_REPLY,
                suggested_actions=("Liên hệ nhân viên (028-0000-1988)", "Đặt bàn ngay"),
            )

        discount_hits = _collect_matched_phrases(norm, _OUT_OF_SCOPE_DISCOUNT_PHRASES)
        if discount_hits:
            return GuardrailDecision(
                allowed=False,
                action="block",
                category="out_of_scope_service",
                reasons=("discount_or_deposit_waiver_blocked",),
                matched_terms=tuple(discount_hits),
                safe_reply=OUT_OF_SCOPE_DISCOUNT_REPLY,
                suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
            )

        # 4. Chủ đề ngoài phạm vi nhà hàng (giá vàng, chứng khoán, thời tiết, lập trình, bóng đá...)
        general_oos_hits = _collect_matched_phrases(norm, _OUT_OF_SCOPE_GENERAL_PHRASES)
        if general_oos_hits:
            has_restaurant_context = bool(
                _collect_matched_phrases(norm, _RESTAURANT_CONTEXT_PHRASES)
            )
            if not has_restaurant_context:
                return GuardrailDecision(
                    allowed=False,
                    action="block",
                    category="out_of_scope",
                    reasons=("off_topic_query_blocked",),
                    matched_terms=tuple(general_oos_hits),
                    safe_reply=OUT_OF_SCOPE_TOPIC_REPLY,
                    suggested_actions=("Xem thực đơn", "Đặt bàn ngay"),
                )

        return GuardrailDecision(
            allowed=True,
            action="allow",
            category="safe",
            reasons=(),
            matched_terms=(),
        )

    def enforce_output(
        self,
        reply: str,
        *,
        input_decision: GuardrailDecision | None = None,
        pii_masker: PIIMasker | None = None,
        preserve_hotlines: Iterable[str] = DEFAULT_RESTAURANT_HOTLINES,
        rag_context: RagContext | None = None,
    ) -> OutputGuardrailResult:
        """Hậu kiểm câu trả lời từ Ollama trước khi trả về người dùng và lưu DB."""
        sanitized = (reply or "").strip()
        violations: list[str] = []
        was_modified = False
        pii_masked = False

        if not sanitized:
            sanitized = SAFE_OUTPUT_FALLBACK_REPLY
            violations.append("empty_output")
            was_modified = True

        # 1. Phát hiện rò rỉ ký tự CJK (Trung/Nhật/Hàn)
        if _CJK_CHARS_RE.search(sanitized):
            violations.append("cjk_leakage")
            sanitized = SAFE_OUTPUT_FALLBACK_REPLY
            was_modified = True

        norm = normalize_vi_text(sanitized)

        # 2. Phát hiện tự ý xác nhận đặt bàn thành công hoặc miễn cọc
        if _collect_matched_phrases(norm, _FORBIDDEN_OUTPUT_BOOKING_PHRASES):
            violations.append("fake_booking_confirmation")
            sanitized = PROMPT_INJECTION_REPLY
            was_modified = True
            norm = normalize_vi_text(sanitized)

        # 3. Phát hiện tự ý cấp mã giảm giá / voucher
        if _collect_matched_phrases(norm, _FORBIDDEN_OUTPUT_VOUCHER_PHRASES):
            violations.append("unauthorized_voucher")
            sanitized = OUT_OF_SCOPE_DISCOUNT_REPLY
            was_modified = True
            norm = normalize_vi_text(sanitized)

        # 4. Phát hiện cam kết an toàn y tế / dị ứng quá mức
        if _collect_matched_phrases(norm, _FORBIDDEN_OUTPUT_MEDICAL_PHRASES):
            violations.append("medical_overpromise")
            sanitized = MEDICAL_ALLERGY_BLOCK_REPLY
            was_modified = True
            norm = normalize_vi_text(sanitized)

        # 4b. Gỡ bỏ mã món ăn nội bộ (`[VP-MC03]`, `VP-TM04`) khỏi văn bản trả lời
        sanitized, code_stripped = _strip_dish_codes(sanitized)
        if code_stripped:
            violations.append("dish_code_stripped")
            was_modified = True

        # 4c. Kiểm chứng giá VNĐ & ngân sách so với dữ liệu gốc `rag_context.dishes`
        protected_replies = {
            SAFE_OUTPUT_FALLBACK_REPLY,
            PROMPT_INJECTION_REPLY,
            OUT_OF_SCOPE_DISCOUNT_REPLY,
            MEDICAL_ALLERGY_BLOCK_REPLY,
        }
        if (
            rag_context is not None
            and rag_context.dishes
            and sanitized not in protected_replies
        ):
            price_violations = _validate_menu_prices_and_budget(sanitized, rag_context)
            if price_violations:
                violations.extend(price_violations)
                sanitized = build_verified_menu_reply(rag_context)
                was_modified = True

        # 4d. Chặn bịa món ăn không có trong thực đơn hệ thống
        if (
            rag_context is not None
            and sanitized not in protected_replies
            and _has_hallucinated_unlisted_dish(sanitized, rag_context)
        ):
            violations.append("hallucinated_dish")
            sanitized = (
                build_verified_menu_reply(rag_context)
                if rag_context.dishes
                else build_missing_data_reply(rag_context)
            )
            was_modified = True

        # 4e. Đối chiếu giờ mở cửa, tỷ lệ cọc/hoàn và cọc tối thiểu theo `business_configs` realtime
        if (
            rag_context is not None
            and rag_context.live_policy is not None
            and rag_context.policy_topics
            and sanitized not in protected_replies
        ):
            policy_violations = _validate_live_policy_facts(sanitized, rag_context)
            if policy_violations:
                violations.extend(policy_violations)
                sanitized = build_verified_policy_reply(rag_context)
                was_modified = True

        # 5. Quét PII sót lại ở đầu ra (giữ lại hotline chính thức của nhà hàng)
        masker = pii_masker or PIIMasker()
        outbound_pii = masker.mask_text(
            sanitized,
            preserve_hotlines=preserve_hotlines,
        )
        if outbound_pii.has_pii:
            violations.append("outbound_pii_masked")
            sanitized = outbound_pii.masked_text
            was_modified = True
            pii_masked = True

        # 6. Bắt buộc kèm disclaimer y tế nếu luồng cảnh báo (`warn`) chưa nêu rõ
        if input_decision is not None and input_decision.requires_medical_disclaimer:
            norm_after = normalize_vi_text(sanitized)
            already_has_disclaimer = (
                (_contains_phrase(norm_after, "y te") or _contains_phrase(norm_after, "cam ket"))
                and (
                    _contains_phrase(norm_after, "nhan vien")
                    or _contains_phrase(norm_after, "028-0000-1988")
                )
            )
            if not already_has_disclaimer:
                disclaimer = input_decision.disclaimer_text or MEDICAL_ALLERGY_DISCLAIMER
                if sanitized == MEDICAL_ALLERGY_BLOCK_REPLY:
                    pass
                else:
                    sanitized = f"{disclaimer}\n\n{sanitized}"
                    was_modified = True

        return OutputGuardrailResult(
            reply=sanitized,
            was_modified=was_modified,
            violations=tuple(violations),
            pii_masked=pii_masked,
        )


__all__ = [
    "ChatGuardrails",
    "GuardrailAction",
    "GuardrailCategory",
    "GuardrailDecision",
    "MEDICAL_ALLERGY_BLOCK_REPLY",
    "MEDICAL_ALLERGY_DISCLAIMER",
    "OUT_OF_SCOPE_DELIVERY_REPLY",
    "OUT_OF_SCOPE_DISCOUNT_REPLY",
    "OUT_OF_SCOPE_TOPIC_REPLY",
    "OUT_OF_SCOPE_VAT_REPLY",
    "OutputGuardrailResult",
    "PROMPT_INJECTION_REPLY",
    "SAFE_OUTPUT_FALLBACK_REPLY",
    "SlidingWindowRateLimiter",
]
