import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MyBookingsPage } from '../pages/MyBookingsPage';
import * as paymentsApi from '../services/paymentsApi';
import * as reservationsApi from '../services/reservationsApi';
import type {
  CancellationPolicySummary,
  ReservationCancelPreviewResponse,
  ReservationCancelResponse,
  ReservationDetail,
  ReservationPreDepositSummaryResponse,
} from '../types/reservations';

const POLICY: CancellationPolicySummary = {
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
  notes: [],
};

const CONFIRMED_BOOKING: ReservationDetail = {
  id: 101,
  code: 'VP-261224-018',
  status: 'confirmed',
  status_label: 'Đã xác nhận',
  user_id: 1,
  customer_name: 'Nguyễn Minh Khang',
  customer_phone: '0901234567',
  customer_email: 'khang@vuonpho.vn',
  table_id: 4,
  table_code: 'SV-04',
  table_capacity: 4,
  area_id: 1,
  area_name: 'Sân vườn',
  guest_count: 4,
  booking_date: '2026-12-24',
  start_time: '19:00',
  end_time: '20:30',
  start_at: '2026-12-24T19:00:00+07:00',
  end_at: '2026-12-24T20:30:00+07:00',
  serving_duration_minutes: 90,
  hold_expires_at: null,
  remaining_hold_seconds: 0,
  temp_hold_minutes: 10,
  note: 'Ít cay, để nước chấm riêng.',
  source: 'web',
  total_food_amount: 550000,
  total_food_amount_formatted: '550.000 ₫',
  deposit_required: 165000,
  deposit_required_formatted: '165.000 ₫',
  deposit_paid: 165000,
  deposit_paid_formatted: '165.000 ₫',
  refund_amount: 0,
  refund_amount_formatted: '0 ₫',
  item_lines_count: 2,
  total_item_quantity: 4,
  latest_payment_provider_label: 'VNPay Sandbox',
  latest_payment_status_label: 'Thành công',
  can_cancel: true,
  can_edit_items: true,
  edit_cutoff_at: '2026-12-24T17:00:00+07:00',
  noshow_grace_minutes: 15,
  created_at: '2026-12-19T10:00:00+07:00',
  updated_at: '2026-12-19T10:05:00+07:00',
};

const COMPLETED_BOOKING: ReservationDetail = {
  ...CONFIRMED_BOOKING,
  id: 99,
  code: 'VP-261210-001',
  status: 'completed',
  status_label: 'Hoàn thành',
  booking_date: '2026-12-10',
  start_at: '2026-12-10T18:00:00+07:00',
  end_at: '2026-12-10T19:30:00+07:00',
  can_cancel: false,
  can_edit_items: false,
};

