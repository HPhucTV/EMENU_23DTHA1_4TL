import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { MenuManagementPage } from '../pages/MenuManagementPage';
import * as menuApi from '../services/menuApi';
import type { UserRole } from '../types/auth';
import type {
  AdminCategoryListResponse,
  AdminDishListResponse,
  DishPriceHistoryListResponse,
} from '../types/menu';

const AUTH_STORAGE_KEY = 'emenu_auth_session';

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

const MOCK_PRICE_HISTORY: DishPriceHistoryListResponse = {
  currency: 'VND',
  total: 1,
  items: [
    {
      id: 501,
      dish_id: 10,
      dish_name: 'Bò cuốn lá lốt',
      dish_code: 'VP-MC01',
      old_price_vnd: 175000,
      old_price_formatted: '175.000 ₫',
      new_price_vnd: 185000,
      new_price_formatted: '185.000 ₫',
      price_diff_vnd: 10000,
      changed_by_id: 1,
      changed_by_name: 'Quản lý Vườn Phố',
      changed_by_role: 'manager',
      changed_at: '2026-12-03T11:30:00+07:00',
    },
  ],
};

function renderPage(role: UserRole = 'manager') {
  window.localStorage.setItem(
    AUTH_STORAGE_KEY,
    JSON.stringify({
      accessToken: 'mock-token',
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      redirectPath: role === 'manager' ? '/ops' : '/ops/reservations',
      user: {
        id: role === 'manager' ? 1 : 2,
        full_name: role === 'manager' ? 'Quản lý Vườn Phố' : 'Nhân viên Bếp',
        email: role === 'manager' ? 'manager@vuonpho.vn' : 'staff@vuonpho.vn',
        phone: '0901234567',
        role,
        is_active: true,
        email_verified: true,
      },
    }),
  );

  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <MenuManagementPage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-11 & US-12 MenuManagementPage (FR-03)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(menuApi, 'fetchAdminCategories').mockResolvedValue(
      MOCK_ADMIN_CATEGORIES,
    );
    vi.spyOn(menuApi, 'fetchAdminDishes').mockResolvedValue(MOCK_ADMIN_DISHES);
  });

  it('validates empty dish name, non-positive price, and invalid image file format', async () => {
    const createSpy = vi.spyOn(menuApi, 'createAdminDish');

    renderPage('manager');
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();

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

    renderPage('manager');
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();

    const orderedRow = screen.getByTestId('admin-dish-row-10');
    expect(orderedRow).toHaveTextContent('Đã có đơn (3)');
    const blockedBtn = Array.from(orderedRow.querySelectorAll('button')).find(
      (b) => b.textContent?.includes('Không thể xóa'),
    );
    expect(blockedBtn).toBeDisabled();

    const unusedRow = screen.getByTestId('admin-dish-row-11');
    const hideBtn = Array.from(unusedRow.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Ẩn món'),
    );
    expect(hideBtn).toBeDefined();
    fireEvent.click(hideBtn!);

    await waitFor(() => {
      expect(deleteDishSpy).toHaveBeenCalledWith(11);
    });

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

  it('allows manager to switch dish statuses and inspect/update price history', async () => {
    const statusSpy = vi
      .spyOn(menuApi, 'updateAdminDishStatus')
      .mockResolvedValue({
        message: "Đã cập nhật tình trạng món 'Bò cuốn lá lốt' thành 'Tạm hết'.",
        dish: {
          ...MOCK_ADMIN_DISHES.items[0],
          status: 'out_of_stock',
          status_label: 'Tạm hết',
        },
      });
    vi.spyOn(menuApi, 'fetchDishPriceHistory').mockResolvedValue(
      MOCK_PRICE_HISTORY,
    );
    const priceSpy = vi
      .spyOn(menuApi, 'updateAdminDishPrice')
      .mockResolvedValue({
        message: "Đã cập nhật giá món 'Bò cuốn lá lốt' thành 199.000 ₫.",
        dish: {
          ...MOCK_ADMIN_DISHES.items[0],
          price_vnd: 199000,
          price_formatted: '199.000 ₫',
        },
      });

    renderPage('manager');
    expect(await screen.findByText('Bò cuốn lá lốt')).toBeInTheDocument();

    const row = await screen.findByTestId('admin-dish-row-10');
    const outBtn = Array.from(row.querySelectorAll('button')).find(
      (b) => b.textContent === 'Tạm hết',
    );
    expect(outBtn).toBeDefined();
    fireEvent.click(outBtn!);

    await waitFor(() => {
      expect(statusSpy).toHaveBeenCalledWith(10, 'out_of_stock');
    });

    // Mở Modal Lịch sử giá và cập nhật nhanh giá mới
    const historyBtn = Array.from(row.querySelectorAll('button')).find(
      (b) => b.textContent === 'Lịch sử giá',
    );
    fireEvent.click(historyBtn!);

    expect(await screen.findByText('Quản lý Vườn Phố')).toBeInTheDocument();
    expect(screen.getByText(/175\.000\s*₫/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Cập nhật nhanh giá mới/i), {
      target: { value: '199000' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Cập nhật giá' }));

    await waitFor(() => {
      expect(priceSpy).toHaveBeenCalledWith(10, 199000);
    });
  });

  it('restricts staff role to only toggling available/out_of_stock without discontinued or CRUD forms', async () => {
    const statusSpy = vi
      .spyOn(menuApi, 'updateAdminDishStatus')
      .mockResolvedValue({
        message: "Đã cập nhật tình trạng món 'Bò cuốn lá lốt' thành 'Tạm hết'.",
        dish: {
          ...MOCK_ADMIN_DISHES.items[0],
          status: 'out_of_stock',
          status_label: 'Tạm hết',
        },
      });

    renderPage('staff');
    expect(
      await screen.findByText('Cập nhật tình trạng món ăn'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /\+ Thêm món vào thực đơn/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('tab', { name: /Quản lý danh mục/i }),
    ).not.toBeInTheDocument();

    const row = await screen.findByTestId('admin-dish-row-10');
    expect(row).not.toHaveTextContent('Ngừng bán');
    const outBtn = Array.from(row.querySelectorAll('button')).find(
      (b) => b.textContent === 'Tạm hết',
    );
    fireEvent.click(outBtn!);

    await waitFor(() => {
      expect(statusSpy).toHaveBeenCalledWith(10, 'out_of_stock');
    });
  });
});
