import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { formatVND } from '../lib/formatters';
import { HomePage } from '../pages/HomePage';
import * as availabilityApi from '../services/availabilityApi';
import * as menuApi from '../services/menuApi';
import * as systemApi from '../services/systemApi';

function BookingLocationProbe() {
  const location = useLocation();
  return <div data-testid="booking-probe">{`${location.pathname}${location.search}`}</div>;
}

describe('HomePage Figma UI & Quick Booking Flow', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('formats Vietnamese currency in VND accurately', () => {
    expect(formatVND(185000)).toContain('185.000');
    expect(formatVND(185000)).toContain('₫');
  });

  it('renders Figma HomePage without Docker/API diagnostic card and submits quick booking search', async () => {
    vi.spyOn(menuApi, 'fetchPublicMenu').mockResolvedValue({
      currency: 'VND',
      timezone: 'Asia/Ho_Chi_Minh',
      selected_category_id: null,
      categories: [
        {
          id: 1,
          name: 'Món chính',
          description: null,
          sort_order: 1,
          dish_count: 1,
          available_count: 1,
          out_of_stock_count: 0,
        },
      ],
      total_dishes: 1,
      available_dishes: 1,
      out_of_stock_dishes: 0,
      available_tags: ['Đặc sản'],
      applied_filters: {
        q: null,
        category_id: null,
        min_price: null,
        max_price: null,
        tag: null,
        active_filter_count: 0,
      },
      items: [
        {
          id: 1,
          code: 'VP-MC01',
          category_id: 1,
          category_name: 'Món chính',
          name: 'Bò cuốn lá lốt',
          description: 'Thơm lừng lá lốt, đậm đà vị Việt.',
          price_vnd: 185000,
          price_formatted: '185.000 ₫',
          currency: 'VND',
          image_url: 'https://images.unsplash.com/photo-1544025162-d76694265947?w=900',
          tags: ['Đặc sản'],
          status: 'available',
          status_label: 'Đang bán',
          can_add_to_order: true,
        },
      ],
    });

    vi.spyOn(availabilityApi, 'fetchPublicAreas').mockResolvedValue({
      total: 3,
      active_count: 3,
      inactive_count: 0,
      items: [
        {
          id: 10,
          code: 'KV-SV',
          name: 'Sân vườn',
          description: 'Khoáng đạt, gần gũi thiên nhiên.',
          sort_order: 1,
          is_active: true,
          active_table_count: 8,
          total_table_count: 8,
          total_capacity: 36,
          future_reservation_count: 0,
          created_at: '2026-12-01T10:00:00+07:00',
          updated_at: '2026-12-01T10:00:00+07:00',
        },
        {
          id: 11,
          code: 'KV-TT',
          name: 'Tầng trệt',
          description: 'Ấm cúng cho những bữa ăn sum họp.',
          sort_order: 2,
          is_active: true,
          active_table_count: 7,
          total_table_count: 7,
          total_capacity: 34,
          future_reservation_count: 0,
          created_at: '2026-12-01T10:00:00+07:00',
          updated_at: '2026-12-01T10:00:00+07:00',
        },
        {
          id: 12,
          code: 'KV-VIP',
          name: 'Phòng riêng VIP',
          description: 'Riêng tư cho cuộc hẹn đặc biệt.',
          sort_order: 3,
          is_active: true,
          active_table_count: 4,
          total_table_count: 4,
          total_capacity: 40,
          future_reservation_count: 0,
          created_at: '2026-12-01T10:00:00+07:00',
          updated_at: '2026-12-01T10:00:00+07:00',
        },
      ],
    });

    vi.spyOn(systemApi, 'fetchRestaurantOverview').mockResolvedValue({
      restaurant_name: 'Nhà hàng Ẩm thực Vườn Phố',
      tagline: 'Một chốn xanh, vạn vị thân quen.',
      city: 'TP. Hồ Chí Minh',
      timezone: 'Asia/Ho_Chi_Minh (GMT+7)',
      currency: 'VND',
      server_time_gmt7: '2026-12-20T12:00:00+07:00',
      database: {
        status: 'connected',
        dialect: 'postgresql',
        latency_ms: 1.5,
        detail: 'Kết nối cơ sở dữ liệu sẵn sàng.',
      },
      areas: [],
      signature_dishes: [],
      booking_rules: {
        slot_step_minutes: 30,
        dining_duration_minutes: 90,
        hold_minutes: 10,
        min_advance_hours: 2,
        max_advance_days: 30,
        default_deposit_percent: 30,
      },
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter
          initialEntries={['/']}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/booking" element={<BookingLocationProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Ẩn hoàn toàn khung Docker/API kỹ thuật US-01 trên trang chủ
    expect(screen.queryByText(/FastAPI 200 OK/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Trạng thái nền tảng/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Mở Swagger/i)).not.toBeInTheDocument();

    // Đủ các khối chuẩn Figma 01_trang_chu.png
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();
    expect(screen.getByText('Những hương vị muốn sẻ chia')).toBeInTheDocument();
    expect(screen.getByText('Một bàn ngon, chỉ ba bước')).toBeInTheDocument();
    expect(screen.getByText('Chưa biết ăn gì? Cứ hỏi mình.')).toBeInTheDocument();

    // Thanh tìm bàn nhanh chuyển đúng query params sang /booking
    fireEvent.change(screen.getByLabelText('Giờ đến'), {
      target: { value: '19:30' },
    });
    fireEvent.change(screen.getByLabelText('Số khách'), {
      target: { value: '6' },
    });
    fireEvent.change(screen.getByLabelText('Khu vực'), {
      target: { value: '10' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Tìm bàn trống/i }));

    const probe = await screen.findByTestId('booking-probe');
    expect(probe.textContent).toContain('/booking?');
    expect(probe.textContent).toContain('time=19%3A30');
    expect(probe.textContent).toContain('guests=6');
    expect(probe.textContent).toContain('area_id=10');
  });
});
