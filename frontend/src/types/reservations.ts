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
