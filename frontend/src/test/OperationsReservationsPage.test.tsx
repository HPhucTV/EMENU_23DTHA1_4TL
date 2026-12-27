import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RoleProtectedRoute } from '../components/RoleProtectedRoute';
import { AuthProvider } from '../context/AuthContext';
import { OperationsReservationsPage } from '../pages/OperationsReservationsPage';
import * as reservationsApi from '../services/reservationsApi';
import * as tablesApi from '../services/tablesApi';
import type { UserRole } from '../types/auth';
import type {
  OpsReservationFullDetailResponse,
  OpsReservationListResponse,
} from '../types/reservations';
import type { AreaListResponse } from '../types/tables';

const AUTH_STORAGE_KEY = 'emenu_auth_session';

const MOCK_AREAS: AreaListResponse = {
  total: 2,
  active_count: 2,
  inactive_count: 0,
  items: [
    {
      id: 1,
      code: 'SV',
      name: 'Sân vườn',
      description: 'Không gian thoáng mát.',
      sort_order: 1,
      is_active: true,
      active_table_count: 5,
      total_table_count: 5,
      total_capacity: 24,
      future_reservation_count: 2,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
    {
      id: 2,
      code: 'VIP',
      name: 'Phòng riêng VIP',
      description: 'Phòng riêng yên tĩnh.',
      sort_order: 2,
      is_active: true,
      active_table_count: 3,
      total_table_count: 3,
      total_capacity: 24,
      future_reservation_count: 1,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
  ],
};

const MOCK_OPS_LIST: OpsReservationListResponse = {
  checked_at: '2026-12-23T18:50:00+07:00',
  booking_date: '2026-12-23',
  status: null,
  area_id: null,
  code: null,
  phone: null,
  q: null,
  page: 1,
  page_size: 10,
  total: 2,
  total_pages: 1,
  summary: {
    total_count: 32,
    pending_deposit_count: 1,
    confirmed_count: 18,
    checked_in_count: 8,
    completed_count: 4,
    cancelled_count: 1,
    no_show_count: 0,
    expired_count: 0,
    overdue_checkin_count: 1,
    total_deposit_paid: 4_950_000,
    total_deposit_paid_formatted: '4.950.000 VNĐ',
    successful_deposit_count: 30,
  },
  items: [
    {
      id: 18,
      code: 'VP-261223-018',
      status: 'confirmed',
      status_label: 'Đã xác nhận',
      user_id: 10,
      customer_name: 'Nguyễn Minh Khang',
      customer_phone: '0907770001',
      customer_email: 'khang@vuonpho.vn',
      table_id: 4,
      table_code: 'SV-04',
      table_capacity: 4,
      area_id: 1,
      area_name: 'Sân vườn',
      guest_count: 4,
      booking_date: '2026-12-23',
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-23T19:00:00+07:00',
      end_at: '2026-12-23T20:30:00+07:00',
      serving_duration_minutes: 90,
      hold_expires_at: null,
      remaining_hold_seconds: 0,
      temp_hold_minutes: 10,
      note: 'Ít cay, để nước chấm riêng.',
      cancel_reason: null,
      cancelled_at: null,
      source: 'web',
      source_label: 'Website',
      total_food_amount: 550_000,
      total_food_amount_formatted: '550.000 VNĐ',
      deposit_required: 165_000,
      deposit_required_formatted: '165.000 VNĐ',
      deposit_paid: 165_000,
      deposit_paid_formatted: '165.000 VNĐ',
      refund_amount: 0,
      refund_amount_formatted: '0 VNĐ',
      item_lines_count: 2,
      total_item_quantity: 3,
      checked_in_at: null,
      completed_at: null,
      is_overdue_checkin: false,
      overdue_minutes: 0,
      created_at: '2026-12-23T10:00:00+07:00',
      updated_at: '2026-12-23T10:05:00+07:00',
    },
    {
      id: 20,
      code: 'VP-261223-020',
      status: 'pending_deposit',
      status_label: 'Chờ cọc',
      user_id: 11,
      customer_name: 'Trần Thảo Vy',
      customer_phone: '0907770002',
      customer_email: 'vy@vuonpho.vn',
      table_id: 9,
      table_code: 'VIP-01',
      table_capacity: 8,
      area_id: 2,
      area_name: 'Phòng riêng VIP',
      guest_count: 6,
      booking_date: '2026-12-23',
      start_time: '19:30',
      end_time: '21:00',
      start_at: '2026-12-23T19:30:00+07:00',
      end_at: '2026-12-23T21:00:00+07:00',
      serving_duration_minutes: 90,
      hold_expires_at: '2026-12-23T19:00:00+07:00',
      remaining_hold_seconds: 540,
      temp_hold_minutes: 10,
      note: null,
      cancel_reason: null,
      cancelled_at: null,
      source: 'chat',
      source_label: 'Trợ lý AI',
      total_food_amount: 0,
      total_food_amount_formatted: '0 VNĐ',
      deposit_required: 300_000,
      deposit_required_formatted: '300.000 VNĐ',
      deposit_paid: 0,
      deposit_paid_formatted: '0 VNĐ',
      refund_amount: 0,
      refund_amount_formatted: '0 VNĐ',
      item_lines_count: 0,
      total_item_quantity: 0,
      checked_in_at: null,
      completed_at: null,
      is_overdue_checkin: false,
      overdue_minutes: 0,
      created_at: '2026-12-23T18:45:00+07:00',
      updated_at: '2026-12-23T18:45:00+07:00',
    },
  ],
};

const MOCK_OPS_DETAIL: OpsReservationFullDetailResponse = {
  checked_at: '2026-12-23T18:50:00+07:00',
  reservation: MOCK_OPS_LIST.items[0],
  customer: {
    user_id: 10,
    full_name: 'Nguyễn Minh Khang',
    phone: '0907770001',
    email: 'khang@vuonpho.vn',
    account_role: 'customer',
    account_role_label: 'Khách hàng',
    is_active: true,
  },
  table: {
    table_id: 4,
    table_code: 'SV-04',
    table_capacity: 4,
    table_status: 'active',
    table_status_label: 'Đang hoạt động',
    can_combine: true,
    area_id: 1,
    area_name: 'Sân vườn',
  },
  items: [
    {
      id: 101,
      dish_id: 5,
      dish_code: 'VP-MC01',
      dish_name: 'Bò cuốn lá lốt nướng than',
      dish_image_url: null,
      dish_status: 'available',
      dish_status_label: 'Đang bán',
      quantity: 2,
      unit_price_locked: 185_000,
      unit_price_formatted: '185.000 VNĐ',
      line_total: 370_000,
      line_total_formatted: '370.000 VNĐ',
      note: 'Ít cay',
      created_at: '2026-12-23T10:01:00+07:00',
      updated_at: '2026-12-23T10:01:00+07:00',
    },
  ],
  deposit_summary: {
    total_food_amount: 550_000,
    total_food_amount_formatted: '550.000 VNĐ',
    deposit_required: 165_000,
    deposit_required_formatted: '165.000 VNĐ',
    deposit_paid: 165_000,
    deposit_paid_formatted: '165.000 VNĐ',
    refund_amount: 0,
    refund_amount_formatted: '0 VNĐ',
    remaining_food_balance: 385_000,
    remaining_food_balance_formatted: '385.000 VNĐ',
    transactions: [
      {
        id: 501,
        reservation_id: 18,
        reservation_code: 'VP-261223-018',
        provider: 'vnpay',
        provider_label: 'VNPay Sandbox',
        txn_ref: 'DEP18202612231002AA',
        provider_txn_id: '14890018',
        amount: 165_000,
        amount_formatted: '165.000 VNĐ',
        txn_type: 'deposit',
        status: 'success',
        status_label: 'Thành công',
        hmac_verified: true,
        response_code: '00',
        created_at: '2026-12-23T10:02:00+07:00',
        processed_at: '2026-12-23T10:04:00+07:00',
      },
    ],
  },
  audit_logs: [
    {
      id: 901,
      reservation_id: 18,
      actor_id: null,
      actor_name: 'Hệ thống tự động',
      actor_role: null,
      actor_role_label: 'Hệ thống',
      action: 'deposit_payment_confirmed',
      action_label: 'Thanh toán cọc thành công',
      old_value: { status: 'pending_deposit' },
      new_value: { status: 'confirmed', deposit_paid: 165_000 },
      reason: 'Xác thực chữ ký VNPay Sandbox hợp lệ.',
      created_at: '2026-12-23T10:04:00+07:00',
    },
  ],
  notifications: [
    {
      id: 701,
      reservation_id: 18,
      reservation_code: 'VP-261223-018',
      channel: 'email',
      recipient: 'khang@vuonpho.vn',
      event_type: 'deposit_confirmed',
      event_label: 'Email xác nhận đặt cọc',
      status: 'sent',
      status_label: 'Đã gửi',
      retry_count: 0,
      max_retries: 3,
      provider_message_id: 'msg-001',
      scheduled_at: null,
      sent_at: '2026-12-23T10:04:10+07:00',
      error_message: null,
      created_at: '2026-12-23T10:04:05+07:00',
    },
  ],
};

function seedAuthSession(role: UserRole) {
  const futureIso = new Date(Date.now() + 3600 * 1000).toISOString();
  localStorage.setItem(
    AUTH_STORAGE_KEY,
    JSON.stringify({
      accessToken: 'mock-ops-token',
      expiresAt: futureIso,
      redirectPath: role === 'manager' ? '/ops' : '/ops/reservations',
      user: {
        id: role === 'manager' ? 1 : role === 'staff' ? 2 : 3,
        full_name:
          role === 'manager'
            ? 'Quản lý Vườn Phố'
            : role === 'staff'
              ? 'Nhân viên Lễ tân'
              : 'Khách hàng A',
        email: `${role}@vuonpho.vn`,
        phone: '0909000101',
        role,
        is_active: true,
        email_verified: true,
        created_at: '2026-12-01T10:00:00+07:00',
      },
    }),
  );
}

function renderOpsPage(role: UserRole = 'staff') {
  seedAuthSession(role);
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={['/ops/reservations']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route
              path="/ops/reservations"
              element={
                <RoleProtectedRoute allowedRoles={['staff', 'manager']}>
                  <OperationsReservationsPage />
                </RoleProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-31 & US-32 OperationsReservationsPage (FR-08)', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(tablesApi, 'fetchAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(reservationsApi, 'fetchOpsReservations').mockResolvedValue(
      MOCK_OPS_LIST,
    );
    vi.spyOn(reservationsApi, 'fetchOpsOverdueCheckins').mockResolvedValue({
      checked_at: '2026-12-23T18:50:00+07:00',
      booking_date: '2026-12-23',
      area_id: null,
      noshow_grace_minutes: 15,
      total: 0,
      items: [],
    });
    vi.spyOn(reservationsApi, 'fetchOpsReservationDetail').mockResolvedValue(
      MOCK_OPS_DETAIL,
    );
  });

  it('renders KPI cards, reservation list, and full detail (customer, table, items, deposit, audit logs)', async () => {
    renderOpsPage('staff');

    expect(
      await screen.findByRole('heading', { name: 'Quản lý đặt chỗ' }),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByTestId('kpi-total-count')).toHaveTextContent('32');
    });
    expect(screen.getByTestId('kpi-confirmed-count')).toHaveTextContent('18');
    expect(screen.getByTestId('kpi-checkedin-count')).toHaveTextContent('8');
    expect(screen.getByTestId('kpi-deposit-paid')).toHaveTextContent('4.950.000');

    // Chi tiết đơn đầu tiên tự động hiển thị đầy đủ khách, bàn, món, khoản cọc
    expect(
      await screen.findByTestId('detail-reservation-code'),
    ).toHaveTextContent('VP-261223-018');
    expect(screen.getByText('Bò cuốn lá lốt nướng than', { exact: false })).toBeInTheDocument();
    expect(screen.getByText('DEP18202612231002AA')).toBeInTheDocument();
    expect(screen.getByText('SV-04 · Sân vườn')).toBeInTheDocument();

    // Chuyển sang tab Xem nhật ký -> hiện lịch sử thay đổi & thông báo Email
    fireEvent.click(screen.getByRole('button', { name: /Xem nhật ký/i }));
    expect(
      await screen.findByText('Thanh toán cọc thành công'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Xác thực chữ ký VNPay Sandbox hợp lệ.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Email xác nhận đặt cọc')).toBeInTheDocument();
  });

  it('triggers API queries with date, status, area_id, code, and phone filters', async () => {
    renderOpsPage('manager');
    await screen.findByTestId('detail-reservation-code');

    fireEvent.change(screen.getByLabelText('Ngày hẹn'), {
      target: { value: '2026-12-25' },
    });
    fireEvent.change(screen.getByLabelText('Khu vực'), {
      target: { value: '2' },
    });
    fireEvent.change(screen.getByLabelText('Mã đơn'), {
      target: { value: 'VP-261225' },
    });
    fireEvent.change(screen.getByLabelText('Số điện thoại'), {
      target: { value: '0907770001' },
    });
    fireEvent.click(screen.getByRole('tab', { name: 'Đã xác nhận' }));

    await waitFor(() => {
      expect(reservationsApi.fetchOpsReservations).toHaveBeenLastCalledWith(
        expect.objectContaining({
          date: '2026-12-25',
          area_id: 2,
          code: 'VP-261225',
          phone: '0907770001',
          status: 'confirmed',
          page: 1,
          page_size: 10,
        }),
      );
    });
  });

  it('blocks customer role with 403 Forbidden page on /ops/reservations', async () => {
    renderOpsPage('customer');

    expect(await screen.findByText(/403/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { name: 'Quản lý đặt chỗ' }),
    ).not.toBeInTheDocument();
  });

  it('shows 15-minute overdue alert, executes Check-in -> Complete lifecycle, and locks terminal state (US-32)', async () => {
    const overdueItem = {
      ...MOCK_OPS_LIST.items[0],
      is_overdue_checkin: true,
      overdue_minutes: 22,
      can_check_in: true,
      can_complete: false,
      can_mark_no_show: true,
      is_terminal: false,
    };
    const checkedInDetail: OpsReservationFullDetailResponse = {
      ...MOCK_OPS_DETAIL,
      reservation: {
        ...overdueItem,
        status: 'checked_in',
        status_label: 'Đã đến',
        checked_in_at: '2026-12-23T19:22:00+07:00',
        is_overdue_checkin: false,
        overdue_minutes: 0,
        can_check_in: false,
        can_complete: true,
        can_mark_no_show: false,
        is_terminal: false,
      },
    };
    const completedDetail: OpsReservationFullDetailResponse = {
      ...checkedInDetail,
      reservation: {
        ...checkedInDetail.reservation,
        status: 'completed',
        status_label: 'Hoàn thành',
        completed_at: '2026-12-23T20:30:00+07:00',
        can_check_in: false,
        can_complete: false,
        can_mark_no_show: false,
        is_terminal: true,
      },
    };

    vi.spyOn(reservationsApi, 'fetchOpsReservations').mockResolvedValue({
      ...MOCK_OPS_LIST,
      items: [overdueItem],
    });
    vi.spyOn(reservationsApi, 'fetchOpsOverdueCheckins').mockResolvedValue({
      checked_at: '2026-12-23T19:22:00+07:00',
      booking_date: '2026-12-23',
      area_id: null,
      noshow_grace_minutes: 15,
      total: 1,
      items: [overdueItem],
    });
    vi.spyOn(reservationsApi, 'fetchOpsReservationDetail').mockResolvedValue({
      ...MOCK_OPS_DETAIL,
      reservation: overdueItem,
    });
    const checkInSpy = vi
      .spyOn(reservationsApi, 'checkInOpsReservation')
      .mockResolvedValue({
        message: 'Đã check-in đơn VP-261223-018 tại bàn SV-04.',
        action: 'check_in',
        previous_status: 'confirmed',
        new_status: 'checked_in',
        table_released: false,
        detail: checkedInDetail,
      });
    const completeSpy = vi
      .spyOn(reservationsApi, 'completeOpsReservation')
      .mockResolvedValue({
        message: 'Đã hoàn thành phục vụ đơn VP-261223-018.',
        action: 'complete',
        previous_status: 'checked_in',
        new_status: 'completed',
        table_released: true,
        detail: completedDetail,
      });

    renderOpsPage('staff');

    // Hiện nhắc quá 15 phút & lọc nhanh đơn quá hạn
    const alert = await screen.findByTestId('overdue-checkin-alert');
    expect(alert).toHaveTextContent(/quá 15 phút/i);
    expect(alert).toHaveTextContent('VP-261223-018');

    fireEvent.click(screen.getByTestId('toggle-overdue-only-btn'));
    await waitFor(() => {
      expect(reservationsApi.fetchOpsReservations).toHaveBeenLastCalledWith(
        expect.objectContaining({ overdue_only: true }),
      );
    });

    // Bấm Check-in khách -> chuyển Đã đến & hiện nút Hoàn thành phục vụ
    fireEvent.click(await screen.findByTestId('ops-checkin-btn'));
    await waitFor(() => {
      expect(checkInSpy).toHaveBeenCalledWith(18, {});
    });
    expect(await screen.findByTestId('ops-action-feedback')).toHaveTextContent(
      /Đã check-in đơn VP-261223-018/i,
    );

    // Bấm Hoàn thành phục vụ -> mở hộp thoại xác nhận -> nhập ghi chú & xác nhận
    fireEvent.click(await screen.findByTestId('ops-complete-btn'));
    expect(
      await screen.findByTestId('ops-status-confirm-modal'),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Ghi chú phục vụ/i), {
      target: { value: 'Khách đã thanh toán đủ' },
    });
    fireEvent.click(screen.getByTestId('ops-modal-confirm-btn'));

    await waitFor(() => {
      expect(completeSpy).toHaveBeenCalledWith(18, {
        note: 'Khách đã thanh toán đủ',
      });
    });

    // Đơn Hoàn thành là trạng thái cuối -> khóa toàn bộ nút thao tác
    expect(
      await screen.findByTestId('terminal-status-lock-notice'),
    ).toHaveTextContent(/Hoàn thành/i);
    expect(screen.queryByTestId('ops-checkin-btn')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ops-complete-btn')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ops-noshow-btn')).not.toBeInTheDocument();
  });

  it('marks confirmed reservation as No-show via confirmation modal and locks terminal state (US-32)', async () => {
    const noShowDetail: OpsReservationFullDetailResponse = {
      ...MOCK_OPS_DETAIL,
      reservation: {
        ...MOCK_OPS_LIST.items[0],
        status: 'no_show',
        status_label: 'Không đến',
        can_check_in: false,
        can_complete: false,
        can_mark_no_show: false,
        is_terminal: true,
      },
    };
    const noShowSpy = vi
      .spyOn(reservationsApi, 'markOpsReservationNoShow')
      .mockResolvedValue({
        message: 'Đã đánh dấu Không đến cho đơn VP-261223-018.',
        action: 'no_show',
        previous_status: 'confirmed',
        new_status: 'no_show',
        table_released: true,
        detail: noShowDetail,
      });

    renderOpsPage('manager');

    fireEvent.click(await screen.findByTestId('ops-noshow-btn'));
    expect(
      await screen.findByTestId('ops-status-confirm-modal'),
    ).toHaveTextContent(/hoàn cọc 0%/i);
    fireEvent.change(screen.getByLabelText(/Lý do \/ ghi chú/i), {
      target: { value: 'Quá 20 phút không liên lạc được' },
    });
    fireEvent.click(screen.getByTestId('ops-modal-confirm-btn'));

    await waitFor(() => {
      expect(noShowSpy).toHaveBeenCalledWith(18, {
        note: 'Quá 20 phút không liên lạc được',
      });
    });
    expect(
      await screen.findByTestId('terminal-status-lock-notice'),
    ).toHaveTextContent(/Không đến/i);
    expect(screen.queryByTestId('ops-checkin-btn')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ops-noshow-btn')).not.toBeInTheDocument();
  });

  it('opens Reassign modal, disables conflicting tables, submits table/time change and shows feedback (US-33)', async () => {
    vi.spyOn(reservationsApi, 'fetchOpsReassignOptions').mockResolvedValue({
      checked_at: '2026-12-23T18:50:00+07:00',
      reservation_id: 18,
      reservation_code: 'VP-261223-018',
      reservation_status: 'confirmed',
      guest_count: 4,
      current_table_id: 4,
      current_table_code: 'SV-04',
      current_area_name: 'Sân vườn',
      current_booking_date: '2026-12-23',
      current_start_time: '19:00',
      current_end_time: '20:30',
      can_change_time: true,
      target_date: '2026-12-23',
      target_time: '19:30',
      target_end_time: '21:00',
      available_time_slots: ['19:00', '19:30', '20:00'],
      tables: [
        {
          table_id: 4,
          code: 'SV-04',
          area_id: 1,
          area_name: 'Sân vườn',
          capacity: 4,
          can_combine: true,
          is_current_table: true,
          capacity_ok: true,
          is_available: true,
          conflict_reason: null,
        },
        {
          table_id: 5,
          code: 'SV-05',
          area_id: 1,
          area_name: 'Sân vườn',
          capacity: 4,
          can_combine: false,
          is_current_table: false,
          capacity_ok: true,
          is_available: false,
          conflict_reason: 'Trùng đơn VP-261223-099 (19:00–20:30).',
        },
        {
          table_id: 9,
          code: 'VIP-01',
          area_id: 2,
          area_name: 'Phòng riêng VIP',
          capacity: 8,
          can_combine: false,
          is_current_table: false,
          capacity_ok: true,
          is_available: true,
          conflict_reason: null,
        },
      ],
    });

    const reassignedDetail: OpsReservationFullDetailResponse = {
      ...MOCK_OPS_DETAIL,
      reservation: {
        ...MOCK_OPS_DETAIL.reservation,
        table_id: 9,
        table_code: 'VIP-01',
        area_id: 2,
        area_name: 'Phòng riêng VIP',
        start_time: '19:30',
        end_time: '21:00',
      },
      table: {
        ...MOCK_OPS_DETAIL.table,
        table_id: 9,
        table_code: 'VIP-01',
        table_capacity: 8,
        area_id: 2,
        area_name: 'Phòng riêng VIP',
      },
    };
    const reassignSpy = vi
      .spyOn(reservationsApi, 'reassignOpsReservation')
      .mockResolvedValue({
        message:
          'Đã cập nhật đơn VP-261223-018 (bàn SV-04 → VIP-01, giờ 23/12/2026 19:00–20:30 → 23/12/2026 19:30–21:00). Đã gửi email thông báo thay đổi cho khách hàng.',
        old_table_code: 'SV-04',
        new_table_code: 'VIP-01',
        old_area_name: 'Sân vườn',
        new_area_name: 'Phòng riêng VIP',
        old_booking_date: '2026-12-23',
        new_booking_date: '2026-12-23',
        old_start_time: '19:00',
        new_start_time: '19:30',
        old_end_time: '20:30',
        new_end_time: '21:00',
        customer_notified: true,
        detail: reassignedDetail,
      });

    renderOpsPage('staff');

    fireEvent.click(await screen.findByTestId('ops-reassign-btn'));
    expect(await screen.findByTestId('ops-reassign-modal')).toBeInTheDocument();

    // Bàn trùng SV-05 bị vô hiệu hóa
    const busyOption = (await screen.findByRole('option', {
      name: /SV-05.*Trùng đơn VP-261223-099/i,
    })) as HTMLOptionElement;
    expect(busyOption.disabled).toBe(true);

    // Chọn giờ 19:30 và bàn VIP-01, nhập lý do và gửi
    fireEvent.change(screen.getByLabelText(/Khung giờ mới/i), {
      target: { value: '19:30' },
    });
    fireEvent.change(await screen.findByLabelText(/Chọn bàn mới/i), {
      target: { value: '9' },
    });
    fireEvent.change(screen.getByLabelText(/Lý do đổi bàn/i), {
      target: { value: 'Khách yêu cầu phòng riêng' },
    });
    fireEvent.click(screen.getByTestId('ops-reassign-submit-btn'));

    await waitFor(() => {
      expect(reassignSpy).toHaveBeenCalledWith(18, {
        table_id: 9,
        date: '2026-12-23',
        time: '19:30',
        reason: 'Khách yêu cầu phòng riêng',
      });
    });

    expect(await screen.findByTestId('ops-action-feedback')).toHaveTextContent(
      /SV-04 → VIP-01/i,
    );
    expect(screen.getByText('VIP-01 · Phòng riêng VIP')).toBeInTheDocument();
  });

  it('allows staff policy cancel with mandatory reason while hiding Manager exception toggle (US-33)', async () => {
    const cancelledDetail: OpsReservationFullDetailResponse = {
      ...MOCK_OPS_DETAIL,
      reservation: {
        ...MOCK_OPS_DETAIL.reservation,
        status: 'cancelled',
        status_label: 'Đã hủy',
        cancel_reason: 'Khách báo hủy qua điện thoại',
        is_terminal: true,
        can_check_in: false,
        can_complete: false,
        can_mark_no_show: false,
        can_reassign: false,
        can_cancel_by_ops: false,
      },
    };
    const cancelSpy = vi
      .spyOn(reservationsApi, 'cancelOpsReservation')
      .mockResolvedValue({
        message: 'Đã hủy đơn VP-261223-018 và giải phóng bàn SV-04.',
        previous_status: 'confirmed',
        new_status: 'cancelled',
        is_exception: false,
        table_released: true,
        policy_refund_percent: 50,
        applied_refund_percent: 50,
        refund_amount: 82_500,
        refund_amount_formatted: '82.500 VNĐ',
        retained_amount: 82_500,
        retained_amount_formatted: '82.500 VNĐ',
        refund_request: null,
        customer_notified: true,
        detail: cancelledDetail,
      });

    renderOpsPage('staff');

    fireEvent.click(await screen.findByTestId('ops-cancel-btn'));
    expect(await screen.findByTestId('ops-cancel-modal')).toBeInTheDocument();

    // Nhân viên không thấy tùy chọn hủy ngoại lệ của Quản lý
    expect(
      screen.queryByTestId('ops-exception-cancel-section'),
    ).not.toBeInTheDocument();
    expect(screen.getByTestId('ops-staff-policy-notice')).toBeInTheDocument();

    // Bắt buộc nhập lý do tối thiểu 3 ký tự
    fireEvent.click(screen.getByTestId('ops-cancel-submit-btn'));
    expect(await screen.findByTestId('ops-cancel-error')).toHaveTextContent(
      /tối thiểu 3 ký tự/i,
    );
    expect(cancelSpy).not.toHaveBeenCalled();

    fireEvent.change(screen.getByTestId('ops-cancel-reason-input'), {
      target: { value: 'Khách báo hủy qua điện thoại' },
    });
    fireEvent.click(screen.getByTestId('ops-cancel-submit-btn'));

    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledWith(18, {
        reason: 'Khách báo hủy qua điện thoại',
        is_exception: false,
        override_refund_percent: undefined,
      });
    });

    expect(
      await screen.findByTestId('terminal-status-lock-notice'),
    ).toHaveTextContent(/Đã hủy/i);
    expect(screen.queryByTestId('ops-reassign-btn')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ops-cancel-btn')).not.toBeInTheDocument();
  });

  it('shows Manager exception cancel controls with custom refund percent and submits with reason (US-33)', async () => {
    const cancelledDetail: OpsReservationFullDetailResponse = {
      ...MOCK_OPS_DETAIL,
      reservation: {
        ...MOCK_OPS_DETAIL.reservation,
        status: 'cancelled',
        status_label: 'Đã hủy',
        cancel_reason: 'Sự cố điện đột xuất tại nhà hàng',
        is_terminal: true,
        can_reassign: false,
        can_cancel_by_ops: false,
      },
    };
    const cancelSpy = vi
      .spyOn(reservationsApi, 'cancelOpsReservation')
      .mockResolvedValue({
        message:
          'Quản lý đã hủy ngoại lệ đơn VP-261223-018 và giải phóng bàn SV-04. Mức hoàn cọc áp dụng: 100% (165.000 VNĐ).',
        previous_status: 'confirmed',
        new_status: 'cancelled',
        is_exception: true,
        table_released: true,
        policy_refund_percent: 0,
        applied_refund_percent: 100,
        refund_amount: 165_000,
        refund_amount_formatted: '165.000 VNĐ',
        retained_amount: 0,
        retained_amount_formatted: '0 VNĐ',
        refund_request: null,
        customer_notified: true,
        detail: cancelledDetail,
      });

    renderOpsPage('manager');

    fireEvent.click(await screen.findByTestId('ops-cancel-btn'));
    expect(
      await screen.findByTestId('ops-exception-cancel-section'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('ops-exception-checkbox'));
    fireEvent.change(screen.getByTestId('ops-override-refund-input'), {
      target: { value: '100' },
    });
    fireEvent.change(screen.getByTestId('ops-cancel-reason-input'), {
      target: { value: 'Sự cố điện đột xuất tại nhà hàng' },
    });
    fireEvent.click(screen.getByTestId('ops-cancel-submit-btn'));

    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledWith(18, {
        reason: 'Sự cố điện đột xuất tại nhà hàng',
        is_exception: true,
        override_refund_percent: 100,
      });
    });

    expect(await screen.findByTestId('ops-action-feedback')).toHaveTextContent(
      /hủy ngoại lệ/i,
    );
  });
});
