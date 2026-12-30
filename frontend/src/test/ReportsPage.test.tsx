import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RoleProtectedRoute } from '../components/RoleProtectedRoute';
import { AuthProvider } from '../context/AuthContext';
import { ReportsPage } from '../pages/ReportsPage';
import * as reportsApi from '../services/reportsApi';
import * as tablesApi from '../services/tablesApi';
import type { UserRole } from '../types/auth';
import type { OperationalReportResponse } from '../types/reports';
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
      description: null,
      sort_order: 1,
      is_active: true,
      active_table_count: 5,
      total_table_count: 5,
      total_capacity: 20,
      future_reservation_count: 2,
      created_at: '2026-12-01T10:00:00+07:00',
      updated_at: '2026-12-01T10:00:00+07:00',
    },
    {
      id: 2,
      code: 'VIP',
      name: 'Phòng VIP',
      description: null,
      sort_order: 2,
      is_active: true,
      active_table_count: 3,
      total_table_count: 3,
      total_capacity: 24,
      future_reservation_count: 1,
      created_at: '2026-12-01T10:00:00+07:00',
      updated_at: '2026-12-01T10:00:00+07:00',
    },
  ],
};

const MOCK_REPORT: OperationalReportResponse = {
  generated_at: '2026-12-30T10:15:00+07:00',
  timezone: 'Asia/Ho_Chi_Minh',
  date_from: '2026-12-01',
  date_to: '2026-12-30',
  days_count: 30,
  group_by: 'day',
  area_id: null,
  area_name: null,
  source: null,
  opening_hour: '10:00',
  closing_hour: '22:00',
  has_data: true,
  empty_message: null,
  summary: {
    total_reservations: 20,
    total_guests: 82,
    completed_count: 11,
    cancelled_count: 3,
    cancellation_rate_percent: 15.0,
    no_show_count: 2,
    no_show_denominator: 14,
    no_show_rate_percent: 14.3,
    deposit_collected_vnd: 4_800_000,
    deposit_collected_formatted: '4.800.000 VNĐ',
    successful_deposit_count: 18,
    refund_total_vnd: 650_000,
    refund_total_formatted: '650.000 VNĐ',
    refund_completed_vnd: 450_000,
    refund_completed_formatted: '450.000 VNĐ',
    refund_pending_vnd: 200_000,
    refund_pending_formatted: '200.000 VNĐ',
    refund_count: 3,
    net_deposit_vnd: 4_150_000,
    net_deposit_formatted: '4.150.000 VNĐ',
    total_food_preorder_vnd: 9_600_000,
    total_food_preorder_formatted: '9.600.000 VNĐ',
    off_hours_count: 7,
    in_hours_count: 13,
    off_hours_rate_percent: 35.0,
  },
  status_breakdown: [
    {
      status: 'pending_deposit',
      status_label: 'Chờ cọc',
      count: 1,
      percentage: 5.0,
      deposit_collected_vnd: 0,
      deposit_collected_formatted: '0 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
    {
      status: 'confirmed',
      status_label: 'Đã xác nhận',
      count: 2,
      percentage: 10.0,
      deposit_collected_vnd: 500_000,
      deposit_collected_formatted: '500.000 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
    {
      status: 'checked_in',
      status_label: 'Đã đến',
      count: 1,
      percentage: 5.0,
      deposit_collected_vnd: 200_000,
      deposit_collected_formatted: '200.000 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
    {
      status: 'completed',
      status_label: 'Hoàn thành',
      count: 11,
      percentage: 55.0,
      deposit_collected_vnd: 2_900_000,
      deposit_collected_formatted: '2.900.000 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
    {
      status: 'cancelled',
      status_label: 'Đã hủy',
      count: 3,
      percentage: 15.0,
      deposit_collected_vnd: 800_000,
      deposit_collected_formatted: '800.000 VNĐ',
      refund_total_vnd: 650_000,
      refund_total_formatted: '650.000 VNĐ',
    },
    {
      status: 'no_show',
      status_label: 'Không đến',
      count: 2,
      percentage: 10.0,
      deposit_collected_vnd: 400_000,
      deposit_collected_formatted: '400.000 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
    {
      status: 'expired',
      status_label: 'Hết hạn',
      count: 0,
      percentage: 0.0,
      deposit_collected_vnd: 0,
      deposit_collected_formatted: '0 VNĐ',
      refund_total_vnd: 0,
      refund_total_formatted: '0 VNĐ',
    },
  ],
  source_breakdown: [
    {
      source: 'web',
      source_label: 'Website',
      total_count: 13,
      in_hours_count: 9,
      off_hours_count: 4,
      off_hours_rate_percent: 30.8,
    },
    {
      source: 'chat',
      source_label: 'Trợ lý AI',
      total_count: 5,
      in_hours_count: 2,
      off_hours_count: 3,
      off_hours_rate_percent: 60.0,
    },
    {
      source: 'phone',
      source_label: 'Điện thoại',
      total_count: 2,
      in_hours_count: 2,
      off_hours_count: 0,
      off_hours_rate_percent: 0.0,
    },
  ],
  time_series: [
    {
      period_key: '2026-12-28',
      period_label: '28/12',
      start_date: '2026-12-28',
      end_date: '2026-12-28',
      total_reservations: 12,
      confirmed_count: 1,
      checked_in_count: 0,
      completed_count: 7,
      cancelled_count: 2,
      no_show_count: 1,
      expired_count: 0,
      pending_deposit_count: 1,
      off_hours_count: 4,
      cancellation_rate_percent: 16.7,
      no_show_rate_percent: 12.5,
      deposit_collected_vnd: 2_800_000,
      deposit_collected_formatted: '2.800.000 VNĐ',
      refund_total_vnd: 450_000,
      refund_total_formatted: '450.000 VNĐ',
      net_deposit_vnd: 2_350_000,
      net_deposit_formatted: '2.350.000 VNĐ',
    },
    {
      period_key: '2026-12-29',
      period_label: '29/12',
      start_date: '2026-12-29',
      end_date: '2026-12-29',
      total_reservations: 8,
      confirmed_count: 1,
      checked_in_count: 1,
      completed_count: 4,
      cancelled_count: 1,
      no_show_count: 1,
      expired_count: 0,
      pending_deposit_count: 0,
      off_hours_count: 3,
      cancellation_rate_percent: 12.5,
      no_show_rate_percent: 16.7,
      deposit_collected_vnd: 2_000_000,
      deposit_collected_formatted: '2.000.000 VNĐ',
      refund_total_vnd: 200_000,
      refund_total_formatted: '200.000 VNĐ',
      net_deposit_vnd: 1_800_000,
      net_deposit_formatted: '1.800.000 VNĐ',
    },
  ],
};

function seedSession(role: UserRole) {
  localStorage.setItem(
    AUTH_STORAGE_KEY,
    JSON.stringify({
      accessToken: 'mock-report-token',
      expiresAt: new Date(Date.now() + 3600 * 1000).toISOString(),
      redirectPath: role === 'manager' ? '/ops/reports' : '/',
      user: {
        id: role === 'manager' ? 1 : role === 'staff' ? 2 : 3,
        full_name: role === 'manager' ? 'Quản lý Vườn Phố' : 'Nhân viên',
        email: `${role}@vuonpho.vn`,
        phone: '0903600009',
        role,
        is_active: true,
        email_verified: true,
        created_at: '2026-12-01T10:00:00+07:00',
      },
    }),
  );
}

function renderReportsPage(role: UserRole) {
  seedSession(role);
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={['/ops/reports']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route
              path="/ops/reports"
              element={
                <RoleProtectedRoute allowedRoles={['manager']}>
                  <ReportsPage />
                </RoleProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-36 ReportsPage — Báo cáo vận hành & doanh thu cọc (FR-12)', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(tablesApi, 'fetchAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(reportsApi, 'fetchOperationalReport').mockResolvedValue(
      MOCK_REPORT,
    );
  });

  it('renders KPIs, all 3 SVG charts, and all 3 breakdown tables for Manager', async () => {
    renderReportsPage('manager');

    expect(
      await screen.findByRole('heading', { name: 'Báo cáo thống kê vận hành' }),
    ).toBeInTheDocument();

    expect(await screen.findByTestId('kpi-report-total')).toHaveTextContent(
      '20',
    );
    expect(screen.getByTestId('kpi-report-cancel-rate')).toHaveTextContent(
      '15%',
    );
    expect(screen.getByTestId('kpi-report-noshow-rate')).toHaveTextContent(
      '14.3%',
    );
    expect(screen.getByTestId('kpi-report-net-deposit')).toHaveTextContent(
      /4\.150\.000/,
    );
    expect(screen.getByTestId('kpi-report-off-hours')).toHaveTextContent('7');

    // Biểu đồ trực quan (Donut trạng thái, Cột cọc/hoàn cọc, Xu hướng theo kỳ)
    expect(screen.getByTestId('chart-status-donut')).toBeInTheDocument();
    expect(screen.getByTestId('chart-deposit-revenue')).toBeInTheDocument();
    expect(screen.getByTestId('chart-reservation-trend')).toBeInTheDocument();

    // Bảng số liệu chi tiết
    expect(screen.getByTestId('table-status-breakdown')).toHaveTextContent(
      'Hoàn thành',
    );
    expect(screen.getByTestId('table-source-breakdown')).toHaveTextContent(
      'Trợ lý AI',
    );
    expect(screen.getByTestId('table-period-series')).toHaveTextContent('28/12');
  });

  it('filters by date range/area/source, validates > 1 year range, and displays empty state', async () => {
    const fetchSpy = vi
      .spyOn(reportsApi, 'fetchOperationalReport')
      .mockResolvedValue(MOCK_REPORT);

    renderReportsPage('manager');
    await screen.findByTestId('kpi-report-total');

    // Thay đổi khu vực và nguồn đặt
    fireEvent.change(screen.getByLabelText('Khu vực'), {
      target: { value: '2' },
    });
    fireEvent.change(screen.getByLabelText('Nguồn đặt chỗ'), {
      target: { value: 'chat' },
    });

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({
          area_id: 2,
          source: 'chat',
        }),
      );
    });

    // Khoảng > 1 năm -> hiển thị cảnh báo yêu cầu thu hẹp
    const callsBeforeWide = fetchSpy.mock.calls.length;
    fireEvent.change(screen.getByLabelText('Từ ngày'), {
      target: { value: '2024-01-01' },
    });
    expect(
      await screen.findByTestId('reports-range-error'),
    ).toHaveTextContent(/tối đa là 1 năm/i);
    expect(fetchSpy.mock.calls.length).toBe(callsBeforeWide);

    // Chuyển sang khoảng rỗng -> hiển thị trạng thái không có dữ liệu
    fetchSpy.mockResolvedValue({
      ...MOCK_REPORT,
      has_data: false,
      empty_message: 'Không có dữ liệu đơn đặt chỗ từ 01/01/2026 đến 07/01/2026 (GMT+7).',
      summary: {
        ...MOCK_REPORT.summary,
        total_reservations: 0,
        cancelled_count: 0,
        cancellation_rate_percent: 0,
        no_show_count: 0,
        no_show_denominator: 0,
        no_show_rate_percent: 0,
        deposit_collected_vnd: 0,
        refund_total_vnd: 0,
        net_deposit_vnd: 0,
        off_hours_count: 0,
      },
      time_series: [],
    });
    fireEvent.change(screen.getByLabelText('Từ ngày'), {
      target: { value: '2026-01-01' },
    });
    fireEvent.change(screen.getByLabelText('Đến ngày'), {
      target: { value: '2026-01-07' },
    });

    expect(
      await screen.findByTestId('reports-empty-state'),
    ).toHaveTextContent(/Không có dữ liệu/i);
  });

  it('blocks staff and customer roles from /ops/reports with 403 Forbidden page', async () => {
    const { unmount } = renderReportsPage('staff');
    expect(await screen.findByText(/403/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { name: 'Báo cáo thống kê vận hành' }),
    ).not.toBeInTheDocument();
    unmount();

    renderReportsPage('customer');
    expect(await screen.findByText(/403/i)).toBeInTheDocument();
  });
});
