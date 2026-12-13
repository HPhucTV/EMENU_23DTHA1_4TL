export type ConfigGroupKey =
  | 'system'
  | 'booking'
  | 'preorder_deposit'
  | 'cancellation'
  | 'notifications_noshow';

export type ConfigValueType = 'string' | 'time' | 'integer' | 'boolean';

export interface BusinessConfigItem {
  key: string;
  label: string;
  group: ConfigGroupKey;
  group_label: string;
  value: string | number | boolean;
  default_value: string | number | boolean;
  value_type: ConfigValueType;
  unit: string | null;
  description: string;
  editable: boolean;
  min_value: number | null;
  max_value: number | null;
  allowed_values: number[] | null;
  updated_by: number | null;
  updated_by_name: string | null;
  updated_at: string | null;
}

export interface BusinessConfigGroup {
  group: ConfigGroupKey;
  label: string;
  description: string;
  items: BusinessConfigItem[];
}

export interface BusinessConfigValues {
  timezone: string;
  currency: string;
  opening_hour: string;
  closing_hour: string;
  slot_step_minutes: number;
  serving_duration_minutes: number;
  min_advance_hours: number;
  max_advance_days: number;
  temp_hold_minutes: number;
  preorder_edit_cutoff_hours: number;
  max_quantity_per_dish: number;
  deposit_percent_with_food: number;
  deposit_min_per_guest_vnd: number;
  refund_full_hours: number;
  refund_half_hours: number;
  reminder_first_hours: number;
  reminder_second_hours: number;
  sms_reminder_2h_enabled: boolean;
  noshow_grace_minutes: number;
}

export interface BusinessConfigListResponse {
  timezone: string;
  currency: string;
  non_retroactive_notice: string;
  values: BusinessConfigValues;
  items: BusinessConfigItem[];
  groups: BusinessConfigGroup[];
}

export interface BusinessConfigUpdatePayload {
  opening_hour?: string;
  closing_hour?: string;
  slot_step_minutes?: number;
  serving_duration_minutes?: number;
  min_advance_hours?: number;
  max_advance_days?: number;
  temp_hold_minutes?: number;
  preorder_edit_cutoff_hours?: number;
  max_quantity_per_dish?: number;
  deposit_percent_with_food?: number;
  deposit_min_per_guest_vnd?: number;
  refund_full_hours?: number;
  refund_half_hours?: number;
  reminder_first_hours?: number;
  reminder_second_hours?: number;
  sms_reminder_2h_enabled?: boolean;
  noshow_grace_minutes?: number;
  reason?: string;
}

export interface BusinessConfigUpdateResponse {
  message: string;
  updated_keys: string[];
  config: BusinessConfigListResponse;
}

export interface ConfigAuditLogItem {
  id: number;
  actor_id: number | null;
  actor_name: string | null;
  action: string;
  old_value: Record<string, string | number | boolean> | null;
  new_value: Record<string, string | number | boolean> | null;
  reason: string | null;
  created_at: string;
}

export interface ConfigAuditLogListResponse {
  items: ConfigAuditLogItem[];
  total: number;
}
