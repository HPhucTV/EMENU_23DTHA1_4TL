import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { MenuPage } from '../pages/MenuPage';
import * as menuApi from '../services/menuApi';
import * as reservationsApi from '../services/reservationsApi';
import type { PublicMenuResponse } from '../types/menu';
import type { ReservationCartResponse } from '../types/reservations';

const MOCK_FULL_MENU: PublicMenuResponse = {
  currency: 'VND',
  timezone: 'Asia/Ho_Chi_Minh',
  selected_category_id: null,
  categories: [
    {
      id: 1,
      name: 'Món chính',
      description: 'Món Việt đậm vị.',
      sort_order: 1,
      dish_count: 1,
      available_count: 1,
      out_of_stock_count: 0,
    },
    {
      id: 2,
      name: 'Hải sản',
      description: 'Hải sản tươi mỗi ngày.',
      sort_order: 2,
      dish_count: 1,
      available_count: 0,
      out_of_stock_count: 1,
    },
  ],
  available_tags: ['Bán chạy', 'Chay', 'Đặc sản', 'Hải sản'],
  applied_filters: {
    q: null,
    category_id: null,
    min_price: null,
    max_price: null,
    tag: null,
    active_filter_count: 0,
  },
  total_dishes: 2,
  available_dishes: 1,
  out_of_stock_dishes: 1,
  items: [
    {
      id: 101,
      code: 'VP-MC01',
      category_id: 1,
      category_name: 'Món chính',
      name: 'Bò cuốn lá lốt nướng than',
      description: 'Thịt bò tươi nướng thơm lá lốt.',
      price_vnd: 185000,
      price_formatted: '185.000 ₫',
      currency: 'VND',
      image_url: 'https://example.com/bo-cuon-la-lot.jpg',
      tags: ['Đặc sản', 'Bán chạy'],
      status: 'available',
      status_label: 'Đang bán',
      can_add_to_order: true,
    },
    {
      id: 102,
      code: 'VP-HS02',
      category_id: 2,
      category_name: 'Hải sản',
      name: 'Tôm càng xanh nướng muối ớt',
      description: 'Tôm càng xanh tươi nướng than hồng.',
      price_vnd: 320000,
      price_formatted: '320.000 ₫',
      currency: 'VND',
      image_url: 'https://example.com/tom-cang.jpg',
      tags: ['Hải sản'],
      status: 'out_of_stock',
      status_label: 'Tạm hết',
      can_add_to_order: false,
    },
  ],
};

