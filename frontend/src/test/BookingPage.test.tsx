import axios from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { BookingPage } from '../pages/BookingPage';
import * as availabilityApi from '../services/availabilityApi';
import * as reservationsApi from '../services/reservationsApi';
import type { AvailabilityCheckResponse } from '../types/availability';
import type { ReservationActionResponse } from '../types/reservations';
import type { AreaListResponse } from '../types/tables';

const MOCK_AREAS: AreaListResponse = {
  total: 2,
  active_count: 2,
  inactive_count: 0,
  items: [
    {
      id: 1,
      code: 'KV-SV',
      name: 'Sân vườn',
      description: 'Thoáng mát.',
      sort_order: 1,
      is_active: true,
      active_table_count: 2,
      total_table_count: 2,
      total_capacity: 10,
      future_reservation_count: 0,
      created_at: '2026-12-07T10:00:00+07:00',
      updated_at: '2026-12-07T10:00:00+07:00',
    },
    {
      id: 2,
      code: 'KV-TT',
      name: 'Tầng trệt',
      description: 'Máy lạnh.',
      sort_order: 2,
      is_active: true,
      active_table_count: 2,
      total_table_count: 2,
      total_capacity: 8,
      future_reservation_count: 0,
      created_at: '2026-12-07T10:00:00+07:00',
      updated_at: '2026-12-07T10:00:00+07:00',
    },
  ],
};

const BASE_RULES = {
  timezone: 'Asia/Ho_Chi_Minh',
  opening_hour: '10:00',
  closing_hour: '22:00',
  slot_step_minutes: 30,
  serving_duration_minutes: 90,
  min_advance_hours: 2,
  max_advance_days: 30,
  temp_hold_minutes: 10,
};

const TABLE_SV04 = {
  id: 10,
  code: 'SV-04',
  area_id: 1,
  area_name: 'Sân vườn',
  area_code: 'KV-SV',
  capacity: 4,
  can_combine: true,
  pos_x: 120,
  pos_y: 120,
};

const TABLE_TT03 = {
  id: 20,
  code: 'TT-03',
  area_id: 2,
  area_name: 'Tầng trệt',
  area_code: 'KV-TT',
  capacity: 4,
  can_combine: true,
  pos_x: 120,
  pos_y: 120,
};

const MOCK_AVAIL_OK: AvailabilityCheckResponse = {
  date: '2026-12-15',
  guests: 4,
  area_id: 1,
  area_name: 'Sân vườn',
  requested_time: '19:00',
  requested_end_time: '20:30',
  requested_slot_available: true,
  total_available_slots: 1,
  rules: BASE_RULES,
  slots: [
    {
      start_time: '18:30',
      end_time: '20:00',
      start_at: '2026-12-15T18:30:00+07:00',
      end_at: '2026-12-15T20:00:00+07:00',
      is_within_booking_window: true,
      is_available: false,
      status: 'full',
      available_table_count: 0,
      recommended_table: null,
    },
    {
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-15T19:00:00+07:00',
      end_at: '2026-12-15T20:30:00+07:00',
      is_within_booking_window: true,
      is_available: true,
      status: 'available',
      available_table_count: 1,
      recommended_table: TABLE_SV04,
    },
  ],
  available_tables: [TABLE_SV04],
  recommended_table: TABLE_SV04,
  suggestions: {
    message: null,
    alternative_areas: [],
    nearby_time_slots: [],
    combinable_table_hint: null,
  },
};

const MOCK_AVAIL_FULL_WITH_SUGGESTIONS: AvailabilityCheckResponse = {
  ...MOCK_AVAIL_OK,
  requested_time: '18:30',
  requested_end_time: '20:00',
  requested_slot_available: false,
  available_tables: [],
  recommended_table: null,
  suggestions: {
    message:
      'Khu vực Sân vườn đã hết bàn lúc 18:30. Bạn có thể chuyển sang Tầng trệt cùng giờ hoặc chọn 19:00.',
    alternative_areas: [
      {
        area_id: 2,
        area_name: 'Tầng trệt',
        area_code: 'KV-TT',
        available_table_count: 1,
        recommended_table: TABLE_TT03,
      },
    ],
    nearby_time_slots: [
      {
        date: '2026-12-15',
        start_time: '19:00',
        end_time: '20:30',
        start_at: '2026-12-15T19:00:00+07:00',
        end_at: '2026-12-15T20:30:00+07:00',
        area_id: 1,
        area_name: 'Sân vườn',
        available_table_count: 1,
        minutes_diff: 30,
        recommended_table: TABLE_SV04,
      },
    ],
    combinable_table_hint: null,
  },
};

