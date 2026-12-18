import { httpClient } from '../lib/http';
import type {
  DepositCreatePayload,
  DepositCreateResponse,
  DepositTransactionDetail,
  DepositTransactionListResponse,
} from '../types/payments';

export async function createDepositPayment(
  payload: DepositCreatePayload,
): Promise<DepositCreateResponse> {
  const response = await httpClient.post<DepositCreateResponse>(
    '/api/v1/payments/create',
    payload,
  );
  return response.data;
}

export async function fetchReservationDepositTransactions(
  reservationId: number,
): Promise<DepositTransactionListResponse> {
  const response = await httpClient.get<DepositTransactionListResponse>(
    `/api/v1/payments/reservations/${reservationId}/transactions`,
  );
  return response.data;
}

export async function fetchDepositTransactionByRef(
  txnRef: string,
): Promise<DepositTransactionDetail> {
  const response = await httpClient.get<DepositTransactionDetail>(
    `/api/v1/payments/transactions/${encodeURIComponent(txnRef)}`,
  );
  return response.data;
}

/**
 * Kiểm tra URL chuyển hướng thuộc cổng VNPay Sandbox (HTTPS) trước khi điều hướng trình duyệt.
 */
export function isSafeSandboxRedirectUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol !== 'https:') {
      return false;
    }
    const host = parsed.hostname.toLowerCase();
    return (
      host === 'sandbox.vnpayment.vn' ||
      (host.endsWith('.vnpayment.vn') && host.includes('sandbox'))
    );
  } catch {
    return false;
  }
}

/**
 * Điều hướng trình duyệt sang cổng thanh toán Sandbox (tách hàm riêng để kiểm thử an toàn).
 */
export function redirectToPaymentGateway(paymentUrl: string): void {
  window.location.assign(paymentUrl);
}
