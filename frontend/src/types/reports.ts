import type { ReservationSource, ReservationStatus } from './reservations';

export type ReportGroupBy = 'day' | 'week' | 'month';

export interface ReportStatusBreakdownItem {
  status: ReservationStatus;
  status_label: string;
  count: number;
  percentage: number;
  deposit_collected_vnd: number;
  deposit_collected_formatted: string;
  refund_total_vnd: number;
  refund_total_formatted: string;
}

export interface ReportSourceBreakdownItem {
  source: ReservationSource;
  source_label: string;
  total_count: number;
  in_hours_count: number;
  off_hours_count: number;
  off_hours_rate_percent: number;
}

export interface ReportPeriodSeriesItem {
  period_key: string;
  period_label: string;
  start_date: string;
  end_date: string;
  total_reservations: number;
  confirmed_count: number;
  checked_in_count: number;
  completed_count: number;
  cancelled_count: number;
  no_show_count: number;
  expired_count: number;
  pending_deposit_count: number;
  off_hours_count: number;
  cancellation_rate_percent: number;
  no_show_rate_percent: number;
  deposit_collected_vnd: number;
  deposit_collected_formatted: string;
  refund_total_vnd: number;
  refund_total_formatted: string;
  net_deposit_vnd: number;
  net_deposit_formatted: string;
}

export interface ReportSummaryMetrics {
  total_reservations: number;
  total_guests: number;
  completed_count: number;
  cancelled_count: number;
  cancellation_rate_percent: number;
  no_show_count: number;
  no_show_denominator: number;
  no_show_rate_percent: number;
  deposit_collected_vnd: number;
  deposit_collected_formatted: string;
  successful_deposit_count: number;
  refund_total_vnd: number;
  refund_total_formatted: string;
  refund_completed_vnd: number;
  refund_completed_formatted: string;
  refund_pending_vnd: number;
  refund_pending_formatted: string;
  refund_count: number;
  net_deposit_vnd: number;
  net_deposit_formatted: string;
  total_food_preorder_vnd: number;
  total_food_preorder_formatted: string;
  off_hours_count: number;
  in_hours_count: number;
  off_hours_rate_percent: number;
}

export interface OperationalReportResponse {
  generated_at: string;
  timezone: string;
  date_from: string;
  date_to: string;
  days_count: number;
  group_by: ReportGroupBy;
  area_id: number | null;
  area_name: string | null;
  source: ReservationSource | null;
  opening_hour: string;
  closing_hour: string;
  has_data: boolean;
  empty_message: string | null;
  summary: ReportSummaryMetrics;
  status_breakdown: ReportStatusBreakdownItem[];
  source_breakdown: ReportSourceBreakdownItem[];
  time_series: ReportPeriodSeriesItem[];
}

export interface OperationalReportFilterParams {
  date_from?: string;
  date_to?: string;
  group_by?: ReportGroupBy;
  area_id?: number;
  source?: ReservationSource;
}
