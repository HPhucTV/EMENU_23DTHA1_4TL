export type PublicDishStatus = 'available' | 'out_of_stock';
export type AdminDishStatus = 'available' | 'out_of_stock' | 'discontinued';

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

export interface AdminCategoryItem {
  id: number;
  name: string;
  description: string | null;
  sort_order: number;
  is_deleted: boolean;
  active_dish_count: number;
  total_dish_count: number;
  created_at: string;
  updated_at: string;
}

export interface AdminCategoryListResponse {
  total: number;
  active_count: number;
  deleted_count: number;
  items: AdminCategoryItem[];
}

export interface AdminCategoryActionResponse {
  message: string;
  category: AdminCategoryItem;
}

export interface CategoryPayload {
  name: string;
  description?: string | null;
  sort_order?: number;
}

export interface AdminDishItem {
  id: number;
  code: string | null;
  category_id: number;
  category_name: string;
  category_is_deleted: boolean;
  name: string;
  description: string | null;
  price_vnd: number;
  price_formatted: string;
  currency: 'VND';
  image_url: string | null;
  tags: string[];
  status: AdminDishStatus;
  status_label: 'Đang bán' | 'Tạm hết' | 'Ngừng bán';
  is_deleted: boolean;
  has_orders: boolean;
  order_item_count: number;
  created_at: string;
  updated_at: string;
}

export interface AdminDishListResponse {
  currency: 'VND';
  total: number;
  available_count: number;
  out_of_stock_count: number;
  discontinued_count: number;
  deleted_count: number;
  items: AdminDishItem[];
}

export interface AdminDishActionResponse {
  message: string;
  dish: AdminDishItem;
}

export interface DishPayload {
  category_id: number;
  name: string;
  code?: string | null;
  description?: string | null;
  price_vnd: number;
  image_url?: string | null;
  tags?: string[];
  status?: AdminDishStatus;
}

export interface DishImageUploadResponse {
  message: string;
  image_url: string;
  filename: string;
  content_type: string;
  size_bytes: number;
}

export interface DishPriceHistoryItem {
  id: number;
  dish_id: number;
  dish_name: string;
  dish_code: string | null;
  old_price_vnd: number;
  old_price_formatted: string;
  new_price_vnd: number;
  new_price_formatted: string;
  price_diff_vnd: number;
  changed_by_id: number | null;
  changed_by_name: string;
  changed_by_role: string | null;
  changed_at: string;
}

export interface DishPriceHistoryListResponse {
  currency: 'VND';
  total: number;
  items: DishPriceHistoryItem[];
}
