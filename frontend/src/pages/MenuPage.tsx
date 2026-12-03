import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { DishCard } from '../components/DishCard';
import { useAuth } from '../context/AuthContext';
import { formatVND } from '../lib/formatters';
import { fetchPublicMenu, resolveMenuImageUrl } from '../services/menuApi';
import type { DraftSelectedDish, PublicDishItem } from '../types/menu';

const DRAFT_DISHES_STORAGE_KEY = 'emenu_draft_dishes_v1';
const MAX_DISH_QUANTITY = 20;
const DEPOSIT_RATIO = 0.3;

type PriceRangeKey = 'all' | 'under_100' | '100_200' | '200_300' | 'over_300';

interface PriceRangeOption {
  key: PriceRangeKey;
  label: string;
  minPrice?: number;
  maxPrice?: number;
}

const PRICE_RANGE_OPTIONS: PriceRangeOption[] = [
  { key: 'all', label: 'Tất cả mức giá' },
  { key: 'under_100', label: 'Dưới 100.000 ₫', maxPrice: 100_000 },
  {
    key: '100_200',
    label: '100.000 ₫ – 200.000 ₫',
    minPrice: 100_000,
    maxPrice: 200_000,
  },
  {
    key: '200_300',
    label: '200.000 ₫ – 300.000 ₫',
    minPrice: 200_000,
    maxPrice: 300_000,
  },
  { key: 'over_300', label: 'Trên 300.000 ₫', minPrice: 300_000 },
];

function loadStoredDraftDishes(): Record<number, DraftSelectedDish> {
  if (typeof window === 'undefined') {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(DRAFT_DISHES_STORAGE_KEY);
    if (!raw) {
      return {};
    }
    const parsed = JSON.parse(raw) as DraftSelectedDish[];
    if (!Array.isArray(parsed)) {
      return {};
    }
    const map: Record<number, DraftSelectedDish> = {};
    for (const entry of parsed) {
      if (
        entry &&
        entry.dish &&
        typeof entry.dish.id === 'number' &&
        entry.dish.can_add_to_order &&
        entry.dish.status === 'available' &&
        typeof entry.quantity === 'number' &&
        entry.quantity >= 1
      ) {
        map[entry.dish.id] = {
          dish: entry.dish,
          quantity: Math.min(entry.quantity, MAX_DISH_QUANTITY),
        };
      }
    }
    return map;
  } catch {
    return {};
  }
}

function saveDraftDishes(draftMap: Record<number, DraftSelectedDish>): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    const entries = Object.values(draftMap);
    if (entries.length === 0) {
      window.localStorage.removeItem(DRAFT_DISHES_STORAGE_KEY);
    } else {
      window.localStorage.setItem(
        DRAFT_DISHES_STORAGE_KEY,
        JSON.stringify(entries),
      );
    }
  } catch {
    // Bỏ qua nếu trình duyệt chặn storage
  }
}