function renderMenuPage(initialEntry = '/menu') {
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
          <MenuPage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-09 & US-10 Public Menu Viewing, Search & Filtering (FR-02)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it('allows guest visitors to browse dishes in VND, blocks out-of-stock dishes, and adds available dishes', async () => {
    vi.spyOn(menuApi, 'fetchPublicMenu').mockResolvedValue(MOCK_FULL_MENU);

    renderMenuPage();

    expect(
      await screen.findByText('Bò cuốn lá lốt nướng than'),
    ).toBeInTheDocument();
    expect(screen.getByText('Tôm càng xanh nướng muối ớt')).toBeInTheDocument();

    expect(screen.getByText(/185\.000\s*₫/)).toBeInTheDocument();
    expect(screen.getByText(/320\.000\s*₫/)).toBeInTheDocument();

    const outOfStockCard = screen.getByTestId('dish-card-102');
    const disabledOutButton = outOfStockCard.querySelector('button[disabled]');
    expect(disabledOutButton).not.toBeNull();
    expect(disabledOutButton).toHaveTextContent('Tạm hết');
    expect(disabledOutButton).toBeDisabled();

    fireEvent.click(
      screen.getByRole('button', { name: /\+?\s*Thêm vào đơn/i }),
    );

    await waitFor(() => {
      expect(screen.getByText(/Tạm tính \(1 phần\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/55\.500\s*₫/)).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: /Đăng nhập để đặt bàn/i }),
    ).toBeInTheDocument();
  });

  it('fetches dishes filtered by category, price range, tag and keyword', async () => {
    const fetchSpy = vi
      .spyOn(menuApi, 'fetchPublicMenu')
      .mockImplementation(async (filters) => {
        if (filters?.category_id === 2) {
          return {
            ...MOCK_FULL_MENU,
            selected_category_id: 2,
            total_dishes: 1,
            available_dishes: 0,
            out_of_stock_dishes: 1,
            items: [MOCK_FULL_MENU.items[1]],
          };
        }
        return MOCK_FULL_MENU;
      });

    renderMenuPage();

    expect(
      await screen.findByText('Bò cuốn lá lốt nướng than'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Hải sản/i }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.objectContaining({ category_id: 2 }),
      );
    });

    fireEvent.change(screen.getByLabelText('Khoảng giá'), {
      target: { value: '100_200' },
    });

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          category_id: 2,
          min_price: 100_000,
          max_price: 200_000,
        }),
      );
    });

    fireEvent.click(screen.getByRole('button', { name: 'Đặc sản' }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          tag: 'Đặc sản',
        }),
      );
    });
  });

  it('shows empty state with filter removal suggestions and resets all filters when clicked', async () => {
    const fetchSpy = vi
      .spyOn(menuApi, 'fetchPublicMenu')
      .mockImplementation(async (filters) => {
        if (filters?.q === 'pizza') {
          return {
            ...MOCK_FULL_MENU,
            total_dishes: 0,
            available_dishes: 0,
            out_of_stock_dishes: 0,
            items: [],
            applied_filters: {
              q: 'pizza',
              category_id: null,
              min_price: null,
              max_price: 100_000,
              tag: null,
              active_filter_count: 2,
            },
          };
        }
        return MOCK_FULL_MENU;
      });

    renderMenuPage();

    expect(
      await screen.findByText('Bò cuốn lá lốt nướng than'),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Tìm tên món, nguyên liệu...'), {
      target: { value: 'pizza' },
    });
    fireEvent.change(screen.getByLabelText('Khoảng giá'), {
      target: { value: 'under_100' },
    });

    expect(
      await screen.findByText('Không tìm thấy món phù hợp'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Bỏ từ khóa/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Bỏ lọc khoảng giá/i }),
    ).toBeInTheDocument();

    // Bấm nút xóa tất cả bộ lọc trong khối trạng thái rỗng
    const resetButtons = screen.getAllByRole('button', {
      name: 'Xóa tất cả bộ lọc',
    });
    fireEvent.click(resetButtons[resetButtons.length - 1]);

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenLastCalledWith({
        q: null,
        category_id: null,
        min_price: null,
        max_price: null,
        tag: null,
      });
    });
    expect(
      await screen.findByText('Bò cuốn lá lốt nướng than'),
    ).toBeInTheDocument();
  });
});

