import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { BookingConfirmPage } from '../pages/BookingConfirmPage';
import { PaymentReturnPage } from '../pages/PaymentReturnPage';
import * as paymentsApi from '../services/paymentsApi';
import * as reservationsApi from '../services/reservationsApi';
import type {
  DepositCreateResponse,
  DepositTransactionDetail,
} from '../types/payments';
import type { ReservationPreDepositSummaryResponse } from '../types/reservations';

const MOCK_SUMMARY_WITH_FOOD: ReservationPreDepositSummaryResponse = {
  message: null,
  reservation_id: 50,
  reservation_code: 'VP-261215-FOOD01',
  reservation_status: 'pending_deposit',
  status_label: 'Chờ cọc',
  preorder_confirmed: false,
  preorder_confirmed_at: null,
  customer_name: 'Nguyễn Minh Khang',
  customer_phone: '0901234567',
  customer_email: 'khang@vuonpho.vn',
  table_code: 'SV-04',
  table_capacity: 4,
  area_name: 'Sân vườn',
  guest_count: 4,
  booking_date: '2026-12-15',
  start_time: '19:00',
  end_time: '20:30',
  start_at: '2026-12-15T19:00:00+07:00',
  end_at: '2026-12-15T20:30:00+07:00',
  serving_duration_minutes: 90,
  note: 'Sinh nhật bé',
  hold_expires_at: new Date(Date.now() + 8 * 60 * 1000).toISOString(),
  remaining_hold_seconds: 480,
  temp_hold_minutes: 10,
  can_edit_items: true,
  edit_locked_reason: null,
  edit_cutoff_at: '2026-12-15T17:00:00+07:00',
  preorder_edit_cutoff_hours: 2,
  items: [
    {
      id: 1,
      dish_id: 101,
      dish_code: 'VP-MC01',
      dish_name: 'Bò cuốn lá lốt nướng than',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 1,
      unit_price_locked: 185000,
      unit_price_formatted: '185.000 VNĐ',
      line_total: 185000,
      line_total_formatted: '185.000 VNĐ',
      note: 'Ít cay',
      created_at: '2026-12-13T14:40:00+07:00',
      updated_at: '2026-12-13T14:40:00+07:00',
    },
    {
      id: 2,
      dish_id: 102,
      dish_code: 'VP-KV01',
      dish_name: 'Gỏi ngó sen tôm thịt',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 1,
      unit_price_locked: 145000,
      unit_price_formatted: '145.000 VNĐ',
      line_total: 145000,
      line_total_formatted: '145.000 VNĐ',
      note: null,
      created_at: '2026-12-13T14:40:00+07:00',
      updated_at: '2026-12-13T14:40:00+07:00',
    },
    {
      id: 3,
      dish_id: 103,
      dish_code: 'VP-MC02',
      dish_name: 'Cơm chiên trái thơm hạt điều',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 1,
      unit_price_locked: 125000,
      unit_price_formatted: '125.000 VNĐ',
      line_total: 125000,
      line_total_formatted: '125.000 VNĐ',
      note: null,
      created_at: '2026-12-13T14:40:00+07:00',
      updated_at: '2026-12-13T14:40:00+07:00',
    },
    {
      id: 4,
      dish_id: 104,
      dish_code: 'VP-CH01',
      dish_name: 'Nấm kho tiêu xanh niêu đất',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 1,
      unit_price_locked: 95000,
      unit_price_formatted: '95.000 VNĐ',
      line_total: 95000,
      line_total_formatted: '95.000 VNĐ',
      note: null,
      created_at: '2026-12-13T14:40:00+07:00',
      updated_at: '2026-12-13T14:40:00+07:00',
    },
  ],
  has_preorder_food: true,
  total_item_lines: 4,
  total_quantity: 4,
  total_food_amount: 550000,
  total_food_amount_formatted: '550.000 VNĐ',
  deposit_rule_type: 'percentage_of_food',
  deposit_rule_label: '30% tổng tiền món đặt trước',
  deposit_percent_with_food: 30,
  deposit_min_per_guest_vnd: 50000,
  deposit_required: 165000,
  deposit_required_formatted: '165.000 VNĐ',
  deposit_paid: 0,
  deposit_difference: 165000,
  cancellation_policy: {
    refund_full_hours: 24,
    refund_half_hours: 2,
    tiers: [
      {
        condition: 'Trước giờ hẹn từ 24 giờ',
        refund_percent: 100,
        refund_label: 'Hoàn 100%',
      },
      {
        condition: 'Từ 2 đến dưới 24 giờ',
        refund_percent: 50,
        refund_label: 'Hoàn 50%',
      },
      {
        condition: 'Dưới 2 giờ hoặc không đến',
        refund_percent: 0,
        refund_label: 'Không hoàn cọc',
      },
    ],
    notes: [
      'Khoản cọc được trừ trực tiếp vào hóa đơn khi dùng bữa tại nhà hàng.',
      'Đây là môi trường thử nghiệm (Sandbox), không sử dụng tiền thật.',
    ],
  },
};

