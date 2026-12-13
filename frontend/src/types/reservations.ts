import type {
  AvailabilitySuggestions,
  AvailableTableItem,
} from './availability';

export type ReservationStatus =
  | 'pending_deposit'
  | 'confirmed'
  | 'checked_in'
  | 'completed'
  | 'cancelled'
  | 'no_show'
  | 'expired';

export type ReservationSource = 'web' | 'chat' | 'phone';

export interface ReservationHoldCreatePayload {
  date: string;
  time: string;
  guests: number;
  table_id?: number | null;
  area_id?: number | null;
  note?: string | null;
  source?: ReservationSource;
}

export interface ReservationDetail {
  id: number;
  code: string;
  status: ReservationStatus;
  status_label: string;
  user_id: number | null;
  customer_name: string | null;
  customer_phone: string | null;
  customer_email: string | null;
  table_id: number;
  table_code: string;
  table_capacity: number;
  area_id: number;
  area_name: string;
  guest_count: number;
  booking_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  serving_duration_minutes: number;
  hold_expires_at: string | null;
  remaining_hold_seconds: number;
  temp_hold_minutes: number;
  note: string | null;
  source: ReservationSource;
  total_food_amount: number;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  refund_amount: number;
  created_at: string;
  updated_at: string;
}

export interface ReservationActionResponse {
  message: string;
  reservation: ReservationDetail;
}

export interface ReservationListResponse {
  total: number;
  items: ReservationDetail[];
}

export interface ReservationConflictPayload {
  code?: string;
  message: string;
  alternative_tables: AvailableTableItem[];
  suggestions: AvailabilitySuggestions | null;
}

export interface ReservationItemAddPayload {
  dish_id: number;
  quantity: number;
  note?: string | null;
}

export interface ReservationItemUpdatePayload {
  quantity?: number;
  note?: string | null;
}

export interface ReservationItemDetail {
  id: number;
  dish_id: number;
  dish_code: string | null;
  dish_name: string;
  dish_image_url: string | null;
  dish_status: string;
  dish_status_label: string;
  quantity: number;
  unit_price_locked: number;
  unit_price_formatted: string;
  line_total: number;
  line_total_formatted: string;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReservationCartResponse {
  message: string | null;
  reservation_id: number;
  reservation_code: string;
  reservation_status: ReservationStatus;
  status_label: string;
  table_code: string;
  area_name: string;
  guest_count: number;
  booking_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  hold_expires_at: string | null;
  remaining_hold_seconds: number;
  can_edit_items: boolean;
  edit_locked_reason: string | null;
  edit_cutoff_at: string;
  preorder_edit_cutoff_hours: number;
  max_quantity_per_dish: number;
  items: ReservationItemDetail[];
  total_item_lines: number;
  total_quantity: number;
  subtotal_vnd: number;
  subtotal_formatted: string;
  deposit_percent_with_food: number;
  deposit_min_per_guest_vnd: number;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  deposit_difference: number;
}

export type DepositRuleType = 'percentage_of_food' | 'min_per_guest';

export interface CancellationPolicyTier {
  condition: string;
  refund_percent: number;
  refund_label: string;
}

export interface CancellationPolicySummary {
  refund_full_hours: number;
  refund_half_hours: number;
  tiers: CancellationPolicyTier[];
  notes: string[];
}

export interface PreorderConfirmPayload {
  accepted_cancellation_policy?: boolean;
}

export interface ReservationPreDepositSummaryResponse {
  message: string | null;
  reservation_id: number;
  reservation_code: string;
  reservation_status: ReservationStatus;
  status_label: string;
  preorder_confirmed: boolean;
  preorder_confirmed_at: string | null;
  customer_name: string | null;
  customer_phone: string | null;
  customer_email: string | null;
  table_code: string;
  table_capacity: number;
  area_name: string;
  guest_count: number;
  booking_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  serving_duration_minutes: number;
  note: string | null;
  hold_expires_at: string | null;
  remaining_hold_seconds: number;
  temp_hold_minutes: number;
  can_edit_items: boolean;
  edit_locked_reason: string | null;
  edit_cutoff_at: string;
  preorder_edit_cutoff_hours: number;
  items: ReservationItemDetail[];
  has_preorder_food: boolean;
  total_item_lines: number;
  total_quantity: number;
  total_food_amount: number;
  total_food_amount_formatted: string;
  deposit_rule_type: DepositRuleType;
  deposit_rule_label: string;
  deposit_percent_with_food: number;
  deposit_min_per_guest_vnd: number;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  deposit_difference: number;
  cancellation_policy: CancellationPolicySummary;
}
