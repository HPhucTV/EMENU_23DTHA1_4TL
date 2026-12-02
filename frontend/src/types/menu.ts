export type PublicDishStatus = 'available' | 'out_of_stock';

export interface MenuCategorySummary {
  id: number;
  name: string;
  description: string | null;
  sort_order: number;
  dish_count: number;
  available_count: number;
  out_of_stock_count: number;
}

export interface PublicDishItem {
  id: number;
  code: string | null;
  category_id: number;
  category_name: string;
  name: string;
  description: string | null;
  price_vnd: number;
  price_formatted: string;
  currency: 'VND';
  image_url: string | null;
  tags: string[];
  status: PublicDishStatus;
  status_label: 'Đang bán' | 'Tạm hết';
  can_add_to_order: boolean;
}

export interface AppliedMenuFilters {
  q: string | null;
  category_id: number | null;
  min_price: number | null;
  max_price: number | null;
  tag: string | null;
  active_filter_count: number;
}

export interface PublicMenuQueryParams {
  q?: string | null;
  category_id?: number | null;
  min_price?: number | null;
  max_price?: number | null;
  tag?: string | null;
}

export interface PublicMenuCategoriesResponse {
  currency: 'VND';
  timezone: string;
  total_categories: number;
  items: MenuCategorySummary[];
}

export interface PublicMenuResponse {
  currency: 'VND';
  timezone: string;
  selected_category_id: number | null;
  categories: MenuCategorySummary[];
  available_tags: string[];
  applied_filters: AppliedMenuFilters;
  total_dishes: number;
  available_dishes: number;
  out_of_stock_dishes: number;
  items: PublicDishItem[];
}

export interface DraftSelectedDish {
  dish: PublicDishItem;
  quantity: number;
}