const MOCK_SUMMARY_NO_FOOD: ReservationPreDepositSummaryResponse = {
  ...MOCK_SUMMARY_WITH_FOOD,
  reservation_id: 51,
  reservation_code: 'VP-261215-NOFOOD',
  preorder_confirmed: true,
  preorder_confirmed_at: '2026-12-18T11:40:00+07:00',
  items: [],
  has_preorder_food: false,
  total_item_lines: 0,
  total_quantity: 0,
  total_food_amount: 0,
  total_food_amount_formatted: '0 VNĐ',
  deposit_rule_type: 'min_per_guest',
  deposit_rule_label:
    'Cọc tối thiểu 50.000 VNĐ × 4 khách (không đặt món trước)',
  deposit_required: 200000,
  deposit_required_formatted: '200.000 VNĐ',
  deposit_difference: 200000,
};

const MOCK_TXN: DepositTransactionDetail = {
  id: 9,
  reservation_id: 50,
  reservation_code: 'VP-261215-FOOD01',
  provider: 'vnpay',
  provider_label: 'VNPay Sandbox',
  txn_ref: 'DEP5020261218115000A1B2C3',
  provider_txn_id: null,
  amount: 165000,
  amount_formatted: '165.000 ₫',
  txn_type: 'deposit',
  status: 'pending',
  status_label: 'Chờ thanh toán',
  hmac_verified: false,
  response_code: null,
  created_at: '2026-12-18T11:50:00+07:00',
  processed_at: null,
};

const MOCK_SANDBOX_URL =
  'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=16500000&vnp_TxnRef=DEP5020261218115000A1B2C3&vnp_SecureHash=abcd';

const MOCK_PAYMENT_RESPONSE: DepositCreateResponse = {
  message: 'Đã tạo giao dịch đặt cọc DEP5020261218115000A1B2C3.',
  transaction: MOCK_TXN,
  payment_url: MOCK_SANDBOX_URL,
  provider: 'vnpay',
  provider_label: 'VNPay Sandbox',
  is_sandbox: true,
  expires_at: new Date(Date.now() + 8 * 60 * 1000).toISOString(),
  remaining_seconds: 480,
  reservation_status: 'pending_deposit',
  reservation_status_label: 'Chờ cọc',
};

