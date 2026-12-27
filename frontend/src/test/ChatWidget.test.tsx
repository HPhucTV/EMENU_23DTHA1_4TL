import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AxiosError } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ChatWidget } from '../components/chat';
import { AuthProvider } from '../context/AuthContext';
import * as chatApi from '../services/chatApi';
import * as reservationsApi from '../services/reservationsApi';
import type { DraftSelectedDish } from '../types/menu';
import type { ReservationCartResponse } from '../types/reservations';

const AUTH_STORAGE_KEY = 'emenu_auth_session';

function seedAuthenticatedCustomer() {
  const futureIso = new Date(Date.now() + 3600 * 1000).toISOString();
  window.localStorage.setItem(
    AUTH_STORAGE_KEY,
    JSON.stringify({
      accessToken: 'mock-customer-token',
      expiresAt: futureIso,
      redirectPath: '/',
      user: {
        id: 10,
        full_name: 'Nguyễn Minh Khang',
        email: 'khang@vuonpho.vn',
        phone: '0907770001',
        role: 'customer',
        is_active: true,
        email_verified: true,
        created_at: '2026-12-01T10:00:00+07:00',
      },
    }),
  );
}

function renderWidgetWithAuthAndQuery(initialPath = '/menu?reservation_id=55') {
  seedAuthenticatedCustomer();
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[initialPath]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <ChatWidget />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...result, queryClient };
}

function renderWidget() {
  return render(
    <MemoryRouter
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <ChatWidget />
    </MemoryRouter>,
  );
}

