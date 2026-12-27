import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { PaymentReturnPage } from '../pages/PaymentReturnPage';
import * as paymentsApi from '../services/paymentsApi';
import type { PaymentReturnResponse } from '../types/payments';

const BASE_RETURN: PaymentReturnResponse = {
  rsp_code: '00',
  rsp_message: 'Confirm Success',
  is_valid: true,
  is_duplicate: false,
  outcome: 'confirmed',
  message:
    'Đặt cọc thành công 165.000 ₫. Đơn đặt chỗ của bạn đã được xác nhận với mã VP-261222-OK0001.',
  is_late_callback: false,
  needs_refund: false,
  can_retry: false,
  txn_ref: 'DEP5020261219123000A1B2C3',
  provider_txn_id: '14567890',
  response_code: '00',
  amount: 165000,
  amount_formatted: '165.000 ₫',
  transaction_status: 'success',
  transaction_status_label: 'Thành công',
  reservation_id: 50,
  reservation_code: 'VP-261222-OK0001',
  reservation_status: 'confirmed',
  reservation_status_label: 'Đã xác nhận',
  remaining_hold_seconds: 0,
  created_at: '2026-12-19T12:25:00+07:00',
  processed_at: '2026-12-19T12:26:00+07:00',
};

function renderReturnPage(search: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[`/payment/vnpay-return${search}`]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route path="/payment/vnpay-return" element={<PaymentReturnPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-25 PaymentReturnPage VNPay Callback Verification (FR-07)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it('calls backend HMAC verification and renders booking code on confirmed callback', async () => {
    const query =
      '?vnp_TxnRef=DEP5020261219123000A1B2C3&vnp_ResponseCode=00&vnp_SecureHash=validhash123';
    const spy = vi
      .spyOn(paymentsApi, 'verifyVnpayReturnCallback')
      .mockResolvedValue(BASE_RETURN);

    renderReturnPage(query);

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith(query);
    });
    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Đã xác nhận',
    );
    expect(
      screen.getByTestId('confirmed-reservation-code'),
    ).toHaveTextContent('VP-261222-OK0001');
    expect(screen.getByTestId('payment-return-card')).toHaveTextContent(
      /165\.000\s*₫/,
    );
    expect(screen.getByTestId('payment-return-card')).toHaveTextContent(
      '14567890',
    );
  });

  it('renders need_refund notice and rebook link when late callback hits taken table', async () => {
    vi.spyOn(paymentsApi, 'verifyVnpayReturnCallback').mockResolvedValue({
      ...BASE_RETURN,
      outcome: 'need_refund',
      is_late_callback: true,
      needs_refund: true,
      transaction_status: 'need_refund',
      transaction_status_label: 'Cần hoàn cọc',
      reservation_status: 'expired',
      reservation_status_label: 'Hết hạn',
      message:
        'Kết quả thanh toán đến sau khi hết thời gian giữ bàn và bàn không còn trống. Hệ thống đã đánh dấu Cần hoàn cọc.',
    });

    renderReturnPage(
      '?vnp_TxnRef=DEP5020261219123000A1B2C3&vnp_ResponseCode=00&vnp_SecureHash=validlate',
    );

    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Cần hoàn cọc',
    );
    expect(screen.getByTestId('payment-need-refund-notice')).toBeVisible();
    expect(
      screen.queryByTestId('confirmed-reservation-code-box'),
    ).not.toBeInTheDocument();
    expect(screen.getByTestId('payment-rebook-link')).toHaveAttribute(
      'href',
      '/booking',
    );
  });

  it('renders retry link back to booking confirm when payment is cancelled and hold remains active', async () => {
    vi.spyOn(paymentsApi, 'verifyVnpayReturnCallback').mockResolvedValue({
      ...BASE_RETURN,
      outcome: 'failed',
      response_code: '24',
      provider_txn_id: null,
      can_retry: true,
      transaction_status: 'failed',
      transaction_status_label: 'Thất bại',
      reservation_status: 'pending_deposit',
      reservation_status_label: 'Chờ cọc',
      remaining_hold_seconds: 320,
      message: 'Bạn đã hủy thao tác thanh toán trên cổng VNPay Sandbox.',
    });

    renderReturnPage(
      '?vnp_TxnRef=DEP5020261219123000A1B2C3&vnp_ResponseCode=24&vnp_SecureHash=validcancel',
    );

    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Đã hủy trên cổng',
    );
    expect(screen.getByTestId('payment-retry-link')).toHaveAttribute(
      'href',
      '/booking/50/confirm',
    );
  });

  it('shows invalid signature alert without revealing booking code when HMAC fails', async () => {
    vi.spyOn(paymentsApi, 'verifyVnpayReturnCallback').mockResolvedValue({
      rsp_code: '97',
      rsp_message: 'Invalid signature',
      is_valid: false,
      is_duplicate: false,
      outcome: 'invalid_signature',
      message:
        'Chữ ký xác thực HMAC-SHA512 không hợp lệ. Hệ thống không cập nhật trạng thái đơn.',
      is_late_callback: false,
      needs_refund: false,
      can_retry: false,
      txn_ref: 'DEP5020261219123000A1B2C3',
      provider_txn_id: null,
      response_code: '00',
      amount: null,
      amount_formatted: null,
      transaction_status: null,
      transaction_status_label: null,
      reservation_id: null,
      reservation_code: null,
      reservation_status: null,
      reservation_status_label: null,
      remaining_hold_seconds: 0,
      created_at: null,
      processed_at: null,
    });

    renderReturnPage(
      '?vnp_TxnRef=DEP5020261219123000A1B2C3&vnp_ResponseCode=00&vnp_SecureHash=tampered',
    );

    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Sai chữ ký',
    );
    expect(
      screen.queryByTestId('confirmed-reservation-code-box'),
    ).not.toBeInTheDocument();
  });
});
