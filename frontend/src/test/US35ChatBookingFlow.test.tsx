import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { CustomerLayout } from '../layouts/CustomerLayout';
import { BookingPage } from '../pages/BookingPage';
import { LoginPage } from '../pages/LoginPage';
import { RegisterPage } from '../pages/RegisterPage';
import * as authApi from '../services/authApi';
import * as availabilityApi from '../services/availabilityApi';
import * as chatApi from '../services/chatApi';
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
      created_at: '2026-12-30T10:00:00+07:00',
      updated_at: '2026-12-30T10:00:00+07:00',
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
      created_at: '2026-12-30T10:00:00+07:00',
      updated_at: '2026-12-30T10:00:00+07:00',
    },
  ],
};

function makeAvailability(
  date: string,
  guests: number,
  time: string | null,
  areaId: number | null,
): AvailabilityCheckResponse {
  const table = {
    id: areaId === 2 ? 20 : 10,
    code: areaId === 2 ? 'TT-03' : 'SV-04',
    area_id: areaId === 2 ? 2 : 1,
    area_name: areaId === 2 ? 'Tầng trệt' : 'Sân vườn',
    area_code: areaId === 2 ? 'KV-TT' : 'KV-SV',
    capacity: guests >= 6 ? 6 : 4,
    can_combine: true,
    pos_x: 120,
    pos_y: 120,
  };
  const slotTime = time ?? '19:00';
  return {
    date,
    guests,
    area_id: areaId,
    area_name: table.area_name,
    requested_time: slotTime,
    requested_end_time: slotTime === '19:30' ? '21:00' : '20:30',
    requested_slot_available: true,
    total_available_slots: 1,
    rules: {
      timezone: 'Asia/Ho_Chi_Minh',
      opening_hour: '10:00',
      closing_hour: '22:00',
      slot_step_minutes: 30,
      serving_duration_minutes: 90,
      min_advance_hours: 2,
      max_advance_days: 30,
      temp_hold_minutes: 10,
    },
    slots: [
      {
        start_time: slotTime,
        end_time: slotTime === '19:30' ? '21:00' : '20:30',
        start_at: `${date}T${slotTime}:00+07:00`,
        end_at: `${date}T${slotTime === '19:30' ? '21:00' : '20:30'}:00+07:00`,
        is_within_booking_window: true,
        is_available: true,
        status: 'available',
        available_table_count: 1,
        recommended_table: table,
      },
    ],
    available_tables: [table],
    recommended_table: table,
    suggestions: {
      message: null,
      alternative_areas: [],
      nearby_time_slots: [],
      combinable_table_hint: null,
    },
  };
}

