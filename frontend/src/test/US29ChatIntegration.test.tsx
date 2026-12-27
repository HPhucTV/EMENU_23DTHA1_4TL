import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import axios, { AxiosError } from 'axios';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { CustomerLayout } from '../layouts/CustomerLayout';
import * as chatApi from '../services/chatApi';

function renderCustomerApp(initialPath = '/') {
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
              <Route path="/menu" element={<div>Trang thực đơn</div>} />
              <Route path="/booking" element={<div>Biểu mẫu đặt bàn</div>} />
              <Route path="/my-bookings" element={<div>Đặt chỗ của tôi</div>} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('US-29 Integration — LLM Ollama & ChatWidget across main routes', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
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
      latency_ms: 12.0,
      timestamp: '2026-12-26T10:00:00+07:00',
      detail: 'Ollama sẵn sàng.',
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('mounts ChatWidget across main routes, discloses AI identity, preserves conversation on navigation, and closes on Escape', async () => {
    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: 'aaaa1111-1111-4111-8111-111111111111',
      user_id: null,
      created_at: '2026-12-26T10:00:00+07:00',
      expires_at: '2027-03-26T10:00:00+07:00',
    });

    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: 'aaaa1111-1111-4111-8111-111111111111',
      message_id: 501,
      reply: 'Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hằng ngày ạ.',
      is_ai_assistant: true,
      is_fallback: false,
      fallback_reason: null,
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [],
      knowledge_sources: [],
      booking_prefill_url: null,
      suggested_actions: ['Đặt bàn ngay'],
      model: 'gemma3:4b',
      latency_ms: 180,
      timestamp: '2026-12-26T10:00:01+07:00',
    });

    renderCustomerApp('/');

    expect(screen.getByText('Trang chủ Vườn Phố')).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    // Xác minh công bố rõ là trợ lý AI
    expect(await screen.findByText('Trợ lý AI Vườn Phố')).toBeInTheDocument();
    expect(
      screen.getByText(/Trợ lý ảo tự động • Tư vấn món ăn, chính sách & đặt bàn/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Em là Trợ lý ảo AI của Nhà hàng Ẩm thực Vườn Phố/),
    ).toBeInTheDocument();

    // Gửi 1 câu hỏi và kiểm tra nhãn "Trợ lý AI" trên bong bóng phản hồi
    const input = screen.getByLabelText('Nhập tin nhắn cho Trợ lý AI');
    fireEvent.change(input, { target: { value: 'Giờ mở cửa nhà hàng?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

    expect(
      await screen.findByText('Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hằng ngày ạ.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Trợ lý AI')).toBeInTheDocument();

    // Chuyển trang sang /menu và /booking — hội thoại vẫn giữ nguyên
    fireEvent.click(screen.getAllByRole('link', { name: 'Thực đơn' })[0]);
    expect(await screen.findByText('Trang thực đơn')).toBeInTheDocument();
    expect(
      screen.getByText('Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hằng ngày ạ.'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('link', { name: /Đặt bàn ngay/ })[0]);
    expect(await screen.findByText('Biểu mẫu đặt bàn')).toBeInTheDocument();
    expect(
      screen.getByText('Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hằng ngày ạ.'),
    ).toBeInTheDocument();

    // Nhấn phím Escape để đóng khung chat
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('region', {
        name: 'Khung trò chuyện Trợ lý AI Vườn Phố',
      }),
    ).not.toBeInTheDocument();
  });

  it('shows timeout fallback notice, updates header status, supports Retry recovery, and handles Axios timeout errors', async () => {
    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: 'bbbb2222-2222-4222-8222-222222222222',
      user_id: null,
      created_at: '2026-12-26T10:05:00+07:00',
      expires_at: '2027-03-26T10:05:00+07:00',
    });

    const sendSpy = vi
      .spyOn(chatApi, 'sendChatMessage')
      .mockResolvedValueOnce({
        session_id: 'bbbb2222-2222-4222-8222-222222222222',
        message_id: 601,
        reply:
          'Dạ trợ lý AI phản hồi quá thời gian chờ. Anh/chị vui lòng xem Thực đơn (/menu) hoặc Đặt bàn (/booking) ạ.',
        is_ai_assistant: true,
        is_fallback: true,
        fallback_reason: 'MODEL_TIMEOUT',
        pii_masked: false,
        guardrail_status: 'passed',
        guardrail_category: null,
        dish_cards: [],
        knowledge_sources: [],
        booking_prefill_url: null,
        suggested_actions: ['Xem thực đơn', 'Đặt bàn ngay'],
        model: 'gemma3:4b',
        latency_ms: 30010,
        timestamp: '2026-12-26T10:05:30+07:00',
      })
      .mockResolvedValueOnce({
        session_id: 'bbbb2222-2222-4222-8222-222222222222',
        message_id: 602,
        reply: 'Dạ nhà hàng có món Gỏi cuốn hoa chuối đậu hũ chay ạ.',
        is_ai_assistant: true,
        is_fallback: false,
        fallback_reason: null,
        pii_masked: false,
        guardrail_status: 'passed',
        guardrail_category: null,
        dish_cards: [],
        knowledge_sources: [],
        booking_prefill_url: null,
        suggested_actions: ['Xem thực đơn'],
        model: 'gemma3:4b',
        latency_ms: 420,
        timestamp: '2026-12-26T10:05:32+07:00',
      })
      .mockRejectedValueOnce(
        new AxiosError('timeout of 75000ms exceeded', axios.AxiosError.ECONNABORTED),
      );

    renderCustomerApp('/');
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );
    expect(await screen.findByText('AI trực tuyến')).toBeInTheDocument();

    // 1. Lần gửi đầu -> Server trả fallback MODEL_TIMEOUT
    fireEvent.click(
      screen.getByRole('button', { name: 'Gợi ý món chay dưới 100k' }),
    );

    expect(
      await screen.findByText(/Trợ lý AI phản hồi quá thời gian chờ/),
    ).toBeInTheDocument();
    expect(screen.getByText('Chế độ dự phòng')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Xem thực đơn →/ })).toHaveAttribute(
      'href',
      '/menu',
    );
    expect(screen.getAllByRole('link', { name: /Đặt bàn ngay →/ })[0]).toHaveAttribute(
      'href',
      '/booking',
    );

    // 2. Bấm "Thử lại" -> gửi lại đúng câu hỏi ban đầu và khôi phục badge AI trực tuyến
    fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }));

    await waitFor(() => {
      expect(sendSpy).toHaveBeenNthCalledWith(2, {
        session_id: 'bbbb2222-2222-4222-8222-222222222222',
        message: 'Gợi ý món chay dưới 100k',
      });
    });
    expect(
      await screen.findByText('Dạ nhà hàng có món Gỏi cuốn hoa chuối đậu hũ chay ạ.'),
    ).toBeInTheDocument();
    expect(await screen.findByText('AI trực tuyến')).toBeInTheDocument();

    // 3. Lỗi Axios ECONNABORTED phía client -> hiển thị fallback banner + nút Thử lại
    const input = screen.getByLabelText('Nhập tin nhắn cho Trợ lý AI');
    fireEvent.change(input, { target: { value: 'Chính sách cọc thế nào?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

    expect(
      await screen.findByText(/Trợ lý AI phản hồi lâu hơn dự kiến/),
    ).toBeInTheDocument();
    expect(await screen.findByText('Chế độ dự phòng')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Thử lại' }).length).toBeGreaterThanOrEqual(2);
  });
});
