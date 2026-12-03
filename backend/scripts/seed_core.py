"""Script nạp dữ liệu mẫu thực đơn Nhà hàng Ẩm thực Vườn Phố (idempotent — Sprint 2).

Cách chạy:
    Local:  python -m scripts.seed_core
    Docker: docker compose exec backend python -m scripts.seed_core
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.core_models import Area, Category, DiningTable, Dish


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
    # 1. Khai vị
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
    # 2. Món chính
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
    # 3. Hải sản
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
    # 4. Món chay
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
    # 5. Lẩu & Canh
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
    # 6. Tráng miệng & Đồ uống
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
        "code": "SV",
        "name": "Sân vườn",
        "description": "Không gian ngoài trời thoáng mát, nhiều cây xanh, phù hợp gia đình và nhóm bạn.",
        "sort_order": 1,
    },
    {
        "code": "T1",
        "name": "Tầng trệt",
        "description": "Khu vực máy lạnh trong nhà ấm cúng, thuận tiện ghép bàn cho nhóm đông.",
        "sort_order": 2,
    },
    {
        "code": "VIP",
        "name": "Phòng riêng VIP",
        "description": "Phòng riêng yên tĩnh, phù hợp tiếp khách và họp mặt gia đình riêng tư.",
        "sort_order": 3,
    },
]

SAMPLE_TABLES: list[dict[str, Any]] = [
    # Sân vườn (6 bàn, khớp bố cục Figma 07_so_do_ban.png)
    {"area_name": "Sân vườn", "code": "SV-01", "capacity": 4, "can_combine": True, "pos_x": 80.0, "pos_y": 80.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-02", "capacity": 4, "can_combine": True, "pos_x": 320.0, "pos_y": 80.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-03", "capacity": 2, "can_combine": False, "pos_x": 560.0, "pos_y": 80.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-04", "capacity": 6, "can_combine": True, "pos_x": 80.0, "pos_y": 250.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-05", "capacity": 4, "can_combine": True, "pos_x": 320.0, "pos_y": 250.0, "status": "active"},
    {"area_name": "Sân vườn", "code": "SV-06", "capacity": 4, "can_combine": False, "pos_x": 560.0, "pos_y": 250.0, "status": "inactive"},
    # Tầng trệt (4 bàn)
    {"area_name": "Tầng trệt", "code": "T1-01", "capacity": 2, "can_combine": True, "pos_x": 80.0, "pos_y": 80.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "T1-02", "capacity": 4, "can_combine": True, "pos_x": 320.0, "pos_y": 80.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "T1-03", "capacity": 6, "can_combine": True, "pos_x": 80.0, "pos_y": 250.0, "status": "active"},
    {"area_name": "Tầng trệt", "code": "T1-04", "capacity": 8, "can_combine": False, "pos_x": 320.0, "pos_y": 250.0, "status": "active"},
    # Phòng riêng VIP (2 phòng)
    {"area_name": "Phòng riêng VIP", "code": "VIP-01", "capacity": 8, "can_combine": False, "pos_x": 120.0, "pos_y": 110.0, "status": "active"},
    {"area_name": "Phòng riêng VIP", "code": "VIP-02", "capacity": 12, "can_combine": False, "pos_x": 420.0, "pos_y": 110.0, "status": "active"},
]


def seed_areas_and_tables(db: Session) -> TableSeedResult:
    """Nạp dữ liệu mẫu khu vực và sơ đồ bàn ăn Vườn Phố (idempotent)."""
    areas_created = 0
    areas_updated = 0
    area_map: dict[str, Area] = {}

    for area_data in SAMPLE_AREAS:
        existing = db.scalar(select(Area).where(Area.name == area_data["name"]))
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


def main() -> None:
    with SessionLocal() as db:
        menu_res = seed_menu_data(db)
        table_res = seed_areas_and_tables(db)
    print(
        f"[seed_core] Thực đơn: +{menu_res.categories_created} danh mục "
        f"({menu_res.categories_updated} cập nhật), "
        f"+{menu_res.dishes_created} món ({menu_res.dishes_updated} cập nhật)."
    )
    print(
        f"[seed_core] Khu vực & Bàn: +{table_res.areas_created} khu vực "
        f"({table_res.areas_updated} cập nhật), "
        f"+{table_res.tables_created} bàn ({table_res.tables_updated} cập nhật)."
    )


if __name__ == "__main__":
    main()