function renderPage(path: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[path]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route
              path="/booking/:reservationId/confirm"
              element={<BookingConfirmPage />}
            />
            <Route
              path="/payment/vnpay-return"
              element={<PaymentReturnPage />}
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-22 & US-24 BookingConfirmPage + VNPay Sandbox Redirect (FR-06, FR-07)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(paymentsApi, 'fetchPaymentMode').mockResolvedValue({
      payment_transfer_locked: false,
      auto_confirm_enabled: false,
      provider: 'vnpay',
      provider_label: 'VNPay Sandbox',
      notice: null,
    });
  });

  it('displays summary, 3-tier policy, no card inputs, enforces consent, creates deposit transaction and redirects to VNPay Sandbox', async () => {
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue(MOCK_SUMMARY_WITH_FOOD);
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 50,
      reservation_code: 'VP-261215-FOOD01',
      total: 0,
      items: [],
    });
    const confirmSpy = vi
      .spyOn(reservationsApi, 'confirmReservationPreorder')
      .mockResolvedValue({
        ...MOCK_SUMMARY_WITH_FOOD,
        preorder_confirmed: true,
      });
    const createDepositSpy = vi
      .spyOn(paymentsApi, 'createDepositPayment')
      .mockResolvedValue(MOCK_PAYMENT_RESPONSE);
    const redirectSpy = vi
      .spyOn(paymentsApi, 'redirectToPaymentGateway')
      .mockImplementation(() => undefined);

    const { container } = renderPage('/booking/50/confirm');

    expect(
      await screen.findByTestId('confirm-food-total'),
    ).toHaveTextContent(/550\.000\s*₫/);
    expect(screen.getByTestId('confirm-deposit-amount')).toHaveTextContent(
      /165\.000\s*₫/,
    );

    // Hiển thị đủ 3 mốc hoàn cọc
    const policySection = screen.getByTestId('cancellation-policy-section');
    expect(policySection).toHaveTextContent('Hoàn 100%');
    expect(policySection).toHaveTextContent('Hoàn 50%');
    expect(policySection).toHaveTextContent('Không hoàn cọc');

    // Không có bất kỳ ô nhập số thẻ / CVV nào trên website (AC #3)
    const textInputs = container.querySelectorAll(
      'input:not([type="checkbox"])',
    );
    expect(textInputs.length).toBe(0);

    // Chưa tích đồng ý chính sách -> chặn và hiện lỗi
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));
    expect(
      await screen.findByTestId('policy-validation-error'),
    ).toHaveTextContent(/đồng ý chính sách đặt cọc/i);
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(createDepositSpy).not.toHaveBeenCalled();

    // Tích đồng ý -> chốt món -> tạo giao dịch -> chuyển hướng VNPay Sandbox
    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    await waitFor(() => {
      expect(confirmSpy).toHaveBeenCalledWith(50, {
        accepted_cancellation_policy: true,
      });
      expect(createDepositSpy).toHaveBeenCalledWith({
        reservation_id: 50,
        accepted_cancellation_policy: true,
        provider: 'vnpay',
        locale: 'vn',
      });
      expect(redirectSpy).toHaveBeenCalledWith(MOCK_SANDBOX_URL);
    });

    const banner = await screen.findByTestId('payment-redirect-banner');
    expect(banner).toHaveTextContent('DEP5020261218115000A1B2C3');
    expect(banner).toHaveTextContent(/165\.000\s*₫/);
    expect(banner).toHaveTextContent('Chờ thanh toán');
    expect(
      screen.getByTestId('payment-redirect-fallback-link'),
    ).toHaveAttribute('href', MOCK_SANDBOX_URL);
  });

  it('supports booking without pre-order food (200.000 ₫) and skips re-confirming when already confirmed', async () => {
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue(MOCK_SUMMARY_NO_FOOD);
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 51,
      reservation_code: 'VP-261215-NOFOOD',
      total: 0,
      items: [],
    });
    const confirmSpy = vi.spyOn(reservationsApi, 'confirmReservationPreorder');
    const createDepositSpy = vi
      .spyOn(paymentsApi, 'createDepositPayment')
      .mockResolvedValue({
        ...MOCK_PAYMENT_RESPONSE,
        transaction: {
          ...MOCK_TXN,
          reservation_id: 51,
          reservation_code: 'VP-261215-NOFOOD',
          amount: 200000,
          amount_formatted: '200.000 ₫',
        },
      });
    vi.spyOn(paymentsApi, 'redirectToPaymentGateway').mockImplementation(
      () => undefined,
    );

    renderPage('/booking/51/confirm');

    expect(
      await screen.findByTestId('no-preorder-food-notice'),
    ).toHaveTextContent(/không đặt món trước/i);
    expect(screen.getByTestId('confirm-food-total')).toHaveTextContent(/0\s*₫/);
    expect(screen.getByTestId('confirm-deposit-amount')).toHaveTextContent(
      /200\.000\s*₫/,
    );
    expect(screen.getByTestId('confirm-deposit-box')).toHaveTextContent(
      /Đặt cọc tối thiểu · 4 khách/i,
    );

    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    await waitFor(() => {
      expect(createDepositSpy).toHaveBeenCalledTimes(1);
    });
    expect(confirmSpy).not.toHaveBeenCalled();
  });

  it('displays previous deposit transactions and handles gateway failure without redirecting', async () => {
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue({
      ...MOCK_SUMMARY_WITH_FOOD,
      preorder_confirmed: true,
    });
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 50,
      reservation_code: 'VP-261215-FOOD01',
      total: 1,
      items: [MOCK_TXN],
    });
    vi.spyOn(paymentsApi, 'createDepositPayment').mockRejectedValue(
      new Error('Gateway unavailable'),
    );
    const redirectSpy = vi
      .spyOn(paymentsApi, 'redirectToPaymentGateway')
      .mockImplementation(() => undefined);

    renderPage('/booking/50/confirm');

    const history = await screen.findByTestId('deposit-transactions-history');
    expect(history).toHaveTextContent('DEP5020261218115000A1B2C3');
    expect(history).toHaveTextContent(/165\.000\s*₫/);
    expect(history).toHaveTextContent('Chờ thanh toán');

    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    expect(await screen.findByTestId('deposit-error-banner')).toBeVisible();
    expect(redirectSpy).not.toHaveBeenCalled();
    expect(screen.getByTestId('confirm-deposit-cta')).not.toBeDisabled();
  });

  it('PaymentReturnPage does not mark reservation confirmed from raw query params and guards sandbox URLs', async () => {
    expect(paymentsApi.isSafeSandboxRedirectUrl(MOCK_SANDBOX_URL)).toBe(true);
    expect(
      paymentsApi.isSafeSandboxRedirectUrl('https://pay.vnpay.vn/vpcpay.html'),
    ).toBe(false);
    expect(
      paymentsApi.isSafeSandboxRedirectUrl(
        'http://sandbox.vnpayment.vn/paymentv2/vpcpay.html',
      ),
    ).toBe(false);
    expect(paymentsApi.isSafeSandboxRedirectUrl('javascript:alert(1)')).toBe(
      false,
    );

    renderPage(
      '/payment/vnpay-return?vnp_TxnRef=DEP5020261218115000A1B2C3&vnp_ResponseCode=00',
    );
    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Chờ xác thực',
    );
    expect(screen.getByTestId('payment-return-card')).toHaveTextContent(
      /HMAC-SHA512/i,
    );
    expect(screen.getByTestId('payment-return-card')).toHaveTextContent(
      'DEP5020261218115000A1B2C3',
    );
  });

  it('generates local SVG QR code for VNPAY-QR method, displays transaction info, and redirects on CTA click', async () => {
    const qrSandboxUrl =
      'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=16500000&vnp_BankCode=VNPAYQR&vnp_TxnRef=DEP5020261218115000A1B2C3&vnp_SecureHash=abcd';

    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue({
      ...MOCK_SUMMARY_WITH_FOOD,
      preorder_confirmed: true,
    });
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 50,
      reservation_code: 'VP-261215-FOOD01',
      total: 0,
      items: [],
    });
    const createDepositSpy = vi
      .spyOn(paymentsApi, 'createDepositPayment')
      .mockResolvedValue({
        ...MOCK_PAYMENT_RESPONSE,
        payment_url: qrSandboxUrl,
      });
    const redirectSpy = vi
      .spyOn(paymentsApi, 'redirectToPaymentGateway')
      .mockImplementation(() => undefined);

    renderPage('/booking/50/confirm');

    await screen.findByTestId('confirm-deposit-amount');

    // Chọn phương thức Quét mã QR · VNPAY-QR Sandbox
    fireEvent.click(screen.getByTestId('payment-method-qr'));
    expect(screen.getByTestId('confirm-deposit-cta')).toHaveTextContent(
      /Tạo mã QR đặt cọc/i,
    );

    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    await waitFor(() => {
      expect(createDepositSpy).toHaveBeenCalledWith({
        reservation_id: 50,
        accepted_cancellation_policy: true,
        provider: 'vnpay',
        bank_code: 'VNPAYQR',
        locale: 'vn',
      });
    });

    // Hiển thị panel mã QR cục bộ (không auto-redirect làm mất QR)
    expect(redirectSpy).not.toHaveBeenCalled();
    expect(await screen.findByTestId('vnpay-qr-panel')).toBeInTheDocument();
    const qrImg = await screen.findByTestId('vnpay-qr-image');
    expect(qrImg.getAttribute('src')).toMatch(
      /^data:image\/svg\+xml;charset=utf-8,/,
    );
    expect(screen.getByTestId('vnpay-qr-txn-ref')).toHaveTextContent(
      'DEP5020261218115000A1B2C3',
    );

    // Nhấn nút mở cổng VNPay Sandbox từ panel QR -> điều hướng tới URL đã ký
    fireEvent.click(screen.getByTestId('vnpay-qr-open-gateway-btn'));
    expect(redirectSpy).toHaveBeenCalledWith(qrSandboxUrl);
  });

  it('locks transfer options and confirms booking directly to success page when temporary bypass mode is enabled', async () => {
    vi.spyOn(paymentsApi, 'fetchPaymentMode').mockResolvedValue({
      payment_transfer_locked: true,
      auto_confirm_enabled: true,
      provider: 'vnpay',
      provider_label: 'Xác nhận trực tiếp (tạm khóa chuyển khoản)',
      notice:
        'Chức năng chuyển khoản / cổng thanh toán VNPay đang tạm khóa. Đơn đặt bàn sẽ được xác nhận thành công ngay.',
    });
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue({
      ...MOCK_SUMMARY_WITH_FOOD,
      preorder_confirmed: true,
    });
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 50,
      reservation_code: 'VP-261215-FOOD01',
      total: 0,
      items: [],
    });
    const successTxn: DepositTransactionDetail = {
      ...MOCK_TXN,
      status: 'success',
      status_label: 'Thành công',
      response_code: '00',
      processed_at: '2026-12-27T12:15:00+07:00',
    };
    vi.spyOn(paymentsApi, 'createDepositPayment').mockResolvedValue({
      ...MOCK_PAYMENT_RESPONSE,
      transaction: successTxn,
      payment_url: '',
      auto_confirmed: true,
      reservation_status: 'confirmed',
      reservation_status_label: 'Đã xác nhận',
    });
    vi.spyOn(paymentsApi, 'fetchDepositTransactionByRef').mockResolvedValue(
      successTxn,
    );
    const redirectSpy = vi
      .spyOn(paymentsApi, 'redirectToPaymentGateway')
      .mockImplementation(() => undefined);

    // Seed auth session để PaymentReturnPage truy vấn giao dịch theo txn_ref
    window.localStorage.setItem(
      'emenu_auth_session',
      JSON.stringify({
        accessToken: 'mock-token',
        expiresAt: new Date(Date.now() + 3600 * 1000).toISOString(),
        redirectPath: '/',
        user: {
          id: 1,
          full_name: 'Nguyễn Minh Khang',
          email: 'khang@vuonpho.vn',
          phone: '0901234567',
          role: 'customer',
          is_active: true,
          email_verified: true,
          created_at: '2026-12-01T10:00:00+07:00',
        },
      }),
    );

    renderPage('/booking/50/confirm');

    expect(
      await screen.findByTestId('payment-transfer-locked-banner'),
    ).toHaveTextContent(/Tạm khóa chuyển khoản/i);
    expect(screen.queryByTestId('payment-method-qr')).not.toBeInTheDocument();
    expect(screen.getByTestId('confirm-deposit-cta')).toHaveTextContent(
      'Xác nhận đặt bàn ngay',
    );

    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    // Chuyển thẳng sang trang xác nhận thành công, không điều hướng sang VNPay
    expect(await screen.findByTestId('payment-return-badge')).toHaveTextContent(
      'Đã xác nhận',
    );
    expect(screen.getByTestId('payment-return-card')).toHaveTextContent(
      'VP-261215-FOOD01',
    );
    expect(redirectSpy).not.toHaveBeenCalled();
  });
});
