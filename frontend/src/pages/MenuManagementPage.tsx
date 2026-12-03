import { type ChangeEvent, type FormEvent, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  createAdminCategory,
  createAdminDish,
  fetchAdminCategories,
  fetchAdminDishes,
  fetchAllPriceHistory,
  fetchDishPriceHistory,
  resolveMenuImageUrl,
  restoreAdminCategory,
  restoreAdminDish,
  softDeleteAdminCategory,
  softDeleteAdminDish,
  updateAdminCategory,
  updateAdminDish,
  updateAdminDishPrice,
  updateAdminDishStatus,
  uploadDishImage,
} from '../services/menuApi';
import type {
  AdminCategoryItem,
  AdminDishItem,
  AdminDishStatus,
  CategoryPayload,
  DishPayload,
} from '../types/menu';

const MAX_IMAGE_BYTES = 2 * 1024 * 1024;
const ALLOWED_IMAGE_MIME_TYPES = new Set([
  'image/jpeg',
  'image/jpg',
  'image/png',
  'image/webp',
]);

interface DishFormState {
  category_id: string;
  name: string;
  code: string;
  price_vnd: string;
  description: string;
  image_url: string;
  tagsText: string;
  status: AdminDishStatus;
}

interface CategoryFormState {
  name: string;
  description: string;
  sort_order: string;
}

const EMPTY_DISH_FORM: DishFormState = {
  category_id: '',
  name: '',
  code: '',
  price_vnd: '',
  description: '',
  image_url: '',
  tagsText: '',
  status: 'available',
};

const EMPTY_CATEGORY_FORM: CategoryFormState = {
  name: '',
  description: '',
  sort_order: '0',
};

function getDishStatusBadgeClass(
  status: AdminDishStatus,
  isDeleted: boolean,
): string {
  if (isDeleted) {
    return 'bg-cancel-bg text-cancel-text';
  }
  switch (status) {
    case 'available':
      return 'bg-brand-soft text-brand';
    case 'out_of_stock':
      return 'bg-hold-bg text-hold-text';
    case 'discontinued':
      return 'bg-stone-200 text-stone-700';
  }
}

function formatPriceDiff(diff: number): string {
  if (diff > 0) {
    return `+${formatVND(diff)}`;
  }
  if (diff < 0) {
    return `-${formatVND(Math.abs(diff))}`;
  }
  return '0 ₫';
}

