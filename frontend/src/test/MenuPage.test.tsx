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

describe('US-09 Public Menu Viewing by Category (FR-02)', () => {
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

    // Giá hiển thị bằng VNĐ
    expect(screen.getByText(/185\.000\s*₫/)).toBeInTheDocument();
    expect(screen.getByText(/320\.000\s*₫/)).toBeInTheDocument();

    // Món tạm hết hiển thị nhãn Tạm hết và nút bị khóa không thể thêm vào đơn
    const outOfStockCard = screen.getByTestId('dish-card-102');
    const disabledOutButton = outOfStockCard.querySelector('button[disabled]');
    expect(disabledOutButton).not.toBeNull();
    expect(disabledOutButton).toHaveTextContent('Tạm hết');
    expect(disabledOutButton).toBeDisabled();

    // Khách vãng lai thêm món đang bán vào khay dự kiến
    const availableCard = screen.getByTestId('dish-card-101');
    const addButton = availableCard.querySelector('button:not([disabled])');
    expect(addButton).not.toBeNull();
    fireEvent.click(
      screen.getByRole('button', { name: /\+?\s*Thêm vào đơn/i }),
    );

    await waitFor(() => {
      expect(screen.getByText(/Tạm tính \(1 phần\)/i)).toBeInTheDocument();
    });
    // Đặt cọc dự kiến 30% của 185.000đ = 55.500 ₫
    expect(screen.getByText(/55\.500\s*₫/)).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: /Đăng nhập để đặt bàn/i }),
    ).toBeInTheDocument();
  });

  it('fetches dishes filtered by category when selecting a category tab', async () => {
    const fetchSpy = vi
      .spyOn(menuApi, 'fetchPublicMenu')
      .mockImplementation(async (categoryId) => {
        if (categoryId === 2) {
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
      expect(fetchSpy).toHaveBeenCalledWith(2);
    });
    expect(
      await screen.findByText('Tôm càng xanh nướng muối ớt'),
    ).toBeInTheDocument();
    expect(
      screen.queryByText('Bò cuốn lá lốt nướng than'),
    ).not.toBeInTheDocument();
  });
});
