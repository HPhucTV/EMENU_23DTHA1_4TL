import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  createChatSession,
  extractChatApiError,
  fetchChatHealth,
  fetchChatSessionMessages,
  sendChatMessage,
  submitChatFeedback,
} from '../services/chatApi';
import { resolveMenuImageUrl } from '../services/menuApi';
import type {
  ChatDishCard,
  ChatFeedbackValue,
  ChatGuardrailStatus,
  ChatHealthResponse,
  ChatMessageHistoryItem,
} from '../types/chat';
import type { DraftSelectedDish } from '../types/menu';

const CHAT_SESSION_STORAGE_KEY = 'emenu_chat_session_id_v1';
const DRAFT_DISHES_STORAGE_KEY = 'emenu_draft_dishes_v1';
const MAX_DISH_QUANTITY = 20;

const QUICK_STARTER_PROMPTS = [
  'Gợi ý món cho 4 người khoảng 500k',
  'Gợi ý món chay dưới 100k',
  'Chính sách đặt cọc và hoàn tiền',
  'Nhà hàng mở cửa mấy giờ?',
];

const STAFF_HOTLINE_DISPLAY = '028-0000-1988';
const STAFF_HOTLINE_TEL = 'tel:02800001988';

function getFallbackNoticeText(reason: string | null): string {
  if (reason === 'MODEL_TIMEOUT') {
    return 'Hệ thống đang dùng chế độ dự phòng (Trợ lý AI phản hồi quá thời gian chờ). Bạn có thể thao tác trực tiếp tại Thực đơn hoặc biểu mẫu Đặt bàn:';
  }
  return 'Hệ thống đang dùng chế độ dự phòng (AI tạm thời gặp lỗi kết nối). Bạn có thể thao tác trực tiếp tại Thực đơn hoặc biểu mẫu Đặt bàn:';
}

interface UiChatMessage {
  id: number;
  sender: 'user' | 'assistant';
  content: string;
  feedback: ChatFeedbackValue | null;
  isFallback: boolean;
  fallbackReason: string | null;
  piiMasked: boolean;
  guardrailStatus: ChatGuardrailStatus | null;
  hasSufficientData: boolean;
  needsStaffContact: boolean;
  dishCards: ChatDishCard[];
  bookingPrefillUrl: string | null;
  suggestedActions: string[];
  model: string | null;
  latencyMs: number | null;
  retryText: string | null;
}

function fromHistoryItem(item: ChatMessageHistoryItem): UiChatMessage {
  return {
    id: item.id,
    sender: item.sender,
    content: item.content,
    feedback: item.feedback,
    isFallback: item.is_fallback,
    fallbackReason: item.fallback_reason,
    piiMasked: item.pii_masked,
    guardrailStatus: item.guardrail_status,
    hasSufficientData: item.has_sufficient_data ?? true,
    needsStaffContact: item.needs_staff_contact ?? false,
    dishCards: item.dish_cards,
    bookingPrefillUrl: item.booking_prefill_url,
    suggestedActions: item.suggested_actions,
    model: item.model,
    latencyMs: item.latency_ms,
    retryText: null,
  };
}

