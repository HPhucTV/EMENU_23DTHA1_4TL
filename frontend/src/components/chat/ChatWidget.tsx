import { QueryClientContext } from '@tanstack/react-query';
import {
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useOptionalAuth } from '../../context/AuthContext';
import { extractApiError } from '../../services/authApi';
import {
  createChatSession,
  extractChatApiError,
  fetchChatHealth,
  fetchChatSessionMessages,
  sendChatMessage,
  submitChatFeedback,
} from '../../services/chatApi';
import {
  addReservationCartItem,
  fetchMyReservations,
  fetchReservationCart,
  updateReservationCartItem,
} from '../../services/reservationsApi';
import type {
  ChatDishCard,
  ChatFeedbackValue,
  ChatGuardrailStatus,
  ChatHealthResponse,
  ChatMessageHistoryItem,
} from '../../types/chat';
import type { ReservationCartResponse } from '../../types/reservations';
import { ChatDishCardItem } from './ChatDishCardItem';
import {
  ChatFallbackBanner,
  STAFF_HOTLINE_DISPLAY,
} from './ChatFallbackBanner';
import { ChatFeedbackBar } from './ChatFeedbackBar';
import {
  addDishCardToDraftTray,
  dispatchReservationCartUpdated,
  DRAFT_DISHES_UPDATED_EVENT,
  extractReservationIdFromLocation,
  isHoldStillActive,
  MAX_DISH_QUANTITY,
  readDraftQuantities,
  readStoredSessionId,
  RESERVATION_CART_UPDATED_EVENT,
  writeStoredSessionId,
} from './chatStorage';

const QUICK_STARTER_PROMPTS = [
  'Gợi ý món cho 4 người khoảng 500k',
  'Gợi ý món chay dưới 100k',
  'Chính sách đặt cọc và hoàn tiền',
  'Nhà hàng mở cửa mấy giờ?',
];

interface UiChatMessage {
  id: number;
  sender: 'user' | 'assistant';
  content: string;
  feedback: ChatFeedbackValue | null;
  feedbackNote: string | null;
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
    feedbackNote: item.feedback_note,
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

export function ChatWidget() {
  const navigate = useNavigate();
  const location = useLocation();
  const auth = useOptionalAuth();
  const queryClient = useContext(QueryClientContext);
  const isAuthenticated = Boolean(auth?.isAuthenticated);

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
  const [feedbackErrors, setFeedbackErrors] = useState<
    Record<number, string | null>
  >({});

  // Trạng thái giỏ món đặt trước US-21 (đơn đang gắn hoặc khay nháp)
  const [attachedCart, setAttachedCart] =
    useState<ReservationCartResponse | null>(null);
  const [draftQuantities, setDraftQuantities] = useState<Record<number, number>>(
    () => readDraftQuantities(),
  );
  const [addingDishIds, setAddingDishIds] = useState<Record<number, boolean>>(
    {},
  );
  const [dishErrors, setDishErrors] = useState<Record<number, string | null>>(
    {},
  );
  const [cartNotice, setCartNotice] = useState<string | null>(null);

  const hasLoadedOnOpenRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const urlReservationId = useMemo(
    () => extractReservationIdFromLocation(location.pathname, location.search),
    [location.pathname, location.search],
  );

  // Đồng bộ giỏ US-21 đang hoạt động khi người dùng đã đăng nhập và mở khung chat
  const refreshAttachedCart = useCallback(async () => {
    if (!isAuthenticated) {
      setAttachedCart(null);
      return;
    }

    let targetResId = urlReservationId;
    if (targetResId === null) {
      try {
        const pendingRes = await fetchMyReservations('pending_deposit');
        const activeHold = pendingRes.items.find(
          (item) =>
            item.status === 'pending_deposit' &&
            isHoldStillActive(item.hold_expires_at, item.remaining_hold_seconds),
        );
        if (activeHold) {
          targetResId = activeHold.id;
        }
      } catch {
        setAttachedCart(null);
        return;
      }
    }

    if (targetResId === null) {
      setAttachedCart(null);
      return;
    }

    try {
      const cart = await fetchReservationCart(targetResId);
      setAttachedCart(cart);
    } catch {
      setAttachedCart(null);
    }
  }, [isAuthenticated, urlReservationId]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    void refreshAttachedCart();
  }, [isOpen, refreshAttachedCart]);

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

