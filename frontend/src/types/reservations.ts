import type {
  AvailabilitySuggestions,
  AvailableTableItem,
} from './availability';
import type { DepositTransactionDetail } from './payments';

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
  cancel_reason?: string | null;
  cancelled_at?: string | null;
  source: ReservationSource;
  total_food_amount: number;
  total_food_amount_formatted?: string;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  deposit_paid_formatted?: string;
  refund_amount: number;
  refund_amount_formatted?: string;
  item_lines_count?: number;
  total_item_quantity?: number;
  latest_payment_provider_label?: string | null;
  latest_payment_status_label?: string | null;
  refund_request_status?: string | null;
  refund_request_status_label?: string | null;
  refund_request_ref?: string | null;
  can_cancel?: boolean;
  can_edit_items?: boolean;
  edit_cutoff_at?: string | null;
  noshow_grace_minutes?: number;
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

export interface ReservationCancelPayload {
  reason?: string | null;
}

export interface ReservationCancelPreviewResponse {
  reservation_id: number;
  reservation_code: string;
  reservation_status: ReservationStatus;
  status_label: string;
  can_cancel: boolean;
  cannot_cancel_reason: string | null;
  table_code: string;
  area_name: string;
  booking_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  checked_at: string;
  remaining_minutes: number;
  remaining_label: string;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  deposit_paid_formatted: string;
  refund_percent: number;
  refund_tier_label: string;
  refund_tier_description: string;
  refund_amount: number;
  refund_amount_formatted: string;
  retained_amount: number;
  retained_amount_formatted: string;
  will_create_refund_request: boolean;
  is_forfeiting_deposit: boolean;
  policy: CancellationPolicySummary;
  notice: string;
}

