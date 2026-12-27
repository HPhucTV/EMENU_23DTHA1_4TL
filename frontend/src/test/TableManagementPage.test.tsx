import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { TableManagementPage } from '../pages/TableManagementPage';
import * as tablesApi from '../services/tablesApi';
import type { UserRole } from '../types/auth';
import type {
  AreaLayoutResponse,
  AreaListResponse,
  TableListResponse,
  TableStatusMapResponse,
} from '../types/tables';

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
      active_table_count: 2,
      total_table_count: 2,
      total_capacity: 10,
      future_reservation_count: 1,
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
      active_table_count: 0,
      total_table_count: 0,
      total_capacity: 0,
      future_reservation_count: 0,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
  ],
};

const MOCK_TABLES: TableListResponse = {
  total: 2,
  active_count: 1,
  inactive_count: 1,
  deleted_count: 0,
  combinable_count: 1,
  total_active_capacity: 4,
  items: [
    {
      id: 101,
      area_id: 1,
      area_name: 'Sân vườn',
      area_is_active: true,
      code: 'SV-01',
      capacity: 4,
      can_combine: true,
      pos_x: 80,
      pos_y: 80,
      status: 'active',
      status_label: 'Đang hoạt động',
      is_deleted: false,
      can_accept_new_orders: true,
      future_reservation_count: 1,
      has_future_reservations: true,
      total_reservation_count: 1,
      has_any_reservations: true,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
    {
      id: 102,
      area_id: 1,
      area_name: 'Sân vườn',
      area_is_active: true,
      code: 'SV-06',
      capacity: 6,
      can_combine: false,
      pos_x: 320,
      pos_y: 80,
      status: 'inactive',
      status_label: 'Ngưng sử dụng',
      is_deleted: false,
      can_accept_new_orders: false,
      future_reservation_count: 0,
      has_future_reservations: false,
      total_reservation_count: 0,
      has_any_reservations: false,
      created_at: '2026-12-03T10:00:00+07:00',
      updated_at: '2026-12-03T10:00:00+07:00',
    },
  ],
};

const MOCK_AREA_LAYOUT: AreaLayoutResponse = {
  area_id: 1,
  area_name: 'Sân vườn',
  area_code: 'SV',
  total_tables: 2,
  items: MOCK_TABLES.items,
};

const MOCK_STATUS_MAP: TableStatusMapResponse = {
  date: '2026-12-17',
  start_time: '19:00',
  end_time: '20:30',
  start_at: '2026-12-17T19:00:00+07:00',
  end_at: '2026-12-17T20:30:00+07:00',
  serving_duration_minutes: 90,
  slot_step_minutes: 30,
  timezone: 'Asia/Ho_Chi_Minh',
  checked_at: '2026-12-17T18:50:00+07:00',
  area_id: 1,
  area_name: 'Sân vườn',
  area_code: 'SV',
  total_tables: 2,
  counts: {
    available: 1,
    holding: 0,
    booked: 0,
    occupied: 0,
    inactive: 1,
  },
  time_slots: [
    { start_time: '18:00', end_time: '19:30', label: '18:00–19:30' },
    { start_time: '19:00', end_time: '20:30', label: '19:00–20:30' },
    { start_time: '20:30', end_time: '22:00', label: '20:30–22:00' },
  ],
  items: [
    {
      ...MOCK_TABLES.items[0],
      operational_status: 'available',
      operational_status_label: 'Trống',
      current_reservation: null,
      day_reservation_count: 1,
    },
    {
      ...MOCK_TABLES.items[1],
      operational_status: 'inactive',
      operational_status_label: 'Ngưng sử dụng',
      current_reservation: null,
      day_reservation_count: 0,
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
        full_name: role === 'manager' ? 'Quản lý Vườn Phố' : 'Nhân viên Lễ tân',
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
          <TableManagementPage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-13 & US-14 TableManagementPage & Visual Floor Map (FR-04)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(tablesApi, 'fetchAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(tablesApi, 'fetchTables').mockResolvedValue(MOCK_TABLES);
    vi.spyOn(tablesApi, 'fetchAreaLayout').mockResolvedValue(MOCK_AREA_LAYOUT);
    vi.spyOn(tablesApi, 'fetchTableStatusMap').mockResolvedValue(MOCK_STATUS_MAP);
  });

  it('validates table form, blocks deactivate/delete on table with future reservations, and creates table & area', async () => {
    const createTableSpy = vi
      .spyOn(tablesApi, 'createTable')
      .mockResolvedValue({
        message: "Đã thêm bàn 'SV-07' (4 chỗ) vào khu vực 'Sân vườn'.",
        table: {
          ...MOCK_TABLES.items[1],
          id: 103,
          code: 'SV-07',
          status: 'active',
        },
      });
    const createAreaSpy = vi.spyOn(tablesApi, 'createArea').mockResolvedValue({
      message: "Đã tạo khu vực 'Tầng 2' thành công.",
      area: { ...MOCK_AREAS.items[1], id: 3, name: 'Tầng 2', code: 'T2' },
    });

    renderPage('manager');
    fireEvent.click(screen.getByRole('tab', { name: /Danh sách bàn/i }));

    const futureRow = await screen.findByTestId('table-row-101');
    expect(futureRow).toHaveTextContent('Có 1 đơn tương lai');
    const deactivateBtn = Array.from(futureRow.querySelectorAll('button')).find(
      (b) => b.textContent === 'Ngưng sử dụng',
    );
    expect(deactivateBtn).toBeDisabled();

    const inactiveRow = screen.getByTestId('table-row-102');
    expect(inactiveRow).toHaveTextContent('Không nhận đơn đặt chỗ mới');

    fireEvent.click(screen.getByRole('button', { name: /\+ Thêm bàn mới/i }));
    expect(
      await screen.findAllByText('Mã bàn không được để trống.'),
    ).not.toHaveLength(0);
    expect(createTableSpy).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Mã bàn/i), {
      target: { value: 'sv-07' },
    });
    fireEvent.click(screen.getByRole('button', { name: /\+ Thêm bàn mới/i }));
    await waitFor(() => {
      expect(createTableSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          code: 'SV-07',
          capacity: 4,
          area_id: 1,
        }),
      );
    });

    fireEvent.click(screen.getByRole('tab', { name: /Khu vực/i }));
    fireEvent.change(screen.getByLabelText(/Tên khu vực/i), {
      target: { value: 'Tầng 2' },
    });
    fireEvent.click(screen.getByRole('button', { name: /\+ Tạo khu vực/i }));
    await waitFor(() => {
      expect(createAreaSpy).toHaveBeenCalledWith(
        expect.objectContaining({ name: 'Tầng 2' }),
      );
    });
  });

  it('allows manager to reposition tables on the visual floor map and save layout', async () => {
    const saveLayoutSpy = vi
      .spyOn(tablesApi, 'updateAreaLayout')
      .mockResolvedValue({
        message: "Đã lưu vị trí sơ đồ cho 2 bàn tại khu vực 'Sân vườn'.",
        area_id: 1,
        area_name: 'Sân vườn',
        updated_count: 2,
        items: MOCK_TABLES.items,
      });

    renderPage('manager');

    // Mặc định mở tab Sơ đồ trực quan
    const tableCard = await screen.findByTestId('floor-table-101');
    expect(tableCard).toBeInTheDocument();

    // Bật chế độ chỉnh sửa sơ đồ
    fireEvent.click(screen.getByRole('button', { name: 'Chỉnh sửa sơ đồ' }));
    expect(screen.getByText(/Đang ở chế độ kéo thả/i)).toBeInTheDocument();

    // Di chuyển bàn SV-01 sang phải 20px bằng phím mũi tên + tinh chỉnh tọa độ Y
    fireEvent.keyDown(tableCard, { key: 'ArrowRight', shiftKey: true });
    fireEvent.change(screen.getByLabelText('Tọa độ Y'), {
      target: { value: '150' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Lưu vị trí/i }));

    await waitFor(() => {
      expect(saveLayoutSpy).toHaveBeenCalledWith(
        1,
        expect.arrayContaining([
          expect.objectContaining({ table_id: 101, pos_x: 100, pos_y: 150 }),
          expect.objectContaining({ table_id: 102, pos_x: 320, pos_y: 80 }),
        ]),
      );
    });
  });

  it('restricts staff role to read-only floor map and read-only table list', async () => {
    renderPage('staff');

    // Trên sơ đồ bàn trực quan: Nhân viên chỉ xem, không có nút chỉnh sửa
    expect(await screen.findByTestId('floor-table-101')).toBeInTheDocument();
    expect(screen.getByTestId('floor-readonly-badge')).toHaveTextContent(
      'Chế độ chỉ xem (Nhân viên)',
    );
    expect(
      screen.queryByRole('button', { name: 'Chỉnh sửa sơ đồ' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Lưu vị trí/i }),
    ).not.toBeInTheDocument();

    // Chuyển tab Danh sách bàn: vẫn chỉ xem
    fireEvent.click(screen.getByRole('tab', { name: /Danh sách bàn/i }));
    expect(await screen.findByTestId('table-row-101')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /\+ Thêm bàn mới/i }),
    ).not.toBeInTheDocument();
  });
});