function seedLoggedInCustomer() {
  window.localStorage.setItem(
    'emenu_auth_session',
    JSON.stringify({
      accessToken: 'mock-customer-jwt',
      tokenType: 'bearer',
      expiresAt: new Date(Date.now() + 3_600_000).toISOString(),
      redirectPath: '/booking',
      user: {
        id: 12,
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

const BASE_CART_EMPTY: ReservationCartResponse = {
  message: null,
  reservation_id: 50,
  reservation_code: 'VP-261215-ABC123',
  reservation_status: 'pending_deposit',
  status_label: 'Chờ cọc',
  table_code: 'SV-04',
  area_name: 'Sân vườn',
  guest_count: 4,
  booking_date: '2026-12-15',
  start_time: '19:00',
  end_time: '20:30',
  start_at: '2026-12-15T19:00:00+07:00',
  hold_expires_at: new Date(Date.now() + 9 * 60 * 1000).toISOString(),
  remaining_hold_seconds: 540,
  can_edit_items: true,
  edit_locked_reason: null,
  edit_cutoff_at: '2026-12-15T17:00:00+07:00',
  preorder_edit_cutoff_hours: 2,
  max_quantity_per_dish: 20,
  items: [],
  total_item_lines: 0,
  total_quantity: 0,
  subtotal_vnd: 0,
  subtotal_formatted: '0 VNĐ',
  deposit_percent_with_food: 30,
  deposit_min_per_guest_vnd: 50000,
  deposit_required: 200000,
  deposit_required_formatted: '200.000 VNĐ',
  deposit_paid: 0,
  deposit_difference: 200000,
};

const CART_WITH_MC01: ReservationCartResponse = {
  ...BASE_CART_EMPTY,
  message: 'Đã thêm 1 × Bò cuốn lá lốt nướng than vào đơn VP-261215-ABC123.',
  total_item_lines: 1,
  total_quantity: 1,
  subtotal_vnd: 185000,
  subtotal_formatted: '185.000 VNĐ',
  deposit_required: 55500,
  deposit_required_formatted: '55.500 VNĐ',
  deposit_difference: 55500,
  items: [
    {
      id: 901,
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
      note: null,
      created_at: '2026-12-13T14:00:00+07:00',
      updated_at: '2026-12-13T14:00:00+07:00',
    },
  ],
};

describe('US-21 Pre-order Reservation Cart attached to Booking (FR-06)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(menuApi, 'fetchPublicMenu').mockResolvedValue(MOCK_FULL_MENU);
  });

  it('adds dish to reservation cart, edits per-item note, deletes item, and updates subtotal live (TC-S3-24)', async () => {
    seedLoggedInCustomer();
    const freshHoldExpiresAt = new Date(Date.now() + 9 * 60 * 1000).toISOString();
    const freshEmptyCart: ReservationCartResponse = {
      ...BASE_CART_EMPTY,
      hold_expires_at: freshHoldExpiresAt,
    };
    const freshCartWithItem: ReservationCartResponse = {
      ...CART_WITH_MC01,
      hold_expires_at: freshHoldExpiresAt,
    };
    vi.spyOn(reservationsApi, 'fetchReservationCart').mockResolvedValue(
      freshEmptyCart,
    );
    const addSpy = vi
      .spyOn(reservationsApi, 'addReservationCartItem')
      .mockResolvedValue(freshCartWithItem);
    const updateSpy = vi
      .spyOn(reservationsApi, 'updateReservationCartItem')
      .mockResolvedValue({
        ...freshCartWithItem,
        items: [{ ...freshCartWithItem.items[0], note: 'Ít cay' }],
      });
    const deleteSpy = vi
      .spyOn(reservationsApi, 'deleteReservationCartItem')
      .mockResolvedValue(freshEmptyCart);

    renderMenuPage('/menu?reservation_id=50');

    expect(
      await screen.findByTestId('reservation-cart-panel'),
    ).toHaveTextContent('VP-261215-ABC123');
    expect(await screen.findByTestId('menu-hold-countdown-pill')).toHaveTextContent(
      /Giữ bàn còn/i,
    );

    // Thêm món vào đơn
    fireEvent.click(
      screen.getByRole('button', { name: /\+?\s*Thêm vào đơn/i }),
    );
    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith(50, {
        dish_id: 101,
        quantity: 1,
        note: null,
      });
    });

    expect(await screen.findByTestId('cart-subtotal-vnd')).toHaveTextContent(
      /185\.000\s*₫/,
    );

    // Thêm ghi chú riêng cho món
    fireEvent.click(screen.getByRole('button', { name: '+ Ghi chú' }));
    fireEvent.change(
      screen.getByLabelText(/Ghi chú cho Bò cuốn lá lốt nướng than/i),
      { target: { value: 'Ít cay' } },
    );
    fireEvent.click(screen.getByRole('button', { name: 'Lưu' }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(50, 901, { note: 'Ít cay' });
    });
    expect(await screen.findByTestId('cart-item-note-901')).toHaveTextContent(
      'Ghi chú: Ít cay',
    );

    // Xóa món khỏi giỏ -> tạm tính về 0 ₫
    fireEvent.click(
      screen.getByRole('button', { name: /Xóa Bò cuốn lá lốt nướng than/i }),
    );
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith(50, 901);
    });
    expect(await screen.findByTestId('cart-subtotal-vnd')).toHaveTextContent(
      /0\s*₫/,
    );
  });

  it('locks dish editing UI and displays clear warning when past 2-hour cutoff (TC-S3-27)', async () => {
    seedLoggedInCustomer();
    vi.spyOn(reservationsApi, 'fetchReservationCart').mockResolvedValue({
      ...CART_WITH_MC01,
      reservation_status: 'confirmed',
      status_label: 'Đã xác nhận',
      can_edit_items: false,
      edit_locked_reason:
        'Đã quá hạn chót chỉnh sửa món đặt trước (chỉ cho phép trước giờ hẹn tối thiểu 2 giờ).',
    });

    renderMenuPage('/menu?reservation_id=50');

    expect(
      await screen.findByTestId('preorder-edit-locked-banner'),
    ).toHaveTextContent(/quá hạn chót chỉnh sửa món/i);
    expect(
      screen.queryByRole('button', { name: /\+?\s*Thêm vào đơn/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Xóa Bò cuốn lá lốt nướng than/i }),
    ).not.toBeInTheDocument();
  });
});
