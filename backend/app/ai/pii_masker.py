"""Bộ che thông tin định danh cá nhân (PII Masker v1) cho Chatbot AI Vườn Phố (MC-79 / WBS 1.7.5.2).

Che sạch Họ tên, SĐT Việt Nam (0x / +84 / 84) và Email TRƯỚC khi gửi sang Ollama
và TRƯỚC khi lưu log `chat_messages.masked_content`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

from app.ai.rag_retriever import normalize_vi_text

MASK_NAME = "[MASKED_NAME]"
MASK_PHONE = "[MASKED_PHONE]"
MASK_EMAIL = "[MASKED_EMAIL]"

DEFAULT_RESTAURANT_HOTLINES: tuple[str, ...] = (
    "028-0000-1988",
    "028 0000 1988",
    "02800001988",
)

_VI_UPPER = (
    "A-ZÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴ"
    "ÈÉẸẺẼÊỀẾỆỂỄ"
    "ÌÍỊỈĨ"
    "ÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠ"
    "ÙÚỤỦŨƯỪỨỰỬỮ"
    "ỲÝỴỶỸ"
    "Đ"
)
_VI_LOWER = (
    "a-zàáạảãâầấậẩẫăằắặẳẵ"
    "èéẹẻẽêềếệểễ"
    "ìíịỉĩ"
    "òóọỏõôồốộổỗơờớợởỡ"
    "ùúụủũưừứựửữ"
    "ỳýỵỷỹ"
    "đ"
)
_VI_ALL_LETTERS = f"{_VI_UPPER}{_VI_LOWER}"

_EMAIL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}"
    r"(?![A-Za-z0-9])"
)

# Mobile 10 digits: 0[35789]xxxxxxxx hoặc (+84|+84|84) [35789]xxxxxxxx
_MOBILE_INTL_PREFIX = r"(?:\(\s*\+84\s*\)|\+84|(?<![A-Za-z0-9])84)(?:[\s.-]*\(0\))?[\s.-]*"
_MOBILE_LOCAL_PREFIX = r"(?:\(\s*0[35789]\d?\s*\)|0[35789])"
_MOBILE_PHONE_PATTERN = re.compile(
    rf"(?<![\dA-Za-z+])"
    rf"(?:"
    rf"{_MOBILE_INTL_PREFIX}[35789](?:[\s.-]*\d){{8}}"
    rf"|"
    rf"\(\s*0[35789]\d\s*\)(?:[\s.-]*\d){{7}}"
    rf"|"
    rf"\(\s*0[35789]\d{{2}}\s*\)(?:[\s.-]*\d){{6}}"
    rf"|"
    rf"0[35789](?:[\s.-]*\d){{8}}"
    rf")"
    rf"(?![\d:])"
)

# Landline / legacy: 0[12] + 8..9 digits (tổng 10–11 số) hoặc +84 [12] + 8..9 digits
_LANDLINE_PHONE_PATTERN = re.compile(
    rf"(?<![\dA-Za-z+])"
    rf"(?:"
    rf"{_MOBILE_INTL_PREFIX}[12](?:[\s.-]*\d){{8,9}}"
    rf"|"
    rf"\(\s*0[12]\d\s*\)(?:[\s.-]*\d){{7,8}}"
    rf"|"
    rf"\(\s*0[12]\d{{2}}\s*\)(?:[\s.-]*\d){{6,7}}"
    rf"|"
    rf"0[12]\d?(?:[\s.-]*\d){{7,9}}"
    rf")"
    rf"(?![\d:])"
)

_DATE_LIKE_PREFIX = re.compile(
    r"^(?:\d{2}[.-]\d{2}[.-](?:19|20)\d{2}|(?:19|20)\d{2}[.-]\d{2}[.-]\d{2})$"
)

_EXPLICIT_NAME_CUES: tuple[str, ...] = (
    "tôi tên là",
    "mình tên là",
    "em tên là",
    "anh tên là",
    "chị tên là",
    "toi ten la",
    "minh ten la",
    "em ten la",
    "anh ten la",
    "chi ten la",
    "tên tôi là",
    "tên mình là",
    "tên em là",
    "tên anh là",
    "tên chị là",
    "ten toi la",
    "ten minh la",
    "ten em la",
    "ten anh la",
    "ten chi la",
    "tôi tên",
    "mình tên",
    "em tên",
    "anh tên",
    "chị tên",
    "toi ten",
    "minh ten",
    "em ten",
    "anh ten",
    "chi ten",
    "tên khách hàng",
    "ten khach hang",
    "tên khách",
    "ten khach",
    "họ và tên",
    "ho va ten",
    "họ tên",
    "ho ten",
    "khách hàng",
    "khach hang",
    "người đặt",
    "nguoi dat",
    "chủ tiệc",
    "chu tiec",
    "đặt dưới tên",
    "dat duoi ten",
    "đặt tên",
    "dat ten",
    "tên là",
    "ten la",
    "full name",
    "my name is",
    "name",
)

_SELF_INTRO_CUES: tuple[str, ...] = (
    "tôi là",
    "mình là",
    "em là",
    "anh là",
    "chị là",
    "toi la",
    "minh la",
    "em la",
    "anh la",
    "chi la",
)

_CONTACT_NAME_CUES: tuple[str, ...] = (
    "liên hệ anh",
    "liên hệ chị",
    "liên hệ em",
    "lien he anh",
    "lien he chi",
    "lien he em",
    "gọi cho anh",
    "gọi cho chị",
    "goi cho anh",
    "goi cho chi",
    "của anh",
    "của chị",
    "cua anh",
    "cua chi",
    "liên hệ",
    "lien he",
)

_CUE_EXPLICIT_PATTERN = re.compile(
    r"(?<![" + _VI_ALL_LETTERS + r"])"
    r"("
    + "|".join(re.escape(c) for c in sorted(_EXPLICIT_NAME_CUES, key=len, reverse=True))
    + r")"
    r"(?:\s*[:\-]\s*|\s+)",
    flags=re.IGNORECASE | re.UNICODE,
)

_CUE_SELF_PATTERN = re.compile(
    r"(?<![" + _VI_ALL_LETTERS + r"])"
    r"("
    + "|".join(re.escape(c) for c in sorted(_SELF_INTRO_CUES, key=len, reverse=True))
    + r")"
    r"\s+",
    flags=re.IGNORECASE | re.UNICODE,
)

_CUE_CONTACT_PATTERN = re.compile(
    r"(?<![" + _VI_ALL_LETTERS + r"])"
    r"("
    + "|".join(re.escape(c) for c in sorted(_CONTACT_NAME_CUES, key=len, reverse=True))
    + r")"
    r"(?:\s*[:\-]\s*|\s+)",
    flags=re.IGNORECASE | re.UNICODE,
)

_NAME_STOP_BIGRAMS: frozenset[str] = frozenset(
    {
        "dat ban",
        "so dien",
        "dien thoai",
        "nha hang",
        "khu vuc",
        "san vuon",
        "tang tret",
        "phong vip",
        "phong rieng",
        "toi mai",
        "ngay mai",
        "chieu mai",
        "sang mai",
        "trua mai",
        "hom nay",
        "hom qua",
        "thuc don",
        "mon an",
        "mon chay",
        "gia ca",
        "tien coc",
        "huy ban",
        "doi ban",
        "gio mo",
        "muon dat",
        "can dat",
        "cho minh",
        "cho toi",
        "cho anh",
        "cho chi",
        "cho nhom",
        "di ung",
        "tieu duong",
        "lien he",
        "khach hang",
        "nhan vien",
        "quan ly",
        "sinh vien",
        "vuon pho",
    }
)

_ALWAYS_STOPWORDS: frozenset[str] = frozenset(
    {
        "sdt",
        "so",
        "email",
        "mail",
        "gmail",
        "muon",
        "can",
        "hoi",
        "khong",
        "ko",
        "nhe",
        "ak",
        "hoac",
        "nhung",
        "roi",
        "nen",
        "cua",
        "ve",
        "tai",
        "ngay",
        "luc",
        "gio",
        "nguoi",
        "khach",
        "mon",
        "ban",
        "gia",
        "coc",
        "huy",
        "doi",
        "khu",
        "tang",
        "phong",
        "san",
        "giam",
        "nhan",
        "vien",
        "hang",
        "gi",
        "nao",
        "nay",
        "dat",
        "nhom",
        "hotline",
        "oi",
        "zalo",
        "facebook",
        "aloha",
    }
)

# Khớp chính xác chữ thường có dấu hoặc các từ nối phổ biến không dùng làm tên
_EXACT_LOWER_STOPWORDS: frozenset[str] = frozenset(
    {
        "là",
        "và",
        "thì",
        "có",
        "cho",
        "ở",
        "từ",
        "đến",
        "với",
        "để",
        "vì",
        "đó",
        "này",
        "kia",
        "ạ",
        "nha",
        "nhé",
        "ơi",
        "đi",
        "bị",
        "tôi",
        "mình",
        "em",
        "anh",
        "chị",
        "quý",
        "xin",
        "cảm",
        "lúc",
        "vào",
        "ra",
        "tại",
    }
)

_ROLE_OR_COMMON_STARTS: frozenset[str] = frozenset(
    {
        "khach",
        "khach hang",
        "nguoi",
        "sinh vien",
        "nhan vien",
        "quan ly",
        "ban",
        "nhom",
        "gia dinh",
        "cong ty",
        "doan",
        "nha hang",
        "vuon pho",
        "mon",
        "khong",
        "mot",
        "ai",
        "tre",
        "be",
        "anh trai",
        "chi gai",
        "co",
        "chu",
    }
)

# Họ phổ biến tại Việt Nam (có dấu + không dấu) để nhận diện họ tên Title Case đứng độc lập
_STRONG_VN_SURNAMES: frozenset[str] = frozenset(
    {
        "nguyen",
        "tran",
        "le",
        "pham",
        "hoang",
        "huynh",
        "phan",
        "vu",
        "vo",
        "dang",
        "bui",
        "do",
        "ngo",
        "duong",
        "dinh",
        "phung",
        "trinh",
        "doan",
        "luu",
        "truong",
        "luong",
        "vuong",
        "ton",
        "ta",
        "quach",
        "trieu",
        "dinh",
        "chu",
        "dam",
        "ma",
    }
)

_ALL_VN_SURNAMES: frozenset[str] = _STRONG_VN_SURNAMES | frozenset(
    {
        "ho",
        "ly",
        "mai",
        "dao",
        "cao",
        "ha",
        "lam",
        "tang",
        "thai",
        "chau",
        "to",
        "lai",
        "khuong",
        "bach",
        "nghiem",
        "mac",
        "ong",
        "vong",
        "la",
        "duong",
    }
)

_PROTECTED_NON_NAMES: frozenset[str] = frozenset(
    {
        "ho chi minh",
        "tp ho chi minh",
        "tp hcm",
        "chu nhat",
        "thu hai",
        "thu ba",
        "thu tu",
        "thu nam",
        "thu sau",
        "thu bay",
        "ha noi",
        "vo thi sau",
        "ca mau",
        "vuon pho",
        "am thuc vuon pho",
        "san vuon",
        "tang tret",
        "phong vip",
        "phong rieng vip",
        "nam bo",
        "ha long",
        "da nang",
        "nha trang",
        "phu quoc",
        "vung tau",
        "da lat",
        "can tho",
        "thai lan",
        "thai binh",
        "thai nguyen",
        "cao bang",
        "cao lanh",
        "cao lau",
        "lam dong",
        "ha giang",
        "ha tinh",
        "ha nam",
        "ho tay",
        "ho guom",
        "ly son",
        "bach mai",
        "mai chau",
        "le loi",
        "nguyen hue",
        "tran hung dao",
        "chau au",
        "chau a",
        "trung quoc",
        "han quoc",
        "nhat ban",
        "la e",
        "nguoi lon",
        "tre em",
        "khach hang",
        "nhan vien",
        "quan ly",
        "ngo sen",
        "dau hu",
    }
)

_PLACE_OR_FOOD_PREFIXES_EXACT: frozenset[str] = frozenset(
    {
        "đường",
        "duong",
        "phường",
        "phuong",
        "quận",
        "huyện",
        "huyen",
        "xã",
        "tỉnh",
        "tinh",
        "tp",
        "thành phố",
        "thanh pho",
        "nhà hàng",
        "nha hang",
        "quán",
        "món",
        "lẩu",
        "gỏi",
        "trà",
        "chè",
        "cơm",
        "bánh",
        "sốt",
        "canh",
        "cá",
        "bò",
        "gà",
        "tôm",
        "cua",
        "nấm",
        "khu",
        "tầng",
        "phòng",
        "cầu",
        "chợ",
        "công viên",
        "cong vien",
        "bệnh viện",
        "benh vien",
        "trường",
        "khách sạn",
        "khach san",
        "đặc sản",
        "dac san",
    }
)

_NON_SURNAME_SECOND_WORDS: frozenset[str] = frozenset(
    {
        "pho",
        "quan",
        "hang",
        "mon",
        "lau",
        "ban",
        "khu",
        "phong",
        "tang",
        "san",
        "gia",
        "gio",
        "ngay",
        "thang",
        "nam",
        "don",
        "coc",
        "chay",
        "cay",
        "tom",
        "cua",
        "ca",
        "bo",
        "ga",
        "nam",
        "tra",
        "che",
        "nuoc",
        "sot",
        "tien",
        "huy",
        "doi",
        "dat",
        "vip",
        "tret",
        "vuon",
        "hue",
        "loi",
        "mai",
    }
)

_ALL_CAPS_ACRONYMS: frozenset[str] = frozenset(
    {
        "VIP",
        "VAT",
        "GTGT",
        "PII",
        "API",
        "VNĐ",
        "VND",
        "GMT",
        "TP",
        "HCM",
        "TPHCM",
        "POS",
        "SMS",
        "URL",
        "PDF",
        "QR",
        "CSV",
        "LLM",
        "AI",
        "ATM",
        "NCB",
        "SJC",
        "KFC",
        "FAQ",
        "MVP",
        "UAT",
        "RBAC",
        "SQL",
        "JSON",
        "HTTP",
        "HTTPS",
        "VNPAY",
        "VNPAYQR",
        "OK",
        "OKE",
        "QA",
        "BA",
        "PM",
        "FS",
    }
)

_TITLE_WORD_RE = re.compile(rf"^[{_VI_UPPER}][{_VI_LOWER}]{{1,18}}$")
_ALL_CAPS_WORD_RE = re.compile(rf"^[{_VI_UPPER}]{{2,18}}$")
_WORD_RE = re.compile(rf"^[{_VI_ALL_LETTERS}]+$")
_TITLE_SPAN_RE = re.compile(
    rf"(?<![{_VI_ALL_LETTERS}0-9])"
    rf"([{_VI_UPPER}][{_VI_LOWER}]{{1,18}}(?:\s+[{_VI_UPPER}][{_VI_LOWER}]{{1,18}}){{1,4}}(?:\s+[{_VI_UPPER}])?)"
    rf"(?![{_VI_ALL_LETTERS}0-9])"
)
_UPPER_SPAN_RE = re.compile(
    rf"(?<![{_VI_ALL_LETTERS}0-9])"
    rf"([{_VI_UPPER}]{{2,18}}(?:\s+[{_VI_UPPER}]{{2,18}}){{1,4}}(?:\s+[{_VI_UPPER}])?)"
    rf"(?![{_VI_ALL_LETTERS}0-9])"
)
_AFTER_CUE_TOKEN_RE = re.compile(rf"\s*([{_VI_ALL_LETTERS}]+)")


@dataclass(frozen=True, slots=True)
class PIIMaskResult:
    """Kết quả che PII trên một chuỗi văn bản (không lưu giá trị PII thô)."""

    original_length: int
    masked_text: str
    has_pii: bool
    masked_counts: dict[str, int]
    detected_types: tuple[str, ...]


def _is_title_case_token(token: str) -> bool:
    return bool(_TITLE_WORD_RE.fullmatch(token))


def _is_capitalized_name_token(token: str) -> bool:
    return _is_title_case_token(token) or (
        bool(_ALL_CAPS_WORD_RE.fullmatch(token)) and token not in _ALL_CAPS_ACRONYMS
    )


def _scan_name_span_after_cue(
    text: str,
    start_pos: int,
    *,
    strict_title_or_explicit: bool,
) -> int | None:
    """Quét chuỗi 1..5 từ tên người ngay sau từ khóa dẫn nhập."""
    pos = start_pos
    tokens: list[str] = []
    last_end = start_pos
    trailing_punct_boundary = frozenset({",", ".", ";", ":", "!", "?", "(", ")", "[", "]", "\n", "\r", "-", "/"})

    while pos < len(text) and len(tokens) < 5:
        ch = text[pos]
        if ch in trailing_punct_boundary or ch.isdigit():
            break

        # Nếu đứng giữa khoảng trắng, đọc từ kế tiếp
        m = _AFTER_CUE_TOKEN_RE.match(text, pos)
        if m is None:
            break

        # Nếu trước từ có ký tự không phải khoảng trắng (VD dấu phẩy, ngoặc) thì dừng
        gap = text[pos : m.start(1)]
        if any(not c.isspace() for c in gap):
            break

        word = m.group(1)
        word_norm = normalize_vi_text(word)
        word_lower = word.lower()

        # Từ khóa đơn lẻ "A", "B" ở cuối tên (VD: "Trần Văn A")
        if len(word) == 1:
            if tokens and word.isupper() and word_norm not in {"o", "a"}:
                tokens.append(word)
                last_end = m.end(1)
                pos = last_end
                break
            if tokens or word_norm in {"a", "o", "y"}:
                break

        if not _WORD_RE.fullmatch(word):
            break

        # Nếu tên bắt đầu bằng chữ Hoa Title Case mà gặp từ viết thường phía sau
        # (trừ trường hợp tên gõ không chuẩn kiểu "Nguyễn văn A" — nhưng "văn/thị" ít dùng thường ở đây,
        # hầu hết từ thường sau Title Case là lời chat: "nhé", "ạ", "cho", "muốn", "tối", "trai", "gái"...)
        if tokens and _is_title_case_token(tokens[0]) and word[0].islower():
            break

        if word_norm in _ALWAYS_STOPWORDS:
            break

        if word.islower() and (
            word_lower in _EXACT_LOWER_STOPWORDS
            or word_norm in {"co", "cho", "nha", "thi", "va", "de", "vi", "thu", "di", "bi", "moi", "cu"}
        ):
            break

        if tokens:
            bigram = f"{normalize_vi_text(tokens[-1])} {word_norm}"
            if bigram in _NAME_STOP_BIGRAMS:
                break

        tokens.append(word)
        last_end = m.end(1)
        pos = last_end

        # Sau từ thứ nhất, nếu là 1 chữ cái viết hoa thì dừng hoặc kiểm tra tiếp
        # Ngừng ngay nếu phần sau là dấu phẩy / số / [MASKED_
        if pos < len(text) and (text[pos] in trailing_punct_boundary or text[pos].isdigit()):
            break

    if not tokens:
        return None

    candidate = " ".join(tokens)
    cand_norm = normalize_vi_text(candidate)
    if cand_norm in _PROTECTED_NON_NAMES or cand_norm in _ROLE_OR_COMMON_STARTS:
        return None
    if any(cand_norm.startswith(prefix + " ") for prefix in _ROLE_OR_COMMON_STARTS):
        return None
    if len(tokens) == 1 and normalize_vi_text(tokens[0]) in _ROLE_OR_COMMON_STARTS:
        return None

    if strict_title_or_explicit:
        # Với mẫu "tôi là / mình là / em là ...": cần ít nhất 2 từ viết hoa Title Case hoặc IN HOA
        # (tránh nuốt "Mình là khách quen")
        cap_words = [t for t in tokens if len(t) > 1 and _is_capitalized_name_token(t)]
        if len(tokens) >= 2 and len(cap_words) == len([t for t in tokens if len(t) > 1]):
            return last_end
        return None

    # Với cue rõ ràng ("Tôi tên ...", "họ tên: ...") hoặc cue liên hệ ("liên hệ anh Minh"):
    # nếu nhiều từ thì chấp nhận cả chữ thường/viết hoa hợp lệ, miễn không phải danh từ chung
    return last_end


class PIIMasker:
    """Bộ che PII (Tên, SĐT 0x/+84, Email) trước khi gọi Ollama và lưu lịch sử."""

    def __init__(
        self,
        *,
        default_hotlines: Iterable[str] = DEFAULT_RESTAURANT_HOTLINES,
    ) -> None:
        self.default_hotlines = tuple(h.strip() for h in default_hotlines if h and h.strip())

    def _mask_emails(self, text: str) -> tuple[str, int]:
        count = 0

        def _replace(_match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            return MASK_EMAIL

        return _EMAIL_PATTERN.sub(_replace, text), count

    def _mask_phones(self, text: str) -> tuple[str, int]:
        count = 0

        def _replace_if_valid(match: re.Match[str]) -> str:
            nonlocal count
            raw = match.group(0)
            if _DATE_LIKE_PREFIX.fullmatch(raw.strip()):
                return raw
            digits = re.sub(r"\D", "", raw)
            if not (9 <= len(digits) <= 13):
                return raw
            count += 1
            return MASK_PHONE

        masked = _MOBILE_PHONE_PATTERN.sub(_replace_if_valid, text)
        masked = _LANDLINE_PHONE_PATTERN.sub(_replace_if_valid, masked)
        return masked, count

    def _mask_known_names(
        self, text: str, known_names: Iterable[str] | None
    ) -> tuple[str, int]:
        if not known_names:
            return text, 0

        cleaned = sorted(
            {
                name.strip()
                for name in known_names
                if name
                and len(name.strip()) >= 2
                and normalize_vi_text(name) not in _PROTECTED_NON_NAMES
            },
            key=len,
            reverse=True,
        )
        if not cleaned:
            return text, 0

        total = 0
        result = text
        for name in cleaned:
            pattern = re.compile(
                rf"(?<![{_VI_ALL_LETTERS}0-9]){re.escape(name)}(?![{_VI_ALL_LETTERS}0-9])",
                flags=re.IGNORECASE | re.UNICODE,
            )

            def _repl(_m: re.Match[str]) -> str:
                nonlocal total
                total += 1
                return MASK_NAME

            result = pattern.sub(_repl, result)
        return result, total

    def _apply_cue_masking(
        self,
        text: str,
        cue_pattern: re.Pattern[str],
        *,
        strict_title_or_explicit: bool,
        require_capitalized: bool = False,
    ) -> tuple[str, int]:
        parts: list[str] = []
        cursor = 0
        count = 0

        for match in cue_pattern.finditer(text):
            if match.start() < cursor:
                continue
            name_start = match.end()
            # Nếu ngay sau cue là token đã che sẵn thì bỏ qua
            if text[name_start:].startswith("[MASKED_"):
                continue

            name_end = _scan_name_span_after_cue(
                text,
                name_start,
                strict_title_or_explicit=strict_title_or_explicit,
            )
            if name_end is None:
                continue

            span_text = text[name_start:name_end].strip()
            if require_capitalized:
                words = span_text.split()
                cap_words = [
                    w for w in words if len(w) == 1 or _is_capitalized_name_token(w)
                ]
                if not words or len(cap_words) != len(words):
                    continue

            parts.append(text[cursor:name_start])
            parts.append(MASK_NAME)
            cursor = name_end
            count += 1

        if count == 0:
            return text, 0

        parts.append(text[cursor:])
        return "".join(parts), count

    def _apply_standalone_span_pattern(
        self,
        text: str,
        span_pattern: re.Pattern[str],
        *,
        skip_acronyms: bool = False,
    ) -> tuple[str, int]:
        parts: list[str] = []
        cursor = 0
        count = 0

        for match in span_pattern.finditer(text):
            if match.start() < cursor:
                continue

            candidate = match.group(1)
            tokens = candidate.split()
            if len(tokens) < 2:
                continue

            if skip_acronyms and any(tok in _ALL_CAPS_ACRONYMS for tok in tokens):
                continue

            cand_norm = normalize_vi_text(candidate)
            if cand_norm in _PROTECTED_NON_NAMES or cand_norm in _ROLE_OR_COMMON_STARTS:
                continue

            first_norm = normalize_vi_text(tokens[0])
            second_norm = normalize_vi_text(tokens[1])

            if len(tokens) == 2:
                if first_norm not in _STRONG_VN_SURNAMES:
                    continue
                if second_norm in _NON_SURNAME_SECOND_WORDS:
                    continue
            else:
                if first_norm not in _ALL_VN_SURNAMES:
                    continue
                # Kiểm tra nếu toàn bộ các từ sau là từ địa danh/thông thường
                if any(
                    f"{normalize_vi_text(tokens[i])} {normalize_vi_text(tokens[i + 1])}"
                    in _PROTECTED_NON_NAMES
                    for i in range(len(tokens) - 1)
                ):
                    continue

            # Kiểm tra tiền tố địa danh/món ăn ngay trước cụm ứng viên (dùng chữ thường chuẩn để tránh nhầm "cho" với "chợ")
            before_chunk = text[max(0, match.start() - 25) : match.start()]
            before_lower = " ".join(before_chunk.strip().lower().split())
            if any(
                before_lower == p
                or before_lower.endswith(f" {p}")
                or before_lower.endswith(f"{p}.")
                for p in _PLACE_OR_FOOD_PREFIXES_EXACT
            ):
                continue

            parts.append(text[cursor : match.start(1)])
            parts.append(MASK_NAME)
            cursor = match.end(1)
            count += 1

        if count == 0:
            return text, 0

        parts.append(text[cursor:])
        return "".join(parts), count

    def _mask_standalone_full_names(self, text: str) -> tuple[str, int]:
        result, n_title = self._apply_standalone_span_pattern(
            text, _TITLE_SPAN_RE, skip_acronyms=False
        )
        result, n_upper = self._apply_standalone_span_pattern(
            result, _UPPER_SPAN_RE, skip_acronyms=True
        )
        return result, n_title + n_upper

    def _mask_names(
        self, text: str, *, known_names: Iterable[str] | None = None
    ) -> tuple[str, int]:
        total = 0
        result, n_known = self._mask_known_names(text, known_names)
        total += n_known

        result, n_exp = self._apply_cue_masking(
            result,
            _CUE_EXPLICIT_PATTERN,
            strict_title_or_explicit=False,
        )
        total += n_exp

        result, n_self = self._apply_cue_masking(
            result,
            _CUE_SELF_PATTERN,
            strict_title_or_explicit=True,
        )
        total += n_self

        result, n_contact = self._apply_cue_masking(
            result,
            _CUE_CONTACT_PATTERN,
            strict_title_or_explicit=False,
            require_capitalized=True,
        )
        total += n_contact

        result, n_standalone = self._mask_standalone_full_names(result)
        total += n_standalone
        return result, total

    def mask_text(
        self,
        text: str,
        *,
        known_names: Iterable[str] | None = None,
        preserve_hotlines: Iterable[str] | None = None,
    ) -> PIIMaskResult:
        """Che toàn bộ Email, SĐT và Họ tên trong `text` mà không lưu PII thô."""
        if not text:
            return PIIMaskResult(
                original_length=0,
                masked_text="",
                has_pii=False,
                masked_counts={"email": 0, "phone": 0, "name": 0},
                detected_types=(),
            )

        hotline_tokens: list[tuple[str, str]] = []
        working = text
        if preserve_hotlines:
            sorted_hotlines = sorted(
                {h.strip() for h in preserve_hotlines if h and h.strip()},
                key=len,
                reverse=True,
            )
            for idx, hotline in enumerate(sorted_hotlines):
                if hotline in working:
                    sentinel = f"__OFFICIAL_HOTLINE_{idx}__"
                    working = working.replace(hotline, sentinel)
                    hotline_tokens.append((sentinel, hotline))

        working, email_count = self._mask_emails(working)
        working, phone_count = self._mask_phones(working)
        working, name_count = self._mask_names(working, known_names=known_names)

        for sentinel, hotline in hotline_tokens:
            working = working.replace(sentinel, hotline)

        counts = {
            "email": email_count,
            "phone": phone_count,
            "name": name_count,
        }
        detected = tuple(
            pii_type for pii_type in ("name", "phone", "email") if counts[pii_type] > 0
        )
        return PIIMaskResult(
            original_length=len(text),
            masked_text=working,
            has_pii=bool(detected),
            masked_counts=counts,
            detected_types=detected,
        )

    def contains_pii(
        self,
        text: str,
        *,
        known_names: Iterable[str] | None = None,
    ) -> bool:
        """Kiểm tra nhanh văn bản có chứa PII (tên/SĐT/email) hay không."""
        return self.mask_text(text, known_names=known_names).has_pii

    def mask_messages(
        self,
        messages: list[dict[str, str]],
        *,
        known_names: Iterable[str] | None = None,
    ) -> tuple[list[dict[str, str]], bool]:
        """Rà soát lần cuối toàn bộ payload gửi `/api/chat` của Ollama."""
        sanitized_messages: list[dict[str, str]] = []
        any_masked = False

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            hotlines = self.default_hotlines if role in {"system", "assistant"} else None
            res = self.mask_text(
                content,
                known_names=known_names,
                preserve_hotlines=hotlines,
            )
            if res.has_pii:
                any_masked = True
            sanitized_messages.append({"role": role, "content": res.masked_text})

        return sanitized_messages, any_masked


def mask_pii(
    text: str,
    *,
    known_names: Iterable[str] | None = None,
    preserve_hotlines: Iterable[str] | None = None,
) -> PIIMaskResult:
    """Hàm tiện ích che PII trả về đầy đủ metadata thống kê."""
    return PIIMasker().mask_text(
        text,
        known_names=known_names,
        preserve_hotlines=preserve_hotlines,
    )


def mask_pii_text(
    text: str,
    *,
    known_names: Iterable[str] | None = None,
    preserve_hotlines: Iterable[str] | None = None,
) -> str:
    """Hàm tiện ích che PII trả về trực tiếp chuỗi đã che."""
    return mask_pii(
        text,
        known_names=known_names,
        preserve_hotlines=preserve_hotlines,
    ).masked_text


__all__ = [
    "DEFAULT_RESTAURANT_HOTLINES",
    "MASK_EMAIL",
    "MASK_NAME",
    "MASK_PHONE",
    "PIIMaskResult",
    "PIIMasker",
    "mask_pii",
    "mask_pii_text",
]