describe('US-23 Table Status Map by Date & Time (FR-04)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(tablesApi, 'fetchAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(tablesApi, 'fetchTables').mockResolvedValue(MOCK_TABLES);
  });

  it('displays all 5 operational statuses, reservation details on click, and refetches when changing date/time', async () => {
    const fiveStatusMap: TableStatusMapResponse = {
      ...MOCK_STATUS_MAP,
      total_tables: 5,
      counts: {
        available: 1,
        holding: 1,
        booked: 1,
        occupied: 1,
        inactive: 1,
      },
      items: [
        {
          ...MOCK_TABLES.items[0],
          id: 201,
          code: 'SV-01',
          operational_status: 'available',
          operational_status_label: 'Trống',
          current_reservation: null,
          day_reservation_count: 0,
        },
        {
          ...MOCK_TABLES.items[0],
          id: 202,
          code: 'SV-02',
          operational_status: 'holding',
          operational_status_label: 'Đang giữ',
          current_reservation: {
            id: 1,
            code: 'VP-261217-HOLD',
            status: 'pending_deposit',
            status_label: 'Chờ cọc',
            customer_name: 'Trần Minh Anh',
            customer_phone: '0901112222',
            guest_count: 4,
            start_time: '19:00',
            end_time: '20:30',
            start_at: '2026-12-17T19:00:00+07:00',
            end_at: '2026-12-17T20:30:00+07:00',
            hold_expires_at: '2026-12-17T19:00:00+07:00',
            remaining_hold_seconds: 420,
            deposit_required: 200000,
            deposit_paid: 0,
            deposit_status_label: 'Chờ cọc 200.000 VNĐ',
            note: null,
          },
          day_reservation_count: 1,
        },
        {
          ...MOCK_TABLES.items[0],
          id: 203,
          code: 'SV-03',
          operational_status: 'booked',
          operational_status_label: 'Đã đặt',
          current_reservation: {
            id: 2,
            code: 'VP-261217-BOOK',
            status: 'confirmed',
            status_label: 'Đã xác nhận',
            customer_name: 'Nguyễn Hoàng Nam',
            customer_phone: '0903334444',
            guest_count: 4,
            start_time: '19:00',
            end_time: '20:30',
            start_at: '2026-12-17T19:00:00+07:00',
            end_at: '2026-12-17T20:30:00+07:00',
            hold_expires_at: null,
            remaining_hold_seconds: 0,
            deposit_required: 165000,
            deposit_paid: 165000,
            deposit_status_label: 'Đã nhận 165.000 VNĐ',
            note: 'Sinh nhật bé',
          },
          day_reservation_count: 1,
        },
        {
          ...MOCK_TABLES.items[0],
          id: 204,
          code: 'SV-04',
          operational_status: 'occupied',
          operational_status_label: 'Đang phục vụ',
          current_reservation: {
            id: 3,
            code: 'VP-261217-OCC',
            status: 'checked_in',
            status_label: 'Đã đến',
            customer_name: 'Lê Thu Trang',
            customer_phone: '0905556666',
            guest_count: 2,
            start_time: '19:00',
            end_time: '20:30',
            start_at: '2026-12-17T19:00:00+07:00',
            end_at: '2026-12-17T20:30:00+07:00',
            hold_expires_at: null,
            remaining_hold_seconds: 0,
            deposit_required: 100000,
            deposit_paid: 100000,
            deposit_status_label: 'Đã nhận 100.000 VNĐ',
            note: null,
          },
          day_reservation_count: 1,
        },
        {
          ...MOCK_TABLES.items[1],
          id: 205,
          code: 'SV-05',
          operational_status: 'inactive',
          operational_status_label: 'Ngưng sử dụng',
          current_reservation: null,
          day_reservation_count: 0,
        },
      ],
    };

    const statusSpy = vi
      .spyOn(tablesApi, 'fetchTableStatusMap')
      .mockResolvedValue(fiveStatusMap);

    renderPage('staff');

    // Chờ dữ liệu 5 trạng thái bàn tải xong rồi kiểm tra chú giải
    expect(await screen.findByTestId('floor-table-201')).toBeInTheDocument();
    expect(screen.getByTestId('status-legend-available')).toHaveTextContent('Trống · 1');
    expect(screen.getByTestId('status-legend-holding')).toHaveTextContent('Đang giữ · 1');
    expect(screen.getByTestId('status-legend-booked')).toHaveTextContent('Đã đặt · 1');
    expect(screen.getByTestId('status-legend-occupied')).toHaveTextContent('Đang phục vụ · 1');
    expect(screen.getByTestId('status-legend-inactive')).toHaveTextContent('Ngưng sử dụng · 1');

    // Nhấn vào bàn SV-03 (Đã đặt) -> hiện chi tiết đơn đặt chỗ ở cột phải
    fireEvent.click(screen.getByTestId('floor-table-203'));
    const detailPanel = screen.getByTestId('floor-table-detail-panel');
    expect(detailPanel).toHaveTextContent('VP-261217-BOOK');
    expect(detailPanel).toHaveTextContent('Nguyễn Hoàng Nam');
    expect(detailPanel).toHaveTextContent('Đã nhận 165.000 VNĐ');
    expect(detailPanel).toHaveTextContent('Sinh nhật bé');

    // Đổi ngày và khung giờ -> gọi lại API fetchTableStatusMap tương ứng
    fireEvent.change(screen.getByTestId('floor-date-input'), {
      target: { value: '2026-12-20' },
    });
    fireEvent.change(screen.getByTestId('floor-time-select'), {
      target: { value: '20:30' },
    });

    await waitFor(() => {
      expect(statusSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          area_id: 1,
          date: '2026-12-20',
          time: '20:30',
        }),
      );
    });
  });
});