function readStoredSessionId(): string | null {
  if (typeof window === 'undefined') {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(CHAT_SESSION_STORAGE_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

function writeStoredSessionId(sessionId: string | null): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    if (sessionId) {
      window.localStorage.setItem(CHAT_SESSION_STORAGE_KEY, sessionId);
    } else {
      window.localStorage.removeItem(CHAT_SESSION_STORAGE_KEY);
    }
  } catch {
    // Bỏ qua nếu trình duyệt chặn storage
  }
}

function readDraftQuantities(): Record<number, number> {
  if (typeof window === 'undefined') {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(DRAFT_DISHES_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as DraftSelectedDish[];
    if (!Array.isArray(parsed)) return {};
    const map: Record<number, number> = {};
    for (const entry of parsed) {
      if (entry?.dish?.id && typeof entry.quantity === 'number') {
        map[entry.dish.id] = entry.quantity;
      }
    }
    return map;
  } catch {
    return {};
  }
}

function addDishCardToDraftTray(card: ChatDishCard): number {
  if (typeof window === 'undefined') {
    return 1;
  }
  let entries: DraftSelectedDish[] = [];
  try {
    const raw = window.localStorage.getItem(DRAFT_DISHES_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as DraftSelectedDish[];
      if (Array.isArray(parsed)) {
        entries = parsed;
      }
    }
  } catch {
    entries = [];
  }

  let nextQuantity = 1;
  const existingIdx = entries.findIndex((item) => item?.dish?.id === card.id);
  if (existingIdx >= 0) {
    nextQuantity = Math.min(
      MAX_DISH_QUANTITY,
      (entries[existingIdx].quantity || 0) + 1,
    );
    entries[existingIdx] = {
      ...entries[existingIdx],
      quantity: nextQuantity,
    };
  } else {
    entries.push({
      dish: {
        id: card.id,
        code: card.code,
        category_id: 0,
        category_name: card.category,
        name: card.name,
        description: null,
        price_vnd: card.price,
        price_formatted: card.price_formatted,
        currency: 'VND',
        image_url: card.image_url,
        tags: card.tags,
        status: 'available',
        status_label: 'Đang bán',
        can_add_to_order: true,
      },
      quantity: 1,
    });
  }

  try {
    window.localStorage.setItem(
      DRAFT_DISHES_STORAGE_KEY,
      JSON.stringify(entries),
    );
    window.dispatchEvent(new CustomEvent('emenu:draft-dishes-updated'));
  } catch {
    // Bỏ qua nếu trình duyệt chặn storage
  }
  return nextQuantity;
}

export function ChatWidget() {
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(() =>
    readStoredSessionId(),
  );
  const [health, setHealth] = useState<ChatHealthResponse | null>(null);
  const [liveFallbackActive, setLiveFallbackActive] = useState<boolean | null>(
    null,
  );
  const [messages, setMessages] = useState<UiChatMessage[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isBootstrapping, setIsBootstrapping] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [pendingFeedbackId, setPendingFeedbackId] = useState<number | null>(
    null,
  );
  const [draftQuantities, setDraftQuantities] = useState<Record<number, number>>(
    () => readDraftQuantities(),
  );
  const [failedImageIds, setFailedImageIds] = useState<Record<number, boolean>>(
    {},
  );

  const hasLoadedOnOpenRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!isOpen || hasLoadedOnOpenRef.current) {
      return;
    }
    hasLoadedOnOpenRef.current = true;
    setDraftQuantities(readDraftQuantities());

    let cancelled = false;

    const bootstrapWidget = async () => {
      setIsBootstrapping(true);
      try {
        const [healthResult, historyResult] = await Promise.allSettled([
          fetchChatHealth(),
          sessionId
            ? fetchChatSessionMessages(sessionId)
            : Promise.resolve(null),
        ]);

        if (cancelled) return;

        if (healthResult.status === 'fulfilled' && healthResult.value) {
          setHealth(healthResult.value);
          setLiveFallbackActive(null);
        }

        if (historyResult.status === 'fulfilled' && historyResult.value) {
          if (historyResult.value.is_expired) {
            writeStoredSessionId(null);
            setSessionId(null);
            setMessages([]);
          } else {
            setMessages(historyResult.value.messages.map(fromHistoryItem));
          }
        } else if (historyResult.status === 'rejected' && sessionId) {
          writeStoredSessionId(null);
          setSessionId(null);
        }
      } finally {
        if (!cancelled) {
          setIsBootstrapping(false);
        }
      }
    };

    void bootstrapWidget();

    return () => {
      cancelled = true;
    };
  }, [isOpen, sessionId]);

  useEffect(() => {
    if (!isOpen) return;
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [isOpen, messages.length, isSending]);

  useEffect(() => {
    if (isOpen) {
      inputRef.current?.focus();
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  const handleStartNewConversation = () => {
    writeStoredSessionId(null);
    setSessionId(null);
    setLiveFallbackActive(null);
    setMessages([]);
    setInputValue('');
    inputRef.current?.focus();
  };

  const ensureActiveSession = async (): Promise<string> => {
    if (sessionId) {
      return sessionId;
    }
    const created = await createChatSession({ channel: 'web', locale: 'vi-VN' });
    setSessionId(created.session_id);
    writeStoredSessionId(created.session_id);
    return created.session_id;
  };

  const dispatchMessage = async (rawText: string) => {
    const trimmed = rawText.trim();
    if (!trimmed || isSending) {
      return;
    }

    const tempUserId = -Date.now();
    const optimisticUserMsg: UiChatMessage = {
      id: tempUserId,
      sender: 'user',
      content: trimmed,
      feedback: null,
      isFallback: false,
      fallbackReason: null,
      piiMasked: false,
      guardrailStatus: null,
      hasSufficientData: true,
      needsStaffContact: false,
      dishCards: [],
      bookingPrefillUrl: null,
      suggestedActions: [],
      model: null,
      latencyMs: null,
      retryText: null,
    };

    setMessages((prev) => [...prev, optimisticUserMsg]);
    setInputValue('');
    setIsSending(true);

    try {
      let activeSessionId = await ensureActiveSession();
      let response;
      try {
        response = await sendChatMessage({
          session_id: activeSessionId,
          message: trimmed,
        });
      } catch (firstErr) {
        const parsedErr = extractChatApiError(firstErr);
        if (
          parsedErr.code === 'SESSION_NOT_FOUND' ||
          parsedErr.code === 'SESSION_EXPIRED' ||
          parsedErr.status === 404 ||
          parsedErr.status === 410
        ) {
          writeStoredSessionId(null);
          setSessionId(null);
          const freshSession = await createChatSession({
            channel: 'web',
            locale: 'vi-VN',
          });
          activeSessionId = freshSession.session_id;
          setSessionId(activeSessionId);
          writeStoredSessionId(activeSessionId);
          response = await sendChatMessage({
            session_id: activeSessionId,
            message: trimmed,
          });
        } else {
          throw firstErr;
        }
      }

      if (response.session_id !== activeSessionId) {
        setSessionId(response.session_id);
        writeStoredSessionId(response.session_id);
      }

      const assistantMsg: UiChatMessage = {
        id: response.message_id,
        sender: 'assistant',
        content: response.reply,
        feedback: null,
        isFallback: response.is_fallback,
        fallbackReason: response.fallback_reason,
        piiMasked: response.pii_masked,
        guardrailStatus: response.guardrail_status,
        hasSufficientData: response.has_sufficient_data ?? true,
        needsStaffContact: response.needs_staff_contact ?? false,
        dishCards: response.dish_cards,
        bookingPrefillUrl: response.booking_prefill_url,
        suggestedActions: response.suggested_actions,
        model: response.model,
        latencyMs: response.latency_ms,
        retryText: response.is_fallback ? trimmed : null,
      };
      setLiveFallbackActive(response.is_fallback);
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const parsed = extractChatApiError(err);
      const fallbackMsg: UiChatMessage = {
        id: -(Date.now() + 1),
        sender: 'assistant',
        content: parsed.message,
        feedback: null,
        isFallback: true,
        fallbackReason: parsed.code ?? 'client_network_error',
        piiMasked: false,
        guardrailStatus: null,
        hasSufficientData: false,
        needsStaffContact: true,
        dishCards: [],
        bookingPrefillUrl: null,
        suggestedActions: ['Xem thực đơn', 'Đặt bàn ngay'],
        model: 'fallback-ui',
        latencyMs: null,
        retryText: trimmed,
      };
      setLiveFallbackActive(true);
      setMessages((prev) => [...prev, fallbackMsg]);
    } finally {
      setIsSending(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void dispatchMessage(inputValue);
  };

  const handleFeedback = async (
    messageId: number,
    value: ChatFeedbackValue,
  ) => {
    if (messageId <= 0 || pendingFeedbackId !== null) {
      return;
    }
    setPendingFeedbackId(messageId);
    try {
      await submitChatFeedback(messageId, {
        feedback: value,
        session_id: sessionId,
      });
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId ? { ...msg, feedback: value } : msg,
        ),
      );
    } catch {
      // Giữ nguyên UI để khách có thể bấm thử lại
    } finally {
      setPendingFeedbackId(null);
    }
  };

  const handleAddDish = (card: ChatDishCard) => {
    const qty = addDishCardToDraftTray(card);
    setDraftQuantities((prev) => ({ ...prev, [card.id]: qty }));
  };

  const handleSuggestedAction = (actionLabel: string) => {
    const normalized = actionLabel.trim().toLowerCase();
    if (normalized.startsWith('liên hệ nhân viên')) {
      return;
    }
    if (normalized.includes('thực đơn')) {
      navigate('/menu');
      return;
    }
    if (normalized.includes('đặt bàn') && !normalized.includes('19:') && !normalized.includes('lúc')) {
      navigate('/booking');
      return;
    }
    void dispatchMessage(actionLabel);
  };

  const statusIsOnline =
    liveFallbackActive !== null
      ? !liveFallbackActive
      : health?.status === 'ok' && !health.is_fallback;
  const showStatusBadge = health !== null || liveFallbackActive !== null;

  return (
    <>
      {!isOpen && (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          aria-label="Mở Trợ lý AI Vườn Phố"
          className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2.5 rounded-full bg-brand px-4 py-3 text-sm font-semibold text-white shadow-xl hover:bg-brand-dark transition-all focus:outline-none focus:ring-2 focus:ring-brand/50"
        >
          <span
            aria-hidden="true"
            className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-300"
          />
          <span>Trợ lý AI</span>
        </button>
      )}

      {isOpen && (
        <section
          aria-label="Khung trò chuyện Trợ lý AI Vườn Phố"
          className="fixed bottom-4 right-4 z-50 w-[calc(100vw-2rem)] sm:w-[410px] h-[min(82vh,640px)] flex flex-col rounded-2xl border border-stone-200 bg-cream shadow-2xl overflow-hidden"
        >
          <header className="bg-brand text-white px-4 py-3 flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-serif text-lg font-semibold leading-tight">
                  Trợ lý AI Vườn Phố
                </span>
                {showStatusBadge && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      statusIsOnline
                        ? 'bg-emerald-500/20 text-emerald-100'
                        : 'bg-amber-400/20 text-amber-100'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-1.5 w-1.5 rounded-full ${
                        statusIsOnline ? 'bg-emerald-300' : 'bg-amber-300'
                      }`}
                    />
                    {statusIsOnline ? 'AI trực tuyến' : 'Chế độ dự phòng'}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-stone-200 mt-0.5">
                Trợ lý ảo tự động • Tư vấn món ăn, chính sách & đặt bàn
              </p>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={handleStartNewConversation}
                className="rounded-lg bg-white/10 hover:bg-white/20 px-2.5 py-1 text-xs font-medium text-white transition-colors"
                title="Bắt đầu cuộc trò chuyện mới"
              >
                Phiên mới
              </button>
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Đóng Trợ lý AI"
                className="rounded-lg bg-white/10 hover:bg-white/20 w-7 h-7 inline-flex items-center justify-center text-base font-semibold text-white transition-colors"
              >
                ×
              </button>
            </div>
          </header>

          <div className="bg-brand-soft/80 border-b border-stone-200 px-3.5 py-1.5 text-[11px] text-brand-dark">
            Bảo mật PII tự động • Giá & trạng thái món đồng bộ theo thực đơn
          </div>

          <div className="flex-1 overflow-y-auto px-3.5 py-3 space-y-3">
            {isBootstrapping && (
              <div className="text-xs text-stone-500 text-center py-2">
                Đang tải hội thoại...
              </div>
            )}

            {messages.length === 0 && !isBootstrapping && (
              <div className="space-y-3">
                <div className="rounded-2xl rounded-tl-sm bg-white border border-stone-200 p-3 text-sm text-stone-800 shadow-sm">
                  <p className="font-medium text-brand">
                    Xin chào! Em là Trợ lý ảo AI của Nhà hàng Ẩm thực Vườn Phố.
                  </p>
                  <p className="mt-1 text-xs text-stone-600 leading-relaxed">
                    Em có thể gợi ý món ăn theo ngân sách/khẩu vị, giải đáp chính sách đặt cọc và hỗ trợ kiểm tra bàn trống theo khung giờ GMT+7.
                  </p>
                </div>

                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-stone-500 mb-1.5">
                    Gợi ý câu hỏi nhanh
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {QUICK_STARTER_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => void dispatchMessage(prompt)}
                        className="rounded-full border border-brand/25 bg-white px-3 py-1.5 text-xs font-medium text-brand hover:bg-brand-soft transition-colors text-left"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {messages.map((msg) =>
              msg.sender === 'user' ? (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-brand px-3.5 py-2.5 text-sm text-white shadow-sm whitespace-pre-line">
                    {msg.content}
                  </div>
                </div>
              ) : (
                <div key={msg.id} className="flex justify-start">
                  <div className="max-w-[92%] rounded-2xl rounded-tl-sm bg-white border border-stone-200 px-3.5 py-2.5 text-sm text-stone-800 shadow-sm space-y-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex items-center rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-semibold text-stone-600">
                        Trợ lý AI
                      </span>
                      {msg.piiMasked && (
                        <span className="inline-flex items-center rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-medium text-brand">
                          Đã ẩn thông tin cá nhân
                        </span>
                      )}
                      {msg.guardrailStatus === 'warned' && (
                        <span className="inline-flex items-center rounded-full bg-hold-bg px-2 py-0.5 text-[10px] font-medium text-hold-text">
                          Lưu ý dị ứng / sức khỏe
                        </span>
                      )}
                    </div>

                    <p className="whitespace-pre-line leading-relaxed">
                      {msg.content}
                    </p>

                    {msg.isFallback && (
                      <div className="rounded-xl bg-hold-bg/80 border border-amber-200 px-3 py-2 text-xs text-hold-text space-y-1.5">
                        <p className="font-medium">
                          {getFallbackNoticeText(msg.fallbackReason)}
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <Link
                            to="/menu"
                            className="inline-flex items-center rounded-lg bg-white px-2.5 py-1 font-semibold text-brand border border-brand/20 hover:bg-brand-soft"
                          >
                            Xem thực đơn →
                          </Link>
                          <Link
                            to="/booking"
                            className="inline-flex items-center rounded-lg bg-brand px-2.5 py-1 font-semibold text-white hover:bg-brand-dark"
                          >
                            Đặt bàn ngay →
                          </Link>
                          {msg.retryText && (
                            <button
                              type="button"
                              disabled={isSending}
                              onClick={() => void dispatchMessage(msg.retryText!)}
                              className="inline-flex items-center rounded-lg border border-amber-400 bg-white px-2.5 py-1 font-semibold text-hold-text hover:bg-amber-50 disabled:opacity-50"
                            >
                              Thử lại
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    {(msg.needsStaffContact || !msg.hasSufficientData) && !msg.isFallback && (
                      <div className="rounded-xl bg-brand-soft/75 border border-brand/20 px-3 py-2 text-xs text-brand-dark space-y-1.5">
                        <p className="font-medium">
                          Cần nhân viên hỗ trợ xác nhận trực tiếp:
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <a
                            href={STAFF_HOTLINE_TEL}
                            className="inline-flex items-center rounded-lg bg-brand px-2.5 py-1 font-semibold text-white hover:bg-brand-dark"
                          >
                            Gọi nhân viên: {STAFF_HOTLINE_DISPLAY}
                          </a>
                          <Link
                            to="/menu"
                            className="inline-flex items-center rounded-lg bg-white px-2.5 py-1 font-semibold text-brand border border-brand/20 hover:bg-brand-soft"
                          >
                            Xem thực đơn →
                          </Link>
                        </div>
                      </div>
                    )}

                    {msg.dishCards.length > 0 && (
                      <div className="space-y-2 pt-1">
                        {msg.dishCards.map((card) => {
                          const imageUrl = failedImageIds[card.id]
                            ? null
                            : resolveMenuImageUrl(card.image_url);
                          const addedQty = draftQuantities[card.id] ?? 0;
                          return (
                            <div
                              key={card.id}
                              className="flex items-center gap-2.5 rounded-xl border border-stone-200 bg-cream-subtle/60 p-2"
                            >
                              {imageUrl ? (
                                <img
                                  src={imageUrl}
                                  alt={card.name}
                                  onError={() =>
                                    setFailedImageIds((prev) => ({
                                      ...prev,
                                      [card.id]: true,
                                    }))
                                  }
                                  className="h-14 w-14 rounded-lg object-cover shrink-0 border border-stone-200"
                                />
                              ) : (
                                <div className="h-14 w-14 rounded-lg bg-brand-soft text-brand flex items-center justify-center text-xs font-serif font-semibold shrink-0">
                                  VP
                                </div>
                              )}
                              <div className="min-w-0 flex-1">
                                <p className="text-xs font-semibold text-stone-900 line-clamp-2 leading-snug">
                                  {card.name}
                                </p>
                                <p className="text-[11px] font-medium text-brand mt-0.5">
                                  {card.price_formatted}
                                </p>
                                {card.tags.length > 0 && (
                                  <p className="text-[10px] text-stone-500 truncate">
                                    {card.tags.join(' • ')}
                                  </p>
                                )}
                              </div>
                              <div className="flex flex-col items-end gap-1 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => handleAddDish(card)}
                                  className="rounded-lg bg-brand px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-brand-dark transition-colors"
                                >
                                  {addedQty > 0
                                    ? `Đã thêm (${addedQty})`
                                    : '+ Thêm vào đơn'}
                                </button>
                                {addedQty > 0 && (
                                  <Link
                                    to="/menu"
                                    className="text-[10px] font-medium text-brand hover:underline"
                                  >
                                    Mở Thực đơn →
                                  </Link>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {msg.bookingPrefillUrl && (
                      <Link
                        to={msg.bookingPrefillUrl}
                        className="flex items-center justify-between rounded-xl bg-brand px-3 py-2 text-xs font-semibold text-white hover:bg-brand-dark transition-colors"
                      >
                        <span>Mở biểu mẫu đặt bàn (đã điền sẵn)</span>
                        <span aria-hidden="true">→</span>
                      </Link>
                    )}

                    {msg.suggestedActions.length > 0 && !msg.isFallback && (
                      <div className="flex flex-wrap gap-1.5 pt-0.5">
                        {msg.suggestedActions.map((action) => (
                          <button
                            key={action}
                            type="button"
                            onClick={() => handleSuggestedAction(action)}
                            className="rounded-full border border-stone-300 bg-cream px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:border-brand hover:text-brand transition-colors"
                          >
                            {action}
                          </button>
                        ))}
                      </div>
                    )}

                    {msg.id > 0 && (
                      <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-stone-100 text-[11px] text-stone-500">
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            aria-pressed={msg.feedback === 'helpful'}
                            disabled={pendingFeedbackId === msg.id}
                            onClick={() => void handleFeedback(msg.id, 'helpful')}
                            className={`rounded-md px-2 py-0.5 border transition-colors ${
                              msg.feedback === 'helpful'
                                ? 'border-brand bg-brand-soft text-brand font-semibold'
                                : 'border-stone-200 hover:border-stone-300 text-stone-600'
                            }`}
                          >
                            Hữu ích
                          </button>
                          <button
                            type="button"
                            aria-pressed={msg.feedback === 'unhelpful'}
                            disabled={pendingFeedbackId === msg.id}
                            onClick={() =>
                              void handleFeedback(msg.id, 'unhelpful')
                            }
                            className={`rounded-md px-2 py-0.5 border transition-colors ${
                              msg.feedback === 'unhelpful'
                                ? 'border-cancel-text bg-cancel-bg text-cancel-text font-semibold'
                                : 'border-stone-200 hover:border-stone-300 text-stone-600'
                            }`}
                          >
                            Không hữu ích
                          </button>
                        </div>
                        {msg.feedback && (
                          <span className="text-[10px] text-brand">
                            Đã ghi nhận đánh giá
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ),
            )}

            {isSending && (
              <div className="flex justify-start">
                <div className="rounded-2xl rounded-tl-sm bg-white border border-stone-200 px-3.5 py-2 text-xs text-stone-500 shadow-sm">
                  Trợ lý AI đang trả lời...
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          <form
            onSubmit={handleSubmit}
            className="border-t border-stone-200 bg-white px-3 py-2.5 flex items-center gap-2"
          >
            <input
              ref={inputRef}
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              maxLength={1000}
              disabled={isSending}
              placeholder="Hỏi món ăn, chính sách hoặc đặt bàn..."
              aria-label="Nhập tin nhắn cho Trợ lý AI"
              className="flex-1 rounded-xl border border-stone-300 bg-cream px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-brand focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={isSending || !inputValue.trim()}
              className="rounded-xl bg-brand px-3.5 py-2 text-sm font-semibold text-white hover:bg-brand-dark transition-colors disabled:opacity-50"
            >
              Gửi
            </button>
          </form>
          {inputValue.length >= 800 && (
            <div className="text-[10px] text-stone-500 text-right px-3.5 pb-1.5 bg-white">
              {inputValue.length}/1000
            </div>
          )}
        </section>
      )}
    </>
  );
}