function renderBookingPage(initialEntry: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[initialEntry]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <BookingPage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-17 BookingPage Table Availability Check (FR-05)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(availabilityApi, 'fetchPublicAreas').mockResolvedValue(MOCK_AREAS);
  });

  it('loads pre-filled query params, displays 30m slots with 90m serving duration and recommended table', async () => {
    const checkSpy = vi
      .spyOn(availabilityApi, 'checkAvailability')
      .mockResolvedValue(MOCK_AVAIL_OK);

    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    expect(
      await screen.findByTestId('recommended-table-card'),
    ).toHaveTextContent('SV-04 · Bàn 4 khách');
    expect(checkSpy).toHaveBeenCalledWith({
      date: '2026-12-15',
      guests: 4,
      time: '19:00',
      area_id: 1,
    });
    expect(screen.getByText(/Bước 30 phút • Lượt 90 phút/i)).toBeInTheDocument();
    expect(screen.getByText('Hết bàn')).toBeInTheDocument();
  });

  it('displays nearby time slot & alternative area suggestions when chosen slot is full and applies suggestion on click', async () => {
    const checkSpy = vi
      .spyOn(availabilityApi, 'checkAvailability')
      .mockImplementation(async (params) => {
        if (params.time === '18:30' && params.area_id === 1) {
          return MOCK_AVAIL_FULL_WITH_SUGGESTIONS;
        }
        return MOCK_AVAIL_OK;
      });

    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    expect(
      await screen.findByTestId('recommended-table-card'),
    ).toBeInTheDocument();

    // Chọn khung giờ 18:30 đang Hết bàn
    fireEvent.click(screen.getByTestId('slot-btn-18:30'));

    const suggestionBox = await screen.findByTestId(
      'availability-suggestions-box',
    );
    expect(suggestionBox).toHaveTextContent('Khu vực Sân vườn đã hết bàn lúc 18:30');

    // Nhấn gợi ý chuyển sang khu vực Tầng trệt cùng giờ 18:30
    fireEvent.click(
      screen.getByRole('button', { name: /Tầng trệt \(1 bàn/i }),
    );

    await waitFor(() => {
      expect(checkSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          date: '2026-12-15',
          time: '18:30',
          guests: 4,
          area_id: 2,
        }),
      );
    });
  });
});

function seedAuthenticatedCustomer() {
  window.localStorage.setItem(
    'emenu_auth_session',
    JSON.stringify({
      accessToken: 'mock-customer-token',
      tokenType: 'bearer',
      expiresAt: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
      redirectPath: '/booking',
      user: {
        id: 7,
        full_name: 'Nguyễn Minh Khang',
        email: 'khang@vuonpho.vn',
        phone: '0901234567',
        role: 'customer',
        is_verified: true,
        is_active: true,
        created_at: '2026-12-07T10:00:00+07:00',
      },
    }),
  );
}

