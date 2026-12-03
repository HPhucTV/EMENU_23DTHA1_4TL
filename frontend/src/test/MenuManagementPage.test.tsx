import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MenuManagementPage } from '../pages/MenuManagementPage';
import * as menuApi from '../services/menuApi';
import type {
  AdminCategoryListResponse,
  AdminDishListResponse,
} from '../types/menu';

const MOCK_ADMIN_CATEGORIES: AdminCategoryListResponse = {
  total: 1,
  active_count: 1,
  deleted_count: 0,
  items: [
    {
      id: 1,
      name: 'Món chính',
      description: 'Món Việt đậm vị.',
      sort_order: 1,
      is_deleted: false,
      active_dish_count: 2,
      total_dish_count: 2,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
  ],
};

const MOCK_ADMIN_DISHES: AdminDishListResponse = {
  currency: 'VND',
  total: 2,
  available_count: 2,
  out_of_stock_count: 0,
  discontinued_count: 0,
  deleted_count: 0,
  items: [
    {
      id: 10,
      code: 'VP-MC01',
      category_id: 1,
      category_name: 'Món chính',
      category_is_deleted: false,
      name: 'Bò cuốn lá lốt',
      description: 'Bò nướng thơm lá lốt.',
      price_vnd: 185000,
      price_formatted: '185.000 ₫',
      currency: 'VND',
      image_url: null,
      tags: ['Đặc sản'],
      status: 'available',
      status_label: 'Đang bán',
      is_deleted: false,
      has_orders: true,
      order_item_count: 3,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
    {
      id: 11,
      code: 'VP-MC02',
      category_id: 1,
      category_name: 'Món chính',
      category_is_deleted: false,
      name: 'Cơm chiên trái thơm',
      description: 'Cơm chiên hạt điều.',
      price_vnd: 125000,
      price_formatted: '125.000 ₫',
      currency: 'VND',
      image_url: null,
      tags: ['Gia đình'],
      status: 'available',
      status_label: 'Đang bán',
      is_deleted: false,
      has_orders: false,
      order_item_count: 0,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
  ],
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <MenuManagementPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-11 MenuManagementPage (FR-03)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(menuApi, 'fetchAdminCategories').mockResolvedValue(
      MOCK_ADMIN_CATEGORIES,
    );
    vi.spyOn(menuApi, 'fetchAdminDishes').mockResolvedValue(MOCK_ADMIN_DISHES);
  });

  it('validates empty dish name, non-positive price, and invalid image file format', async () => {
    const createSpy = vi.spyOn(menuApi, 'createAdminDish');

    renderPage();
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();

    // Submit form trống -> báo lỗi tên & giá
    fireEvent.click(
      screen.getByRole('button', { name: /\+ Thêm món vào thực đơn/i }),
    );
    expect(
      await screen.findAllByText('Tên món ăn không được để trống.'),
    ).not.toHaveLength(0);
    expect(
      screen.getByText('Giá món phải là số nguyên lớn hơn 0 VNĐ.'),
    ).toBeInTheDocument();
    expect(createSpy).not.toHaveBeenCalled();

    // Upload file sai định dạng (.txt)
    const fileInput = screen.getByLabelText(/Hình ảnh món/i);
    const badFile = new File(['hello'], 'menu.txt', { type: 'text/plain' });
    fireEvent.change(fileInput, { target: { files: [badFile] } });

    expect(
      await screen.findAllByText(
        /Hình ảnh không đúng định dạng\. Chỉ chấp nhận JPG, PNG hoặc WebP\./i,
      ),
    ).not.toHaveLength(0);
  });

  it('blocks soft-delete button for ordered dish, allows soft-deleting unused dish, and creates category', async () => {
    const deleteDishSpy = vi
      .spyOn(menuApi, 'softDeleteAdminDish')
      .mockResolvedValue({
        message: "Đã ẩn (xóa mềm) món 'Cơm chiên trái thơm' khỏi thực đơn.",
        dish: { ...MOCK_ADMIN_DISHES.items[1], is_deleted: true },
      });
    const createCatSpy = vi
      .spyOn(menuApi, 'createAdminCategory')
      .mockResolvedValue({
        message: "Đã thêm danh mục 'Tráng miệng' thành công.",
        category: {
          ...MOCK_ADMIN_CATEGORIES.items[0],
          id: 2,
          name: 'Tráng miệng',
        },
      });

    renderPage();
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();

    // Món đã phát sinh đơn -> hiển thị badge và khóa nút xóa
    const orderedRow = screen.getByTestId('admin-dish-row-10');
    expect(orderedRow).toHaveTextContent('Đã có đơn (3)');
    const blockedBtn = orderedRow.querySelector('button[disabled]');
    expect(blockedBtn).toHaveTextContent('Không thể xóa');

    // Món chưa có đơn -> cho phép ẩn (xóa mềm)
    const unusedRow = screen.getByTestId('admin-dish-row-11');
    const hideBtn = Array.from(unusedRow.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Ẩn món'),
    );
    expect(hideBtn).toBeDefined();
    fireEvent.click(hideBtn!);

    await waitFor(() => {
      expect(deleteDishSpy).toHaveBeenCalledWith(11);
    });

    // Chuyển sang tab Danh mục và thêm danh mục mới
    fireEvent.click(screen.getByRole('tab', { name: /Quản lý danh mục/i }));
    fireEvent.change(screen.getByLabelText(/Tên danh mục/i), {
      target: { value: 'Tráng miệng' },
    });
    fireEvent.click(screen.getByRole('button', { name: /\+ Thêm danh mục/i }));

    await waitFor(() => {
      expect(createCatSpy).toHaveBeenCalledWith(
        expect.objectContaining({ name: 'Tráng miệng' }),
      );
    });
  });
});