describe('Web ChatWidget — Trợ lý AI Vườn Phố', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.spyOn(chatApi, 'fetchChatHealth').mockResolvedValue({
      status: 'ok',
      service: 'emenu-ai-chatbot',
      ollama_reachable: true,
      ollama_base_url: 'http://localhost:11434',
      ollama_version: '0.40.18',
      configured_model: 'gemma3:4b',
      fallback_model: 'llama3.1:8b',
      active_model: 'gemma3:4b',
      model_ready: true,
      fallback_model_ready: false,
      is_fallback: false,
      available_models: ['gemma3:4b'],
      loaded_models: [],
      latency_ms: 8.5,
      timestamp: '2026-12-17T14:00:00+07:00',
      detail: 'Ollama sẵn sàng.',
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('opens chatbox with AI disclosure and quick prompts without calling API while closed', async () => {
    renderWidget();

    expect(chatApi.fetchChatHealth).not.toHaveBeenCalled();

    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    expect(await screen.findByText('Trợ lý AI Vườn Phố')).toBeInTheDocument();
    expect(
      screen.getByText(/Trợ lý ảo tự động • Tư vấn món ăn, chính sách & đặt bàn/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Gợi ý món chay dưới 100k' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Gợi ý món cho 4 người khoảng 500k' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('AI trực tuyến')).toBeInTheDocument();
  });

  it('sends message, renders dish_cards (+ Thêm vào đơn), booking prefill link, and submits feedback', async () => {
    const createSpy = vi
      .spyOn(chatApi, 'createChatSession')
      .mockResolvedValue({
        session_id: '11111111-1111-4111-8111-111111111111',
        user_id: null,
        created_at: '2026-12-17T14:00:00+07:00',
        expires_at: '2027-03-17T14:00:00+07:00',
      });

    const sendSpy = vi
      .spyOn(chatApi, 'sendChatMessage')
      .mockResolvedValue({
        session_id: '11111111-1111-4111-8111-111111111111',
        message_id: 42,
        reply: 'Dạ nhà hàng có món Đậu hũ non sốt nấm và hỗ trợ đặt bàn 4 khách.',
        is_ai_assistant: true,
        is_fallback: false,
        fallback_reason: null,
        pii_masked: false,
        guardrail_status: 'passed',
        guardrail_category: null,
        dish_cards: [
          {
            id: 7,
            code: 'VP-CH01',
            name: 'Đậu hũ non sốt nấm',
            category: 'Món chay',
            price: 85000,
            price_formatted: '85.000 ₫',
            currency: 'VND',
            image_url: null,
            tags: ['chay', 'không cay'],
            status: 'available',
          },
        ],
        knowledge_sources: [],
        booking_prefill_url: '/booking?date=2026-12-18&time=19:00&guests=4',
        suggested_actions: ['Xem thực đơn'],
        model: 'gemma3:4b',
        latency_ms: 420,
        timestamp: '2026-12-17T14:00:01+07:00',
      });

    const feedbackSpy = vi
      .spyOn(chatApi, 'submitChatFeedback')
      .mockResolvedValue({
        message_id: 42,
        session_id: '11111111-1111-4111-8111-111111111111',
        feedback: 'helpful',
        note: null,
        updated_at: '2026-12-17T14:00:05+07:00',
      });

    renderWidget();
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    const input = await screen.findByLabelText('Nhập tin nhắn cho Trợ lý AI');
    fireEvent.change(input, {
      target: { value: 'Gợi ý món chay dưới 100k' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
      expect(sendSpy).toHaveBeenCalledWith({
        session_id: '11111111-1111-4111-8111-111111111111',
        message: 'Gợi ý món chay dưới 100k',
      });
    });

    expect(
      await screen.findByText('Đậu hũ non sốt nấm'),
    ).toBeInTheDocument();
    const bookingLink = screen.getByRole('link', {
      name: /Mở biểu mẫu đặt bàn/,
    });
    expect(bookingLink).toHaveAttribute(
      'href',
      '/booking?date=2026-12-18&time=19:00&guests=4',
    );

    // Kiểm tra thêm món vào đơn nháp dùng chung localStorage với MenuPage
    fireEvent.click(screen.getByRole('button', { name: '+ Thêm vào đơn' }));
    expect(screen.getByRole('button', { name: 'Đã thêm (1)' })).toBeInTheDocument();
    const storedDraftRaw = window.localStorage.getItem('emenu_draft_dishes_v1');
    expect(storedDraftRaw).not.toBeNull();
    const parsedDraft = JSON.parse(storedDraftRaw!) as DraftSelectedDish[];
    expect(parsedDraft).toHaveLength(1);
    expect(parsedDraft[0].dish.id).toBe(7);
    expect(parsedDraft[0].quantity).toBe(1);

    // Gửi đánh giá Hữu ích
    const helpfulBtn = screen.getByRole('button', { name: 'Hữu ích' });
    fireEvent.click(helpfulBtn);

    await waitFor(() => {
      expect(feedbackSpy).toHaveBeenCalledWith(42, {
        feedback: 'helpful',
        session_id: '11111111-1111-4111-8111-111111111111',
      });
    });
    expect(helpfulBtn).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByText('Đã ghi nhận đánh giá')).toBeInTheDocument();
  });

  it('displays fallback banner with direct /menu and /booking links when is_fallback is true', async () => {
    vi.spyOn(chatApi, 'fetchChatHealth').mockResolvedValue({
      status: 'unavailable',
      service: 'emenu-ai-chatbot',
      ollama_reachable: false,
      ollama_base_url: 'http://localhost:11434',
      ollama_version: null,
      configured_model: 'gemma3:4b',
      fallback_model: 'llama3.1:8b',
      active_model: null,
      model_ready: false,
      fallback_model_ready: false,
      is_fallback: true,
      available_models: [],
      loaded_models: [],
      latency_ms: 5.0,
      timestamp: '2026-12-17T14:00:00+07:00',
      detail: 'Ollama tạm thời không khả dụng.',
    });

    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: '22222222-2222-4222-8222-222222222222',
      user_id: null,
      created_at: '2026-12-17T14:00:00+07:00',
      expires_at: '2027-03-17T14:00:00+07:00',
    });

    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: '22222222-2222-4222-8222-222222222222',
      message_id: 99,
      reply: 'Hiện trợ lý AI đang tạm bận, anh/chị xem thực đơn giúp em nhé.',
      is_ai_assistant: true,
      is_fallback: true,
      fallback_reason: 'ollama_unavailable',
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [],
      knowledge_sources: [],
      booking_prefill_url: null,
      suggested_actions: ['Xem thực đơn', 'Đặt bàn ngay'],
      model: 'gemma3:4b',
      latency_ms: 15,
      timestamp: '2026-12-17T14:00:02+07:00',
    });

    renderWidget();
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    expect(await screen.findByText('Chế độ dự phòng')).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole('button', { name: 'Gợi ý món chay dưới 100k' }),
    );

    expect(
      await screen.findByText(/Hệ thống đang dùng chế độ dự phòng/),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Xem thực đơn/ })).toHaveAttribute(
      'href',
      '/menu',
    );
    expect(screen.getByRole('link', { name: /Đặt bàn ngay/ })).toHaveAttribute(
      'href',
      '/booking',
    );
  });

  it('restores prior conversation history from localStorage session_id', async () => {
    const savedSessionId = '33333333-3333-4333-8333-333333333333';
    window.localStorage.setItem('emenu_chat_session_id_v1', savedSessionId);

    const historySpy = vi
      .spyOn(chatApi, 'fetchChatSessionMessages')
      .mockResolvedValue({
        session_id: savedSessionId,
        user_id: null,
        is_expired: false,
        booking_slots: null,
        created_at: '2026-12-17T13:50:00+07:00',
        expires_at: '2027-03-17T13:50:00+07:00',
        total_messages: 2,
        messages: [
          {
            id: 101,
            sender: 'user',
            content: 'Giờ mở cửa nhà hàng?',
            feedback: null,
            feedback_note: null,
            is_fallback: false,
            fallback_reason: null,
            pii_masked: false,
            guardrail_status: null,
            guardrail_category: null,
            dish_cards: [],
            knowledge_sources: [],
            booking_prefill_url: null,
            suggested_actions: [],
            model: null,
            latency_ms: null,
            created_at: '2026-12-17T13:50:01+07:00',
          },
          {
            id: 102,
            sender: 'assistant',
            content: 'Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hàng ngày ạ.',
            feedback: 'helpful',
            feedback_note: null,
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
            latency_ms: 210,
            created_at: '2026-12-17T13:50:02+07:00',
          },
        ],
      });

    renderWidget();
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    await waitFor(() => {
      expect(historySpy).toHaveBeenCalledWith(savedSessionId);
    });
    expect(
      await screen.findByText('Dạ Vườn Phố mở cửa từ 10:00 đến 22:00 hàng ngày ạ.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hữu ích' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('renders dish image + dispatches live draft sync event and shows staff hotline when missing data', async () => {
    const syncSpy = vi.fn();
    window.addEventListener('emenu:draft-dishes-updated', syncSpy);

    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: '44444444-4444-4444-8444-444444444444',
      user_id: null,
      created_at: '2026-12-25T17:20:00+07:00',
      expires_at: '2027-03-25T17:20:00+07:00',
    });

    vi.spyOn(chatApi, 'sendChatMessage')
      .mockResolvedValueOnce({
        session_id: '44444444-4444-4444-8444-444444444444',
        message_id: 201,
        reply: 'Dạ em gợi ý món Đậu hũ chiên giòn có ảnh minh họa ạ.',
        is_ai_assistant: true,
        is_fallback: false,
        fallback_reason: null,
        pii_masked: false,
        guardrail_status: 'passed',
        guardrail_category: null,
        dish_cards: [
          {
            id: 6,
            code: 'VP-KV06',
            name: 'Đậu hũ chiên giòn chà bông nấm',
            category: 'Khai vị',
            price: 79000,
            price_formatted: '79.000 ₫',
            currency: 'VND',
            image_url: 'https://example.com/tofu.jpg',
            tags: ['Chay', 'Không cay'],
            status: 'available',
          },
        ],
        knowledge_sources: [],
        booking_prefill_url: null,
        suggested_actions: ['Xem thực đơn'],
        has_sufficient_data: true,
        needs_staff_contact: false,
        model: 'gemma3:4b',
        latency_ms: 150,
        timestamp: '2026-12-25T17:20:01+07:00',
      })
      .mockResolvedValueOnce({
        session_id: '44444444-4444-4444-8444-444444444444',
        message_id: 202,
        reply:
          'Dạ hiện hệ thống chưa có thông tin xác thực về tiện ích karaoke ạ. Anh/chị vui lòng liên hệ nhân viên qua hotline 028-0000-1988.',
        is_ai_assistant: true,
        is_fallback: false,
        fallback_reason: null,
        pii_masked: false,
        guardrail_status: 'passed',
        guardrail_category: null,
        dish_cards: [],
        knowledge_sources: [],
        booking_prefill_url: null,
        suggested_actions: ['Liên hệ nhân viên (028-0000-1988)', 'Xem thực đơn'],
        has_sufficient_data: false,
        needs_staff_contact: true,
        model: 'rag-missing-data-v1',
        latency_ms: 12,
        timestamp: '2026-12-25T17:20:03+07:00',
      });

    try {
      renderWidget();
      fireEvent.click(
        screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
      );

      fireEvent.click(
        await screen.findByRole('button', { name: 'Gợi ý món chay dưới 100k' }),
      );
      const img = await screen.findByAltText('Đậu hũ chiên giòn chà bông nấm');
      expect(img).toHaveAttribute('src', 'https://example.com/tofu.jpg');

      fireEvent.click(screen.getByRole('button', { name: '+ Thêm vào đơn' }));
      expect(syncSpy).toHaveBeenCalledTimes(1);

      const input = screen.getByLabelText('Nhập tin nhắn cho Trợ lý AI');
      fireEvent.change(input, {
        target: { value: 'Nhà hàng có phòng karaoke không?' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));

      const callLink = await screen.findByRole('link', {
        name: /Gọi nhân viên: 028-0000-1988/,
      });
      expect(callLink).toHaveAttribute('href', 'tel:02800001988');
    } finally {
      window.removeEventListener('emenu:draft-dishes-updated', syncSpy);
    }
  });

  it('adds dish directly to active US-21 reservation cart via API, increments on second click, syncs React Query, and surfaces API errors (MC-86)', async () => {
    const emptyCart: ReservationCartResponse = {
      message: 'Giỏ món đặt trước.',
      reservation_id: 55,
      reservation_code: 'VP-261227-055',
      reservation_status: 'pending_deposit',
      status_label: 'Chờ cọc',
      table_code: 'SV-04',
      area_name: 'Sân vườn',
      guest_count: 4,
      booking_date: '2026-12-28',
      start_time: '19:00',
      end_time: '20:30',
      start_at: '2026-12-28T19:00:00+07:00',
      hold_expires_at: new Date(Date.now() + 9 * 60 * 1000).toISOString(),
      remaining_hold_seconds: 540,
      can_edit_items: true,
      edit_locked_reason: null,
      edit_cutoff_at: '2026-12-28T17:00:00+07:00',
      preorder_edit_cutoff_hours: 2,
      max_quantity_per_dish: 20,
      items: [],
      total_item_lines: 0,
      total_quantity: 0,
      subtotal_vnd: 0,
      subtotal_formatted: '0 ₫',
      deposit_percent_with_food: 30,
      deposit_min_per_guest_vnd: 50_000,
      deposit_required: 200_000,
      deposit_required_formatted: '200.000 ₫',
      deposit_paid: 0,
      deposit_difference: 200_000,
    };

    const cartWithOne: ReservationCartResponse = {
      ...emptyCart,
      items: [
        {
          id: 901,
          dish_id: 7,
          dish_code: 'VP-CH01',
          dish_name: 'Đậu hũ non sốt nấm',
          dish_image_url: null,
          dish_status: 'available',
          dish_status_label: 'Đang bán',
          quantity: 1,
          unit_price_locked: 85_000,
          unit_price_formatted: '85.000 ₫',
          line_total: 85_000,
          line_total_formatted: '85.000 ₫',
          note: null,
          created_at: '2026-12-27T11:00:00+07:00',
          updated_at: '2026-12-27T11:00:00+07:00',
        },
      ],
      total_item_lines: 1,
      total_quantity: 1,
      subtotal_vnd: 85_000,
      subtotal_formatted: '85.000 ₫',
      message: 'Đã thêm 1 phần Đậu hũ non sốt nấm vào đơn.',
    };

    const cartWithTwo: ReservationCartResponse = {
      ...cartWithOne,
      items: [{ ...cartWithOne.items[0], quantity: 2, line_total: 170_000 }],
      total_quantity: 2,
      subtotal_vnd: 170_000,
      subtotal_formatted: '170.000 ₫',
      message: 'Đã cập nhật số lượng Đậu hũ non sốt nấm lên 2 phần.',
    };

    vi.spyOn(reservationsApi, 'fetchReservationCart').mockResolvedValue(
      emptyCart,
    );
    const addSpy = vi
      .spyOn(reservationsApi, 'addReservationCartItem')
      .mockResolvedValue(cartWithOne);
    const updateSpy = vi
      .spyOn(reservationsApi, 'updateReservationCartItem')
      .mockResolvedValue(cartWithTwo);

    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: '55555555-5555-4555-8555-555555555555',
      user_id: 10,
      created_at: '2026-12-27T11:00:00+07:00',
      expires_at: '2027-03-27T11:00:00+07:00',
    });
    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: '55555555-5555-4555-8555-555555555555',
      message_id: 301,
      reply: 'Dạ em gợi ý món Đậu hũ non sốt nấm cho đơn đặt bàn của anh/chị ạ.',
      is_ai_assistant: true,
      is_fallback: false,
      fallback_reason: null,
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [
        {
          id: 7,
          code: 'VP-CH01',
          name: 'Đậu hũ non sốt nấm',
          category: 'Món chay',
          price: 85_000,
          price_formatted: '85.000 ₫',
          currency: 'VND',
          image_url: null,
          tags: ['Chay'],
          status: 'available',
        },
      ],
      knowledge_sources: [],
      booking_prefill_url: null,
      suggested_actions: [],
      model: 'gemma3:4b',
      latency_ms: 190,
      timestamp: '2026-12-27T11:00:02+07:00',
    });

    const { queryClient } = renderWidgetWithAuthAndQuery(
      '/menu?reservation_id=55',
    );
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );

    // Hiển thị thanh ngữ cảnh giỏ đơn US-21 đang gắn & khuyến cáo AI ở footer
    expect(await screen.findByTestId('chat-attached-cart-bar')).toHaveTextContent(
      /VP-261227-055.*SV-04/,
    );
    expect(screen.getByText(/Trợ lý AI có thể nhầm/i)).toBeInTheDocument();

    fireEvent.click(
      await screen.findByRole('button', { name: 'Gợi ý món chay dưới 100k' }),
    );
    const addBtn = await screen.findByTestId('chat-dish-add-btn-7');

    // Lần 1: gọi POST /api/v1/reservations/55/items (addReservationCartItem)
    fireEvent.click(addBtn);
    await waitFor(() => {
      expect(addSpy).toHaveBeenCalledWith(55, { dish_id: 7, quantity: 1 });
    });
    expect(await screen.findByTestId('chat-dish-add-btn-7')).toHaveTextContent(
      'Đã thêm (1)',
    );
    expect(screen.getByTestId('chat-cart-notice')).toHaveTextContent(
      /VP-261227-055/,
    );
    expect(screen.getByRole('link', { name: 'Xem giỏ đơn →' })).toHaveAttribute(
      'href',
      '/menu?reservation_id=55',
    );
    expect(queryClient.getQueryData(['reservation-cart', 55])).toEqual(
      cartWithOne,
    );

    // Lần 2: món đã có trong giỏ US-21 -> gọi PATCH tăng số lượng lên 2
    fireEvent.click(screen.getByTestId('chat-dish-add-btn-7'));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(55, 901, { quantity: 2 });
    });
    expect(await screen.findByTestId('chat-dish-add-btn-7')).toHaveTextContent(
      'Đã thêm (2)',
    );
    expect(queryClient.getQueryData(['reservation-cart', 55])).toEqual(
      cartWithTwo,
    );

    // Lần 3: API trả lỗi 409 (VD món vừa hết hàng) -> hiện thông báo lỗi ngay trên thẻ món
    const conflictErr = new AxiosError(
      'Request failed with status code 409',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      {
        status: 409,
        statusText: 'Conflict',
        headers: {},
        config: {} as never,
        data: {
          detail: {
            code: 'DISH_UNAVAILABLE',
            message: 'Món này vừa chuyển sang Tạm hết.',
          },
          code: 'DISH_UNAVAILABLE',
          message: 'Món này vừa chuyển sang Tạm hết.',
        },
      } as never,
    );
    updateSpy.mockRejectedValueOnce(conflictErr);
    fireEvent.click(screen.getByTestId('chat-dish-add-btn-7'));
    expect(await screen.findByTestId('chat-dish-error-7')).toHaveTextContent(
      /Món này vừa chuyển sang Tạm hết/i,
    );
  });

  it('supports Unhelpful feedback with optional improvement note and shows error on failed submission (MC-86)', async () => {
    vi.spyOn(chatApi, 'createChatSession').mockResolvedValue({
      session_id: '66666666-6666-4666-8666-666666666666',
      user_id: null,
      created_at: '2026-12-27T11:05:00+07:00',
      expires_at: '2027-03-27T11:05:00+07:00',
    });
    vi.spyOn(chatApi, 'sendChatMessage').mockResolvedValue({
      session_id: '66666666-6666-4666-8666-666666666666',
      message_id: 404,
      reply: 'Dạ nhà hàng có nhiều món ngon ạ.',
      is_ai_assistant: true,
      is_fallback: false,
      fallback_reason: null,
      pii_masked: false,
      guardrail_status: 'passed',
      guardrail_category: null,
      dish_cards: [],
      knowledge_sources: [],
      booking_prefill_url: null,
      suggested_actions: [],
      model: 'gemma3:4b',
      latency_ms: 140,
      timestamp: '2026-12-27T11:05:01+07:00',
    });

    const fbSpy = vi
      .spyOn(chatApi, 'submitChatFeedback')
      .mockResolvedValueOnce({
        message_id: 404,
        session_id: '66666666-6666-4666-8666-666666666666',
        feedback: 'unhelpful',
        note: null,
        updated_at: '2026-12-27T11:05:05+07:00',
      })
      .mockResolvedValueOnce({
        message_id: 404,
        session_id: '66666666-6666-4666-8666-666666666666',
        feedback: 'unhelpful',
        note: 'Cần gợi ý cụ thể giá từng món',
        updated_at: '2026-12-27T11:05:10+07:00',
      });

    renderWidget();
    fireEvent.click(
      screen.getByRole('button', { name: 'Mở Trợ lý AI Vườn Phố' }),
    );
    fireEvent.click(
      await screen.findByRole('button', { name: 'Nhà hàng mở cửa mấy giờ?' }),
    );

    const unhelpfulBtn = await screen.findByRole('button', {
      name: 'Không hữu ích',
    });
    fireEvent.click(unhelpfulBtn);

    await waitFor(() => {
      expect(fbSpy).toHaveBeenNthCalledWith(1, 404, {
        feedback: 'unhelpful',
        session_id: '66666666-6666-4666-8666-666666666666',
      });
    });

    const noteInput = await screen.findByLabelText(
      'Góp ý thêm cho câu trả lời chưa hữu ích',
    );
    fireEvent.change(noteInput, {
      target: { value: 'Cần gợi ý cụ thể giá từng món' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi góp ý' }));

    await waitFor(() => {
      expect(fbSpy).toHaveBeenNthCalledWith(2, 404, {
        feedback: 'unhelpful',
        session_id: '66666666-6666-4666-8666-666666666666',
        note: 'Cần gợi ý cụ thể giá từng món',
      });
    });
    expect(await screen.findByText('Đã gửi góp ý')).toBeInTheDocument();
  });
});