function renderFlowApp(initialPath = '/') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[initialPath]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <Routes>
            <Route element={<CustomerLayout />}>
              <Route path="/" element={<div>Trang chủ Vườn Phố</div>} />
              <Route path="/booking" element={<BookingPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-35 Chat Booking Flow — Pre-fill URL, Login preservation & Live Sync', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.spyOn(availabilityApi, 'fetchPublicAreas').mockResolvedValue(MOCK_AREAS);
    vi.spyOn(chatApi, 'fetchChatHealth').mockResolvedValue({
      status: 'ok',
      service: 'emenu-ai-chatbot',
      ollama_reachable: true,
      ollama_base_url: 'http://localhost:11434',
      ollama_version: '0.10.0',
      configured_model: 'gemma3:4b',
      fallback_model: 'llama3.1:8b',
      active_model: 'gemma3:4b',
      model_ready: true,
      fallback_model_ready: false,
      is_fallback: false,
      available_models: ['gemma3:4b'],
      loaded_models: [],
      latency_ms: 8,
      timestamp: '2026-12-30T10:00:00+07:00',
      detail: 'Ollama sẵn sàng.',
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('preserves pre-filled booking URL from ChatWidget through /login (and /register link) back to /booking', async () => {
    const prefillUrl = '/booking?date=2026-12-31&time=19:00&guests=4&area_id=1';
    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: 'cccc3333-3333-4333-8333-333333333333',
      user_id: null,
      created_at: '2026-12-30T10:00:00+07:00',
      expires_at: '2027-03-30T10:00:00+07:00',
    });
    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: 'cccc3333-3333-4333-8333-333333333333',
      message_id: 701,
      reply:
        'Dạ, Vườn Phố còn bàn 4 người tại khu Sân vườn khung 19:00–20:30 thứ Năm 31/12/2026 (GMT+7). Anh/chị cần đăng nhập trước khi giữ bàn 10 phút nhé.',
      is_ai_assistant: true,
      is_fallback: false,
      fallback_reason: null,
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [],
      knowledge_sources: [],
      booking_prefill_url: prefillUrl,
      suggested_actions: ['Xác nhận đặt bàn ngay', 'Xem thực đơn'],
      model: 'booking-assistant-v1',
      latency_ms: 25,
      timestamp: '2026-12-30T10:00:01+07:00',
    });

    const checkSpy = vi
      .spyOn(availabilityApi, 'checkAvailability')
      .mockImplementation(async (params) =>
        makeAvailability(params.date, params.guests, params.time ?? null, params.area_id ?? null),
      );

    const futureIso = new Date(Date.now() + 3600 * 1000).toISOString();
    vi.spyOn(authApi, 'loginUser').mockResolvedValueOnce({
      message: 'Đăng nhập thành công!',
      access_token: 'mock-us35-token',
      token_type: 'bearer',
      expires_in: 3600,
      expires_at: futureIso,
      redirect_path: '/',
      user: {
        id: 12,
        full_name: 'Khách US35',
        email: 'us35@example.com',
        phone: '0903555666',
        role: 'customer',
        is_active: true,
        email_verified: true,
        created_at: '2026-12-30T09:00:00+07:00',
      },
    });

    renderFlowApp('/');

    fireEvent.click(screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }));
    const input = await screen.findByLabelText('Nhập tin nhắn cho Trợ lý AI');
    fireEvent.change(input, { target: { value: 'Đặt bàn 4 người tối mai 19h sân vườn' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

    const loginKeepLink = await screen.findByTestId('chat-booking-login-link');
    expect(loginKeepLink).toHaveAttribute(
      'href',
      `/login?next=${encodeURIComponent(prefillUrl)}`,
    );

    fireEvent.click(loginKeepLink);

    expect(await screen.findByTestId('login-booking-preserve-notice')).toBeInTheDocument();
    const mainArea = screen.getByRole('main');
    const registerTabLink = within(mainArea).getByRole('link', { name: 'Đăng ký' });
    expect(registerTabLink).toHaveAttribute(
      'href',
      `/register?next=${encodeURIComponent(prefillUrl)}`,
    );

    // Chuyển qua Register rồi quay lại Login vẫn giữ nguyên next=/booking?...
    fireEvent.click(registerTabLink);
    expect(await screen.findByText('Tạo tài khoản Vườn Phố')).toBeInTheDocument();
    const loginLinks = within(mainArea).getAllByRole('link', { name: 'Đăng nhập' });
    expect(loginLinks.length).toBeGreaterThanOrEqual(2);
    for (const link of loginLinks) {
      expect(link).toHaveAttribute(
        'href',
        `/login?next=${encodeURIComponent(prefillUrl)}`,
      );
    }

    fireEvent.click(loginLinks[0]);
    fireEvent.change(await screen.findByLabelText(/Email hoặc số điện thoại/i), {
      target: { value: 'us35@example.com' },
    });
    fireEvent.change(screen.getByLabelText(/^Mật khẩu/i), {
      target: { value: 'MatKhau123' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Đăng nhập/i }));

    await waitFor(() => {
      expect(checkSpy).toHaveBeenCalledWith({
        date: '2026-12-31',
        guests: 4,
        time: '19:00',
        area_id: 1,
      });
    });
    expect(await screen.findByTestId('recommended-table-card')).toHaveTextContent('SV-04');
  });

  it('syncs BookingPage live when clicking a new prefilled chat action while already on /booking', async () => {
    const updatedUrl = '/booking?date=2027-01-02&time=19:30&guests=6&area_id=2';
    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: 'dddd4444-4444-4444-8444-444444444444',
      user_id: null,
      created_at: '2026-12-30T10:05:00+07:00',
      expires_at: '2027-03-30T10:05:00+07:00',
    });
    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: 'dddd4444-4444-4444-8444-444444444444',
      message_id: 702,
      reply:
        'Dạ, Vườn Phố còn bàn 6 người tại khu Tầng trệt khung 19:30–21:00 thứ Bảy 02/01/2027 (GMT+7).',
      is_ai_assistant: true,
      is_fallback: false,
      fallback_reason: null,
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [],
      knowledge_sources: [],
      booking_prefill_url: updatedUrl,
      suggested_actions: ['Xác nhận đặt bàn ngay'],
      model: 'booking-assistant-v1',
      latency_ms: 20,
      timestamp: '2026-12-30T10:05:01+07:00',
    });

    const checkSpy = vi
      .spyOn(availabilityApi, 'checkAvailability')
      .mockImplementation(async (params) =>
        makeAvailability(params.date, params.guests, params.time ?? null, params.area_id ?? null),
      );

    renderFlowApp('/booking?date=2026-12-31&time=19:00&guests=4&area_id=1');
    expect(await screen.findByTestId('recommended-table-card')).toHaveTextContent('SV-04');

    fireEvent.click(screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }));
    const input = await screen.findByLabelText('Nhập tin nhắn cho Trợ lý AI');
    fireEvent.change(input, { target: { value: 'Đổi sang 6 người tối 02/01 19h30 tầng trệt' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Xác nhận đặt bàn ngay' }));

    await waitFor(() => {
      expect(checkSpy).toHaveBeenCalledWith({
        date: '2027-01-02',
        guests: 6,
        time: '19:30',
        area_id: 2,
      });
    });
    expect(await screen.findByTestId('recommended-table-card')).toHaveTextContent('TT-03');
  });
});
