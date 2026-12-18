import type { ReservationStatus } from './reservations';

export type PaymentProvider = 'vnpay';
export type PaymentLocale = 'vn' | 'en';
export type DepositTransactionType = 'deposit' | 'refund';
export type DepositTransactionStatus =
  | 'pending'
  | 'success'
  | 'failed'
  | 'need_refund'
  | 'refunded'
  | 'manual_refund';

/**
 * Payload tạo giao dịch đặt cọc (US-24).
 * Tuyệt đối không chứa số thẻ, CVV, ngày hết hạn hay số tiền (server tự tính).
 */
export interface DepositCreatePayload {
  reservation_id: number;
  accepted_cancellation_policy: boolean;
  provider?: PaymentProvider;
  bank_code?: string | null;
  locale?: PaymentLocale;
}

export interface DepositTransactionDetail {
  id: number;
  reservation_id: number;
  reservation_code: string;
  provider: string;
  provider_label: string;
  txn_ref: string;
  provider_txn_id: string | null;
  amount: number;
  amount_formatted: string;
  txn_type: DepositTransactionType;
  status: DepositTransactionStatus;
  status_label: string;
  hmac_verified: boolean;
  response_code: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface DepositCreateResponse {
  message: string;
  transaction: DepositTransactionDetail;
  payment_url: string;
  provider: string;
  provider_label: string;
  is_sandbox: boolean;
  expires_at: string;
  remaining_seconds: number;
  reservation_status: ReservationStatus;
  reservation_status_label: string;
}

export interface DepositTransactionListResponse {
  reservation_id: number;
  reservation_code: string;
  total: number;
  items: DepositTransactionDetail[];
}
