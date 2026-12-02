import { httpClient } from '../lib/http';
import type {
  PublicDishItem,
  PublicMenuCategoriesResponse,
  PublicMenuResponse,
} from '../types/menu';

export async function fetchPublicCategories(): Promise<PublicMenuCategoriesResponse> {
  const { data } = await httpClient.get<PublicMenuCategoriesResponse>(
    '/api/v1/menu/categories',
  );
  return data;
}

export async function fetchPublicMenu(
  categoryId?: number | null,
): Promise<PublicMenuResponse> {
  const params =
    typeof categoryId === 'number' ? { category_id: categoryId } : undefined;
  const { data } = await httpClient.get<PublicMenuResponse>(
    '/api/v1/menu/dishes',
    { params },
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