describe('US-18 BookingPage Hold Table, 10m Countdown & 409 Conflict (FR-05)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(availabilityApi, 'fetchPublicAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(availabilityApi, 'checkAvailability').mockResolvedValue(
      MOCK_AVAIL_OK,
    );
    vi.spyOn(reservationsApi, 'fetchMyReservations').mockResolvedValue({
      total: 0,
      items: [],
    });
  });

  it('preserves booking parameters in /login redirect link when unauthenticated (TC-S3-15)', async () => {
    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    const loginLink = await screen.findByTestId('login-to-hold-link');
    const href = loginLink.getAttribute('href') ?? '';
    const loginUrl = new URL(href, 'http://localhost');
    expect(loginUrl.pathname).toBe('/login');
    const nextPath = loginUrl.searchParams.get('next');
    expect(nextPath).toBeTruthy();
    const nextUrl = new URL(nextPath!, 'http://localhost');
    expect(nextUrl.pathname).toBe('/booking');
    expect(nextUrl.searchParams.get('date')).toBe('2026-12-15');
    expect(nextUrl.searchParams.get('time')).toBe('19:00');
    expect(nextUrl.searchParams.get('guests')).toBe('4');
    expect(nextUrl.searchParams.get('area_id')).toBe('1');
  });

  it('creates pending_deposit hold with 10m countdown timer on click', async () => {
    seedAuthenticatedCustomer();
    const expiresAt = new Date(Date.now() + 10 * 60 * 1000).toISOString();
    const mockHoldResponse: ReservationActionResponse = {
      message: 'Đã giữ bàn SV-04 (Sân vườn) trong 10 phút (mã đơn VP-261215-ABC123).',
      reservation: {
        id: 101,
        code: 'VP-261215-ABC123',
        status: 'pending_deposit',
        status_label: 'Chờ cọc',
        user_id: 7,
        customer_name: 'Nguyễn Minh Khang',
        customer_phone: '0901234567',
        customer_email: 'khang@vuonpho.vn',
        table_id: 10,
        table_code: 'SV-04',
        table_capacity: 4,
        area_id: 1,
        area_name: 'Sân vườn',
        guest_count: 4,
        booking_date: '2026-12-15',
        start_time: '19:00',
        end_time: '20:30',
        start_at: '2026-12-15T19:00:00+07:00',
        end_at: '2026-12-15T20:30:00+07:00',
        serving_duration_minutes: 90,
        hold_expires_at: expiresAt,
        remaining_hold_seconds: 600,
        temp_hold_minutes: 10,
        note: null,
        source: 'chat',
        total_food_amount: 0,
        deposit_required: 200000,
        deposit_required_formatted: '200.000 VNĐ',
        deposit_paid: 0,
        refund_amount: 0,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    };
    const holdSpy = vi
      .spyOn(reservationsApi, 'createReservationHold')
      .mockResolvedValue(mockHoldResponse);

    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    const holdBtn = await screen.findByTestId('confirm-hold-button');
    await waitFor(() => expect(holdBtn).not.toBeDisabled());
    fireEvent.click(holdBtn);

    const holdCard = await screen.findByTestId('active-hold-card');
    expect(holdCard).toHaveTextContent('VP-261215-ABC123');
    expect(screen.getByTestId('hold-status-badge')).toHaveTextContent('Chờ cọc');
    expect(screen.getByTestId('hold-countdown-timer')).toHaveTextContent(
      /^(09:5\d|10:00)$/,
    );
    expect(holdSpy).toHaveBeenCalledTimes(1);
    expect(holdSpy.mock.calls[0][0]).toEqual(
      expect.objectContaining({
        date: '2026-12-15',
        time: '19:00',
        guests: 4,
        table_id: 10,
        area_id: 1,
      }),
    );
  });

  it('shows conflict alert and 1-click alternative table button when receiving 409 TABLE_SLOT_CONFLICT', async () => {
    seedAuthenticatedCustomer();
    const conflictErr = new axios.AxiosError(
      'Conflict',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      {
        status: 409,
        statusText: 'Conflict',
        headers: {},
        config: {} as never,
        data: {
          code: 'TABLE_SLOT_CONFLICT',
          message: 'Bàn SV-04 lúc 19:00 vừa có khách khác giữ chỗ.',
          alternative_tables: [TABLE_TT03],
          suggestions: {
            message: 'Vẫn còn 1 bàn trống khác phù hợp.',
            alternative_areas: [],
            nearby_time_slots: [],
            combinable_table_hint: null,
          },
        },
      },
    );
    vi.spyOn(reservationsApi, 'createReservationHold').mockRejectedValue(
      conflictErr,
    );

    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    const holdBtn = await screen.findByTestId('confirm-hold-button');
    await waitFor(() => expect(holdBtn).not.toBeDisabled());
    fireEvent.click(holdBtn);

    const conflictAlert = await screen.findByTestId('hold-conflict-alert');
    expect(conflictAlert).toHaveTextContent(
      'Bàn SV-04 lúc 19:00 vừa có khách khác giữ chỗ.',
    );
    expect(
      screen.getByRole('button', { name: /Chọn bàn TT-03/i }),
    ).toBeInTheDocument();
  });
});