export function MenuManagementPage() {
  const { user } = useAuth();
  const isManager = user?.role === 'manager';

  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<
    'dishes' | 'categories' | 'price_history'
  >('dishes');
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [includeDeleted, setIncludeDeleted] = useState<boolean>(isManager);

  const [editingDish, setEditingDish] = useState<AdminDishItem | null>(null);
  const [dishForm, setDishForm] = useState<DishFormState>(EMPTY_DISH_FORM);
  const [dishFieldErrors, setDishFieldErrors] = useState<
    Record<string, string>
  >({});
  const [uploadingImage, setUploadingImage] = useState(false);

  const [editingCategory, setEditingCategory] =
    useState<AdminCategoryItem | null>(null);
  const [categoryForm, setCategoryForm] =
    useState<CategoryFormState>(EMPTY_CATEGORY_FORM);
  const [categoryFieldErrors, setCategoryFieldErrors] = useState<
    Record<string, string>
  >({});

  // Modal lịch sử đổi giá & cập nhật nhanh giá (US-12)
  const [priceHistoryDish, setPriceHistoryDish] =
    useState<AdminDishItem | null>(null);
  const [quickPriceInput, setQuickPriceInput] = useState('');
  const [quickPriceError, setQuickPriceError] = useState<string | null>(null);

  const [feedback, setFeedback] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  const categoriesQuery = useQuery({
    queryKey: ['admin-menu-categories'],
    queryFn: () => fetchAdminCategories(true),
  });

  const dishesQuery = useQuery({
    queryKey: [
      'admin-menu-dishes',
      search,
      categoryFilter,
      statusFilter,
      isManager ? includeDeleted : false,
    ],
    queryFn: () =>
      fetchAdminDishes({
        q: search.trim() || undefined,
        category_id:
          categoryFilter === 'all' ? undefined : Number(categoryFilter),
        status_filter: statusFilter === 'all' ? undefined : statusFilter,
        include_deleted: isManager ? includeDeleted : false,
      }),
  });

  const allPriceHistoryQuery = useQuery({
    queryKey: ['admin-menu-price-history-all'],
    queryFn: () => fetchAllPriceHistory({ limit: 50 }),
    enabled: isManager && activeTab === 'price_history',
  });

  const dishPriceHistoryQuery = useQuery({
    queryKey: ['admin-menu-price-history', priceHistoryDish?.id],
    queryFn: () => fetchDishPriceHistory(priceHistoryDish!.id, 50),
    enabled: Boolean(priceHistoryDish),
  });

  const activeCategories = useMemo(
    () => (categoriesQuery.data?.items ?? []).filter((cat) => !cat.is_deleted),
    [categoriesQuery.data],
  );

  // Đồng bộ dữ liệu ngay lập tức sang cả màn hình vận hành lẫn thực đơn công khai của khách
  const syncAllMenuQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin-menu-categories'] }),
      queryClient.invalidateQueries({ queryKey: ['admin-menu-dishes'] }),
      queryClient.invalidateQueries({ queryKey: ['admin-menu-price-history'] }),
      queryClient.invalidateQueries({
        queryKey: ['admin-menu-price-history-all'],
      }),
      queryClient.invalidateQueries({ queryKey: ['public-menu'] }),
    ]);
  };

  // --- Mutations Danh mục ---
  const createCategoryMutation = useMutation({
    mutationFn: (payload: CategoryPayload) => createAdminCategory(payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setCategoryForm(EMPTY_CATEGORY_FORM);
      setCategoryFieldErrors({});
      await syncAllMenuQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setCategoryFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const updateCategoryMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Partial<CategoryPayload>;
    }) => updateAdminCategory(id, payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setEditingCategory(null);
      setCategoryForm(EMPTY_CATEGORY_FORM);
      setCategoryFieldErrors({});
      await syncAllMenuQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setCategoryFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const deleteCategoryMutation = useMutation({
    mutationFn: (id: number) => softDeleteAdminCategory(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await syncAllMenuQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const restoreCategoryMutation = useMutation({
    mutationFn: (id: number) => restoreAdminCategory(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await syncAllMenuQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  // --- Mutations Món ăn ---
  const createDishMutation = useMutation({
    mutationFn: (payload: DishPayload) => createAdminDish(payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setDishForm({
        ...EMPTY_DISH_FORM,
        category_id: dishForm.category_id,
      });
      setDishFieldErrors({});
      await syncAllMenuQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setDishFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const updateDishMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Partial<DishPayload>;
    }) => updateAdminDish(id, payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setEditingDish(null);
      setDishForm(EMPTY_DISH_FORM);
      setDishFieldErrors({});
      await syncAllMenuQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setDishFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const updateDishStatusMutation = useMutation({
    mutationFn: ({
      dishId,
      status,
    }: {
      dishId: number;
      status: AdminDishStatus;
    }) => updateAdminDishStatus(dishId, status),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await syncAllMenuQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const updateDishPriceMutation = useMutation({
    mutationFn: ({ dishId, priceVnd }: { dishId: number; priceVnd: number }) =>
      updateAdminDishPrice(dishId, priceVnd),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setQuickPriceError(null);
      setPriceHistoryDish(res.dish);
      setQuickPriceInput(String(res.dish.price_vnd));
      await syncAllMenuQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setQuickPriceError(parsed.message);
    },
  });

  const deleteDishMutation = useMutation({
    mutationFn: (id: number) => softDeleteAdminDish(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await syncAllMenuQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const restoreDishMutation = useMutation({
    mutationFn: (id: number) => restoreAdminDish(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await syncAllMenuQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const handleImageFileChange = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    setFeedback(null);
    setDishFieldErrors((prev) => {
      const next = { ...prev };
      delete next.image;
      delete next.image_url;
      return next;
    });

    if (!ALLOWED_IMAGE_MIME_TYPES.has(file.type.toLowerCase())) {
      const msg =
        'Hình ảnh không đúng định dạng. Chỉ chấp nhận JPG, PNG hoặc WebP.';
      setDishFieldErrors((prev) => ({ ...prev, image: msg }));
      setFeedback({ type: 'error', text: msg });
      event.target.value = '';
      return;
    }

    if (file.size > MAX_IMAGE_BYTES) {
      const msg = 'Dung lượng hình ảnh vượt quá giới hạn tối đa 2 MB.';
      setDishFieldErrors((prev) => ({ ...prev, image: msg }));
      setFeedback({ type: 'error', text: msg });
      event.target.value = '';
      return;
    }

    setUploadingImage(true);
    try {
      const uploaded = await uploadDishImage(file);
      setDishForm((prev) => ({ ...prev, image_url: uploaded.image_url }));
      setFeedback({ type: 'success', text: uploaded.message });
    } catch (err) {
      const parsed = extractApiError(err);
      setDishFieldErrors((prev) => ({
        ...prev,
        image: parsed.fieldErrors.image || parsed.message,
      }));
      setFeedback({ type: 'error', text: parsed.message });
    } finally {
      setUploadingImage(false);
      event.target.value = '';
    }
  };

  const handleDishSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFeedback(null);

    const errors: Record<string, string> = {};
    const trimmedName = dishForm.name.trim();
    const numericPrice = Number(dishForm.price_vnd);
    const chosenCategoryId = Number(
      dishForm.category_id || activeCategories[0]?.id || 0,
    );

    if (!trimmedName) {
      errors.name = 'Tên món ăn không được để trống.';
    }
    if (!chosenCategoryId || Number.isNaN(chosenCategoryId)) {
      errors.category_id = 'Vui lòng chọn danh mục hợp lệ.';
    }
    if (
      !dishForm.price_vnd.trim() ||
      Number.isNaN(numericPrice) ||
      !Number.isInteger(numericPrice) ||
      numericPrice <= 0
    ) {
      errors.price_vnd = 'Giá món phải là số nguyên lớn hơn 0 VNĐ.';
    }

    if (Object.keys(errors).length > 0) {
      setDishFieldErrors(errors);
      setFeedback({
        type: 'error',
        text: Object.values(errors)[0],
      });
      return;
    }

    const parsedTags = dishForm.tagsText
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);

    const payload: DishPayload = {
      category_id: chosenCategoryId,
      name: trimmedName,
      code: dishForm.code.trim() || null,
      description: dishForm.description.trim() || null,
      price_vnd: numericPrice,
      image_url: dishForm.image_url.trim() || null,
      tags: parsedTags,
      status: dishForm.status,
    };

    if (editingDish) {
      updateDishMutation.mutate({ id: editingDish.id, payload });
    } else {
      createDishMutation.mutate(payload);
    }
  };

  const handleCategorySubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFeedback(null);

    const errors: Record<string, string> = {};
    const trimmedName = categoryForm.name.trim();
    const parsedSort = Number(categoryForm.sort_order || '0');

    if (!trimmedName) {
      errors.name = 'Tên danh mục không được để trống.';
    }
    if (Number.isNaN(parsedSort) || parsedSort < 0) {
      errors.sort_order = 'Thứ tự hiển thị phải từ 0 trở lên.';
    }

    if (Object.keys(errors).length > 0) {
      setCategoryFieldErrors(errors);
      setFeedback({ type: 'error', text: Object.values(errors)[0] });
      return;
    }

    const payload: CategoryPayload = {
      name: trimmedName,
      description: categoryForm.description.trim() || null,
      sort_order: parsedSort,
    };

    if (editingCategory) {
      updateCategoryMutation.mutate({ id: editingCategory.id, payload });
    } else {
      createCategoryMutation.mutate(payload);
    }
  };

  const handleQuickPriceSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!priceHistoryDish) {
      return;
    }
    const parsed = Number(quickPriceInput);
    if (
      !quickPriceInput.trim() ||
      Number.isNaN(parsed) ||
      !Number.isInteger(parsed) ||
      parsed <= 0
    ) {
      setQuickPriceError('Giá món phải là số nguyên lớn hơn 0 VNĐ.');
      return;
    }
    setQuickPriceError(null);
    updateDishPriceMutation.mutate({
      dishId: priceHistoryDish.id,
      priceVnd: parsed,
    });
  };

  const openPriceHistoryModal = (dish: AdminDishItem) => {
    setPriceHistoryDish(dish);
    setQuickPriceInput(String(dish.price_vnd));
    setQuickPriceError(null);
  };

  const startEditDish = (dish: AdminDishItem) => {
    setActiveTab('dishes');
    setEditingDish(dish);
    setDishFieldErrors({});
    setFeedback(null);
    setDishForm({
      category_id: String(dish.category_id),
      name: dish.name,
      code: dish.code ?? '',
      price_vnd: String(dish.price_vnd),
      description: dish.description ?? '',
      image_url: dish.image_url ?? '',
      tagsText: dish.tags.join(', '),
      status: dish.status,
    });
  };

  const cancelEditDish = () => {
    setEditingDish(null);
    setDishForm(EMPTY_DISH_FORM);
    setDishFieldErrors({});
  };

  const startEditCategory = (cat: AdminCategoryItem) => {
    setActiveTab('categories');
    setEditingCategory(cat);
    setCategoryFieldErrors({});
    setFeedback(null);
    setCategoryForm({
      name: cat.name,
      description: cat.description ?? '',
      sort_order: String(cat.sort_order),
    });
  };

  const cancelEditCategory = () => {
    setEditingCategory(null);
    setCategoryForm(EMPTY_CATEGORY_FORM);
    setCategoryFieldErrors({});
  };

  const previewUrl = resolveMenuImageUrl(dishForm.image_url);
  const categoriesData = categoriesQuery.data;
  const dishesData = dishesQuery.data;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <span className="inline-flex rounded-full bg-brand-soft px-3 py-1 text-xs font-semibold text-brand">
            {isManager
              ? 'FR-03 • US-11 & US-12 • Toàn quyền Quản lý'
              : 'FR-03 • US-12 • Quyền Nhân viên (Đang bán ↔ Tạm hết)'}
          </span>
          <h1 className="mt-2 font-serif text-3xl font-semibold text-brand sm:text-4xl">
            {isManager
              ? 'Quản lý thực đơn, tình trạng & lịch sử giá'
              : 'Cập nhật tình trạng món ăn'}
          </h1>
          <p className="mt-1 text-sm text-stone-600">
            {isManager
              ? 'Thêm, sửa, ẩn danh mục & món, cập nhật trạng thái bán và theo dõi lịch sử thay đổi giá. Thay đổi đồng bộ ngay cho khách.'
              : 'Bật/tắt nhanh trạng thái Đang bán hoặc Tạm hết để khách không đặt món đã hết trong ca phục vụ.'}
          </p>
        </div>

        <Link
          to="/menu"
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-brand/30 bg-white px-4 py-2.5 text-sm font-medium text-brand transition-colors hover:bg-brand-soft"
        >
          <span>Xem thực đơn khách</span>
          <span aria-hidden="true">↗</span>
        </Link>
      </div>

      {/* Thống kê tổng quan */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Danh mục đang hiện</p>
          <p className="mt-1 text-2xl font-semibold text-brand">
            {categoriesData?.active_count ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Món đang bán</p>
          <p className="mt-1 text-2xl font-semibold text-emerald-700">
            {dishesData?.available_count ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Món tạm hết</p>
          <p className="mt-1 text-2xl font-semibold text-hold-text">
            {dishesData?.out_of_stock_count ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">
            {isManager ? 'Ngừng bán / Đã ẩn' : 'Món ngừng bán'}
          </p>
          <p className="mt-1 text-2xl font-semibold text-stone-700">
            {isManager
              ? (dishesData?.discontinued_count ?? 0) +
                (dishesData?.deleted_count ?? 0)
              : (dishesData?.discontinued_count ?? 0)}
          </p>
        </div>
      </div>

      {/* Thông báo phản hồi */}
      {feedback && (
        <div
          role={feedback.type === 'error' ? 'alert' : 'status'}
          className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
            feedback.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-cancel-text/30 bg-cancel-bg text-cancel-text'
          }`}
        >
          <span>{feedback.text}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="text-xs font-semibold opacity-75 hover:opacity-100"
          >
            Đóng
          </button>
        </div>
      )}

      {/* Thanh chuyển tab (Quản lý có 3 tab; Nhân viên chỉ dùng danh sách tình trạng món) */}
      {isManager && (
        <div
          role="tablist"
          aria-label="Phân mục quản lý thực đơn"
          className="flex flex-wrap gap-2 border-b border-stone-200 pb-3"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'dishes'}
            onClick={() => setActiveTab('dishes')}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
              activeTab === 'dishes'
                ? 'bg-brand text-white shadow-sm'
                : 'bg-white text-stone-700 hover:bg-brand-soft'
            }`}
          >
            Quản lý món ăn ({dishesData?.total ?? 0})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'categories'}
            onClick={() => setActiveTab('categories')}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
              activeTab === 'categories'
                ? 'bg-brand text-white shadow-sm'
                : 'bg-white text-stone-700 hover:bg-brand-soft'
            }`}
          >
            Quản lý danh mục ({categoriesData?.total ?? 0})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'price_history'}
            onClick={() => setActiveTab('price_history')}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
              activeTab === 'price_history'
                ? 'bg-brand text-white shadow-sm'
                : 'bg-white text-stone-700 hover:bg-brand-soft'
            }`}
          >
            Lịch sử đổi giá
          </button>
        </div>
      )}

      {/* ================= TAB QUẢN LÝ MÓN ĂN / CẬP NHẬT TÌNH TRẠNG ================= */}
      {(activeTab === 'dishes' || !isManager) && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          {/* Form thêm / sửa món ăn — chỉ hiển thị cho Quản lý */}
          {isManager && (
            <section className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-serif text-2xl font-semibold text-brand">
                  {editingDish
                    ? `Chỉnh sửa món: ${editingDish.name}`
                    : 'Thêm món ăn mới'}
                </h2>
                {editingDish && (
                  <button
                    type="button"
                    onClick={cancelEditDish}
                    className="text-xs font-medium text-stone-500 hover:text-stone-800"
                  >
                    Hủy sửa
                  </button>
                )}
              </div>

              <form
                onSubmit={handleDishSubmit}
                className="mt-5 space-y-4"
                noValidate
              >
                <div>
                  <label
                    htmlFor="dish-name-input"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Tên món ăn *
                  </label>
                  <input
                    id="dish-name-input"
                    type="text"
                    value={dishForm.name}
                    onChange={(e) =>
                      setDishForm((prev) => ({ ...prev, name: e.target.value }))
                    }
                    placeholder="VD: Bò cuốn lá lốt nướng than"
                    className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  />
                  {dishFieldErrors.name && (
                    <p className="mt-1 text-xs text-cancel-text">
                      {dishFieldErrors.name}
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="dish-category-select"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Danh mục *
                    </label>
                    <select
                      id="dish-category-select"
                      value={
                        dishForm.category_id ||
                        (activeCategories[0]
                          ? String(activeCategories[0].id)
                          : '')
                      }
                      onChange={(e) =>
                        setDishForm((prev) => ({
                          ...prev,
                          category_id: e.target.value,
                        }))
                      }
                      className="mt-1.5 w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    >
                      {activeCategories.length === 0 ? (
                        <option value="">Chưa có danh mục hoạt động</option>
                      ) : (
                        activeCategories.map((cat) => (
                          <option key={cat.id} value={cat.id}>
                            {cat.name}
                          </option>
                        ))
                      )}
                    </select>
                    {dishFieldErrors.category_id && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {dishFieldErrors.category_id}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="dish-price-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Giá bán (VNĐ) *
                    </label>
                    <input
                      id="dish-price-input"
                      type="number"
                      min={1}
                      step={1}
                      value={dishForm.price_vnd}
                      onChange={(e) =>
                        setDishForm((prev) => ({
                          ...prev,
                          price_vnd: e.target.value,
                        }))
                      }
                      placeholder="VD: 185000"
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {dishFieldErrors.price_vnd && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {dishFieldErrors.price_vnd}
                      </p>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="dish-code-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Mã món
                    </label>
                    <input
                      id="dish-code-input"
                      type="text"
                      value={dishForm.code}
                      onChange={(e) =>
                        setDishForm((prev) => ({
                          ...prev,
                          code: e.target.value,
                        }))
                      }
                      placeholder="VD: VP-MC10"
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {dishFieldErrors.code && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {dishFieldErrors.code}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="dish-status-select"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Trạng thái bán
                    </label>
                    <select
                      id="dish-status-select"
                      value={dishForm.status}
                      onChange={(e) =>
                        setDishForm((prev) => ({
                          ...prev,
                          status: e.target.value as AdminDishStatus,
                        }))
                      }
                      className="mt-1.5 w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    >
                      <option value="available">Đang bán</option>
                      <option value="out_of_stock">Tạm hết</option>
                      <option value="discontinued">
                        Ngừng bán (ẩn khỏi khách)
                      </option>
                    </select>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="dish-tags-input"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Nhãn món (cách nhau bằng dấu phẩy)
                  </label>
                  <input
                    id="dish-tags-input"
                    type="text"
                    value={dishForm.tagsText}
                    onChange={(e) =>
                      setDishForm((prev) => ({
                        ...prev,
                        tagsText: e.target.value,
                      }))
                    }
                    placeholder="VD: Đặc sản, Ít cay, Bán chạy"
                    className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  />
                </div>

                <div>
                  <label
                    htmlFor="dish-description-input"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Mô tả món ăn
                  </label>
                  <textarea
                    id="dish-description-input"
                    rows={3}
                    value={dishForm.description}
                    onChange={(e) =>
                      setDishForm((prev) => ({
                        ...prev,
                        description: e.target.value,
                      }))
                    }
                    placeholder="Nguyên liệu, hương vị, khẩu phần gợi ý..."
                    className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  />
                </div>

                <div className="space-y-2 rounded-xl border border-stone-200/80 bg-cream/60 p-3.5">
                  <label
                    htmlFor="dish-image-file"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Hình ảnh món (JPG, PNG, WebP · Tối đa 2 MB)
                  </label>
                  <input
                    id="dish-image-file"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={handleImageFileChange}
                    disabled={uploadingImage}
                    className="block w-full text-xs text-stone-600 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-soft file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-brand hover:file:bg-brand-muted"
                  />
                  <input
                    id="dish-image-url-input"
                    type="text"
                    value={dishForm.image_url}
                    onChange={(e) =>
                      setDishForm((prev) => ({
                        ...prev,
                        image_url: e.target.value,
                      }))
                    }
                    placeholder="Hoặc dán URL hình ảnh (https://...)"
                    className="w-full rounded-lg border border-stone-200 bg-white px-3 py-2 text-xs focus:border-brand focus:outline-none"
                  />
                  {(dishFieldErrors.image || dishFieldErrors.image_url) && (
                    <p className="text-xs text-cancel-text">
                      {dishFieldErrors.image || dishFieldErrors.image_url}
                    </p>
                  )}
                  {uploadingImage && (
                    <p className="text-xs text-brand">Đang tải ảnh lên...</p>
                  )}
                  {previewUrl && (
                    <div className="pt-1">
                      <img
                        src={previewUrl}
                        alt="Xem trước hình ảnh món"
                        className="h-28 w-full rounded-lg border border-stone-200 object-cover"
                      />
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-3 pt-1">
                  <button
                    type="submit"
                    disabled={
                      createDishMutation.isPending ||
                      updateDishMutation.isPending ||
                      uploadingImage
                    }
                    className="flex-1 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:opacity-60"
                  >
                    {editingDish
                      ? 'Lưu cập nhật món'
                      : '+ Thêm món vào thực đơn'}
                  </button>
                  {editingDish && (
                    <button
                      type="button"
                      onClick={cancelEditDish}
                      className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-medium text-stone-600 hover:bg-stone-100"
                    >
                      Hủy
                    </button>
                  )}
                </div>
              </form>
            </section>
          )}

          {/* Danh sách món ăn & cập nhật nhanh tình trạng */}
          <section
            className={`space-y-4 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm ${
              isManager ? 'xl:col-span-7' : 'xl:col-span-12'
            }`}
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm tên món, mã món..."
                aria-label="Tìm món trong quản trị"
                className="rounded-xl border border-stone-200 px-3.5 py-2 text-sm sm:col-span-5 focus:border-brand focus:outline-none"
              />
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Lọc danh mục quản trị"
                className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm sm:col-span-4"
              >
                <option value="all">Tất cả danh mục</option>
                {(categoriesData?.items ?? []).map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.name} {cat.is_deleted ? '(Đã ẩn)' : ''}
                  </option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Lọc trạng thái món"
                className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm sm:col-span-3"
              >
                <option value="all">Mọi trạng thái</option>
                <option value="available">Đang bán</option>
                <option value="out_of_stock">Tạm hết</option>
                <option value="discontinued">Ngừng bán</option>
              </select>
            </div>

            {isManager && (
              <label className="inline-flex items-center gap-2 text-xs text-stone-600">
                <input
                  type="checkbox"
                  checked={includeDeleted}
                  onChange={(e) => setIncludeDeleted(e.target.checked)}
                  className="rounded border-stone-300 text-brand focus:ring-brand"
                />
                Hiển thị cả món đã ẩn (xóa mềm)
              </label>
            )}

            {dishesQuery.isLoading ? (
              <p className="py-8 text-center text-sm text-stone-500">
                Đang tải danh sách món ăn...
              </p>
            ) : !dishesData || dishesData.items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-stone-200 py-8 text-center text-sm text-stone-500">
                Chưa có món ăn nào khớp điều kiện lọc.
              </p>
            ) : (
              <div className="space-y-3">
                {dishesData.items.map((dish) => {
                  const thumb = resolveMenuImageUrl(dish.image_url);
                  return (
                    <div
                      key={dish.id}
                      data-testid={`admin-dish-row-${dish.id}`}
                      className={`flex flex-col gap-3 rounded-xl border p-4 ${
                        dish.is_deleted
                          ? 'border-stone-200 bg-stone-50/80 opacity-80'
                          : 'border-stone-200/80 bg-white'
                      }`}
                    >
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="flex min-w-0 items-start gap-3">
                          <div className="h-16 w-20 shrink-0 overflow-hidden rounded-lg bg-brand-soft">
                            {thumb ? (
                              <img
                                src={thumb}
                                alt={dish.name}
                                className="h-full w-full object-cover"
                              />
                            ) : (
                              <div className="flex h-full w-full items-center justify-center font-serif text-xs font-semibold text-brand">
                                Vườn Phố
                              </div>
                            )}
                          </div>
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <p className="truncate font-semibold text-stone-900">
                                {dish.name}
                              </p>
                              {dish.code && (
                                <span className="rounded bg-stone-100 px-1.5 py-0.5 text-[11px] text-stone-500">
                                  {dish.code}
                                </span>
                              )}
                              <span
                                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${getDishStatusBadgeClass(
                                  dish.status,
                                  dish.is_deleted,
                                )}`}
                              >
                                {dish.is_deleted ? 'Đã ẩn' : dish.status_label}
                              </span>
                              {dish.has_orders && (
                                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                                  Đã có đơn ({dish.order_item_count})
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 text-xs text-stone-500">
                              {dish.category_name} •{' '}
                              <strong className="text-stone-800">
                                {formatVND(dish.price_vnd)}
                              </strong>
                            </p>
                            {dish.tags.length > 0 && (
                              <p className="mt-1 text-[11px] text-stone-500">
                                Nhãn: {dish.tags.join(', ')}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openPriceHistoryModal(dish)}
                            className="rounded-lg border border-brand/25 bg-brand-soft/60 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-soft"
                          >
                            Lịch sử giá
                          </button>

                          {isManager && (
                            <>
                              <button
                                type="button"
                                onClick={() => startEditDish(dish)}
                                className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                              >
                                Sửa
                              </button>
                              {dish.is_deleted ? (
                                <button
                                  type="button"
                                  onClick={() =>
                                    restoreDishMutation.mutate(dish.id)
                                  }
                                  disabled={restoreDishMutation.isPending}
                                  className="rounded-lg bg-brand-soft px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-muted"
                                >
                                  Khôi phục
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() =>
                                    deleteDishMutation.mutate(dish.id)
                                  }
                                  disabled={
                                    dish.has_orders ||
                                    deleteDishMutation.isPending
                                  }
                                  title={
                                    dish.has_orders
                                      ? 'Món đã phát sinh đơn đặt chỗ — chỉ được chuyển sang Ngừng bán'
                                      : 'Ẩn (xóa mềm) món khỏi thực đơn'
                                  }
                                  className="rounded-lg border border-cancel-text/30 bg-cancel-bg/60 px-3 py-1.5 text-xs font-semibold text-cancel-text hover:bg-cancel-bg disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {dish.has_orders
                                    ? 'Không thể xóa'
                                    : 'Ẩn món'}
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </div>

                      {/* Thanh chuyển nhanh tình trạng món (US-12) */}
                      {!dish.is_deleted && (
                        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 pt-2.5 text-xs">
                          <span className="font-medium text-stone-500">
                            Đổi nhanh tình trạng:
                          </span>
                          {!isManager && dish.status === 'discontinued' ? (
                            <span className="rounded-md bg-stone-100 px-2.5 py-1 text-stone-500">
                              Ngừng bán (Chỉ Quản lý điều chỉnh)
                            </span>
                          ) : (
                            <div
                              role="group"
                              aria-label={`Tình trạng món ${dish.name}`}
                              className="inline-flex flex-wrap gap-1.5"
                            >
                              {(
                                [
                                  { value: 'available', label: 'Đang bán' },
                                  { value: 'out_of_stock', label: 'Tạm hết' },
                                  ...(isManager
                                    ? [
                                        {
                                          value: 'discontinued' as const,
                                          label: 'Ngừng bán',
                                        },
                                      ]
                                    : []),
                                ] as Array<{
                                  value: AdminDishStatus;
                                  label: string;
                                }>
                              ).map((option) => {
                                const isActive = dish.status === option.value;
                                return (
                                  <button
                                    key={option.value}
                                    type="button"
                                    disabled={
                                      isActive ||
                                      updateDishStatusMutation.isPending
                                    }
                                    onClick={() =>
                                      updateDishStatusMutation.mutate({
                                        dishId: dish.id,
                                        status: option.value,
                                      })
                                    }
                                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                                      isActive
                                        ? option.value === 'available'
                                          ? 'bg-brand text-white'
                                          : option.value === 'out_of_stock'
                                            ? 'bg-amber-600 text-white'
                                            : 'bg-stone-700 text-white'
                                        : 'border border-stone-200 bg-white text-stone-600 hover:border-brand/40 hover:text-brand'
                                    }`}
                                  >
                                    {option.label}
                                  </button>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================= TAB QUẢN LÝ DANH MỤC (Chỉ Quản lý) ================= */}
      {isManager && activeTab === 'categories' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <section className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-serif text-2xl font-semibold text-brand">
                {editingCategory
                  ? `Sửa danh mục: ${editingCategory.name}`
                  : 'Thêm danh mục mới'}
              </h2>
              {editingCategory && (
                <button
                  type="button"
                  onClick={cancelEditCategory}
                  className="text-xs font-medium text-stone-500 hover:text-stone-800"
                >
                  Hủy sửa
                </button>
              )}
            </div>

            <form
              onSubmit={handleCategorySubmit}
              className="mt-5 space-y-4"
              noValidate
            >
              <div>
                <label
                  htmlFor="category-name-input"
                  className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                >
                  Tên danh mục *
                </label>
                <input
                  id="category-name-input"
                  type="text"
                  value={categoryForm.name}
                  onChange={(e) =>
                    setCategoryForm((prev) => ({
                      ...prev,
                      name: e.target.value,
                    }))
                  }
                  placeholder="VD: Món nướng than hoa"
                  className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                />
                {categoryFieldErrors.name && (
                  <p className="mt-1 text-xs text-cancel-text">
                    {categoryFieldErrors.name}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="category-sort-input"
                  className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                >
                  Thứ tự hiển thị
                </label>
                <input
                  id="category-sort-input"
                  type="number"
                  min={0}
                  value={categoryForm.sort_order}
                  onChange={(e) =>
                    setCategoryForm((prev) => ({
                      ...prev,
                      sort_order: e.target.value,
                    }))
                  }
                  className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                />
                {categoryFieldErrors.sort_order && (
                  <p className="mt-1 text-xs text-cancel-text">
                    {categoryFieldErrors.sort_order}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="category-desc-input"
                  className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                >
                  Mô tả danh mục
                </label>
                <textarea
                  id="category-desc-input"
                  rows={3}
                  value={categoryForm.description}
                  onChange={(e) =>
                    setCategoryForm((prev) => ({
                      ...prev,
                      description: e.target.value,
                    }))
                  }
                  placeholder="Mô tả ngắn hiển thị cho khách trên trang thực đơn..."
                  className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                />
              </div>

              <div className="flex items-center gap-3 pt-1">
                <button
                  type="submit"
                  disabled={
                    createCategoryMutation.isPending ||
                    updateCategoryMutation.isPending
                  }
                  className="flex-1 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:opacity-60"
                >
                  {editingCategory ? 'Lưu cập nhật danh mục' : '+ Thêm danh mục'}
                </button>
                {editingCategory && (
                  <button
                    type="button"
                    onClick={cancelEditCategory}
                    className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-medium text-stone-600 hover:bg-stone-100"
                  >
                    Hủy
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="space-y-3 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-7">
            <h2 className="font-serif text-2xl font-semibold text-brand">
              Danh sách danh mục thực đơn
            </h2>

            {categoriesQuery.isLoading ? (
              <p className="py-8 text-center text-sm text-stone-500">
                Đang tải danh mục...
              </p>
            ) : !categoriesData || categoriesData.items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-stone-200 py-8 text-center text-sm text-stone-500">
                Chưa có danh mục thực đơn nào.
              </p>
            ) : (
              <div className="space-y-3">
                {categoriesData.items.map((cat) => (
                  <div
                    key={cat.id}
                    data-testid={`admin-category-row-${cat.id}`}
                    className={`flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between ${
                      cat.is_deleted
                        ? 'border-stone-200 bg-stone-50/80 opacity-80'
                        : 'border-stone-200/80 bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold text-stone-900">
                          {cat.name}
                        </p>
                        <span className="rounded bg-stone-100 px-2 py-0.5 text-[11px] text-stone-600">
                          Thứ tự #{cat.sort_order}
                        </span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            cat.is_deleted
                              ? 'bg-cancel-bg text-cancel-text'
                              : 'bg-brand-soft text-brand'
                          }`}
                        >
                          {cat.is_deleted ? 'Đã ẩn' : 'Đang hiện'}
                        </span>
                      </div>
                      {cat.description && (
                        <p className="mt-1 text-xs text-stone-600">
                          {cat.description}
                        </p>
                      )}
                      <p className="mt-1 text-xs text-stone-500">
                        {cat.active_dish_count} món đang hoạt động (tổng{' '}
                        {cat.total_dish_count} món)
                      </p>
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => startEditCategory(cat)}
                        className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                      >
                        Sửa
                      </button>
                      {cat.is_deleted ? (
                        <button
                          type="button"
                          onClick={() => restoreCategoryMutation.mutate(cat.id)}
                          disabled={restoreCategoryMutation.isPending}
                          className="rounded-lg bg-brand-soft px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-muted"
                        >
                          Khôi phục
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => deleteCategoryMutation.mutate(cat.id)}
                          disabled={deleteCategoryMutation.isPending}
                          className="rounded-lg border border-cancel-text/30 bg-cancel-bg/60 px-3 py-1.5 text-xs font-semibold text-cancel-text hover:bg-cancel-bg"
                        >
                          Ẩn danh mục
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================= TAB LỊCH SỬ ĐỔI GIÁ TOÀN THỰC ĐƠN (Chỉ Quản lý — US-12) ================= */}
      {isManager && activeTab === 'price_history' && (
        <section className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="font-serif text-2xl font-semibold text-brand">
                Nhật ký thay đổi giá toàn thực đơn
              </h2>
              <p className="text-xs text-stone-500">
                Ghi nhận tự động người sửa, thời điểm (GMT+7), giá cũ và giá mới (VNĐ). Đơn khách đã đặt trước giữ nguyên giá chốt.
              </p>
            </div>
            <span className="text-xs font-medium text-stone-500">
              {allPriceHistoryQuery.data?.total ?? 0} lượt thay đổi
            </span>
          </div>

          {allPriceHistoryQuery.isLoading ? (
            <p className="py-8 text-center text-sm text-stone-500">
              Đang tải lịch sử đổi giá...
            </p>
          ) : !allPriceHistoryQuery.data ||
            allPriceHistoryQuery.data.items.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-stone-200 py-8 text-center text-sm text-stone-500">
              Chưa có lượt thay đổi giá nào được ghi nhận.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-stone-200 text-xs uppercase tracking-wider text-stone-500">
                    <th className="py-3 pr-4">Món ăn</th>
                    <th className="py-3 pr-4">Giá cũ</th>
                    <th className="py-3 pr-4">Giá mới</th>
                    <th className="py-3 pr-4">Chênh lệch</th>
                    <th className="py-3 pr-4">Người sửa</th>
                    <th className="py-3">Thời điểm (GMT+7)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {allPriceHistoryQuery.data.items.map((entry) => (
                    <tr key={entry.id}>
                      <td className="py-3 pr-4 font-medium text-stone-900">
                        {entry.dish_name}
                        {entry.dish_code ? (
                          <span className="ml-1.5 text-xs text-stone-400">
                            ({entry.dish_code})
                          </span>
                        ) : null}
                      </td>
                      <td className="py-3 pr-4 text-stone-500 line-through">
                        {formatVND(entry.old_price_vnd)}
                      </td>
                      <td className="py-3 pr-4 font-semibold text-brand">
                        {formatVND(entry.new_price_vnd)}
                      </td>
                      <td
                        className={`py-3 pr-4 text-xs font-semibold ${
                          entry.price_diff_vnd >= 0
                            ? 'text-emerald-700'
                            : 'text-cancel-text'
                        }`}
                      >
                        {formatPriceDiff(entry.price_diff_vnd)}
                      </td>
                      <td className="py-3 pr-4 text-stone-700">
                        {entry.changed_by_name}
                      </td>
                      <td className="py-3 text-xs text-stone-500">
                        {formatDateTimeGMT7(entry.changed_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* ================= MODAL LỊCH SỬ ĐỔI GIÁ TỪNG MÓN (US-12) ================= */}
      {priceHistoryDish && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/55 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="price-history-modal-title"
          onClick={() => setPriceHistoryDish(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 border-b border-stone-200 pb-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">
                  Lịch sử đổi giá món • FR-03 (US-12)
                </p>
                <h3
                  id="price-history-modal-title"
                  className="mt-1 font-serif text-2xl font-semibold text-brand"
                >
                  {priceHistoryDish.name}
                </h3>
                <p className="mt-0.5 text-xs text-stone-600">
                  Giá hiện hành:{' '}
                  <strong className="text-stone-900">
                    {formatVND(priceHistoryDish.price_vnd)}
                  </strong>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPriceHistoryDish(null)}
                aria-label="Đóng lịch sử giá"
                className="rounded-lg px-2.5 py-1 text-sm text-stone-500 hover:bg-stone-100"
              >
                ✕
              </button>
            </div>

            {/* Form đổi giá nhanh dành riêng cho Quản lý */}
            {isManager && (
              <form
                onSubmit={handleQuickPriceSubmit}
                noValidate
                className="mt-4 rounded-xl border border-stone-200 bg-cream/60 p-4"
              >
                <label
                  htmlFor="quick-price-input"
                  className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                >
                  Cập nhật nhanh giá mới (VNĐ)
                </label>
                <div className="mt-2 flex flex-col gap-2 sm:flex-row">
                  <input
                    id="quick-price-input"
                    type="number"
                    min={1}
                    step={1}
                    value={quickPriceInput}
                    onChange={(e) => setQuickPriceInput(e.target.value)}
                    className="flex-1 rounded-xl border border-stone-200 bg-white px-3.5 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={updateDishPriceMutation.isPending}
                    className="rounded-xl bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark disabled:opacity-60"
                  >
                    Cập nhật giá
                  </button>
                </div>
                {quickPriceError && (
                  <p className="mt-1.5 text-xs text-cancel-text">
                    {quickPriceError}
                  </p>
                )}
              </form>
            )}

            {/* Bảng lịch sử đổi giá của món */}
            <div className="mt-5">
              {dishPriceHistoryQuery.isLoading ? (
                <p className="py-6 text-center text-sm text-stone-500">
                  Đang tải lịch sử giá...
                </p>
              ) : !dishPriceHistoryQuery.data ||
                dishPriceHistoryQuery.data.items.length === 0 ? (
                <p className="rounded-xl border border-dashed border-stone-200 py-6 text-center text-sm text-stone-500">
                  Món này chưa có lần điều chỉnh giá nào.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {dishPriceHistoryQuery.data.items.map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-col gap-1 rounded-xl border border-stone-200/80 p-3.5 text-sm sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div>
                        <p className="font-medium text-stone-900">
                          <span className="text-stone-500 line-through">
                            {formatVND(item.old_price_vnd)}
                          </span>{' '}
                          <span aria-hidden="true">→</span>{' '}
                          <span className="font-semibold text-brand">
                            {formatVND(item.new_price_vnd)}
                          </span>{' '}
                          <span
                            className={`ml-1 text-xs font-semibold ${
                              item.price_diff_vnd >= 0
                                ? 'text-emerald-700'
                                : 'text-cancel-text'
                            }`}
                          >
                            ({formatPriceDiff(item.price_diff_vnd)})
                          </span>
                        </p>
                        <p className="mt-0.5 text-xs text-stone-500">
                          Người sửa: <strong>{item.changed_by_name}</strong>
                        </p>
                      </div>
                      <span className="text-xs text-stone-500">
                        {formatDateTimeGMT7(item.changed_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
