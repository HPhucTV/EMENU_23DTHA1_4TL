export type SlotStatus = 'available' | 'full' | 'unavailable_window';

export interface BookingRulesSummary {
  timezone: string;
  opening_hour: string;
  closing_hour: string;
  slot_step_minutes: number;
  serving_duration_minutes: number;
  min_advance_hours: number;
  max_advance_days: number;
  temp_hold_minutes: number;
}

export interface AvailableTableItem {
  id: number;
  code: string;
  area_id: number;
  area_name: string;
  area_code: string | null;
  capacity: number;
  can_combine: boolean;
  pos_x: number;
  pos_y: number;
}

export interface TimeSlotAvailability {
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  is_within_booking_window: boolean;
  is_available: boolean;
  status: SlotStatus;
  available_table_count: number;
  recommended_table: AvailableTableItem | null;
}

export interface AlternativeAreaSuggestion {
  area_id: number;
  area_name: string;
  area_code: string | null;
  available_table_count: number;
  recommended_table: AvailableTableItem;
}

export interface NearbyTimeSlotSuggestion {
  date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  area_id: number | null;
  area_name: string;
  available_table_count: number;
  minutes_diff: number;
  recommended_table: AvailableTableItem;
}

export interface CombinableTableHint {
  area_id: number;
  area_name: string;
  table_codes: string[];
  combined_capacity: number;
  message: string;
}

export interface AvailabilitySuggestions {
  message: string | null;
  alternative_areas: AlternativeAreaSuggestion[];
  nearby_time_slots: NearbyTimeSlotSuggestion[];
  combinable_table_hint: CombinableTableHint | null;
}

export interface AvailabilityCheckResponse {
  date: string;
  guests: number;
  area_id: number | null;
  area_name: string | null;
  requested_time: string | null;
  requested_end_time: string | null;
  requested_slot_available: boolean | null;
  total_available_slots: number;
  rules: BookingRulesSummary;
  slots: TimeSlotAvailability[];
  available_tables: AvailableTableItem[];
  recommended_table: AvailableTableItem | null;
  suggestions: AvailabilitySuggestions;
}

export interface AvailabilityQueryParams {
  date: string;
  guests: number;
  time?: string | null;
  area_id?: number | null;
}