export function MenuPage() {
  const { isAuthenticated } = useAuth();
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(
    null,
  );
  const [priceRangeKey, setPriceRangeKey] = useState<PriceRangeKey>('all');
  const [selectedTag, setSelectedTag] = useState<string | null>(null);

  const [draftDishes, setDraftDishes] = useState<
    Record<number, DraftSelectedDish>
  >(() => loadStoredDraftDishes());
  const [detailDish, setDetailDish] = useState<PublicDishItem | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [removedUnavailableNames, setRemovedUnavailableNames] = useState<
    string[]
  >([]);

  // Debounce ô tìm kiếm để giảm số lần gọi API khi khách đang gõ
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const activePriceOption = useMemo(
    () =>
      PRICE_RANGE_OPTIONS.find((opt) => opt.key === priceRangeKey) ??
      PRICE_RANGE_OPTIONS[0],
    [priceRangeKey],
  );

  const queryFilters = useMemo(
    () => ({
      q: debouncedSearch || null,
      category_id: selectedCategoryId,
      min_price: activePriceOption.minPrice ?? null,
      max_price: activePriceOption.maxPrice ?? null,
      tag: selectedTag,
    }),
    [debouncedSearch, selectedCategoryId, activePriceOption, selectedTag],
  );

  const hasActiveFilters = Boolean(
    debouncedSearch ||
      selectedCategoryId !== null ||
      priceRangeKey !== 'all' ||
      selectedTag,
  );

  const menuQuery = useQuery({
    queryKey: [
      'public-menu',
      queryFilters.q,
      queryFilters.category_id,
      queryFilters.min_price,
      queryFilters.max_price,
      queryFilters.tag,
    ],
    queryFn: () => fetchPublicMenu(queryFilters),
    retry: 1,
  });

  const menuData = menuQuery.data;

  // Đồng bộ khay chọn nháp với dữ liệu thực tế từ API (tự loại món vừa chuyển Tạm hết / Ngừng bán)
  useEffect(() => {
    if (!menuData) {
      return;
    }
    const dishesById = new Map(menuData.items.map((dish) => [dish.id, dish]));
    const removedNames: string[] = [];
    setDraftDishes((prev) => {
      let changed = false;
      const next: Record<number, DraftSelectedDish> = {};
      for (const [key, entry] of Object.entries(prev)) {
        const id = Number(key);
        const fresh = dishesById.get(id);
        if (fresh) {
          if (!fresh.can_add_to_order || fresh.status !== 'available') {
            changed = true;
            removedNames.push(entry.dish.name);
            continue;
          }
          if (
            fresh.price_vnd !== entry.dish.price_vnd ||
            fresh.name !== entry.dish.name
          ) {
            changed = true;
            next[id] = { dish: fresh, quantity: entry.quantity };
          } else {
            next[id] = entry;
          }
        } else if (!hasActiveFilters) {
          changed = true;
          removedNames.push(entry.dish.name);
        } else {
          next[id] = entry;
        }
      }
      return changed ? next : prev;
    });
    if (removedNames.length > 0) {
      setRemovedUnavailableNames(removedNames);
    }
  }, [menuData, hasActiveFilters]);

  useEffect(() => {
    saveDraftDishes(draftDishes);
  }, [draftDishes]);

  useEffect(() => {
    if (!detailDish) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setDetailDish(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [detailDish]);

  const handleAddDish = (dish: PublicDishItem) => {
    if (!dish.can_add_to_order || dish.status !== 'available') {
      return;
    }
    setDraftDishes((prev) => {
      const currentQty = prev[dish.id]?.quantity ?? 0;
      if (currentQty >= MAX_DISH_QUANTITY) {
        return prev;
      }
      return {
        ...prev,
        [dish.id]: {
          dish,
          quantity: currentQty + 1,
        },
      };
    });
  };

  const handleDecreaseDish = (dishId: number) => {
    setDraftDishes((prev) => {
      const current = prev[dishId];
      if (!current) {
        return prev;
      }
      if (current.quantity <= 1) {
        const next = { ...prev };
        delete next[dishId];
        return next;
      }
      return {
        ...prev,
        [dishId]: {
          ...current,
          quantity: current.quantity - 1,
        },
      };
    });
  };

  const handleClearDraft = () => {
    setDraftDishes({});
    setMobileCartOpen(false);
  };

  const handleResetAllFilters = () => {
    setSearchInput('');
    setDebouncedSearch('');
    setSelectedCategoryId(null);
    setPriceRangeKey('all');
    setSelectedTag(null);
  };

  const selectedCategoryName = useMemo(() => {
    if (selectedCategoryId === null || !menuData) {
      return null;
    }
    return (
      menuData.categories.find((cat) => cat.id === selectedCategoryId)?.name ??
      null
    );
  }, [selectedCategoryId, menuData]);

  const selectedEntries = useMemo(
    () => Object.values(draftDishes),
    [draftDishes],
  );

  const totalSelectedCount = useMemo(
    () => selectedEntries.reduce((sum, item) => sum + item.quantity, 0),
    [selectedEntries],
  );

  const subtotalVnd = useMemo(
    () =>
      selectedEntries.reduce(
        (sum, item) => sum + item.dish.price_vnd * item.quantity,
        0,
      ),
    [selectedEntries],
  );

  const estimatedDepositVnd = Math.round(subtotalVnd * DEPOSIT_RATIO);

  const totalAllDishesAcrossCategories = useMemo(() => {
    if (!menuData) {
      return 0;
    }
    return menuData.categories.reduce((sum, cat) => sum + cat.dish_count, 0);
  }, [menuData]);

  const groupedSections = useMemo(() => {
    if (!menuData) {
      return [];
    }
    const itemsByCategory = new Map<number, PublicDishItem[]>();
    for (const dish of menuData.items) {
      const list = itemsByCategory.get(dish.category_id) ?? [];
      list.push(dish);
      itemsByCategory.set(dish.category_id, list);
    }

    if (selectedCategoryId !== null) {
      const activeCategory = menuData.categories.find(
        (cat) => cat.id === selectedCategoryId,
      );
      if (!activeCategory) {
        return [];
      }
      const dishes = itemsByCategory.get(activeCategory.id) ?? [];
      if (dishes.length === 0) {
        return [];
      }
      return [{ category: activeCategory, dishes }];
    }

    return menuData.categories
      .map((category) => ({
        category,
        dishes: itemsByCategory.get(category.id) ?? [],
      }))
      .filter((section) => section.dishes.length > 0);
  }, [menuData, selectedCategoryId]);

  const renderOrderSummaryContent = () => (
    <div className="space-y-4">
      <div>
        <h2 className="font-serif text-2xl font-semibold text-brand">
          Bữa hẹn của bạn
        </h2>
        <p className="mt-1 text-xs text-stone-500">
          Chọn trước các món yêu thích để Vườn Phố chuẩn bị chu đáo khi bạn đặt bàn.
        </p>
      </div>

      <div className="border-t border-stone-200/80 pt-4">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-stone-500">
            Món dự kiến đặt trước
          </span>
          {selectedEntries.length > 0 && (
            <button
              type="button"
              onClick={handleClearDraft}
              className="text-xs font-medium text-cancel-text hover:underline"
            >
              Xóa chọn
            </button>
          )}
        </div>

        {selectedEntries.length === 0 ? (
          <div className="mt-3 rounded-xl border border-dashed border-stone-200 bg-cream/70 px-4 py-5 text-center">
            <p className="text-sm font-medium text-stone-700">
              Chưa có món nào được chọn
            </p>
            <p className="mt-1 text-xs text-stone-500">
              Nhấn <strong>+ Thêm vào đơn</strong> ở các món đang bán để tạm tính chi phí.
            </p>
          </div>
        ) : (
          <ul className="mt-3 max-h-64 space-y-3 overflow-y-auto pr-1">
            {selectedEntries.map(({ dish, quantity }) => (
              <li
                key={dish.id}
                className="flex items-start justify-between gap-3 text-sm"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-stone-800">
                    <span className="font-semibold text-brand">
                      {quantity} ×
                    </span>{' '}
                    {dish.name}
                  </p>
                  <div className="mt-1 inline-flex items-center gap-2 text-xs text-stone-500">
                    <button
                      type="button"
                      onClick={() => handleDecreaseDish(dish.id)}
                      className="rounded border border-stone-200 px-1.5 py-0.5 hover:bg-stone-100"
                      aria-label={`Giảm ${dish.name}`}
                    >
                      −
                    </button>
                    <span>{quantity}</span>
                    <button
                      type="button"
                      onClick={() => handleAddDish(dish)}
                      disabled={quantity >= MAX_DISH_QUANTITY}
                      className="rounded border border-stone-200 px-1.5 py-0.5 hover:bg-stone-100 disabled:opacity-40"
                      aria-label={`Tăng ${dish.name}`}
                    >
                      +
                    </button>
                  </div>
                </div>
                <span className="whitespace-nowrap font-medium text-stone-900">
                  {formatVND(dish.price_vnd * quantity)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="space-y-2 border-t border-stone-200/80 pt-4 text-sm">
        <div className="flex items-center justify-between text-stone-600">
          <span>Tạm tính ({totalSelectedCount} phần)</span>
          <span className="text-base font-semibold text-stone-900">
            {formatVND(subtotalVnd)}
          </span>
        </div>
        <div className="flex items-center justify-between text-stone-600">
          <span>Đặt cọc dự kiến (30%)</span>
          <span className="font-semibold text-brand">
            {formatVND(estimatedDepositVnd)}
          </span>
        </div>
      </div>

      <div className="pt-1">
        {isAuthenticated ? (
          <Link
            to="/booking"
            onClick={() => setMobileCartOpen(false)}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
          >
            <span>Tiếp tục chọn bàn</span>
            <span aria-hidden="true">→</span>
          </Link>
        ) : (
          <Link
            to="/login"
            onClick={() => setMobileCartOpen(false)}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
          >
            <span>Đăng nhập để đặt bàn</span>
            <span aria-hidden="true">→</span>
          </Link>
        )}
        <p className="mt-2.5 text-[11px] leading-relaxed text-stone-500">
          Giá hiển thị bằng VNĐ và sẽ được chốt khi bạn xác nhận đơn đặt bàn. Món mang nhãn{' '}
          <strong>Tạm hết</strong> hiện không thể thêm vào đơn.
        </p>
      </div>
    </div>
  );

  return (
    <div className="pb-24 lg:pb-12">
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
        {/* Breadcrumb */}
        <nav
          aria-label="Điều hướng phân cấp"
          className="text-xs font-medium uppercase tracking-[0.16em] text-stone-500"
        >
          <Link to="/" className="transition-colors hover:text-brand">
            Trang chủ
          </Link>
          <span className="mx-2 text-stone-400">/</span>
          <span className="text-brand">Thực đơn</span>
        </nav>

        {/* Header thực đơn theo Figma 02_thuc_don_va_dat_mon.png */}
        <header className="mt-3 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <h1 className="font-serif text-3xl font-semibold text-brand sm:text-5xl">
              Chọn vị ngon cho cuộc hẹn
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-stone-600 sm:text-base">
              Món Việt thân quen, được chuẩn bị trước cho bàn của bạn tại Nhà hàng Ẩm thực Vườn Phố.
            </p>
          </div>

          {menuData && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1.5 font-medium text-brand">
                <span className="h-2 w-2 rounded-full bg-emerald-600" />
                {menuData.available_dishes} món đang bán
              </span>
              {menuData.out_of_stock_dishes > 0 && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-hold-bg px-3 py-1.5 font-medium text-hold-text">
                  <span className="h-2 w-2 rounded-full bg-amber-600" />
                  {menuData.out_of_stock_dishes} món tạm hết
                </span>
              )}
              <span className="inline-flex rounded-full border border-stone-200 bg-white px-3 py-1.5 font-medium text-stone-600">
                Đơn vị: VNĐ
              </span>
            </div>
          )}
        </header>

        {/* Thông báo nếu có món trong khay nháp vừa chuyển Tạm hết / Ngừng bán */}
        {removedUnavailableNames.length > 0 && (
          <div
            role="status"
            className="mt-5 flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-hold-bg/80 px-4 py-3 text-sm text-hold-text"
          >
            <span>
              Các món{' '}
              <strong>{removedUnavailableNames.join(', ')}</strong> vừa chuyển sang{' '}
              <strong>Tạm hết</strong> hoặc <strong>Ngừng bán</strong> nên đã được tự động gỡ khỏi danh sách chọn trước.
            </span>
            <button
              type="button"
              onClick={() => setRemovedUnavailableNames([])}
              className="shrink-0 text-xs font-semibold hover:underline"
            >
              Đóng
            </button>
          </div>
        )}

        {/* Bố cục 2 cột trên Desktop (Trái: Tìm kiếm, Lọc, Lưới món; Phải: Bữa hẹn của bạn) */}
        <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
          {/* Cột chính */}
          <div className="space-y-5 lg:col-span-8">
            {/* Thanh tìm kiếm từ khóa + chọn khoảng giá (US-10) */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
              <div className="relative sm:col-span-8">
                <label htmlFor="menu-search-input" className="sr-only">
                  Tìm kiếm món ăn theo từ khóa
                </label>
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-stone-400"
                >
                  🔍
                </span>
                <input
                  id="menu-search-input"
                  type="search"
                  value={searchInput}
                  onChange={(event) => setSearchInput(event.target.value)}
                  placeholder="Tìm tên món, nguyên liệu..."
                  className="w-full rounded-xl border border-stone-200/90 bg-white py-2.5 pl-10 pr-10 text-sm text-stone-900 placeholder:text-stone-400 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                />
                {searchInput && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearchInput('');
                      setDebouncedSearch('');
                    }}
                    aria-label="Xóa từ khóa tìm kiếm"
                    className="absolute inset-y-0 right-2.5 flex items-center rounded-md px-1.5 text-xs text-stone-400 hover:text-stone-700"
                  >
                    ✕
                  </button>
                )}
              </div>

              <div className="sm:col-span-4">
                <label htmlFor="menu-price-filter" className="sr-only">
                  Lọc theo khoảng giá VNĐ
                </label>
                <select
                  id="menu-price-filter"
                  aria-label="Khoảng giá"
                  value={priceRangeKey}
                  onChange={(event) =>
                    setPriceRangeKey(event.target.value as PriceRangeKey)
                  }
                  className="w-full rounded-xl border border-stone-200/90 bg-brand-soft/75 px-3.5 py-2.5 text-sm font-medium text-stone-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                >
                  {PRICE_RANGE_OPTIONS.map((option) => (
                    <option key={option.key} value={option.key}>
                      {option.key === 'all' ? 'Khoảng giá' : option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Thanh chọn danh mục responsive (cuộn ngang mượt trên điện thoại) */}
            <div
              role="tablist"
              aria-label="Danh mục thực đơn"
              className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0"
            >
              <button
                type="button"
                role="tab"
                aria-selected={selectedCategoryId === null}
                onClick={() => setSelectedCategoryId(null)}
                className={`shrink-0 rounded-xl px-4 py-2.5 text-sm font-medium transition-colors ${
                  selectedCategoryId === null
                    ? 'bg-brand text-white shadow-sm'
                    : 'bg-brand-soft/80 text-stone-700 hover:bg-brand-muted'
                }`}
              >
                Tất cả
                {menuData ? (
                  <span
                    className={`ml-1.5 text-xs ${
                      selectedCategoryId === null
                        ? 'text-emerald-100'
                        : 'text-stone-500'
                    }`}
                  >
                    ({totalAllDishesAcrossCategories})
                  </span>
                ) : null}
              </button>

              {menuData?.categories.map((category) => {
                const isActive = selectedCategoryId === category.id;
                return (
                  <button
                    key={category.id}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => setSelectedCategoryId(category.id)}
                    className={`shrink-0 rounded-xl px-4 py-2.5 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-brand text-white shadow-sm'
                        : 'bg-brand-soft/80 text-stone-700 hover:bg-brand-muted'
                    }`}
                  >
                    {category.name}
                    <span
                      className={`ml-1.5 text-xs ${
                        isActive ? 'text-emerald-100' : 'text-stone-500'
                      }`}
                    >
                      ({category.dish_count})
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Bộ lọc theo nhãn món (US-10) */}
            {menuData && menuData.available_tags.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-stone-500">
                    Lọc theo nhãn món:
                  </span>
                  {selectedTag && (
                    <button
                      type="button"
                      onClick={() => setSelectedTag(null)}
                      className="text-xs font-medium text-brand hover:underline"
                    >
                      Bỏ lọc nhãn
                    </button>
                  )}
                </div>
                <div
                  role="group"
                  aria-label="Lọc theo nhãn món"
                  className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0"
                >
                  <button
                    type="button"
                    aria-pressed={selectedTag === null}
                    onClick={() => setSelectedTag(null)}
                    className={`shrink-0 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                      selectedTag === null
                        ? 'border-brand bg-brand/10 text-brand'
                        : 'border-stone-200 bg-white text-stone-600 hover:border-brand/40 hover:text-brand'
                    }`}
                  >
                    Tất cả nhãn
                  </button>
                  {menuData.available_tags.map((tag) => {
                    const isTagActive = selectedTag === tag;
                    return (
                      <button
                        key={tag}
                        type="button"
                        aria-pressed={isTagActive}
                        onClick={() =>
                          setSelectedTag(isTagActive ? null : tag)
                        }
                        className={`shrink-0 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                          isTagActive
                            ? 'border-brand bg-brand text-white'
                            : 'border-stone-200 bg-white text-stone-600 hover:border-brand/40 hover:text-brand'
                        }`}
                      >
                        {tag}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Tóm tắt bộ lọc đang bật để khách gỡ nhanh từng điều kiện */}
            {hasActiveFilters && (
              <div
                aria-label="Bộ lọc đang áp dụng"
                className="flex flex-wrap items-center gap-2 rounded-xl border border-stone-200/80 bg-white/80 px-3.5 py-2.5 text-xs"
              >
                <span className="font-medium text-stone-500">Đang lọc:</span>

                {debouncedSearch && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearchInput('');
                      setDebouncedSearch('');
                    }}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 font-medium text-brand hover:bg-brand-muted"
                  >
                    <span>Từ khóa: &ldquo;{debouncedSearch}&rdquo;</span>
                    <span aria-hidden="true">✕</span>
                  </button>
                )}

                {selectedCategoryName && (
                  <button
                    type="button"
                    onClick={() => setSelectedCategoryId(null)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 font-medium text-brand hover:bg-brand-muted"
                  >
                    <span>Danh mục: {selectedCategoryName}</span>
                    <span aria-hidden="true">✕</span>
                  </button>
                )}

                {priceRangeKey !== 'all' && (
                  <button
                    type="button"
                    onClick={() => setPriceRangeKey('all')}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 font-medium text-brand hover:bg-brand-muted"
                  >
                    <span>Giá: {activePriceOption.label}</span>
                    <span aria-hidden="true">✕</span>
                  </button>
                )}

                {selectedTag && (
                  <button
                    type="button"
                    onClick={() => setSelectedTag(null)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 font-medium text-brand hover:bg-brand-muted"
                  >
                    <span>Nhãn: {selectedTag}</span>
                    <span aria-hidden="true">✕</span>
                  </button>
                )}

                <button
                  type="button"
                  onClick={handleResetAllFilters}
                  className="ml-auto font-semibold text-cancel-text hover:underline"
                >
                  Xóa tất cả bộ lọc
                </button>
              </div>
            )}

            {/* Trạng thái đang tải */}
            {menuQuery.isLoading && (
              <div
                className="grid grid-cols-1 gap-5 sm:grid-cols-2"
                aria-label="Đang tải thực đơn"
              >
                {[1, 2, 3, 4].map((skeleton) => (
                  <div
                    key={skeleton}
                    className="overflow-hidden rounded-2xl border border-stone-200/80 bg-white"
                  >
                    <div className="aspect-[16/10] animate-pulse bg-brand-soft/80" />
                    <div className="space-y-3 p-5">
                      <div className="h-3 w-20 animate-pulse rounded bg-stone-200" />
                      <div className="h-6 w-3/4 animate-pulse rounded bg-stone-200" />
                      <div className="h-4 w-full animate-pulse rounded bg-stone-100" />
                      <div className="flex items-center justify-between pt-2">
                        <div className="h-5 w-24 animate-pulse rounded bg-stone-200" />
                        <div className="h-9 w-28 animate-pulse rounded-lg bg-brand-soft" />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Trạng thái lỗi kết nối */}
            {menuQuery.isError && (
              <div
                role="alert"
                className="rounded-2xl border border-cancel-text/20 bg-cancel-bg/60 p-6 text-center"
              >
                <p className="font-semibold text-cancel-text">
                  Không thể tải dữ liệu thực đơn lúc này.
                </p>
                <p className="mt-1 text-sm text-stone-600">
                  Vui lòng kiểm tra kết nối tới máy chủ Back-end và thử lại.
                </p>
                <button
                  type="button"
                  onClick={() => menuQuery.refetch()}
                  className="mt-4 inline-flex items-center rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-dark"
                >
                  Thử tải lại thực đơn
                </button>
              </div>
            )}

            {/* Danh sách món ăn hoặc thông báo không có kết quả kèm gợi ý bỏ bớt bộ lọc */}
            {!menuQuery.isLoading && !menuQuery.isError && menuData && (
              <>
                {groupedSections.length === 0 ? (
                  <div
                    role="status"
                    className="rounded-2xl border border-stone-200/80 bg-white p-8 text-center"
                  >
                    {hasActiveFilters ? (
                      <>
                        <p className="font-serif text-2xl font-semibold text-brand">
                          Không tìm thấy món phù hợp
                        </p>
                        <p className="mx-auto mt-2 max-w-md text-sm text-stone-600">
                          Không có món nào khớp với tổ hợp tìm kiếm hiện tại. Bạn có thể bỏ bớt bộ lọc bên dưới để xem thêm món ngon của Vườn Phố:
                        </p>

                        <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
                          {debouncedSearch && (
                            <button
                              type="button"
                              onClick={() => {
                                setSearchInput('');
                                setDebouncedSearch('');
                              }}
                              className="rounded-lg border border-stone-200 bg-cream px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-brand hover:text-brand"
                            >
                              Bỏ từ khóa &ldquo;{debouncedSearch}&rdquo;
                            </button>
                          )}
                          {priceRangeKey !== 'all' && (
                            <button
                              type="button"
                              onClick={() => setPriceRangeKey('all')}
                              className="rounded-lg border border-stone-200 bg-cream px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-brand hover:text-brand"
                            >
                              Bỏ lọc khoảng giá
                            </button>
                          )}
                          {selectedTag && (
                            <button
                              type="button"
                              onClick={() => setSelectedTag(null)}
                              className="rounded-lg border border-stone-200 bg-cream px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-brand hover:text-brand"
                            >
                              Bỏ nhãn &ldquo;{selectedTag}&rdquo;
                            </button>
                          )}
                          {selectedCategoryId !== null && (
                            <button
                              type="button"
                              onClick={() => setSelectedCategoryId(null)}
                              className="rounded-lg border border-stone-200 bg-cream px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-brand hover:text-brand"
                            >
                              Xem tất cả danh mục
                            </button>
                          )}
                        </div>

                        <div className="mt-5">
                          <button
                            type="button"
                            onClick={handleResetAllFilters}
                            className="inline-flex items-center rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                          >
                            Xóa tất cả bộ lọc
                          </button>
                        </div>
                      </>
                    ) : (
                      <>
                        <p className="font-serif text-2xl font-semibold text-brand">
                          Thực đơn đang được cập nhật
                        </p>
                        <p className="mt-2 text-sm text-stone-600">
                          Hiện chưa có món nào đang phục vụ. Vui lòng quay lại sau.
                        </p>
                      </>
                    )}
                  </div>
                ) : (
                  <div className="space-y-9 pt-1">
                    {groupedSections.map(({ category, dishes }) => (
                      <section
                        key={category.id}
                        aria-labelledby={`menu-cat-${category.id}`}
                        className="space-y-4"
                      >
                        <div className="flex flex-col gap-1 border-b border-stone-200/80 pb-3 sm:flex-row sm:items-end sm:justify-between">
                          <div>
                            <h2
                              id={`menu-cat-${category.id}`}
                              className="font-serif text-2xl font-semibold text-brand sm:text-3xl"
                            >
                              {category.name}
                            </h2>
                            {category.description && (
                              <p className="mt-1 text-sm text-stone-600">
                                {category.description}
                              </p>
                            )}
                          </div>
                          <span className="text-xs font-medium text-stone-500">
                            {dishes.length} món
                          </span>
                        </div>

                        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
                          {dishes.map((dish) => (
                            <DishCard
                              key={dish.id}
                              dish={dish}
                              quantity={draftDishes[dish.id]?.quantity ?? 0}
                              onAdd={handleAddDish}
                              onDecrease={handleDecreaseDish}
                              onViewDetail={setDetailDish}
                            />
                          ))}
                        </div>
                      </section>
                    ))}
                  </div>
                )}

                <p className="pt-2 text-xs text-stone-500">
                  Bạn có thể bỏ qua bước chọn món trước. Tiền cọc sẽ được tính theo số khách theo chính sách Nhà hàng Ẩm thực Vườn Phố.
                </p>
              </>
            )}
          </div>

          {/* Cột phải trên Desktop: Bữa hẹn của bạn (Sticky) */}
          <aside className="hidden lg:sticky lg:top-24 lg:col-span-4 lg:block">
            <div className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm">
              {renderOrderSummaryContent()}
            </div>
          </aside>
        </div>
      </div>

      {/* Thanh tóm tắt cố định dưới đáy cho điện thoại (Mobile Sticky Bar) */}
      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-stone-200 bg-white/95 px-4 py-3 shadow-lg backdrop-blur lg:hidden">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
          <div>
            <p className="text-xs text-stone-500">
              {totalSelectedCount > 0
                ? `Đã chọn ${totalSelectedCount} phần món`
                : 'Khám phá thực đơn Vườn Phố'}
            </p>
            <p className="text-base font-semibold text-brand">
              {totalSelectedCount > 0
                ? formatVND(subtotalVnd)
                : 'Đơn vị chuẩn: VNĐ'}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setMobileCartOpen(true)}
            className="rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
          >
            {totalSelectedCount > 0
              ? `Xem bữa hẹn (${totalSelectedCount})`
              : 'Xem tóm tắt'}
          </button>
        </div>
      </div>

      {/* Drawer tóm tắt bữa hẹn trên điện thoại */}
      {mobileCartOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end bg-stone-900/50 backdrop-blur-[2px] lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Tóm tắt món đã chọn"
          onClick={() => setMobileCartOpen(false)}
        >
          <div
            className="max-h-[85vh] w-full overflow-y-auto rounded-t-3xl bg-white p-6 shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-3 flex justify-end">
              <button
                type="button"
                onClick={() => setMobileCartOpen(false)}
                className="rounded-lg px-2.5 py-1 text-sm text-stone-500 hover:bg-stone-100"
                aria-label="Đóng tóm tắt món đã chọn"
              >
                ✕ Đóng
              </button>
            </div>
            {renderOrderSummaryContent()}
          </div>
        </div>
      )}

      {/* Modal chi tiết món ăn */}
      {detailDish && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/55 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="dish-detail-title"
          onClick={() => setDetailDish(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="relative aspect-[16/10] w-full bg-brand-soft">
              {resolveMenuImageUrl(detailDish.image_url) ? (
                <img
                  src={resolveMenuImageUrl(detailDish.image_url) ?? undefined}
                  alt={detailDish.name}
                  className={`h-full w-full object-cover ${
                    detailDish.status === 'out_of_stock'
                      ? 'grayscale-[35%] opacity-75'
                      : ''
                  }`}
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center font-serif text-2xl font-semibold text-brand">
                  Nhà hàng Ẩm thực Vườn Phố
                </div>
              )}

              <button
                type="button"
                onClick={() => setDetailDish(null)}
                className="absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-full bg-white/90 text-stone-700 shadow hover:bg-white"
                aria-label="Đóng chi tiết món"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                  {detailDish.category_name}
                  {detailDish.code ? ` • ${detailDish.code}` : ''}
                </span>
                <span
                  className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${
                    detailDish.status === 'out_of_stock'
                      ? 'bg-hold-bg text-hold-text'
                      : 'bg-brand-soft text-brand'
                  }`}
                >
                  {detailDish.status_label}
                </span>
              </div>

              <h3
                id="dish-detail-title"
                className="font-serif text-3xl font-semibold text-stone-900"
              >
                {detailDish.name}
              </h3>

              <p className="text-sm leading-relaxed text-stone-600">
                {detailDish.description ||
                  'Món ngon truyền thống được chuẩn bị tươi mỗi ngày tại Nhà hàng Ẩm thực Vườn Phố.'}
              </p>

              {detailDish.tags.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {detailDish.tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-full bg-cream-subtle px-3 py-1 text-xs font-medium text-stone-700"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}

              <div className="flex items-center justify-between gap-4 border-t border-stone-200 pt-4">
                <div>
                  <p className="text-xs text-stone-500">Đơn giá</p>
                  <p className="text-xl font-semibold text-brand">
                    {formatVND(detailDish.price_vnd)}
                  </p>
                </div>

                {!detailDish.can_add_to_order ||
                detailDish.status === 'out_of_stock' ? (
                  <button
                    type="button"
                    disabled
                    aria-disabled="true"
                    className="cursor-not-allowed rounded-xl border border-amber-200 bg-hold-bg px-5 py-2.5 text-sm font-semibold text-hold-text"
                  >
                    Tạm hết — Không thể thêm
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      handleAddDish(detailDish);
                      setDetailDish(null);
                    }}
                    className="rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                  >
                    + Thêm vào đơn
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