  // Lắng nghe đồng bộ 2 chiều với MenuPage (cả khay nháp lẫn giỏ US-21)
  useEffect(() => {
    const handleDraftSync = () => {
      setDraftQuantities(readDraftQuantities());
    };
    const handleCartSync = (event: Event) => {
      const custom = event as CustomEvent<ReservationCartResponse | undefined>;
      if (custom.detail && typeof custom.detail.reservation_id === 'number') {
        setAttachedCart(custom.detail);
      }
    };
    window.addEventListener(DRAFT_DISHES_UPDATED_EVENT, handleDraftSync);
    window.addEventListener(RESERVATION_CART_UPDATED_EVENT, handleCartSync);
    return () => {
      window.removeEventListener(DRAFT_DISHES_UPDATED_EVENT, handleDraftSync);
      window.removeEventListener(
        RESERVATION_CART_UPDATED_EVENT,
        handleCartSync,
      );
    };
  }, []);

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
    setFeedbackErrors({});
    setDishErrors({});
    setCartNotice(null);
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
      feedbackNote: null,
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
        feedbackNote: null,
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
        feedbackNote: null,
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
    note?: string | null,
  ) => {
    if (messageId <= 0 || pendingFeedbackId !== null) {
      return;
    }
    setPendingFeedbackId(messageId);
    setFeedbackErrors((prev) => ({ ...prev, [messageId]: null }));
    try {
      const payload = {
        feedback: value,
        session_id: sessionId,
        ...(note !== undefined ? { note } : {}),
      };
      const result = await submitChatFeedback(messageId, payload);
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId
            ? {
                ...msg,
                feedback: result.feedback,
                feedbackNote: result.note ?? msg.feedbackNote,
              }
            : msg,
        ),
      );
    } catch {
      setFeedbackErrors((prev) => ({
        ...prev,
        [messageId]: 'Chưa lưu được đánh giá, vui lòng thử lại.',
      }));
    } finally {
      setPendingFeedbackId(null);
    }
  };

  // Bản đồ số lượng theo dish_id từ giỏ US-21 đang gắn (nếu có)
  const attachedCartItemMap = useMemo(() => {
    const map = new Map<number, { itemId: number; quantity: number }>();
    if (attachedCart) {
      for (const item of attachedCart.items) {
        map.set(item.dish_id, { itemId: item.id, quantity: item.quantity });
      }
    }
    return map;
  }, [attachedCart]);

  const maxQuantityPerDish =
    attachedCart?.max_quantity_per_dish ?? MAX_DISH_QUANTITY;
  const menuLinkPath = attachedCart
    ? `/menu?reservation_id=${attachedCart.reservation_id}`
    : '/menu';

  const handleAddDish = async (card: ChatDishCard) => {
    if (addingDishIds[card.id]) {
      return;
    }
    setDishErrors((prev) => ({ ...prev, [card.id]: null }));

    // Trường hợp 1: Khách đang có đơn đặt bàn hoạt động -> thêm thẳng vào giỏ US-21 qua API
    if (attachedCart) {
      if (!attachedCart.can_edit_items) {
        setDishErrors((prev) => ({
          ...prev,
          [card.id]:
            attachedCart.edit_locked_reason ||
            'Đã quá hạn chót chỉnh sửa món đặt trước của đơn này.',
        }));
        return;
      }

      const existing = attachedCartItemMap.get(card.id);
      if (existing && existing.quantity >= maxQuantityPerDish) {
        setDishErrors((prev) => ({
          ...prev,
          [card.id]: `Mỗi món chỉ được đặt tối đa ${maxQuantityPerDish} phần trong một đơn.`,
        }));
        return;
      }

      setAddingDishIds((prev) => ({ ...prev, [card.id]: true }));
      try {
        const updatedCart = existing
          ? await updateReservationCartItem(
              attachedCart.reservation_id,
              existing.itemId,
              { quantity: existing.quantity + 1 },
            )
          : await addReservationCartItem(attachedCart.reservation_id, {
              dish_id: card.id,
              quantity: 1,
            });

        setAttachedCart(updatedCart);
        queryClient?.setQueryData(
          ['reservation-cart', updatedCart.reservation_id],
          updatedCart,
        );
        dispatchReservationCartUpdated(updatedCart);
        setCartNotice(
          `Đã thêm "${card.name}" vào giỏ đơn ${updatedCart.reservation_code}.`,
        );
      } catch (err) {
        const parsed = extractApiError(err);
        setDishErrors((prev) => ({
          ...prev,
          [card.id]: parsed.message,
        }));
        void queryClient?.invalidateQueries({
          queryKey: ['reservation-cart', attachedCart.reservation_id],
        });
      } finally {
        setAddingDishIds((prev) => ({ ...prev, [card.id]: false }));
      }
      return;
    }

    // Trường hợp 2: Khách chưa tạo đơn giữ bàn -> lưu vào khay nháp dùng chung với trang Thực đơn (US-21)
    const { quantity, reachedMax } = addDishCardToDraftTray(
      card,
      maxQuantityPerDish,
    );
    setDraftQuantities((prev) => ({ ...prev, [card.id]: quantity }));
    if (reachedMax && (draftQuantities[card.id] ?? 0) >= maxQuantityPerDish) {
      setDishErrors((prev) => ({
        ...prev,
        [card.id]: `Mỗi món chỉ được chọn tối đa ${maxQuantityPerDish} phần.`,
      }));
    } else {
      setCartNotice(
        `Đã thêm "${card.name}" vào khay chọn món (${quantity} phần).`,
      );
    }
  };

  const handleSuggestedAction = (
    actionLabel: string,
    bookingPrefillUrl?: string | null,
  ) => {
    const normalized = actionLabel.trim().toLowerCase();
    if (
      normalized.startsWith('liên hệ nhân viên') ||
      normalized.startsWith('liên hệ lễ tân')
    ) {
      return;
    }
    if (normalized.includes('thực đơn')) {
      navigate(menuLinkPath);
      return;
    }
    if (
      normalized.includes('ngày khác') ||
      normalized.includes('khung giờ khác')
    ) {
      void dispatchMessage(actionLabel);
      return;
    }
    if (normalized.includes('xác nhận đặt bàn')) {
      navigate(bookingPrefillUrl ?? '/booking');
      return;
    }
    if (
      normalized.includes('đặt bàn') &&
      !normalized.includes(':') &&
      !normalized.includes('lúc')
    ) {
      navigate(bookingPrefillUrl ?? '/booking');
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
                Trợ lý ảo tự động • Tư vấn món ăn, chính sách &amp; đặt bàn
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
            Bảo mật PII tự động • Giá &amp; trạng thái món đồng bộ theo thực đơn
          </div>

          {attachedCart && (
            <div
              data-testid="chat-attached-cart-bar"
              className="bg-emerald-50/90 border-b border-emerald-200 px-3.5 py-1.5 flex items-center justify-between gap-2 text-[11px] text-emerald-900"
            >
              <span className="truncate">
                Giỏ đơn{' '}
                <strong className="font-mono">
                  {attachedCart.reservation_code}
                </strong>{' '}
                (Bàn {attachedCart.table_code}) •{' '}
                <strong>{attachedCart.total_quantity}</strong> món
              </span>
              <Link
                to={`/menu?reservation_id=${attachedCart.reservation_id}`}
                className="shrink-0 font-semibold text-brand hover:underline"
              >
                Mở giỏ →
              </Link>
            </div>
          )}

          {cartNotice && (
            <div
              role="status"
              data-testid="chat-cart-notice"
              className="bg-white border-b border-stone-200 px-3.5 py-1.5 flex items-center justify-between gap-2 text-[11px] text-emerald-800"
            >
              <span className="truncate">✓ {cartNotice}</span>
              <button
                type="button"
                onClick={() => setCartNotice(null)}
                className="shrink-0 text-[10px] font-semibold text-stone-500 hover:text-stone-800"
              >
                Đóng
              </button>
            </div>
          )}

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
                    Em có thể gợi ý món ăn theo ngân sách/khẩu vị, giải đáp
                    chính sách đặt cọc và hỗ trợ kiểm tra bàn trống theo khung
                    giờ GMT+7.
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
                      <ChatFallbackBanner
                        mode="fallback"
                        fallbackReason={msg.fallbackReason}
                        retryText={msg.retryText}
                        isSending={isSending}
                        menuPath={menuLinkPath}
                        onRetry={(text) => void dispatchMessage(text)}
                      />
                    )}

                    {(msg.needsStaffContact || !msg.hasSufficientData) &&
                      !msg.isFallback && (
                        <ChatFallbackBanner
                          mode="staff_handover"
                          menuPath={menuLinkPath}
                        />
                      )}

                    {msg.dishCards.length > 0 && (
                      <div className="space-y-2 pt-1">
                        {msg.dishCards.map((card) => {
                          const addedQty = attachedCart
                            ? (attachedCartItemMap.get(card.id)?.quantity ?? 0)
                            : (draftQuantities[card.id] ?? 0);
                          return (
                            <ChatDishCardItem
                              key={card.id}
                              card={card}
                              addedQuantity={addedQty}
                              maxQuantity={maxQuantityPerDish}
                              attachedReservationId={
                                attachedCart?.reservation_id ?? null
                              }
                              attachedReservationCode={
                                attachedCart?.reservation_code ?? null
                              }
                              isAdding={Boolean(addingDishIds[card.id])}
                              isLocked={Boolean(
                                attachedCart && !attachedCart.can_edit_items,
                              )}
                              errorMessage={dishErrors[card.id] ?? null}
                              onAddDish={(target) => void handleAddDish(target)}
                            />
                          );
                        })}
                      </div>
                    )}

                    {msg.bookingPrefillUrl && (
                      <div className="space-y-1.5">
                        <Link
                          to={msg.bookingPrefillUrl}
                          className="flex items-center justify-between rounded-xl bg-brand px-3 py-2 text-xs font-semibold text-white hover:bg-brand-dark transition-colors"
                        >
                          <span>Mở biểu mẫu đặt bàn (đã điền sẵn)</span>
                          <span aria-hidden="true">→</span>
                        </Link>
                        {!isAuthenticated && (
                          <Link
                            to={`/login?next=${encodeURIComponent(msg.bookingPrefillUrl)}`}
                            data-testid="chat-booking-login-link"
                            className="flex items-center justify-between rounded-xl border border-brand/30 bg-brand-soft/80 px-3 py-2 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
                          >
                            <span>Đăng nhập &amp; giữ thông tin đặt bàn</span>
                            <span aria-hidden="true">→</span>
                          </Link>
                        )}
                      </div>
                    )}

                    {msg.suggestedActions.length > 0 && !msg.isFallback && (
                      <div className="flex flex-wrap gap-1.5 pt-0.5">
                        {msg.suggestedActions.map((action) => (
                          <button
                            key={action}
                            type="button"
                            onClick={() =>
                              handleSuggestedAction(
                                action,
                                msg.bookingPrefillUrl,
                              )
                            }
                            className="rounded-full border border-stone-300 bg-cream px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:border-brand hover:text-brand transition-colors"
                          >
                            {action}
                          </button>
                        ))}
                      </div>
                    )}

                    {msg.id > 0 && (
                      <ChatFeedbackBar
                        messageId={msg.id}
                        feedback={msg.feedback}
                        feedbackNote={msg.feedbackNote}
                        isPending={pendingFeedbackId === msg.id}
                        errorMessage={feedbackErrors[msg.id] ?? null}
                        onSubmitFeedback={handleFeedback}
                      />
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

          <div className="bg-white px-3.5 pb-2 flex items-center justify-between gap-2 text-[10px] text-stone-500">
            <span>
              Trợ lý AI có thể nhầm • Dị ứng thực phẩm vui lòng gọi{' '}
              {STAFF_HOTLINE_DISPLAY}
            </span>
            {inputValue.length >= 800 && (
              <span className="shrink-0 font-mono">
                {inputValue.length}/1000
              </span>
            )}
          </div>
        </section>
      )}
    </>
  );
}
