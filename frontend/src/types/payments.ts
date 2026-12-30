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
  auto_confirmed?: boolean;
  expires_at: string;
  remaining_seconds: number;
  reservation_status: ReservationStatus;
  reservation_status_label: string;
}

export interface PaymentModeResponse {
  payment_transfer_locked: boolean;
  auto_confirm_enabled: boolean;
  provider: string;
  provider_label: string;
  notice: string | null;
}

export interface DepositTransactionListResponse {
  reservation_id: number;
  reservation_code: string;
  total: number;
  items: DepositTransactionDetail[];
}

export type VNPayIpnRspCode = '00' | '01' | '02' | '04' | '97' | '99';

export type PaymentCallbackOutcome =
  | 'confirmed'
  | 'confirmed_late'
  | 'need_refund'
  | 'failed'
  | 'invalid_signature'
  | 'amount_mismatch'
  | 'not_found'
  | 'error';

export interface PaymentReturnResponse {
  rsp_code: VNPayIpnRspCode;
  rsp_message: string;
  is_valid: boolean;
  is_duplicate: boolean;
  outcome: PaymentCallbackOutcome;
  message: string;
  is_late_callback: boolean;
  needs_refund: boolean;
  can_retry: boolean;
  txn_ref: string | null;
  provider_txn_id: string | null;
  response_code: string | null;
  amount: number | null;
  amount_formatted: string | null;
  transaction_status: DepositTransactionStatus | null;
  transaction_status_label: string | null;
  reservation_id: number | null;
  reservation_code: string | null;
  reservation_status: ReservationStatus | null;
  reservation_status_label: string | null;
  remaining_hold_seconds: number;
  created_at: string | null;
  processed_at: string | null;
}