export interface RefundRequestBrief {
  id: number;
  txn_ref: string;
  reservation_id: number;
  reservation_code: string;
  customer_name: string | null;
  customer_phone: string | null;
  provider: string;
  provider_label: string;
  amount: number;
  amount_formatted: string;
  refund_percent: number | null;
  status: string;
  status_label: string;
  reason: string | null;
  original_deposit_txn_ref: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface ReservationCancelResponse {
  message: string;
  reservation: ReservationDetail;
  table_released: boolean;
  refund_percent: number;
  refund_amount: number;
  refund_amount_formatted: string;
  retained_amount: number;
  retained_amount_formatted: string;
  refund_request: RefundRequestBrief | null;
}

export type NotificationStatus = 'pending' | 'sent' | 'failed' | 'skipped';

export interface NotificationLogItem {
  id: number;
  reservation_id: number;
  reservation_code: string;
  channel: 'email' | 'sms';
  recipient: string | null;
  event_type:
    | 'deposit_confirmed'
    | 'reservation_cancelled'
    | 'reservation_updated'
    | 'reminder_24h'
    | 'reminder_2h'
    | 'refund_notice';
  event_label: string;
  status: NotificationStatus;
  status_label: string;
  retry_count: number;
  max_retries: number;
  provider_message_id: string | null;
  scheduled_at: string | null;
  sent_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface ReservationNotificationListResponse {
  reservation_id: number;
  reservation_code: string;
  total: number;
  items: NotificationLogItem[];
}

// =========================================================
// Vận hành Nhân viên & Quản lý: Danh sách, lọc & chi tiết đơn (FR-08 — US-31)
// =========================================================

export interface OpsReservationSummary {
  total_count: number;
  pending_deposit_count: number;
  confirmed_count: number;
  checked_in_count: number;
  completed_count: number;
  cancelled_count: number;
  no_show_count: number;
  expired_count: number;
  overdue_checkin_count: number;
  noshow_grace_minutes?: number;
  total_deposit_paid: number;
  total_deposit_paid_formatted: string;
  successful_deposit_count: number;
}

export interface OpsReservationListItem extends ReservationDetail {
  source_label: string;
  checked_in_at: string | null;
  completed_at: string | null;
  is_overdue_checkin: boolean;
  overdue_minutes: number;
  is_terminal?: boolean;
  can_check_in?: boolean;
  can_complete?: boolean;
  can_mark_no_show?: boolean;
  can_reassign?: boolean;
  can_cancel_by_ops?: boolean;
}

export interface OpsReservationFilterParams {
  date?: string;
  status?: ReservationStatus;
  area_id?: number;
  code?: string;
  phone?: string;
  q?: string;
  overdue_only?: boolean;
  page?: number;
  page_size?: number;
}

export interface OpsReservationListResponse {
  checked_at: string;
  booking_date: string | null;
  status: ReservationStatus | null;
  area_id: number | null;
  code: string | null;
  phone: string | null;
  q: string | null;
  overdue_only?: boolean;
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  summary: OpsReservationSummary;
  items: OpsReservationListItem[];
}

export interface OpsCustomerSummary {
  user_id: number | null;
  full_name: string | null;
  phone: string | null;
  email: string | null;
  account_role: string | null;
  account_role_label: string | null;
  is_active: boolean | null;
}

export interface OpsTableSummary {
  table_id: number;
  table_code: string;
  table_capacity: number;
  table_status: string;
  table_status_label: string;
  can_combine: boolean;
  area_id: number;
  area_name: string;
}

export interface OpsDepositSummary {
  total_food_amount: number;
  total_food_amount_formatted: string;
  deposit_required: number;
  deposit_required_formatted: string;
  deposit_paid: number;
  deposit_paid_formatted: string;
  refund_amount: number;
  refund_amount_formatted: string;
  remaining_food_balance: number;
  remaining_food_balance_formatted: string;
  transactions: DepositTransactionDetail[];
}

export interface ReservationAuditLogItem {
  id: number;
  reservation_id: number | null;
  actor_id: number | null;
  actor_name: string | null;
  actor_role: string | null;
  actor_role_label: string;
  action: string;
  action_label: string;
  old_value: Record<string, unknown> | null;
  new_value: Record<string, unknown> | null;
  reason: string | null;
  created_at: string;
}

export interface OpsReservationFullDetailResponse {
  checked_at: string;
  reservation: OpsReservationListItem;
  customer: OpsCustomerSummary;
  table: OpsTableSummary;
  items: ReservationItemDetail[];
  deposit_summary: OpsDepositSummary;
  audit_logs: ReservationAuditLogItem[];
  notifications: NotificationLogItem[];
}

// =========================================================
// Check-in, Hoàn thành & Đánh dấu Không đến (FR-08 — US-32)
// =========================================================

export type OpsStatusActionType = 'check_in' | 'complete' | 'no_show';

export interface OpsStatusActionPayload {
  note?: string | null;
}

export interface OpsReservationActionResponse {
  message: string;
  action: OpsStatusActionType;
  previous_status: ReservationStatus;
  new_status: ReservationStatus;
  table_released: boolean;
  detail: OpsReservationFullDetailResponse;
}

export interface OpsOverdueCheckinListResponse {
  checked_at: string;
  booking_date: string | null;
  area_id: number | null;
  noshow_grace_minutes: number;
  total: number;
  items: OpsReservationListItem[];
}

// =========================================================================
// Đổi bàn / giờ, hủy bởi Nhân viên / ngoại lệ Quản lý & nhật ký (FR-08 — US-33)
// =========================================================================

export interface OpsReassignTableOption {
  table_id: number;
  code: string;
  area_id: number;
  area_name: string;
  capacity: number;
  can_combine: boolean;
  is_current_table: boolean;
  capacity_ok: boolean;
  is_available: boolean;
  conflict_reason: string | null;
}

export interface OpsReassignOptionsResponse {
  checked_at: string;
  reservation_id: number;
  reservation_code: string;
  reservation_status: ReservationStatus;
  guest_count: number;
  current_table_id: number;
  current_table_code: string;
  current_area_name: string;
  current_booking_date: string;
  current_start_time: string;
  current_end_time: string;
  can_change_time: boolean;
  target_date: string;
  target_time: string;
  target_end_time: string;
  available_time_slots: string[];
  tables: OpsReassignTableOption[];
}

export interface OpsReassignReservationPayload {
  table_id?: number;
  date?: string;
  time?: string;
  reason?: string | null;
}

export interface OpsReassignReservationResponse {
  message: string;
  old_table_code: string;
  new_table_code: string;
  old_area_name: string;
  new_area_name: string;
  old_booking_date: string;
  new_booking_date: string;
  old_start_time: string;
  new_start_time: string;
  old_end_time: string;
  new_end_time: string;
  customer_notified: boolean;
  detail: OpsReservationFullDetailResponse;
}

export interface OpsCancelReservationPayload {
  reason: string;
  is_exception?: boolean;
  override_refund_percent?: number | null;
}

export interface OpsCancelReservationResponse {
  message: string;
  previous_status: ReservationStatus;
  new_status: ReservationStatus;
  is_exception: boolean;
  table_released: boolean;
  policy_refund_percent: number;
  applied_refund_percent: number;
  refund_amount: number;
  refund_amount_formatted: string;
  retained_amount: number;
  retained_amount_formatted: string;
  refund_request: RefundRequestBrief | null;
  customer_notified: boolean;
  detail: OpsReservationFullDetailResponse;
}
