import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { MenuPage } from '../pages/MenuPage';
import * as menuApi from '../services/menuApi';
import type { PublicMenuResponse } from '../types/menu';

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

function renderMenuPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={['/menu']}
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
