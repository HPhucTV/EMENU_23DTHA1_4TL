import { httpClient } from '../lib/http';
import type {
  PublicDishItem,
  PublicMenuCategoriesResponse,
  PublicMenuQueryParams,
  PublicMenuResponse,
} from '../types/menu';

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
