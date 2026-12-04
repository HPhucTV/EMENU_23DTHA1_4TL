"""Script nạp dữ liệu mẫu thực tế đã ẩn danh Nhà hàng Ẩm thực Vườn Phố (idempotent — US-16).

Bao gồm đầy đủ bộ dữ liệu chuẩn hóa từ BA (`docs/SAMPLE_DATA_VUON_PHO.md`):
- 6 danh mục thực đơn (`categories`)
- 36 món ăn & đồ uống (`dishes`: 32 available, 3 out_of_stock, 1 discontinued)
- 3 khu vực (`areas`: KV-SV, KV-TT, KV-VIP)
- 20 bàn / 110 chỗ kèm tọa độ sơ đồ (`tables`: 19 active, 1 inactive SV-08)
- 15 tham số nghiệp vụ mặc định (`business_configs`)

Cách chạy:
    Local:  python -m scripts.seed_core
    Docker: docker compose exec backend python -m scripts.seed_core
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.core_models import (
    Area,
    BusinessConfig,
    Category,
    DiningTable,
    Dish,
)


@dataclass(frozen=True)
class SeedResult:
    categories_created: int
    categories_updated: int
    dishes_created: int
    dishes_updated: int


@dataclass(frozen=True)
class TableSeedResult:
    areas_created: int
    areas_updated: int
    tables_created: int
    tables_updated: int


@dataclass(frozen=True)
class ConfigSeedResult:
    configs_created: int
    configs_updated: int


@dataclass(frozen=True)
class CoreSeedSummary:
    menu: SeedResult
    tables: TableSeedResult
    configs: ConfigSeedResult


SAMPLE_CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "Khai vị",
        "description": "Món khai vị thanh mát, giòn thơm đánh thức vị giác đầu bữa.",
        "sort_order": 1,
    },
    {
        "name": "Món chính",
        "description": "Tinh hoa ẩm thực Việt truyền thống chế biến đậm đà từ nguyên liệu tươi.",
        "sort_order": 2,
    },
    {
        "name": "Hải sản",
        "description": "Hải sản tươi sống đánh bắt trong ngày, chế biến giữ trọn vị ngọt tự nhiên.",
        "sort_order": 3,
    },
    {
        "name": "Món chay",
        "description": "Thanh đạm từ nấm, rau củ hữu cơ và đậu hũ nhà làm.",
        "sort_order": 4,
    },
    {
        "name": "Lẩu & Canh",
        "description": "Nồi lẩu ấm cúng và canh chua Nam Bộ dành cho gia đình, nhóm bạn.",
        "sort_order": 5,
    },
    {
        "name": "Tráng miệng & Đồ uống",
        "description": "Chè thanh nhiệt và trà ủ hoa quả tươi đặc trưng Vườn Phố.",
        "sort_order": 6,
    },
]


SAMPLE_DISHES: list[dict[str, Any]] = [
    # 1. Khai vị (6 món)
    {
        "code": "VP-KV01",
        "category_name": "Khai vị",
        "name": "Gỏi ngó sen tôm thịt",
        "description": "Ngó sen giòn mát trộn tôm sú tươi, thịt ba rọi, rau răm và nước mắm chua ngọt.",
        "price": 145000,
        "image_url": "https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Khai vị", "Ít cay"],
        "status": "available",
    },
    {
        "code": "VP-KV02",
        "category_name": "Khai vị",
        "name": "Chả giò rế hải sản Vườn Phố",
        "description": "Vỏ bánh tráng rế chiên giòn rụm, nhân tôm mực tươi béo bùi dùng kèm rau sống.",
        "price": 135000,
        "image_url": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Trẻ em thích"],
        "status": "available",
    },
    {
        "code": "VP-KV03",
        "category_name": "Khai vị",
        "name": "Gỏi bưởi năm roi tôm khô",
        "description": "Tép bưởi mọng nước kết hợp tôm khô Cà Mau, đậu phộng rang và hành phi thơm lừng.",
        "price": 128000,
        "image_url": "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=900&q=80",
        "tags": ["Thanh mát", "Ít cay"],
        "status": "available",
    },
    {
        "code": "VP-KV04",
        "category_name": "Khai vị",
        "name": "Gỏi cuốn tôm thịt nước chấm đậu phộng",
        "description": "Bánh tráng mềm cuốn tôm luộc, thịt ba chỉ, bún tươi và rau vườn chấm tương đậu phộng.",
        "price": 89000,
        "image_url": "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=900&q=80",
        "tags": ["Khai vị", "Không cay", "Ít dầu mỡ"],
        "status": "available",
    },
    {
        "code": "VP-KV05",
        "category_name": "Khai vị",
        "name": "Bò bóp thấu khế chua",
        "description": "Thịt bò thăn tái chanh trộn khế chua, chuối chát, rau thơm và mè rang.",
        "price": 155000,
        "image_url": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Khai vị"],
        "status": "available",
    },
    {
        "code": "VP-KV06",
        "category_name": "Khai vị",
        "name": "Đậu hũ chiên giòn chà bông nấm",
        "description": "Đậu hũ non cắt khối chiên giòn ngoài mềm trong, phủ chà bông nấm đông cô và hành phi.",
        "price": 79000,
        "image_url": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Không cay", "Trẻ em thích"],
        "status": "available",
    },
    # 2. Món chính (8 đang bán + 1 ngừng bán)
    {
        "code": "VP-MC01",
        "category_name": "Món chính",
        "name": "Bò cuốn lá lốt nướng than",
        "description": "Thịt bò tươi ướp sả tiêu cuộn lá lốt nướng thơm lừng, cuốn bánh tráng rau sống mắm nêm.",
        "price": 185000,
        "image_url": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Bán chạy"],
        "status": "available",
    },
    {
        "code": "VP-MC02",
        "category_name": "Món chính",
        "name": "Cơm chiên trái thơm hạt điều",
        "description": "Cơm chiên tơi hạt cùng tôm, rau củ, hạt điều rang giòn bày trong trái thơm tươi.",
        "price": 125000,
        "image_url": "https://images.unsplash.com/photo-1603133872878-684f208fb84b?auto=format&fit=crop&w=900&q=80",
        "tags": ["Bán chạy", "Gia đình"],
        "status": "available",
    },
    {
        "code": "VP-MC03",
        "category_name": "Món chính",
        "name": "Gà ta nướng mật ong xôi chiên phồng",
        "description": "Gà thả vườn nướng da vàng giòn thấm vị mật ong rừng, ăn kèm xôi chiên phồng nóng hổi.",
        "price": 265000,
        "image_url": "https://images.unsplash.com/photo-1598103442097-8b74394b95c6?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Nhóm 4 người"],
        "status": "available",
    },
    {
        "code": "VP-MC04",
        "category_name": "Món chính",
        "name": "Sườn non kho tộ nước dừa xiêm",
        "description": "Sườn heo non rim mềm trong niêu đất với nước dừa tươi và tiêu xanh Phú Quốc.",
        "price": 175000,
        "image_url": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=900&q=80",
        "tags": ["Truyền thống", "Đưa cơm"],
        "status": "available",
    },
    {
        "code": "VP-MC05",
        "category_name": "Món chính",
        "name": "Cá kho tộ thịt ba rọi tiêu xanh",
        "description": "Cá basa cắt khúc kho niêu đất cùng thịt ba rọi, nước màu dừa và tiêu xanh nguyên chùm.",
        "price": 165000,
        "image_url": "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80",
        "tags": ["Truyền thống", "Đưa cơm", "Gia đình"],
        "status": "available",
    },
    {
        "code": "VP-MC06",
        "category_name": "Món chính",
        "name": "Thịt kho trứng nước dừa Nam Bộ",
        "description": "Thịt ba rọi kho mềm thấm vị nước dừa xiêm Bến Tre cùng trứng vịt chín bùi.",
        "price": 158000,
        "image_url": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=900&q=80",
        "tags": ["Truyền thống", "Không cay", "Đưa cơm"],
        "status": "available",
    },
    {
        "code": "VP-MC07",
        "category_name": "Món chính",
        "name": "Cơm chiên cá mặn gà xé",
        "description": "Cơm chiên vàng tơi cùng cá thu mặn thơm dịu, ức gà xé sợi và cải rổ giòn.",
        "price": 135000,
        "image_url": "https://images.unsplash.com/photo-1603133872878-684f208fb84b?auto=format&fit=crop&w=900&q=80",
        "tags": ["Không cay", "Gia đình"],
        "status": "available",
    },
    {
        "code": "VP-MC08",
        "category_name": "Món chính",
        "name": "Bò lúc lắc khoai tây chiên",
        "description": "Thăn bò Úc cắt vuông xào lửa lớn cùng ớt chuông, hành tây và khoai tây chiên giòn.",
        "price": 210000,
        "image_url": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=900&q=80",
        "tags": ["Không cay", "Trẻ em thích", "Bán chạy"],
        "status": "available",
    },
    # Món ngừng bán theo mùa (chỉ dùng kiểm chứng FR-02: KHÔNG hiển thị cho khách)
    {
        "code": "VP-OLD01",
        "category_name": "Món chính",
        "name": "Lẩu cua đồng mùa cũ (Ngừng phục vụ)",
        "description": "Món theo mùa đã ngừng phục vụ — ẩn khỏi thực đơn công khai của khách hàng.",
        "price": 280000,
        "image_url": None,
        "tags": ["Theo mùa"],
        "status": "discontinued",
    },
    # 3. Hải sản (6 món: 4 đang bán + 2 tạm hết)
    {
        "code": "VP-HS01",
        "category_name": "Hải sản",
        "name": "Cá lóc đồng nướng trui mỡ hành",
        "description": "Cá lóc thịt chắc nướng thơm, phủ mỡ hành đậu phộng rang, cuốn bánh tráng rau vườn.",
        "price": 245000,
        "image_url": "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Đặc sản"],
        "status": "available",
    },
    {
        "code": "VP-HS02",
        "category_name": "Hải sản",
        "name": "Tôm càng xanh nướng muối ớt",
        "description": "Tôm càng xanh tươi nguyên con nướng than hồng cùng muối ớt xiêm xanh cay nhẹ.",
        "price": 320000,
        "image_url": "https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Cay nhẹ"],
        "status": "out_of_stock",
    },
    {
        "code": "VP-HS03",
        "category_name": "Hải sản",
        "name": "Mực lá hấp gừng hành kiểu Vườn Phố",
        "description": "Mực lá dày thịt hấp chín tới cùng gừng sợi, cần tây, chấm nước mắm gừng đậm đà.",
        "price": 215000,
        "image_url": "https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Thanh đạm"],
        "status": "available",
    },
    {
        "code": "VP-HS04",
        "category_name": "Hải sản",
        "name": "Cá hồi nướng sốt chanh dây",
        "description": "Phi lê cá hồi áp chảo da giòn dùng kèm sốt chanh dây chua thanh và măng tây xanh.",
        "price": 189000,
        "image_url": "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Không cay"],
        "status": "available",
    },
    {
        "code": "VP-HS05",
        "category_name": "Hải sản",
        "name": "Mì xào hải sản sốt cay",
        "description": "Mì trứng xào săn cùng tôm sú, mực ống, nghêu và sốt sa tế cay nồng kích thích vị giác.",
        "price": 135000,
        "image_url": "https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Cay"],
        "status": "available",
    },
    {
        "code": "VP-HS06",
        "category_name": "Hải sản",
        "name": "Cua Cà Mau rang me",
        "description": "Cua thịt Cà Mau chắc gạch rang sốt me chua ngọt đậm vị, ăn kèm bánh mì nóng.",
        "price": 450000,
        "image_url": "https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Đặc sản"],
        "status": "out_of_stock",
    },
    # 4. Món chay (5 món)
    {
        "code": "VP-CH01",
        "category_name": "Món chay",
        "name": "Nấm kho tiêu xanh niêu đất",
        "description": "Nấm đùi gà, nấm đông cô và đậu hũ non kho niêu đậm đà vị tiêu xanh cay thơm.",
        "price": 95000,
        "image_url": "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Bán chạy"],
        "status": "available",
    },
    {
        "code": "VP-CH02",
        "category_name": "Món chay",
        "name": "Đậu hũ non sốt nấm đông cô cải thìa",
        "description": "Đậu hũ trứng mượt mà dùng cùng sốt nấm đông cô thanh ngọt và cải thìa xanh giòn.",
        "price": 105000,
        "image_url": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Thanh đạm"],
        "status": "available",
    },
    {
        "code": "VP-CH03",
        "category_name": "Món chay",
        "name": "Gỏi cuốn hoa chuối đậu hũ chay",
        "description": "Bánh tráng cuốn rau vườn, hoa chuối bào và đậu hũ chiên vàng chấm tương đậu phộng.",
        "price": 85000,
        "image_url": "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Ít dầu mỡ"],
        "status": "available",
    },
    {
        "code": "VP-CH04",
        "category_name": "Món chay",
        "name": "Rau củ thập cẩm xào nấm đông cô",
        "description": "Bông cải xanh, cà rốt, bắp non và nấm đông cô xào lửa lớn giữ trọn độ giòn ngọt tự nhiên.",
        "price": 88000,
        "image_url": "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Không cay", "Thanh đạm"],
        "status": "available",
    },
    {
        "code": "VP-CH05",
        "category_name": "Món chay",
        "name": "Lẩu nấm chay thanh ngọt",
        "description": "Nước dùng hầm từ lê, táo và củ cải trắng dùng kèm 5 loại nấm tươi, đậu hũ và mì rau củ.",
        "price": 225000,
        "image_url": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80",
        "tags": ["Chay", "Không cay", "Nhóm 4 người"],
        "status": "available",
    },
    # 5. Lẩu & Canh (5 món: 4 đang bán + 1 tạm hết)
    {
        "code": "VP-LC01",
        "category_name": "Lẩu & Canh",
        "name": "Lẩu gà lá é Phú Yên",
        "description": "Nước dùng gà ta hầm thanh ngọt, măng tươi giòn và lá é thơm nồng đặc trưng, kèm bún tươi.",
        "price": 295000,
        "image_url": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Cay nhẹ", "Nhóm 4 người"],
        "status": "available",
    },
    {
        "code": "VP-LC02",
        "category_name": "Lẩu & Canh",
        "name": "Canh chua cá bông lau Nam Bộ",
        "description": "Cá bông lau béo mềm nấu cùng bạc hà, đậu bắp, bông điên điển và rau ngổ thơm lừng.",
        "price": 195000,
        "image_url": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80",
        "tags": ["Truyền thống", "Gia đình"],
        "status": "out_of_stock",
    },
    {
        "code": "VP-LC03",
        "category_name": "Lẩu & Canh",
        "name": "Lẩu thái hải sản chua cay",
        "description": "Nước dùng tom yum chua cay hài hòa từ sả riềng lá chanh, dùng kèm tôm, mực, nghêu và bún.",
        "price": 325000,
        "image_url": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80",
        "tags": ["Hải sản", "Cay nhẹ", "Nhóm 4 người"],
        "status": "available",
    },
    {
        "code": "VP-LC04",
        "category_name": "Lẩu & Canh",
        "name": "Canh khổ qua thác lác",
        "description": "Khổ qua xanh dồn chả cá thác lác dai giòn nấu nước dùng xương hầm thanh nhiệt.",
        "price": 138000,
        "image_url": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80",
        "tags": ["Thanh đạm", "Gia đình", "Không cay"],
        "status": "available",
    },
    {
        "code": "VP-LC05",
        "category_name": "Lẩu & Canh",
        "name": "Lẩu bò nhúng giấm cuốn bánh tráng",
        "description": "Nước dùng giấm gạo và nước dừa thanh chua dùng kèm bắp bò hoa thái mỏng, rau sống bánh tráng.",
        "price": 315000,
        "image_url": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đặc sản", "Nhóm 4 người"],
        "status": "available",
    },
    # 6. Tráng miệng & Đồ uống (5 món)
    {
        "code": "VP-TM01",
        "category_name": "Tráng miệng & Đồ uống",
        "name": "Chè hạt sen nhãn nhục đường phèn",
        "description": "Hạt sen Huế ninh bùi mềm cùng long nhãn Hưng Yên trong nước đường phèn thanh mát.",
        "price": 55000,
        "image_url": "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=900&q=80",
        "tags": ["Tráng miệng", "Chay"],
        "status": "available",
    },
    {
        "code": "VP-TM02",
        "category_name": "Tráng miệng & Đồ uống",
        "name": "Trà sen vàng mật ong Vườn Phố",
        "description": "Trà ô long ủ lạnh thoang thoảng hương sen tươi, hạt sen giòn và lớp kem dịu nhẹ.",
        "price": 49000,
        "image_url": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đồ uống", "Đặc sản"],
        "status": "available",
    },
    {
        "code": "VP-TM03",
        "category_name": "Tráng miệng & Đồ uống",
        "name": "Chè khúc bạch hạnh nhân trái cây",
        "description": "Khúc bạch phô mai mềm mịn dùng cùng nhãn tươi, vải thiều và hạnh nhân lát rang thơm.",
        "price": 59000,
        "image_url": "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=900&q=80",
        "tags": ["Tráng miệng", "Chay", "Thanh mát"],
        "status": "available",
    },
    {
        "code": "VP-TM04",
        "category_name": "Tráng miệng & Đồ uống",
        "name": "Trà đào cam sả tươi",
        "description": "Hồng trà ủ lạnh hòa quyện đào ngâm giòn ngọt, cam vàng tươi và sả cây thơm dịu.",
        "price": 45000,
        "image_url": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đồ uống", "Thanh mát", "Bán chạy"],
        "status": "available",
    },
    {
        "code": "VP-TM05",
        "category_name": "Tráng miệng & Đồ uống",
        "name": "Nước ép dưa hấu bạc hà",
        "description": "Nước ép dưa hấu đỏ nguyên chất không đường kết hợp lá bạc hà tươi mát lạnh.",
        "price": 39000,
        "image_url": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
        "tags": ["Đồ uống", "Chay", "Trẻ em thích"],
        "status": "available",
    },
]


def seed_menu_data(db: Session) -> SeedResult:
    """Nạp dữ liệu danh mục và thực đơn mẫu Vườn Phố theo cơ chế idempotent."""
    categories_created = 0
    categories_updated = 0
    category_map: dict[str, Category] = {}

    for cat_data in SAMPLE_CATEGORIES:
        existing = db.scalar(
            select(Category).where(Category.name == cat_data["name"])
        )
        if existing is None:
            category = Category(
                name=cat_data["name"],
                description=cat_data["description"],
                sort_order=cat_data["sort_order"],
                is_deleted=False,
            )
            db.add(category)
            db.flush()
            category_map[category.name] = category
            categories_created += 1
        else:
            existing.description = cat_data["description"]
            existing.sort_order = cat_data["sort_order"]
            existing.is_deleted = False
            category_map[existing.name] = existing
            categories_updated += 1

    dishes_created = 0
    dishes_updated = 0
    for dish_data in SAMPLE_DISHES:
        category = category_map[dish_data["category_name"]]
        existing_dish = db.scalar(
            select(Dish).where(Dish.code == dish_data["code"])
        )
        if existing_dish is None:
            dish = Dish(
                code=dish_data["code"],
                category_id=category.id,
                name=dish_data["name"],
                description=dish_data["description"],
                price=dish_data["price"],
                image_url=dish_data["image_url"],
                tags=list(dish_data["tags"]),
                status=dish_data["status"],
                is_deleted=False,
            )
            db.add(dish)
            dishes_created += 1
        else:
            existing_dish.category_id = category.id
            existing_dish.name = dish_data["name"]
            existing_dish.description = dish_data["description"]
            existing_dish.price = dish_data["price"]
            existing_dish.image_url = dish_data["image_url"]
            existing_dish.tags = list(dish_data["tags"])
            existing_dish.status = dish_data["status"]
            existing_dish.is_deleted = False
            dishes_updated += 1

    db.commit()
    return SeedResult(
        categories_created=categories_created,
        categories_updated=categories_updated,
        dishes_created=dishes_created,
        dishes_updated=dishes_updated,
    )


SAMPLE_AREAS: list[dict[str, Any]] = [
    {
        "code": "KV-SV",
        "name": "Sân vườn",
        "description": "Không gian mở nhiều cây xanh, thoáng mát, phù hợp họp mặt bạn bè và gia đình buổi tối.",
        "sort_order": 1,
    },
    {
        "code": "KV-TT",
        "name": "Tầng trệt",
        "description": "Sảnh chính máy lạnh, yên tĩnh, thuận tiện cho khách gia đình có trẻ nhỏ và tiếp khách công việc.",
        "sort_order": 2,
    },
    {
        "code": "KV-VIP",
        "name": "Phòng riêng VIP",
        "description": "Phòng kín riêng tư cách âm tốt, phục vụ tiếp khách và tiệc gia đình ấm cúng (tối đa 12 người/phòng).",
        "sort_order": 3,
    },
]


SAMPLE_TABLES: list[dict[str, Any]] = [
    # 1. Sân vườn (KV-SV): 8 bàn / 32 chỗ (7 active + 1 inactive)
    {"area_name": "Sân vườn", "code": "SV-01", "capacity": 2, "can_combine": False, "pos_x": 120.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-02", "capacity": 2, "can_combine": True, "pos_x": 280.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-03", "capacity": 4, "can_combine": True, "pos_x": 460.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-04", "capacity": 4, "can_combine": True, "pos_x": 640.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-05", "capacity": 4, "can_combine": False, "pos_x": 120.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-06", "capacity": 6, "can_combine": True, "pos_x": 320.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-07", "capacity": 6, "can_combine": True, "pos_x": 520.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-08", "capacity": 4, "can_combine": False, "pos_x": 720.0, "pos_y": 320.0, "status": "inactive"},
    # 2. Tầng trệt (KV-TT): 8 bàn / 36 chỗ
    {"area_name": "Tầng trệt", "code": "TT-01", "capacity": 2, "can_combine": False, "pos_x": 120.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-02", "capacity": 2, "can_combine": True, "pos_x": 280.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-03", "capacity": 4, "can_combine": True, "pos_x": 460.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-04", "capacity": 4, "can_combine": True, "pos_x": 640.0, "pos_y": 120.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-05", "capacity": 4, "can_combine": False, "pos_x": 120.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-06", "capacity": 6, "can_combine": True, "pos_x": 320.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-07", "capacity": 6, "can_combine": True, "pos_x": 520.0, "pos_y": 320.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "TT-08", "capacity": 8, "can_combine": False, "pos_x": 740.0, "pos_y": 320.0, "status": "active"},
    # 3. Phòng riêng VIP (KV-VIP): 4 phòng / 42 chỗ
    {"area_name": "Phòng riêng VIP", "code": "VIP-01", "capacity": 8, "can_combine": False, "pos_x": 180.0, "pos_y": 160.0, "status": "active"},
    {"area_name": "Phòng riêng VIP", "code": "VIP-02", "capacity": 10, "can_combine": False, "pos_x": 520.0, "pos_y": 160.0, "status": "active"},
    {"area_name": "Phòng riêng VIP", "code": "VIP-03", "capacity": 12, "can_combine": False, "pos_x": 180.0, "pos_y": 380.0, "status": "active"},
    {"area_name": "Phòng riêng VIP", "code": "VIP-04", "capacity": 12, "can_combine": False, "pos_x": 520.0, "pos_y": 380.0, "status": "active"},
]


def seed_areas_and_tables(db: Session) -> TableSeedResult:
    """Nạp dữ liệu mẫu khu vực và sơ đồ bàn ăn Vườn Phố (idempotent)."""
    areas_created = 0
    areas_updated = 0
    area_map: dict[str, Area] = {}

    for area_data in SAMPLE_AREAS:
        existing = db.scalar(
            select(Area).where(
                or_(
                    Area.code == area_data["code"],
                    Area.name == area_data["name"],
                )
            )
        )
        if existing is None:
            area = Area(
                code=area_data["code"],
                name=area_data["name"],
                description=area_data["description"],
                sort_order=area_data["sort_order"],
                is_active=True,
            )
            db.add(area)
            db.flush()
            area_map[area.name] = area
            areas_created += 1
        else:
            existing.code = area_data["code"]
            existing.name = area_data["name"]
            existing.description = area_data["description"]
            existing.sort_order = area_data["sort_order"]
            existing.is_active = True
            area_map[existing.name] = existing
            areas_updated += 1

    tables_created = 0
    tables_updated = 0
    for tbl_data in SAMPLE_TABLES:
        area = area_map[tbl_data["area_name"]]
        existing_tbl = db.scalar(
            select(DiningTable).where(DiningTable.code == tbl_data["code"])
        )
        if existing_tbl is None:
            table = DiningTable(
                area_id=area.id,
                code=tbl_data["code"],
                capacity=tbl_data["capacity"],
                can_combine=tbl_data["can_combine"],
                pos_x=tbl_data["pos_x"],
                pos_y=tbl_data["pos_y"],
                status=tbl_data["status"],
                is_deleted=False,
            )
            db.add(table)
            tables_created += 1
        else:
            existing_tbl.area_id = area.id
            existing_tbl.capacity = tbl_data["capacity"]
            existing_tbl.can_combine = tbl_data["can_combine"]
            existing_tbl.pos_x = tbl_data["pos_x"]
            existing_tbl.pos_y = tbl_data["pos_y"]
            existing_tbl.status = tbl_data["status"]
            existing_tbl.is_deleted = False
            tables_updated += 1

    db.commit()
    return TableSeedResult(
        areas_created=areas_created,
        areas_updated=areas_updated,
        tables_created=tables_created,
        tables_updated=tables_updated,
    )


SAMPLE_BUSINESS_CONFIGS: list[dict[str, Any]] = [
    {
        "key": "timezone",
        "value": "Asia/Ho_Chi_Minh",
        "description": "Múi giờ chuẩn hệ thống (GMT+7)",
    },
    {
        "key": "currency",
        "value": "VND",
        "description": "Đơn vị tiền tệ chuẩn (VNĐ)",
    },
    {
        "key": "opening_hour",
        "value": "10:00",
        "description": "Giờ mở cửa phục vụ hằng ngày (GMT+7)",
    },
    {
        "key": "closing_hour",
        "value": "22:00",
        "description": "Giờ đóng cửa phục vụ hằng ngày (GMT+7)",
    },
    {
        "key": "slot_step_minutes",
        "value": 30,
        "description": "Bước chia khung giờ đặt bàn (30 phút)",
    },
    {
        "key": "serving_duration_minutes",
        "value": 90,
        "description": "Thời lượng mặc định mỗi lượt dùng bữa (90 phút)",
    },
    {
        "key": "min_advance_hours",
        "value": 2,
        "description": "Thời gian đặt bàn trước tối thiểu (2 giờ)",
    },
    {
        "key": "max_advance_days",
        "value": 30,
        "description": "Thời gian đặt bàn trước tối đa (30 ngày)",
    },
    {
        "key": "temp_hold_minutes",
        "value": 10,
        "description": "Thời gian giữ bàn tạm thời trạng thái pending_deposit (10 phút)",
    },
    {
        "key": "preorder_edit_cutoff_hours",
        "value": 2,
        "description": "Hạn chót sửa/hủy món đặt trước (2 giờ trước giờ hẹn)",
    },
    {
        "key": "deposit_percent_with_food",
        "value": 30,
        "description": "Tỷ lệ tiền cọc mặc định (30% tổng tiền món đặt trước)",
    },
    {
        "key": "deposit_min_per_guest_vnd",
        "value": 50000,
        "description": "Mức cọc tối thiểu theo đầu khách khi chưa đặt món (50.000 VNĐ/khách)",
    },
    {
        "key": "refund_full_hours",
        "value": 24,
        "description": "Hủy trước >= 24 giờ: hoàn 100% tiền cọc",
    },
    {
        "key": "refund_half_hours",
        "value": 2,
        "description": "Hủy trước từ 2 giờ đến < 24 giờ: hoàn 50%; dưới 2 giờ hoặc no_show: 0%",
    },
    {
        "key": "noshow_grace_minutes",
        "value": 15,
        "description": "Quá 15 phút sau giờ hẹn chưa check-in thì cảnh báo nhân viên đánh dấu no_show",
    },
]


def seed_business_configs(db: Session) -> ConfigSeedResult:
    """Nạp 15 tham số nghiệp vụ mặc định vào bảng `business_configs` (idempotent)."""
    configs_created = 0
    configs_updated = 0

    for cfg in SAMPLE_BUSINESS_CONFIGS:
        existing = db.scalar(
            select(BusinessConfig).where(BusinessConfig.key == cfg["key"])
        )
        if existing is None:
            db.add(
                BusinessConfig(
                    key=cfg["key"],
                    value=cfg["value"],
                    description=cfg["description"],
                )
            )
            configs_created += 1
        else:
            existing.value = cfg["value"]
            existing.description = cfg["description"]
            configs_updated += 1

    db.commit()
    return ConfigSeedResult(
        configs_created=configs_created,
        configs_updated=configs_updated,
    )


def seed_all_core(db: Session) -> CoreSeedSummary:
    """Chạy trọn bộ seed Core từ BA US-16: Thực đơn, Khu vực & Bàn, Tham số nghiệp vụ."""
    menu_res = seed_menu_data(db)
    table_res = seed_areas_and_tables(db)
    config_res = seed_business_configs(db)
    return CoreSeedSummary(
        menu=menu_res,
        tables=table_res,
        configs=config_res,
    )


def main() -> None:
    with SessionLocal() as db:
        summary = seed_all_core(db)
    print(
        f"[seed_core] Thực đơn: +{summary.menu.categories_created} danh mục "
        f"({summary.menu.categories_updated} cập nhật), "
        f"+{summary.menu.dishes_created} món ({summary.menu.dishes_updated} cập nhật)."
    )
    print(
        f"[seed_core] Khu vực & Bàn: +{summary.tables.areas_created} khu vực "
        f"({summary.tables.areas_updated} cập nhật), "
        f"+{summary.tables.tables_created} bàn ({summary.tables.tables_updated} cập nhật)."
    )
    print(
        f"[seed_core] Tham số nghiệp vụ: +{summary.configs.configs_created} khóa "
        f"({summary.configs.configs_updated} cập nhật)."
    )


if __name__ == "__main__":
    main()
