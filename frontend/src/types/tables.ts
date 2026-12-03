export type TableStatus = 'active' | 'inactive';

export interface AreaItem {
  id: number;
  code: string | null;
  name: string;
  description: string | null;
  sort_order: number;
  is_active: boolean;
  active_table_count: number;
  total_table_count: number;
  total_capacity: number;
  future_reservation_count: number;
  created_at: string;
  updated_at: string;
}

export interface AreaListResponse {
  total: number;
  active_count: number;
  inactive_count: number;
  items: AreaItem[];
}

export interface AreaActionResponse {
  message: string;
  area: AreaItem;
}

export interface AreaPayload {
  name: string;
  code?: string | null;
  description?: string | null;
  sort_order?: number;
  is_active?: boolean;
}

export interface TableItem {
  id: number;
  area_id: number;
  area_name: string;
  area_is_active: boolean;
  code: string;
  capacity: number;
  can_combine: boolean;
  pos_x: number;
  pos_y: number;
  status: TableStatus;
  status_label: 'Đang hoạt động' | 'Ngưng sử dụng';
  is_deleted: boolean;
  can_accept_new_orders: boolean;
  future_reservation_count: number;
  has_future_reservations: boolean;
  total_reservation_count: number;
  has_any_reservations: boolean;
  created_at: string;
  updated_at: string;
}

export interface TableListResponse {
  total: number;
  active_count: number;
  inactive_count: number;
  deleted_count: number;
  combinable_count: number;
  total_active_capacity: number;
  items: TableItem[];
}

export interface TableActionResponse {
  message: string;
  table: TableItem;
}

export interface TablePayload {
  area_id: number;
  code: string;
  capacity: number;
  can_combine: boolean;
  status?: TableStatus;
  pos_x?: number;
  pos_y?: number;
}

export interface TablePositionUpdate {
  table_id: number;
  pos_x: number;
  pos_y: number;
}

export interface AreaLayoutResponse {
  area_id: number;
  area_name: string;
  area_code: string | null;
  total_tables: number;
  items: TableItem[];
}

export interface AreaLayoutUpdateResponse {
  message: string;
  area_id: number;
  area_name: string;
  updated_count: number;
  items: TableItem[];
}