describe('US-19 BookingPage UX Polish, Validation, Restore Hold & Mobile Bar (FR-05)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(availabilityApi, 'fetchPublicAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(availabilityApi, 'checkAvailability').mockResolvedValue(
      MOCK_AVAIL_OK,
    );
    vi.spyOn(reservationsApi, 'fetchMyReservations').mockResolvedValue({
      total: 0,
      items: [],
    });
  });

  it('displays live note summary, quick note chips, period tabs, and mobile sticky bar (TC-S3-16 & TC-S3-19)', async () => {
    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    expect(
      await screen.findByTestId('recommended-table-card'),
    ).toHaveTextContent('SV-04 · Bàn 4 khách');

    // Nhập ghi chú bằng quick chip + gõ thêm
    fireEvent.click(screen.getByRole('button', { name: /\+ Sinh nhật/i }));
    fireEvent.click(screen.getByRole('button', { name: /\+ Cần ghế trẻ em/i }));

    const notePreview = await screen.findByTestId('summary-note-preview');
    expect(notePreview).toHaveTextContent('Sinh nhật, Cần ghế trẻ em');

    // Thanh sticky dành cho điện thoại hiển thị tóm tắt bàn & khung giờ
    const mobileBar = screen.getByTestId('mobile-sticky-booking-bar');
    expect(mobileBar).toHaveTextContent('Bàn SV-04 • 4 khách');
    expect(mobileBar).toHaveTextContent('19:00–20:30');

    // Lọc nhanh sang buổi Trưa không có slot -> hiện thông báo & nút quay về Tất cả
    fireEvent.click(screen.getByRole('tab', { name: 'Trưa' }));
    expect(
      screen.getByText(/Không có khung giờ phục vụ trong buổi này/i),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Xem tất cả khung giờ/i }));
    expect(screen.getByTestId('slot-btn-19:00')).toBeInTheDocument();
  });

  it('shows clear Vietnamese validation errors for over-limit note and full slot submission', async () => {
    seedAuthenticatedCustomer();
    vi.spyOn(availabilityApi, 'checkAvailability').mockResolvedValue(
      MOCK_AVAIL_FULL_WITH_SUGGESTIONS,
    );

    renderBookingPage('/booking?date=2026-12-15&time=18:30&guests=4&area_id=1');

    expect(
      await screen.findByTestId('availability-suggestions-box'),
    ).toBeInTheDocument();

    // 1. Nhấn giữ bàn khi khung giờ đang Hết bàn -> thông báo lỗi rõ ràng
    fireEvent.click(screen.getByTestId('confirm-hold-button'));
    expect(
      await screen.findByTestId('booking-validation-error'),
    ).toHaveTextContent(/hiện đã hết bàn phù hợp/i);

    // 2. Nhập lời nhắn vượt quá 500 ký tự -> thông báo lỗi vượt giới hạn
    fireEvent.change(screen.getByLabelText(/Lời nhắn cho nhà hàng/i), {
      target: { value: 'A'.repeat(505) },
    });
    fireEvent.click(screen.getByTestId('confirm-hold-button'));
    expect(
      await screen.findByTestId('booking-validation-error'),
    ).toHaveTextContent(/tối đa 500 ký tự/i);
  });

  it('restores active pending_deposit hold on reload and transitions to expired with rebook CTA (TC-S3-17)', async () => {
    seedAuthenticatedCustomer();
    const activeHoldItem: ReservationActionResponse['reservation'] = {
      id: 202,
      code: 'VP-261215-RESTORE',
      status: 'pending_deposit',
      status_label: 'Chờ cọc',
      user_id: 7,
      customer_name: 'Nguyễn Minh Khang',
      customer_phone: '0901234567',
      customer_email: 'khang@vuonpho.vn',
      table_id: 10,
      table_code: 'SV-04',
      table_capacity: 4,
      area_id: 1,
      area_name: 'Sân vườn',
      guest_count: 4,
      booking_date: '2026-12-15',
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-15T19:00:00+07:00',
      end_at: '2026-12-15T20:30:00+07:00',
      serving_duration_minutes: 90,
      hold_expires_at: new Date(Date.now() + 9 * 60 * 1000).toISOString(),
      remaining_hold_seconds: 540,
      temp_hold_minutes: 10,
      note: 'Bàn gần cây xanh',
      source: 'web',
      total_food_amount: 0,
      deposit_required: 200000,
      deposit_required_formatted: '200.000 VNĐ',
      deposit_paid: 0,
      refund_amount: 0,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    vi.spyOn(reservationsApi, 'fetchMyReservations').mockResolvedValue({
      total: 1,
      items: [activeHoldItem],
    });

    renderBookingPage('/booking?date=2026-12-15&time=19:00&guests=4&area_id=1');

    // Khôi phục banner đếm ngược ở đầu trang và thẻ giữ chỗ trong cột tóm tắt
    const topBanner = await screen.findByTestId('hold-countdown-banner');
    expect(topBanner).toHaveTextContent('VP-261215-RESTORE');
    expect(topBanner).toHaveTextContent('Chờ cọc');
    expect(screen.getByTestId('hold-countdown-timer')).toHaveTextContent(
      /^0[89]:\d{2}$/,
    );
  });
});
