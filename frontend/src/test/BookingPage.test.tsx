import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { BookingPage } from '../pages/BookingPage';
import * as availabilityApi from '../services/availabilityApi';
import type { AvailabilityCheckResponse } from '../types/availability';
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
