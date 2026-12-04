"""Script nạp kho tri thức RAG (`knowledge_docs`) cho Chatbot AI Vườn Phố (idempotent — WBS 1.5.5.2).

Dữ liệu chuẩn hóa Zero PII lấy từ bộ dữ liệu mẫu BA `US-16` (`10` tài liệu thuộc 4 nhóm:
`hours`, `info`, `policy`, `faq`).

Cách chạy:
    Local:  python -m scripts.seed_ai
    Docker: docker compose exec backend python -m scripts.seed_ai
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.ai_models import KnowledgeDoc


@dataclass(frozen=True)
class AISeedResult:
    docs_created: int
    docs_updated: int
    total_active_docs: int


SAMPLE_KNOWLEDGE_DOCS: list[dict[str, Any]] = [
    {
        "category": "hours",
        "title": "Giờ mở cửa và nhận khách đặt bàn",
        "content": (
            "Nhà hàng Ẩm thực Vườn Phố mở cửa phục vụ từ 10:00 đến 22:00 hằng ngày "
            "(múi giờ GMT+7, kể cả cuối tuần và ngày lễ). Khách đặt bàn trực tuyến "
            "cần chọn khung giờ nằm trong khoảng 10:00 – 22:00."
        ),
    },
    {
        "category": "info",
        "title": "Địa chỉ cơ sở và khu vực phục vụ",
        "content": (
            "Nhà hàng hoạt động tại 1 cơ sở: Số 128 Đường Vườn Phố (mẫu ẩn danh), "
            "Phường Võ Thị Sáu, Quận 3, TP. Hồ Chí Minh; hotline mẫu 028-0000-1988. "
            "Nhà hàng có 3 khu vực: Sân vườn, Tầng trệt máy lạnh và Phòng riêng VIP "
            "(sức chứa tối đa 12 người/phòng)."
        ),
    },
    {
        "category": "policy",
        "title": "Quy định khung giờ và thời gian giữ bàn tạm thời",
        "content": (
            "Khách có thể đặt bàn trước tối thiểu 2 giờ và tối đa 30 ngày theo giờ GMT+7. "
            "Khung giờ chia theo bước 30 phút, mỗi lượt dùng bữa mặc định 90 phút. "
            "Khi tạo đơn chờ cọc, hệ thống giữ bàn tạm trong 10 phút để khách hoàn tất thanh toán."
        ),
    },
    {
        "category": "policy",
        "title": "Chính sách đặt cọc trực tuyến",
        "content": (
            "Đơn đặt món trước yêu cầu đặt cọc 30% tổng giá trị món đã chọn. "
            "Với đơn chỉ đặt bàn chưa chọn món trước, tiền cọc áp dụng theo mức tối thiểu "
            "50.000 VNĐ/khách. Khoản tiền cọc được trừ trực tiếp vào hóa đơn khi khách dùng bữa "
            "tại nhà hàng; hệ thống không lưu số thẻ của khách."
        ),
    },
    {
        "category": "policy",
        "title": "Chính sách hủy đặt chỗ và hoàn cọc",
        "content": (
            "Hủy trước giờ hẹn từ 24 giờ trở lên được hoàn 100% tiền cọc; "
            "hủy trước từ 2 giờ đến dưới 24 giờ được hoàn 50% tiền cọc; "
            "hủy dưới 2 giờ hoặc khách không đến (no-show quá 15 phút) sẽ không được hoàn cọc (0%)."
        ),
    },
    {
        "category": "policy",
        "title": "Quy định đặt món trước và hạn chót chỉnh sửa món",
        "content": (
            "Khách có thể chọn từ 1 đến 20 phần cho mỗi món và ghi chú khẩu vị riêng. "
            "Giá món được khóa cố định tại thời điểm xác nhận. Khách chỉ được thêm, sửa "
            "hoặc xóa món đặt trước chậm nhất 2 giờ trước giờ hẹn."
        ),
    },
    {
        "category": "faq",
        "title": "Lưu ý về dị ứng thực phẩm và chế độ ăn đặc biệt",
        "content": (
            "Chatbot không cam kết an toàn y tế hoặc dị ứng tuyệt đối. Khách có tiền sử "
            "dị ứng hải sản, đậu phộng, nấm hoặc yêu cầu kiêng đặc biệt vui lòng ghi chú rõ "
            "khi đặt đơn và trao đổi trực tiếp với nhân viên phục vụ trước khi dùng bữa."
        ),
    },
    {
        "category": "faq",
        "title": "Giải đáp tiện ích ngoài dữ liệu thực đơn và bàn",
        "content": (
            "Đối với các tiện ích chưa có thông tin xác thực trong dữ liệu hệ thống "
            "(như chỗ đậu xe ô tô theo khung giờ cao điểm, dịch vụ trang trí tiệc riêng "
            "hoặc phòng hát karaoke), khách vui lòng liên hệ nhân viên qua hotline mẫu "
            "028-0000-1988 để được xác nhận chính xác."
        ),
    },
    {
        "category": "faq",
        "title": "Hướng dẫn đổi bàn, đổi khung giờ hoặc hủy đơn đã cọc",
        "content": (
            "Khách có thể xem và hủy đơn tại mục Đặt chỗ của tôi trên website. "
            "Khi cần đổi bàn hoặc dời khung giờ cho đơn đã xác nhận, khách vui lòng "
            "cung cấp mã đặt bàn hoặc số điện thoại đã đăng ký để nhân viên kiểm tra bàn trống "
            "và hỗ trợ xử lý."
        ),
    },
    {
        "category": "faq",
        "title": "Phạm vi hỗ trợ của Trợ lý AI Vườn Phố",
        "content": (
            "Trợ lý AI chỉ hỗ trợ tư vấn món ăn, giá VNĐ, chính sách nhà hàng và tạo liên kết "
            "đặt bàn điền sẵn thông tin. Nhà hàng không phục vụ giao hàng tận nơi (delivery), "
            "không bán mang đi (take-away) và không tự cấp mã giảm giá qua khung chat."
        ),
    },
]


def seed_knowledge_docs(db: Session) -> AISeedResult:
    """Nạp 10 tài liệu tri thức RAG vào bảng `knowledge_docs` (idempotent)."""
    docs_created = 0
    docs_updated = 0

    for doc_data in SAMPLE_KNOWLEDGE_DOCS:
        existing = db.scalar(
            select(KnowledgeDoc).where(
                KnowledgeDoc.category == doc_data["category"],
                KnowledgeDoc.title == doc_data["title"],
            )
        )
        if existing is None:
            db.add(
                KnowledgeDoc(
                    category=doc_data["category"],
                    title=doc_data["title"],
                    content=doc_data["content"],
                    is_active=True,
                )
            )
            docs_created += 1
        else:
            existing.content = doc_data["content"]
            existing.is_active = True
            docs_updated += 1

    db.commit()
    total_active = (
        db.scalar(
            select(func.count(KnowledgeDoc.id)).where(
                KnowledgeDoc.is_active.is_(True)
            )
        )
        or 0
    )
    return AISeedResult(
        docs_created=docs_created,
        docs_updated=docs_updated,
        total_active_docs=int(total_active),
    )


def main() -> None:
    with SessionLocal() as db:
        result = seed_knowledge_docs(db)
    print(
        f"[seed_ai] Tri thức RAG: +{result.docs_created} tài liệu "
        f"({result.docs_updated} cập nhật), tổng đang kích hoạt: {result.total_active_docs}."
    )


if __name__ == "__main__":
    main()
