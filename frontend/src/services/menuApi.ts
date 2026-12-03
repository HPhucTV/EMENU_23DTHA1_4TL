import { ENV } from '../config/env';
import { httpClient } from '../lib/http';
import type {
  AdminCategoryActionResponse,
  AdminCategoryListResponse,
  AdminDishActionResponse,
  AdminDishListResponse,
  AdminDishStatus,
  CategoryPayload,
  DishImageUploadResponse,
  DishPayload,
  DishPriceHistoryListResponse,
  PublicDishItem,
  PublicMenuCategoriesResponse,
  PublicMenuQueryParams,
  PublicMenuResponse,
} from '../types/menu';

export function resolveMenuImageUrl(url: string | null | undefined): string | null {
  if (!url) {
    return null;
  }
  const trimmed = url.trim();
  if (!trimmed) {
    return null;
  }
  if (trimmed.startsWith('/uploads/')) {
    const base = ENV.API_BASE_URL.replace(/\/+$/, '');
    return `${base}${trimmed}`;
  }
  return trimmed;
}

export async function fetchPublicCategories(): Promise<PublicMenuCategoriesResponse> {
  const { data } = await httpClient.get<PublicMenuCategoriesResponse>(
    '/api/v1/menu/categories',
  );
  return data;
}

export async function fetchPublicMenu(
  filters?: PublicMenuQueryParams,
): Promise<PublicMenuResponse> {
  const params: Record<string, string | number> = {};

  if (filters?.q && filters.q.trim()) {
    params.q = filters.q.trim();
  }
  if (typeof filters?.category_id === 'number') {
    params.category_id = filters.category_id;
  }
  if (typeof filters?.min_price === 'number') {
    params.min_price = filters.min_price;
  }
  if (typeof filters?.max_price === 'number') {
    params.max_price = filters.max_price;
  }
  if (filters?.tag && filters.tag.trim()) {
    params.tag = filters.tag.trim();
  }

  const { data } = await httpClient.get<PublicMenuResponse>(
    '/api/v1/menu/dishes',
    { params: Object.keys(params).length > 0 ? params : undefined },
  );
  return data;
}

export async function fetchPublicDishDetail(
  dishId: number,
): Promise<PublicDishItem> {
  const { data } = await httpClient.get<PublicDishItem>(
    `/api/v1/menu/dishes/${dishId}`,
  );
  return data;
}

// =======================================
// API Quản trị Thực đơn (FR-03 — US-11)
// =======================================

export async function uploadDishImage(
  file: File,
): Promise<DishImageUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);
  const { data } = await httpClient.post<DishImageUploadResponse>(
    '/api/v1/menu/admin/upload-image',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    },
  );
  return data;
}

export async function fetchAdminCategories(
  includeDeleted = true,
): Promise<AdminCategoryListResponse> {
  const { data } = await httpClient.get<AdminCategoryListResponse>(
    '/api/v1/menu/admin/categories',
    { params: { include_deleted: includeDeleted } },
  );
  return data;
}

export async function createAdminCategory(
  payload: CategoryPayload,
): Promise<AdminCategoryActionResponse> {
  const { data } = await httpClient.post<AdminCategoryActionResponse>(
    '/api/v1/menu/admin/categories',
    payload,
  );
  return data;
}

export async function updateAdminCategory(
  categoryId: number,
  payload: Partial<CategoryPayload>,
): Promise<AdminCategoryActionResponse> {
  const { data } = await httpClient.patch<AdminCategoryActionResponse>(
    `/api/v1/menu/admin/categories/${categoryId}`,
    payload,
  );
  return data;
}

export async function softDeleteAdminCategory(
  categoryId: number,
): Promise<AdminCategoryActionResponse> {
  const { data } = await httpClient.delete<AdminCategoryActionResponse>(
    `/api/v1/menu/admin/categories/${categoryId}`,
  );
  return data;
}

export async function restoreAdminCategory(
  categoryId: number,
): Promise<AdminCategoryActionResponse> {
  const { data } = await httpClient.patch<AdminCategoryActionResponse>(
    `/api/v1/menu/admin/categories/${categoryId}/restore`,
  );
  return data;
}

export async function fetchAdminDishes(params?: {
  q?: string;
  category_id?: number;
  status_filter?: string;
  include_deleted?: boolean;
}): Promise<AdminDishListResponse> {
  const { data } = await httpClient.get<AdminDishListResponse>(
    '/api/v1/menu/admin/dishes',
    { params },
  );
  return data;
}

export async function createAdminDish(
  payload: DishPayload,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.post<AdminDishActionResponse>(
    '/api/v1/menu/admin/dishes',
    payload,
  );
  return data;
}

export async function updateAdminDish(
  dishId: number,
  payload: Partial<DishPayload>,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.patch<AdminDishActionResponse>(
    `/api/v1/menu/admin/dishes/${dishId}`,
    payload,
  );
  return data;
}

export async function softDeleteAdminDish(
  dishId: number,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.delete<AdminDishActionResponse>(
    `/api/v1/menu/admin/dishes/${dishId}`,
  );
  return data;
}

export async function restoreAdminDish(
  dishId: number,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.patch<AdminDishActionResponse>(
    `/api/v1/menu/admin/dishes/${dishId}/restore`,
  );
  return data;
}

export async function updateAdminDishStatus(
  dishId: number,
  status: AdminDishStatus,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.patch<AdminDishActionResponse>(
    `/api/v1/menu/admin/dishes/${dishId}/status`,
    { status },
  );
  return data;
}

export async function updateAdminDishPrice(
  dishId: number,
  priceVnd: number,
): Promise<AdminDishActionResponse> {
  const { data } = await httpClient.patch<AdminDishActionResponse>(
    `/api/v1/menu/admin/dishes/${dishId}/price`,
    { price_vnd: priceVnd },
  );
  return data;
}

export async function fetchDishPriceHistory(
  dishId: number,
  limit = 50,
): Promise<DishPriceHistoryListResponse> {
  const { data } = await httpClient.get<DishPriceHistoryListResponse>(
    `/api/v1/menu/admin/dishes/${dishId}/price-history`,
    { params: { limit } },
  );
  return data;
}

export async function fetchAllPriceHistory(params?: {
  dish_id?: number;
  limit?: number;
}): Promise<DishPriceHistoryListResponse> {
  const { data } = await httpClient.get<DishPriceHistoryListResponse>(
    '/api/v1/menu/admin/price-history',
    { params },
  );
  return data;
}
