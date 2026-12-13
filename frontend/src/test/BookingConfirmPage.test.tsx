import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { BookingConfirmPage } from '../pages/BookingConfirmPage';
import * as reservationsApi from '../services/reservationsApi';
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

function renderConfirmPage(path: string) {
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
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-22 BookingConfirmPage Pre-Deposit Summary, Locked Price & Policy (FR-06)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it('displays 4 locked dishes (550.000 ₫), 30% deposit (165.000 ₫), 3-tier cancellation policy, and requires checkbox before confirming (TC-S3-30 & TC-S3-32)', async () => {
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue(MOCK_SUMMARY_WITH_FOOD);
    const confirmSpy = vi
      .spyOn(reservationsApi, 'confirmReservationPreorder')
      .mockResolvedValue({
        ...MOCK_SUMMARY_WITH_FOOD,
        preorder_confirmed: true,
        message: 'Đã chốt 4 món đặt trước với giá khóa 550.000 VNĐ.',
      });

    renderConfirmPage('/booking/50/confirm');

    expect(
      await screen.findByTestId('confirm-food-total'),
    ).toHaveTextContent(/550\.000\s*₫/);
    expect(screen.getByTestId('confirm-deposit-amount')).toHaveTextContent(
      /165\.000\s*₫/,
    );

    // Hiển thị đầy đủ 3 mốc hoàn cọc theo cấu hình (TC-S3-32)
    const policySection = screen.getByTestId('cancellation-policy-section');
    expect(policySection).toHaveTextContent('Hoàn 100%');
    expect(policySection).toHaveTextContent('Hoàn 50%');
    expect(policySection).toHaveTextContent('Không hoàn cọc');

    // Nhấn Đặt cọc khi chưa tích đồng ý -> hiện lỗi validation rõ ràng
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));
    expect(
      await screen.findByTestId('policy-validation-error'),
    ).toHaveTextContent(/đồng ý chính sách đặt cọc/i);
    expect(confirmSpy).not.toHaveBeenCalled();

    // Tích đồng ý chính sách và xác nhận chốt đơn
    fireEvent.click(screen.getByTestId('policy-agree-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-deposit-cta'));

    await waitFor(() => {
      expect(confirmSpy).toHaveBeenCalledWith(50, {
        accepted_cancellation_policy: true,
      });
    });
    expect(
      await screen.findByTestId('preorder-confirmed-banner'),
    ).toHaveTextContent('Đã chốt 4 món đặt trước');
  });

  it('supports booking without pre-order food and displays min-per-guest deposit (200.000 ₫) (TC-S3-31)', async () => {
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue(MOCK_SUMMARY_NO_FOOD);

    renderConfirmPage('/booking/51/confirm');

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
  });
});
