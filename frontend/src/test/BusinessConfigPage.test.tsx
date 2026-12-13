import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RoleProtectedRoute } from '../components/RoleProtectedRoute';
import { AuthProvider } from '../context/AuthContext';
import { BusinessConfigPage } from '../pages/BusinessConfigPage';
import * as configsApi from '../services/configsApi';
import type { RegisteredUser } from '../types/auth';
import type { BusinessConfigListResponse } from '../types/configs';

function seedSession(user: RegisteredUser) {
  sessionStorage.setItem(
    'emenu_auth_session',
    JSON.stringify({
      accessToken: 'fake-jwt-token',
      expiresAt: new Date(Date.now() + 3600 * 1000).toISOString(),
      redirectPath: user.role === 'manager' ? '/ops' : '/ops/reservations',
      user,
    }),
  );
}

function makeMockConfigResponse(
  overrides: Partial<BusinessConfigListResponse['values']> = {},
): BusinessConfigListResponse {
  const values: BusinessConfigListResponse['values'] = {
    timezone: 'Asia/Ho_Chi_Minh',
    currency: 'VND',
    opening_hour: '10:00',
    closing_hour: '22:00',
    slot_step_minutes: 30,
    serving_duration_minutes: 90,
    min_advance_hours: 2,
    max_advance_days: 30,
    temp_hold_minutes: 10,
    preorder_edit_cutoff_hours: 2,
    max_quantity_per_dish: 20,
    deposit_percent_with_food: 30,
    deposit_min_per_guest_vnd: 50000,
    refund_full_hours: 24,
    refund_half_hours: 2,
    reminder_first_hours: 24,
    reminder_second_hours: 2,
    sms_reminder_2h_enabled: false,
    noshow_grace_minutes: 15,
    ...overrides,
  };

  const makeItem = (
    key: keyof BusinessConfigListResponse['values'],
    label: string,
    group: BusinessConfigListResponse['groups'][number]['group'],
    group_label: string,
    value_type: 'string' | 'time' | 'integer' | 'boolean',
    unit: string | null,
    min_value: number | null = null,
    max_value: number | null = null,
    allowed_values: number[] | null = null,
  ) => ({
    key,
    label,
    group,
    group_label,
    value: values[key],
    default_value: values[key],
    value_type,
    unit,
    description: `Mô tả ${label}`,
    editable: group !== 'system',
    min_value,
    max_value,
    allowed_values,
    updated_by: null,
    updated_by_name: null,
    updated_at: null,
  });

  const bookingItems = [
    makeItem('opening_hour', 'Giờ mở cửa phục vụ', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'time', 'HH:MM'),
    makeItem('closing_hour', 'Giờ đóng cửa phục vụ', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'time', 'HH:MM'),
    makeItem('slot_step_minutes', 'Bước chia khung giờ đặt bàn', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'integer', 'phút', 15, 60, [15, 30, 60]),
    makeItem('serving_duration_minutes', 'Thời lượng mỗi lượt phục vụ', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'integer', 'phút', 30, 240),
    makeItem('min_advance_hours', 'Thời gian đặt trước tối thiểu', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'integer', 'giờ', 1, 168),
    makeItem('max_advance_days', 'Thời gian đặt trước tối đa', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'integer', 'ngày', 1, 90),
    makeItem('temp_hold_minutes', 'Thời gian giữ bàn tạm thời', 'booking', 'Giờ phục vụ & Khung giờ đặt bàn', 'integer', 'phút', 5, 30),
  ];
  const preorderItems = [
    makeItem('preorder_edit_cutoff_hours', 'Hạn chót sửa/hủy món đặt trước', 'preorder_deposit', 'Đặt món trước & Mức đặt cọc', 'integer', 'giờ', 1, 72),
    makeItem('max_quantity_per_dish', 'Số lượng tối đa mỗi món', 'preorder_deposit', 'Đặt món trước & Mức đặt cọc', 'integer', 'phần/món', 1, 20),
    makeItem('deposit_percent_with_food', 'Tỷ lệ tiền cọc khi có đặt món', 'preorder_deposit', 'Đặt món trước & Mức đặt cọc', 'integer', '%', 1, 100),
    makeItem('deposit_min_per_guest_vnd', 'Mức cọc tối thiểu theo đầu khách', 'preorder_deposit', 'Đặt món trước & Mức đặt cọc', 'integer', 'VNĐ/khách', 0, 5000000),
  ];
  const cancelItems = [
    makeItem('refund_full_hours', 'Mốc hủy hoàn cọc 100%', 'cancellation', 'Chính sách hủy & Hoàn cọc', 'integer', 'giờ trước hẹn', 2, 720),
    makeItem('refund_half_hours', 'Mốc hủy hoàn cọc 50%', 'cancellation', 'Chính sách hủy & Hoàn cọc', 'integer', 'giờ trước hẹn', 0, 719),
  ];
  const notifyItems = [
    makeItem('reminder_first_hours', 'Mốc nhắc lịch lần 1 (Email)', 'notifications_noshow', 'Nhắc lịch tự động & No-show', 'integer', 'giờ trước hẹn', 2, 168),
    makeItem('reminder_second_hours', 'Mốc nhắc lịch lần 2 (Email / SMS)', 'notifications_noshow', 'Nhắc lịch tự động & No-show', 'integer', 'giờ trước hẹn', 1, 167),
    makeItem('sms_reminder_2h_enabled', 'Bật gửi SMS ở mốc nhắc lịch 2 giờ', 'notifications_noshow', 'Nhắc lịch tự động & No-show', 'boolean', null),
    makeItem('noshow_grace_minutes', 'Thời gian ân hạn đánh dấu Không đến (No-show)', 'notifications_noshow', 'Nhắc lịch tự động & No-show', 'integer', 'phút', 5, 60),
  ];

  return {
    timezone: 'Asia/Ho_Chi_Minh',
    currency: 'VND',
    non_retroactive_notice:
      'Mọi thay đổi tham số chỉ áp dụng cho các đơn đặt chỗ tạo mới sau thời điểm lưu.',
    values,
    items: [...bookingItems, ...preorderItems, ...cancelItems, ...notifyItems],
    groups: [
      {
        group: 'booking',
        label: 'Giờ phục vụ & Khung giờ đặt bàn',
        description: 'Kiểm soát khung giờ mở cửa và thời lượng phục vụ.',
        items: bookingItems,
      },
      {
        group: 'preorder_deposit',
        label: 'Đặt món trước & Mức đặt cọc',
        description: 'Kiểm soát mức đặt cọc và hạn sửa món.',
        items: preorderItems,
      },
      {
        group: 'cancellation',
        label: 'Chính sách hủy & Hoàn cọc',
        description: 'Mốc hoàn cọc 100% / 50% / 0%.',
        items: cancelItems,
      },
      {
        group: 'notifications_noshow',
        label: 'Nhắc lịch tự động & No-show',
        description: 'Mốc nhắc lịch và ân hạn không đến.',
        items: notifyItems,
      },
    ],
  };
}

function renderSettingsPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter
        initialEntries={['/ops/settings']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route
              path="/ops/settings"
              element={
                <RoleProtectedRoute allowedRoles={['manager']}>
                  <BusinessConfigPage />
                </RoleProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-20 BusinessConfigPage (/ops/settings)', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it('blocks non-manager roles with 403', () => {
    seedSession({
      id: 2,
      full_name: 'Nhân Viên Bàn',
      email: 'staff@vuonpho.vn',
      phone: '0901112223',
      role: 'staff',
      is_active: true,
      email_verified: true,
      created_at: '2026-12-01T08:00:00+07:00',
    });

    renderSettingsPage();
    expect(screen.getByRole('alert')).toHaveTextContent('403 • Không có quyền truy cập');
  });

  it('renders 4 config groups, validates cross-field rules, saves and resets configs', async () => {
    seedSession({
      id: 1,
      full_name: 'Trần Hoàng Phúc',
      email: 'phuc.pm@vuonpho.vn',
      phone: '0909000001',
      role: 'manager',
      is_active: true,
      email_verified: true,
      created_at: '2026-11-28T08:00:00+07:00',
    });

    vi.spyOn(configsApi, 'fetchBusinessConfigs').mockResolvedValue(makeMockConfigResponse());
    vi.spyOn(configsApi, 'fetchConfigAuditLogs').mockResolvedValue({
      items: [
        {
          id: 11,
          actor_id: 1,
          actor_name: 'Trần Hoàng Phúc',
          action: 'business_config_updated',
          old_value: { deposit_percent_with_food: 30 },
          new_value: { deposit_percent_with_food: 40 },
          reason: 'Thử nghiệm cuối tuần',
          created_at: '2026-12-13T18:00:00+07:00',
        },
      ],
      total: 1,
    });
    const updateSpy = vi.spyOn(configsApi, 'updateBusinessConfigs').mockResolvedValue({
      message: 'Đã lưu 1 tham số nghiệp vụ (áp dụng cho các đơn đặt mới từ thời điểm này).',
      updated_keys: ['deposit_percent_with_food'],
      config: makeMockConfigResponse({ deposit_percent_with_food: 40 }),
    });
    const resetSpy = vi.spyOn(configsApi, 'resetBusinessConfigs').mockResolvedValue({
      message: 'Đã khôi phục 1 tham số về giá trị mặc định chuẩn SRS (áp dụng cho đơn đặt mới).',
      updated_keys: ['deposit_percent_with_food'],
      config: makeMockConfigResponse(),
    });

    renderSettingsPage();

    await screen.findByText('Giờ phục vụ & Khung giờ đặt bàn');
    expect(screen.getByText('Đặt món trước & Mức đặt cọc')).toBeInTheDocument();
    expect(screen.getByText('Chính sách hủy & Hoàn cọc')).toBeInTheDocument();
    expect(screen.getByText('Nhắc lịch tự động & No-show')).toBeInTheDocument();
    expect(
      screen.getByText('Nguyên tắc không hồi tố (Chỉ áp dụng cho đơn đặt mới)'),
    ).toBeInTheDocument();
    expect(screen.getByText('Thử nghiệm cuối tuần')).toBeInTheDocument();

    // Kiểm tra validate chéo: refund_half_hours >= refund_full_hours
    const halfRefundInput = screen.getByLabelText('Mốc hủy hoàn cọc 50%');
    fireEvent.change(halfRefundInput, { target: { value: '24' } });
    fireEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Mốc hoàn cọc 50% phải nhỏ hơn mốc hoàn cọc 100%.',
      );
    });
    expect(updateSpy).not.toHaveBeenCalled();

    // Sửa lại hợp lệ và cập nhật cọc 40%
    fireEvent.change(halfRefundInput, { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText('Tỷ lệ tiền cọc khi có đặt món'), {
      target: { value: '40' },
    });
    fireEvent.change(
      screen.getByLabelText('Lý do điều chỉnh tham số (tùy chọn — lưu vào nhật ký kiểm toán)'),
      { target: { value: 'Tăng cọc mùa cao điểm' } },
    );
    fireEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          deposit_percent_with_food: 40,
          reason: 'Tăng cọc mùa cao điểm',
        }),
      );
    });
    expect(screen.getByRole('status')).toHaveTextContent('Đã lưu 1 tham số nghiệp vụ');

    // Khôi phục mặc định với bước xác nhận 2 lần
    fireEvent.click(screen.getByRole('button', { name: 'Khôi phục mặc định SRS' }));
    fireEvent.click(screen.getByRole('button', { name: 'Đồng ý khôi phục' }));

    await waitFor(() => {
      expect(resetSpy).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole('status')).toHaveTextContent('Đã khôi phục 1 tham số');
  });
});