const SUMMARY_MOCK: ReservationPreDepositSummaryResponse = {
  message: null,
  reservation_id: 101,
  reservation_code: 'VP-261224-018',
  reservation_status: 'confirmed',
  status_label: 'Đã xác nhận',
  preorder_confirmed: true,
  preorder_confirmed_at: '2026-12-19T10:02:00+07:00',
  customer_name: 'Nguyễn Minh Khang',
  customer_phone: '0901234567',
  customer_email: 'khang@vuonpho.vn',
  table_code: 'SV-04',
  table_capacity: 4,
  area_name: 'Sân vườn',
  guest_count: 4,
  booking_date: '2026-12-24',
  start_time: '19:00',
  end_time: '20:30',
  start_at: '2026-12-24T19:00:00+07:00',
  end_at: '2026-12-24T20:30:00+07:00',
  serving_duration_minutes: 90,
  note: 'Ít cay, để nước chấm riêng.',
  hold_expires_at: null,
  remaining_hold_seconds: 0,
  temp_hold_minutes: 10,
  can_edit_items: true,
  edit_locked_reason: null,
  edit_cutoff_at: '2026-12-24T17:00:00+07:00',
  preorder_edit_cutoff_hours: 2,
  items: [
    {
      id: 1,
      dish_id: 11,
      dish_code: 'VP-MC01',
      dish_name: 'Bò cuốn lá lốt nướng than',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 2,
      unit_price_locked: 185000,
      unit_price_formatted: '185.000 ₫',
      line_total: 370000,
      line_total_formatted: '370.000 ₫',
      note: 'Ít cay',
      created_at: '2026-12-19T10:01:00+07:00',
      updated_at: '2026-12-19T10:01:00+07:00',
    },
  ],
  has_preorder_food: true,
  total_item_lines: 1,
  total_quantity: 2,
  total_food_amount: 370000,
  total_food_amount_formatted: '370.000 ₫',
  deposit_rule_type: 'percentage_of_food',
  deposit_rule_label: '30% tổng tiền món đặt trước',
  deposit_percent_with_food: 30,
  deposit_min_per_guest_vnd: 50000,
  deposit_required: 165000,
  deposit_required_formatted: '165.000 ₫',
  deposit_paid: 165000,
  deposit_difference: 0,
  cancellation_policy: POLICY,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={['/my-bookings']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <Routes>
          <Route path="/my-bookings" element={<MyBookingsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-26 MyBookingsPage (FR-09)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(
      reservationsApi,
      'fetchReservationPreDepositSummary',
    ).mockResolvedValue(SUMMARY_MOCK);
    vi.spyOn(
      paymentsApi,
      'fetchReservationDepositTransactions',
    ).mockResolvedValue({
      reservation_id: 101,
      reservation_code: 'VP-261224-018',
      total: 1,
      items: [
        {
          id: 50,
          reservation_id: 101,
          reservation_code: 'VP-261224-018',
          provider: 'vnpay',
          provider_label: 'VNPay Sandbox',
          txn_ref: 'DEP10120261219100300ABC123',
          provider_txn_id: '14567890',
          amount: 165000,
          amount_formatted: '165.000 ₫',
          txn_type: 'deposit',
          status: 'success',
          status_label: 'Thành công',
          hmac_verified: true,
          response_code: '00',
          created_at: '2026-12-19T10:03:00+07:00',
          processed_at: '2026-12-19T10:04:00+07:00',
        },
      ],
    });
    vi.spyOn(
      reservationsApi,
      'fetchReservationNotifications',
    ).mockResolvedValue({
      reservation_id: 101,
      reservation_code: 'VP-261224-018',
      total: 1,
      items: [
        {
          id: 88,
          reservation_id: 101,
          reservation_code: 'VP-261224-018',
          channel: 'email',
          recipient: 'khang@vuonpho.vn',
          event_type: 'deposit_confirmed',
          event_label: 'Email xác nhận đặt cọc',
          status: 'sent',
          status_label: 'Đã gửi',
          retry_count: 0,
          max_retries: 3,
          provider_message_id: 'console-abc123',
          scheduled_at: '2026-12-19T10:04:00+07:00',
          sent_at: '2026-12-19T10:04:01+07:00',
          error_message: null,
          created_at: '2026-12-19T10:04:00+07:00',
        },
      ],
    });
  });

  it('renders upcoming reservation details, preorder items, transactions and switches tabs', async () => {
    vi.spyOn(reservationsApi, 'fetchMyReservations').mockResolvedValue({
      total: 2,
      items: [CONFIRMED_BOOKING, COMPLETED_BOOKING],
    });

    renderPage();

    expect(await screen.findByTestId('booking-detail-code')).toHaveTextContent(
      'VP-261224-018',
    );
    expect(screen.getByTestId('tab-upcoming')).toHaveTextContent('Sắp tới (1)');
    expect(screen.getByTestId('tab-completed')).toHaveTextContent(
      'Đã hoàn thành (1)',
    );
    expect(screen.getByTestId('booking-detail-card')).toHaveTextContent(
      'Sân vườn · SV-04 · 4 khách',
    );
    expect(
      await screen.findByTestId('booking-detail-items'),
    ).toHaveTextContent('Bò cuốn lá lốt nướng than');
    expect(
      await screen.findByTestId('booking-detail-transactions'),
    ).toHaveTextContent('DEP10120261219100300ABC123');
    expect(
      await screen.findByTestId('booking-detail-notifications'),
    ).toHaveTextContent('Email xác nhận đặt cọc');
    expect(
      screen.getByTestId('booking-detail-notifications'),
    ).toHaveTextContent('Đã gửi');

    fireEvent.click(screen.getByTestId('tab-completed'));
    expect(await screen.findByTestId('booking-detail-code')).toHaveTextContent(
      'VP-261210-001',
    );
    expect(
      screen.queryByTestId('open-cancel-modal-btn'),
    ).not.toBeInTheDocument();
  });

  it('shows refund preview modal and cancels reservation with refund request', async () => {
    const cancelledBooking: ReservationDetail = {
      ...CONFIRMED_BOOKING,
      status: 'cancelled',
      status_label: 'Đã hủy',
      can_cancel: false,
      can_edit_items: false,
      cancel_reason: 'Đổi kế hoạch cuối tuần',
      cancelled_at: '2026-12-24T07:00:00+07:00',
      refund_amount: 82500,
      refund_amount_formatted: '82.500 ₫',
      refund_request_status: 'need_refund',
      refund_request_status_label: 'Cần hoàn cọc',
      refund_request_ref: 'REF10120261224070000XYZ999',
    };

    const listSpy = vi
      .spyOn(reservationsApi, 'fetchMyReservations')
      .mockResolvedValue({
        total: 1,
        items: [CONFIRMED_BOOKING],
      });

    const previewMock: ReservationCancelPreviewResponse = {
      reservation_id: 101,
      reservation_code: 'VP-261224-018',
      reservation_status: 'confirmed',
      status_label: 'Đã xác nhận',
      can_cancel: true,
      cannot_cancel_reason: null,
      table_code: 'SV-04',
      area_name: 'Sân vườn',
      booking_date: '2026-12-24',
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-24T19:00:00+07:00',
      checked_at: '2026-12-24T07:00:00+07:00',
      remaining_minutes: 720,
      remaining_label: '12 giờ',
      deposit_required: 165000,
      deposit_required_formatted: '165.000 ₫',
      deposit_paid: 165000,
      deposit_paid_formatted: '165.000 ₫',
      refund_percent: 50,
      refund_tier_label: 'Hoàn 50%',
      refund_tier_description:
        'Hủy trong khoảng từ 2 đến dưới 24 giờ trước giờ hẹn: hoàn 50%.',
      refund_amount: 82500,
      refund_amount_formatted: '82.500 ₫',
      retained_amount: 82500,
      retained_amount_formatted: '82.500 ₫',
      will_create_refund_request: true,
      is_forfeiting_deposit: false,
      policy: POLICY,
      notice:
        'Sau khi xác nhận hủy, bàn sẽ được giải phóng ngay và hệ thống sẽ tạo yêu cầu hoàn cọc 82.500 ₫ (50%).',
    };
    vi.spyOn(
      reservationsApi,
      'fetchReservationCancelPreview',
    ).mockResolvedValue(previewMock);

    const cancelResponse: ReservationCancelResponse = {
      message:
        'Đã hủy đơn VP-261224-018 và giải phóng bàn SV-04. Yêu cầu hoàn cọc REF10120261224070000XYZ999 (82.500 ₫) đã được gửi tới Quản lý xử lý.',
      reservation: cancelledBooking,
      table_released: true,
      refund_percent: 50,
      refund_amount: 82500,
      refund_amount_formatted: '82.500 ₫',
      retained_amount: 82500,
      retained_amount_formatted: '82.500 ₫',
      refund_request: {
        id: 77,
        txn_ref: 'REF10120261224070000XYZ999',
        reservation_id: 101,
        reservation_code: 'VP-261224-018',
        customer_name: 'Nguyễn Minh Khang',
        customer_phone: '0901234567',
        provider: 'vnpay',
        provider_label: 'VNPay Sandbox',
        amount: 82500,
        amount_formatted: '82.500 ₫',
        refund_percent: 50,
        status: 'need_refund',
        status_label: 'Cần hoàn cọc',
        reason: 'Đổi kế hoạch cuối tuần',
        original_deposit_txn_ref: 'DEP10120261219100300ABC123',
        created_at: '2026-12-24T07:00:00+07:00',
        processed_at: null,
      },
    };
    const cancelSpy = vi
      .spyOn(reservationsApi, 'cancelReservation')
      .mockImplementation(async () => {
        listSpy.mockResolvedValue({
          total: 1,
          items: [cancelledBooking],
        });
        return cancelResponse;
      });

    renderPage();

    fireEvent.click(await screen.findByTestId('open-cancel-modal-btn'));
    expect(
      await screen.findByTestId('cancel-preview-tier'),
    ).toHaveTextContent('Hoàn 50%');
    expect(
      screen.getByTestId('cancel-preview-refund-amount'),
    ).toHaveTextContent(/82\.500\s*₫/);

    fireEvent.change(screen.getByTestId('cancel-reason-input'), {
      target: { value: 'Đổi kế hoạch cuối tuần' },
    });
    fireEvent.click(screen.getByTestId('confirm-cancel-btn'));

    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledWith(101, {
        reason: 'Đổi kế hoạch cuối tuần',
      });
    });

    const banner = await screen.findByTestId('cancel-success-banner');
    expect(banner).toHaveTextContent('REF10120261224070000XYZ999');
    expect(await screen.findByTestId('booking-detail-status')).toHaveTextContent(
      'Đã hủy',
    );
    expect(screen.getByTestId('tab-cancelled')).toHaveAttribute(
      'aria-selected',
      'true',
    );
  });

  it('displays forfeit warning when cancelling less than 2 hours before start', async () => {
    vi.spyOn(reservationsApi, 'fetchMyReservations').mockResolvedValue({
      total: 1,
      items: [CONFIRMED_BOOKING],
    });
    vi.spyOn(
      reservationsApi,
      'fetchReservationCancelPreview',
    ).mockResolvedValue({
      reservation_id: 101,
      reservation_code: 'VP-261224-018',
      reservation_status: 'confirmed',
      status_label: 'Đã xác nhận',
      can_cancel: true,
      cannot_cancel_reason: null,
      table_code: 'SV-04',
      area_name: 'Sân vườn',
      booking_date: '2026-12-24',
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-24T19:00:00+07:00',
      checked_at: '2026-12-24T18:00:00+07:00',
      remaining_minutes: 60,
      remaining_label: '1 giờ',
      deposit_required: 165000,
      deposit_required_formatted: '165.000 ₫',
      deposit_paid: 165000,
      deposit_paid_formatted: '165.000 ₫',
      refund_percent: 0,
      refund_tier_label: 'Không hoàn cọc (0%)',
      refund_tier_description: 'Hủy dưới 2 giờ trước giờ hẹn: không hoàn cọc.',
      refund_amount: 0,
      refund_amount_formatted: '0 ₫',
      retained_amount: 165000,
      retained_amount_formatted: '165.000 ₫',
      will_create_refund_request: false,
      is_forfeiting_deposit: true,
      policy: POLICY,
      notice:
        'Cảnh báo: Bạn đang hủy sát giờ hẹn (dưới 2 giờ). Toàn bộ khoản cọc 165.000 ₫ đã thanh toán sẽ không được hoàn lại.',
    });

    renderPage();

    fireEvent.click(await screen.findByTestId('open-cancel-modal-btn'));
    expect(
      await screen.findByTestId('cancel-forfeit-warning'),
    ).toHaveTextContent('không được hoàn lại');
    expect(
      screen.getByTestId('cancel-preview-refund-amount'),
    ).toHaveTextContent(/0\s*₫/);
  });
});
