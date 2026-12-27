import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { formatCountdownMMSS } from '../components/HoldCountdownBanner';
import { ENV } from '../config/env';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import { fetchReservationDepositTransactions } from '../services/paymentsApi';
import {
  cancelReservation,
  fetchMyReservations,
  fetchReservationCancelPreview,
  fetchReservationNotifications,
  fetchReservationPreDepositSummary,
} from '../services/reservationsApi';
import type { DepositTransactionDetail } from '../types/payments';
import type {
  CancellationPolicyTier,
  NotificationStatus,
  ReservationCancelResponse,
  ReservationDetail,
  ReservationStatus,
} from '../types/reservations';

type BookingTabKey = 'upcoming' | 'completed' | 'cancelled';

const UPCOMING_STATUSES: ReadonlySet<ReservationStatus> = new Set([
  'pending_deposit',
  'confirmed',
  'checked_in',
]);

const CANCELLED_STATUSES: ReadonlySet<ReservationStatus> = new Set([
  'cancelled',
  'expired',
  'no_show',
]);

const DEFAULT_POLICY_TIERS: CancellationPolicyTier[] = [
  {
    condition: 'Trước giờ hẹn từ 24 giờ',
    refund_percent: 100,
    refund_label: 'Hoàn 100%',
  },
  {
    condition: 'Từ 2 đến dưới 24 giờ',
    refund_percent: 50,
    refund_label: 'Hoàn 50%',
  },
  {
    condition: 'Dưới 2 giờ hoặc không đến',
    refund_percent: 0,
    refund_label: 'Không hoàn cọc',
  },
];

function formatVietnameseWeekdayDate(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  const parsed = new Date(`${ymd}T12:00:00+07:00`);
  if (Number.isNaN(parsed.getTime())) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  const weekday = new Intl.DateTimeFormat('vi-VN', {
    timeZone: ENV.TIMEZONE,
    weekday: 'long',
  }).format(parsed);
  const capitalized = weekday.charAt(0).toUpperCase() + weekday.slice(1);
  return `${capitalized}, ${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatShortDate(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatCutoffLabel(isoString: string | null | undefined): string | null {
  if (!isoString) return null;
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return null;
  const timePart = new Intl.DateTimeFormat('vi-VN', {
    timeZone: ENV.TIMEZONE,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
  const datePart = new Intl.DateTimeFormat('vi-VN', {
    timeZone: ENV.TIMEZONE,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(date);
  return `${timePart}, ${datePart}`;
}

function getStatusBadgeClass(status: ReservationStatus): string {
  switch (status) {
    case 'confirmed':
      return 'text-brand';
    case 'pending_deposit':
      return 'text-hold-text';
    case 'checked_in':
      return 'text-emerald-800';
    case 'completed':
      return 'text-stone-600';
    case 'cancelled':
    case 'no_show':
      return 'text-cancel-text';
    case 'expired':
      return 'text-stone-500';
    default:
      return 'text-stone-700';
  }
}

function getStatusPillClass(status: ReservationStatus): string {
  switch (status) {
    case 'confirmed':
      return 'bg-brand-soft text-brand';
    case 'pending_deposit':
      return 'bg-hold-bg text-hold-text';
    case 'checked_in':
      return 'bg-emerald-100 text-emerald-900';
    case 'completed':
      return 'bg-stone-100 text-stone-700';
    case 'cancelled':
    case 'no_show':
      return 'bg-cancel-bg text-cancel-text';
    case 'expired':
      return 'bg-stone-100 text-stone-600';
    default:
      return 'bg-stone-100 text-stone-700';
  }
}

function getTxnBadgeClass(status: DepositTransactionDetail['status']): string {
  switch (status) {
    case 'success':
    case 'refunded':
      return 'bg-emerald-100 text-emerald-900';
    case 'need_refund':
    case 'manual_refund':
      return 'bg-amber-100 text-amber-900';
    case 'pending':
      return 'bg-hold-bg text-hold-text';
    case 'failed':
      return 'bg-cancel-bg text-cancel-text';
    default:
      return 'bg-stone-100 text-stone-700';
  }
}

function getNotificationBadgeClass(status: NotificationStatus): string {
  switch (status) {
    case 'sent':
      return 'bg-emerald-100 text-emerald-900';
    case 'pending':
      return 'bg-hold-bg text-hold-text';
    case 'failed':
      return 'bg-cancel-bg text-cancel-text';
    case 'skipped':
    default:
      return 'bg-stone-100 text-stone-600';
  }
}

function computeHoldRemainingSeconds(
  holdExpiresAt: string | null,
  fallbackSeconds: number,
): number {
  if (holdExpiresAt) {
    const ms = Date.parse(holdExpiresAt);
    if (!Number.isNaN(ms)) {
      return Math.max(0, Math.ceil((ms - Date.now()) / 1000));
    }
  }
  return Math.max(0, fallbackSeconds);
}

export function MyBookingsPage() {
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<BookingTabKey>('upcoming');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showContactInfo, setShowContactInfo] = useState(false);
  const [cancelModalOpen, setCancelModalOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelBanner, setCancelBanner] =
    useState<ReservationCancelResponse | null>(null);
  const [, setCountdownTick] = useState(0);

  const listQuery = useQuery({
    queryKey: ['my-reservations'],
    queryFn: () => fetchMyReservations(),
    staleTime: 15_000,
  });

  const allItems = useMemo(
    () => listQuery.data?.items ?? [],
    [listQuery.data?.items],
  );

  const grouped = useMemo(() => {
    const upcoming = allItems
      .filter((item) => UPCOMING_STATUSES.has(item.status))
      .sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at));
    const completed = allItems
      .filter((item) => item.status === 'completed')
      .sort((a, b) => Date.parse(b.start_at) - Date.parse(a.start_at));
    const cancelled = allItems
      .filter((item) => CANCELLED_STATUSES.has(item.status))
      .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
    return { upcoming, completed, cancelled };
  }, [allItems]);

  const tabItems = grouped[activeTab];

  const selectedReservation: ReservationDetail | null = useMemo(() => {
    if (tabItems.length === 0) return null;
    if (selectedId !== null) {
      const found = tabItems.find((item) => item.id === selectedId);
      if (found) return found;
    }
    return tabItems[0];
  }, [tabItems, selectedId]);

  // Cập nhật đồng hồ đếm ngược giữ chỗ mỗi giây nếu đơn đang chọn ở trạng thái Chờ cọc
  const hasActivePendingHold =
    selectedReservation?.status === 'pending_deposit';
  useEffect(() => {
    if (!hasActivePendingHold) return;
    const timer = window.setInterval(() => {
      setCountdownTick((tick) => tick + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [hasActivePendingHold]);

  const holdRemainingSeconds =
    selectedReservation?.status === 'pending_deposit'
      ? computeHoldRemainingSeconds(
          selectedReservation.hold_expires_at,
          selectedReservation.remaining_hold_seconds,
        )
      : 0;

  useEffect(() => {
    if (
      selectedReservation?.status === 'pending_deposit' &&
      holdRemainingSeconds === 0 &&
      selectedReservation.hold_expires_at !== null
    ) {
      void queryClient.invalidateQueries({ queryKey: ['my-reservations'] });
    }
  }, [
    selectedReservation?.id,
    selectedReservation?.status,
    selectedReservation?.hold_expires_at,
    holdRemainingSeconds,
    queryClient,
  ]);

  const summaryQuery = useQuery({
    queryKey: ['reservation-predeposit-summary', selectedReservation?.id],
    queryFn: () => fetchReservationPreDepositSummary(selectedReservation!.id),
    enabled: selectedReservation !== null,
    staleTime: 15_000,
    retry: 0,
  });

  const transactionsQuery = useQuery({
    queryKey: ['reservation-deposit-transactions', selectedReservation?.id],
    queryFn: () =>
      fetchReservationDepositTransactions(selectedReservation!.id),
    enabled: selectedReservation !== null,
    staleTime: 15_000,
    retry: 0,
  });

  const notificationsQuery = useQuery({
    queryKey: ['reservation-notifications', selectedReservation?.id],
    queryFn: () => fetchReservationNotifications(selectedReservation!.id),
    enabled: selectedReservation !== null,
    staleTime: 15_000,
    retry: 0,
  });

  const cancelPreviewQuery = useQuery({
    queryKey: ['reservation-cancel-preview', selectedReservation?.id],
    queryFn: () => fetchReservationCancelPreview(selectedReservation!.id),
    enabled: cancelModalOpen && selectedReservation !== null,
    staleTime: 0,
    gcTime: 0,
    retry: 0,
  });

  const cancelMutation = useMutation({
    mutationFn: ({
      reservationId,
      reason,
    }: {
      reservationId: number;
      reason: string;
    }) =>
      cancelReservation(reservationId, {
        reason: reason.trim() ? reason.trim() : null,
      }),
    onSuccess: (data) => {
      setCancelModalOpen(false);
      setCancelReason('');
      setCancelBanner(data);
      setActiveTab('cancelled');
      setSelectedId(data.reservation.id);
      void queryClient.invalidateQueries({ queryKey: ['my-reservations'] });
      void queryClient.invalidateQueries({
        queryKey: ['reservation-predeposit-summary', data.reservation.id],
      });
      void queryClient.invalidateQueries({
        queryKey: ['reservation-deposit-transactions', data.reservation.id],
      });
      void queryClient.invalidateQueries({
        queryKey: ['reservation-notifications', data.reservation.id],
      });
      void queryClient.invalidateQueries({ queryKey: ['ops-table-status-map'] });
      void queryClient.invalidateQueries({ queryKey: ['table-availability'] });
    },
  });

  const handleSelectTab = (tab: BookingTabKey) => {
    setActiveTab(tab);
    setSelectedId(null);
    setCancelModalOpen(false);
    setCancelReason('');
    cancelMutation.reset();
  };

  const handleOpenCancelModal = () => {
    setCancelReason('');
    cancelMutation.reset();
    setCancelModalOpen(true);
  };

  const handleCloseCancelModal = () => {
    if (cancelMutation.isPending) return;
    setCancelModalOpen(false);
    setCancelReason('');
    cancelMutation.reset();
  };

  const summary = summaryQuery.data ?? null;
  const transactions = transactionsQuery.data?.items ?? [];
  const notifications = notificationsQuery.data?.items ?? [];
  const policyTiers =
    summary?.cancellation_policy.tiers ?? DEFAULT_POLICY_TIERS;

  const displayItemLines =
    summary?.total_item_lines ?? selectedReservation?.item_lines_count ?? 0;
  const displayTotalQty =
    summary?.total_quantity ?? selectedReservation?.total_item_quantity ?? 0;
  const displayTotalFood =
    summary?.total_food_amount ?? selectedReservation?.total_food_amount ?? 0;
  const canEditItems =
    summary?.can_edit_items ?? selectedReservation?.can_edit_items ?? false;
  const editCutoffText = formatCutoffLabel(
    summary?.edit_cutoff_at ?? selectedReservation?.edit_cutoff_at,
  );
  const noshowGraceMinutes = selectedReservation?.noshow_grace_minutes ?? 15;
  const canCancel = selectedReservation?.can_cancel ?? false;

  const tabs: Array<{ key: BookingTabKey; label: string; count: number }> = [
    { key: 'upcoming', label: 'Sắp tới', count: grouped.upcoming.length },
    {
      key: 'completed',
      label: 'Đã hoàn thành',
      count: grouped.completed.length,
    },
    { key: 'cancelled', label: 'Đã hủy', count: grouped.cancelled.length },
  ];

  const preview = cancelPreviewQuery.data ?? null;

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      {/* Tiêu đề trang (Figma 05_dat_cho_cua_toi) */}
      <header>
        <h1 className="font-serif text-4xl font-semibold tracking-tight text-brand-dark sm:text-[42px]">
          Đặt chỗ của tôi
        </h1>
        <p className="mt-2 text-sm text-stone-600">
          Quản lý cuộc hẹn và những bữa ăn sắp tới của bạn.
        </p>
      </header>

      {/* Thanh 3 tab lọc nhóm trạng thái */}
      <div
        role="tablist"
        aria-label="Phân loại đơn đặt chỗ"
        className="mt-7 grid grid-cols-1 gap-3 sm:max-w-2xl sm:grid-cols-3"
      >
        {tabs.map((tab) => {
          const isActive = activeTab === tab.key;
          const labelText =
            tab.key === 'upcoming' || tab.count > 0
              ? `${tab.label} (${tab.count})`
              : tab.label;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={isActive}
              data-testid={`tab-${tab.key}`}
              onClick={() => handleSelectTab(tab.key)}
              className={`rounded-xl px-5 py-3 text-left text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-brand text-white shadow-sm'
                  : 'bg-brand-soft/80 text-stone-700 hover:bg-brand-muted/80'
              }`}
            >
              {labelText}
            </button>
          );
        })}
      </div>

      {/* Banner thông báo vừa hủy đơn thành công */}
      {cancelBanner && (
        <div
          role="status"
          data-testid="cancel-success-banner"
          className="mt-6 flex items-start justify-between gap-4 rounded-2xl border border-brand-muted bg-brand-soft/90 px-5 py-4 text-sm text-brand-dark"
        >
          <div className="space-y-1">
            <p className="font-semibold">
              ✓ Đã hủy đơn {cancelBanner.reservation.code} · Bàn đã được giải
              phóng
            </p>
            <p className="text-stone-700">{cancelBanner.message}</p>
            {cancelBanner.refund_request && (
              <p className="text-xs text-stone-600">
                Mã yêu cầu hoàn cọc:{' '}
                <span className="font-mono font-semibold text-brand-dark">
                  {cancelBanner.refund_request.txn_ref}
                </span>{' '}
                · Trạng thái:{' '}
                <span className="font-medium">
                  {cancelBanner.refund_request.status_label}
                </span>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCancelBanner(null)}
            className="text-xs font-medium text-stone-500 hover:text-stone-800"
          >
            Đóng
          </button>
        </div>
      )}

      {/* Trạng thái tải dữ liệu / lỗi */}
      {listQuery.isLoading && (
        <div
          role="status"
          className="mt-8 rounded-2xl border border-stone-200/70 bg-white p-10 text-center text-sm text-stone-500"
        >
          Đang tải danh sách đặt chỗ của bạn...
        </div>
      )}

      {listQuery.isError && (
        <div
          role="alert"
          className="mt-8 rounded-2xl border border-cancel-text/25 bg-cancel-bg/60 p-6 text-sm text-cancel-text"
        >
          <p className="font-semibold">Không thể tải danh sách đặt chỗ</p>
          <p className="mt-1">{extractApiError(listQuery.error).message}</p>
          <button
            type="button"
            onClick={() => void listQuery.refetch()}
            className="mt-3 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-cancel-text shadow-sm hover:bg-stone-50"
          >
            Thử lại
          </button>
        </div>
      )}

      {!listQuery.isLoading && !listQuery.isError && (
        <>
          {/* Banner trạng thái nổi bật cho đơn đang chọn (Figma 05) */}
          {selectedReservation && !cancelBanner && (
            <div className="mt-6">
              {selectedReservation.status === 'confirmed' && (
                <div className="rounded-2xl border border-brand-muted bg-brand-soft/80 px-5 py-4">
                  <p className="text-base font-semibold text-brand-dark">
                    ✓ Cuộc hẹn đã được xác nhận
                  </p>
                  <p className="mt-1 text-xs text-stone-600">
                    Email xác nhận đã được xếp hàng gửi. Bạn sẽ được nhắc lịch
                    trước 24 giờ và 2 giờ.
                  </p>
                </div>
              )}

              {selectedReservation.status === 'pending_deposit' && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300/60 bg-hold-bg/80 px-5 py-4">
                  <div>
                    <p className="text-base font-semibold text-hold-text">
                      Đơn đang giữ bàn tạm thời — chờ thanh toán cọc
                    </p>
                    <p className="mt-1 text-xs text-hold-text/90">
                      Vui lòng hoàn tất đặt cọc trước khi hết thời gian giữ chỗ,
                      nếu không hệ thống sẽ tự động giải phóng bàn.
                    </p>
                  </div>
                  <div className="rounded-xl bg-white/80 px-4 py-2 text-right shadow-sm">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-hold-text/80">
                      Còn lại
                    </p>
                    <p className="font-mono text-lg font-bold text-hold-text">
                      {formatCountdownMMSS(holdRemainingSeconds)}
                    </p>
                  </div>
                </div>
              )}

              {selectedReservation.status === 'checked_in' && (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-5 py-4">
                  <p className="text-base font-semibold text-emerald-900">
                    ✓ Bạn đang dùng bữa tại nhà hàng
                  </p>
                  <p className="mt-1 text-xs text-emerald-800">
                    Chúc bạn ngon miệng tại Nhà hàng Ẩm thực Vườn Phố. Khoản cọc
                    sẽ được trừ trực tiếp vào hóa đơn.
                  </p>
                </div>
              )}

              {selectedReservation.status === 'cancelled' && (
                <div className="rounded-2xl border border-cancel-text/20 bg-cancel-bg/55 px-5 py-4">
                  <p className="text-base font-semibold text-cancel-text">
                    Đơn đặt chỗ đã được hủy
                  </p>
                  <p className="mt-1 text-xs text-stone-700">
                    {selectedReservation.refund_request_ref
                      ? `Bàn ${selectedReservation.table_code} đã được giải phóng. Yêu cầu hoàn cọc ${selectedReservation.refund_request_ref} đang ở trạng thái "${selectedReservation.refund_request_status_label ?? 'Cần hoàn cọc'}".`
                      : `Bàn ${selectedReservation.table_code} đã được giải phóng và sẵn sàng phục vụ lượt đặt mới.`}
                  </p>
                </div>
              )}

              {selectedReservation.status === 'expired' && (
                <div className="rounded-2xl border border-stone-200 bg-stone-100/90 px-5 py-4">
                  <p className="text-base font-semibold text-stone-800">
                    Đơn giữ chỗ tạm thời đã hết hạn
                  </p>
                  <p className="mt-1 text-xs text-stone-600">
                    Quá thời gian giữ bàn chưa hoàn tất đặt cọc; bạn có thể đặt
                    lại khung giờ mới bên dưới.
                  </p>
                </div>
              )}

              {selectedReservation.status === 'no_show' && (
                <div className="rounded-2xl border border-cancel-text/20 bg-cancel-bg/45 px-5 py-4">
                  <p className="text-base font-semibold text-cancel-text">
                    Đơn được ghi nhận không đến
                  </p>
                  <p className="mt-1 text-xs text-stone-700">
                    Theo chính sách nhà hàng, đơn không đến sau{' '}
                    {noshowGraceMinutes} phút không được hoàn lại tiền cọc.
                  </p>
                </div>
              )}

              {selectedReservation.status === 'completed' && (
                <div className="rounded-2xl border border-brand-muted bg-brand-soft/65 px-5 py-4">
                  <p className="text-base font-semibold text-brand-dark">
                    ✓ Đã hoàn thành bữa ăn
                  </p>
                  <p className="mt-1 text-xs text-stone-600">
                    Cảm ơn bạn đã ghé thăm Nhà hàng Ẩm thực Vườn Phố. Rất hân
                    hạnh được đón tiếp bạn lần sau.
                  </p>
                </div>
              )}
            </div>
          )}

          {/* Bố cục 2 cột chính */}
          <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
            {/* Cột trái: Danh sách (nếu >= 2 đơn) + Thẻ chi tiết đơn */}
            <section className="space-y-5 lg:col-span-8">
              {tabItems.length === 0 ? (
                <div
                  data-testid="bookings-empty-state"
                  className="rounded-2xl border border-stone-200/70 bg-white px-6 py-14 text-center shadow-sm"
                >
                  <h2 className="font-serif text-2xl font-medium text-brand-dark">
                    {activeTab === 'upcoming'
                      ? 'Bạn chưa có cuộc hẹn sắp tới nào'
                      : activeTab === 'completed'
                        ? 'Chưa có đơn đặt chỗ đã hoàn thành'
                        : 'Chưa có đơn đặt chỗ nào bị hủy'}
                  </h2>
                  <p className="mx-auto mt-2 max-w-md text-sm text-stone-500">
                    {activeTab === 'upcoming'
                      ? 'Chọn ngày, khung giờ và bàn yêu thích tại Vườn Phố chỉ trong vài bước.'
                      : 'Lịch sử các đơn đặt chỗ của bạn sẽ hiển thị đầy đủ tại đây.'}
                  </p>
                  <Link
                    to="/booking"
                    className="mt-6 inline-flex items-center gap-2 rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-dark"
                  >
                    <span>Đặt bàn ngay</span>
                    <span aria-hidden="true">→</span>
                  </Link>
                </div>
              ) : (
                <>
                  {tabItems.length > 1 && (
                    <div
                      data-testid="booking-list"
                      className="space-y-2.5"
                      aria-label="Danh sách đơn đặt chỗ trong mục hiện tại"
                    >
                      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                        Chọn đơn để xem chi tiết ({tabItems.length})
                      </p>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {tabItems.map((item) => {
                          const isSelected =
                            selectedReservation?.id === item.id;
                          return (
                            <button
                              key={item.id}
                              type="button"
                              data-testid={`booking-list-item-${item.id}`}
                              onClick={() => {
                                setSelectedId(item.id);
                                setCancelBanner(null);
                              }}
                              className={`flex flex-col rounded-2xl border bg-white p-4 text-left transition-all ${
                                isSelected
                                  ? 'border-brand ring-2 ring-brand/15 shadow-sm'
                                  : 'border-stone-200/80 hover:border-brand/40'
                              }`}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <span className="font-mono text-sm font-semibold text-brand-dark">
                                  {item.code}
                                </span>
                                <span
                                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${getStatusPillClass(
                                    item.status,
                                  )}`}
                                >
                                  {item.status_label}
                                </span>
                              </div>
                              <p className="mt-2 text-sm font-medium text-stone-900">
                                {formatShortDate(item.booking_date)} ·{' '}
                                {item.start_time}–{item.end_time}
                              </p>
                              <p className="mt-0.5 text-xs text-stone-500">
                                {item.area_name} · {item.table_code} ·{' '}
                                {item.guest_count} khách
                              </p>
                              <div className="mt-3 flex items-center justify-between border-t border-stone-100 pt-2.5 text-xs">
                                <span className="text-stone-500">
                                  {item.deposit_paid > 0
                                    ? 'Đã cọc'
                                    : 'Cọc yêu cầu'}
                                </span>
                                <span className="font-semibold text-stone-900">
                                  {formatVND(
                                    item.deposit_paid > 0
                                      ? item.deposit_paid
                                      : item.deposit_required,
                                  )}
                                </span>
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {selectedReservation && (
                    <article
                      data-testid="booking-detail-card"
                      className="rounded-2xl border border-stone-200/70 bg-white p-6 shadow-sm sm:p-8"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <h2
                            data-testid="booking-detail-code"
                            className="font-serif text-3xl font-medium tracking-tight text-brand-dark"
                          >
                            {selectedReservation.code}
                          </h2>
                          <p
                            data-testid="booking-detail-status"
                            className={`mt-1 text-[11px] font-semibold uppercase tracking-[0.14em] ${getStatusBadgeClass(
                              selectedReservation.status,
                            )}`}
                          >
                            {selectedReservation.status_label}
                          </p>
                        </div>
                        <span className="text-xs text-stone-400">
                          Tạo lúc{' '}
                          {formatDateTimeGMT7(selectedReservation.created_at)}
                        </span>
                      </div>

                      <dl className="mt-7 space-y-4 text-sm">
                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Ngày dùng bữa
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {formatVietnameseWeekdayDate(
                              selectedReservation.booking_date,
                            )}
                          </dd>
                        </div>

                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Thời gian
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {selectedReservation.start_time}–
                            {selectedReservation.end_time} (GMT+7)
                          </dd>
                        </div>

                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Chỗ ngồi
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {selectedReservation.area_name} ·{' '}
                            {selectedReservation.table_code} ·{' '}
                            {selectedReservation.guest_count} khách
                          </dd>
                        </div>

                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Món đặt trước
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {displayItemLines > 0
                              ? `${displayTotalQty} món · Tổng ${formatVND(
                                  displayTotalFood,
                                )}`
                              : 'Chưa đặt món trước'}
                          </dd>
                        </div>

                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Đã đặt cọc
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {selectedReservation.deposit_paid > 0
                              ? `${formatVND(
                                  selectedReservation.deposit_paid,
                                )} · ${
                                  selectedReservation.latest_payment_provider_label ??
                                  'Thanh toán Sandbox'
                                }`
                              : `Chưa thanh toán · Cần cọc ${formatVND(
                                  selectedReservation.deposit_required,
                                )}`}
                          </dd>
                        </div>

                        <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                          <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                            Ghi chú
                          </dt>
                          <dd className="font-medium text-stone-900">
                            {selectedReservation.note || 'Không có ghi chú'}
                          </dd>
                        </div>

                        {selectedReservation.status === 'cancelled' && (
                          <>
                            <div className="flex flex-col gap-1 border-t border-stone-100 pt-4 sm:flex-row sm:items-baseline sm:gap-6">
                              <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                                Thời điểm hủy
                              </dt>
                              <dd className="font-medium text-stone-900">
                                {selectedReservation.cancelled_at
                                  ? `${formatDateTimeGMT7(
                                      selectedReservation.cancelled_at,
                                    )} (GMT+7)`
                                  : '—'}
                              </dd>
                            </div>

                            <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                              <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                                Lý do hủy
                              </dt>
                              <dd className="font-medium text-stone-900">
                                {selectedReservation.cancel_reason ||
                                  'Không ghi lý do'}
                              </dd>
                            </div>

                            <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-6">
                              <dt className="text-stone-500 sm:w-44 sm:shrink-0">
                                Hoàn cọc
                              </dt>
                              <dd
                                data-testid="booking-detail-refund"
                                className="flex flex-wrap items-center gap-2 font-medium text-stone-900"
                              >
                                {selectedReservation.refund_amount > 0 ? (
                                  <>
                                    <span>
                                      {formatVND(
                                        selectedReservation.refund_amount,
                                      )}
                                    </span>
                                    {selectedReservation.refund_request_status_label && (
                                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                                        {
                                          selectedReservation.refund_request_status_label
                                        }
                                      </span>
                                    )}
                                    {selectedReservation.refund_request_ref && (
                                      <span className="font-mono text-xs text-stone-500">
                                        {selectedReservation.refund_request_ref}
                                      </span>
                                    )}
                                  </>
                                ) : (
                                  <span className="text-stone-600">
                                    0 ₫ (Không phát sinh hoàn cọc)
                                  </span>
                                )}
                              </dd>
                            </div>
                          </>
                        )}
                      </dl>

                      {/* Nhóm nút thao tác (Figma 05) */}
                      <div className="mt-8 flex flex-wrap gap-3">
                        {selectedReservation.status === 'pending_deposit' && (
                          <Link
                            to={`/booking/${selectedReservation.id}/confirm`}
                            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-dark"
                          >
                            Tiếp tục đặt cọc →
                          </Link>
                        )}

                        {(selectedReservation.status === 'pending_deposit' ||
                          selectedReservation.status === 'confirmed') &&
                          (canEditItems ? (
                            <Link
                              to={`/menu?reservation_id=${selectedReservation.id}`}
                              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand-soft px-6 py-2.5 text-sm font-medium text-brand-dark transition-colors hover:bg-brand-muted"
                            >
                              Chỉnh sửa món
                            </Link>
                          ) : (
                            <button
                              type="button"
                              disabled
                              title="Đã quá hạn chót chỉnh sửa món trước 2 giờ"
                              className="inline-flex min-h-[42px] cursor-not-allowed items-center justify-center rounded-xl bg-stone-100 px-6 py-2.5 text-sm font-medium text-stone-400"
                            >
                              Đã khóa sửa món
                            </button>
                          ))}

                        {canCancel && (
                          <button
                            type="button"
                            data-testid="open-cancel-modal-btn"
                            onClick={handleOpenCancelModal}
                            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-cancel-bg px-6 py-2.5 text-sm font-medium text-cancel-text transition-colors hover:bg-[#f0d4cf]"
                          >
                            Hủy đặt chỗ
                          </button>
                        )}

                        {(selectedReservation.status === 'cancelled' ||
                          selectedReservation.status === 'expired' ||
                          selectedReservation.status === 'completed' ||
                          selectedReservation.status === 'no_show') && (
                          <Link
                            to={`/booking?area_id=${selectedReservation.area_id}&guests=${selectedReservation.guest_count}`}
                            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand-soft px-6 py-2.5 text-sm font-medium text-brand-dark transition-colors hover:bg-brand-muted"
                          >
                            Đặt bàn lại →
                          </Link>
                        )}
                      </div>

                      {/* Chi tiết món đặt trước (giá chốt unit_price_locked) */}
                      {summary && summary.items.length > 0 && (
                        <div className="mt-8 border-t border-stone-100 pt-6">
                          <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                            Chi tiết món đặt trước ({summary.total_item_lines}{' '}
                            món)
                          </h3>
                          <ul
                            data-testid="booking-detail-items"
                            className="mt-3 divide-y divide-stone-100"
                          >
                            {summary.items.map((item) => (
                              <li
                                key={item.id}
                                className="flex items-start justify-between gap-4 py-3 text-sm"
                              >
                                <div>
                                  <p className="font-medium text-stone-900">
                                    {item.dish_name}{' '}
                                    <span className="text-stone-500">
                                      × {item.quantity}
                                    </span>
                                  </p>
                                  <p className="text-xs text-stone-500">
                                    Giá chốt: {formatVND(item.unit_price_locked)}
                                    {item.note ? ` · ${item.note}` : ''}
                                  </p>
                                </div>
                                <span className="shrink-0 font-semibold text-stone-900">
                                  {formatVND(item.line_total)}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Lịch sử giao dịch cọc & hoàn cọc */}
                      {transactions.length > 0 && (
                        <div className="mt-7 border-t border-stone-100 pt-6">
                          <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                            Lịch sử giao dịch cọc & hoàn cọc
                          </h3>
                          <ul
                            data-testid="booking-detail-transactions"
                            className="mt-3 space-y-2.5"
                          >
                            {transactions.map((txn) => (
                              <li
                                key={txn.id}
                                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-stone-100 bg-cream/50 px-4 py-3 text-xs"
                              >
                                <div>
                                  <p className="font-semibold text-stone-900">
                                    {txn.txn_type === 'refund'
                                      ? 'Yêu cầu hoàn cọc'
                                      : 'Đặt cọc'}{' '}
                                    ·{' '}
                                    <span className="font-mono font-medium">
                                      {txn.txn_ref}
                                    </span>
                                  </p>
                                  <p className="mt-0.5 text-stone-500">
                                    {txn.provider_label} ·{' '}
                                    {formatDateTimeGMT7(txn.created_at)} (GMT+7)
                                  </p>
                                </div>
                                <div className="flex items-center gap-2.5">
                                  <span className="text-sm font-semibold text-stone-900">
                                    {formatVND(txn.amount)}
                                  </span>
                                  <span
                                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${getTxnBadgeClass(
                                      txn.status,
                                    )}`}
                                  >
                                    {txn.status_label}
                                  </span>
                                </div>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Nhật ký gửi Email xác nhận & hủy đặt chỗ (FR-10 — US-27) */}
                      {notifications.length > 0 && (
                        <div className="mt-7 border-t border-stone-100 pt-6">
                          <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                            Lịch sử thông báo Email
                          </h3>
                          <ul
                            data-testid="booking-detail-notifications"
                            className="mt-3 space-y-2.5"
                          >
                            {notifications.map((notif) => (
                              <li
                                key={notif.id}
                                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-stone-100 bg-cream/50 px-4 py-3 text-xs"
                              >
                                <div>
                                  <p className="font-semibold text-stone-900">
                                    {notif.event_label}
                                  </p>
                                  <p className="mt-0.5 text-stone-500">
                                    {notif.recipient || 'Email tài khoản'} ·{' '}
                                    {formatDateTimeGMT7(
                                      notif.sent_at ?? notif.created_at,
                                    )}{' '}
                                    (GMT+7)
                                    {notif.retry_count > 0
                                      ? ` · Thử lại ${notif.retry_count}/${notif.max_retries}`
                                      : ''}
                                  </p>
                                  {notif.status === 'failed' &&
                                    notif.error_message && (
                                      <p className="mt-1 text-[11px] text-cancel-text">
                                        Lỗi: {notif.error_message}
                                      </p>
                                    )}
                                </div>
                                <span
                                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${getNotificationBadgeClass(
                                    notif.status,
                                  )}`}
                                >
                                  {notif.status_label}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </article>
                  )}
                </>
              )}
            </section>

            {/* Cột phải: Thẻ "An tâm trước giờ hẹn" (Figma 05) */}
            <aside className="rounded-2xl border border-stone-200/70 bg-white p-6 shadow-sm sm:p-8 lg:col-span-4">
              <h2 className="font-serif text-3xl font-medium tracking-tight text-brand-dark">
                An tâm trước giờ hẹn
              </h2>

              <div className="mt-6 space-y-6 text-sm leading-relaxed">
                <div>
                  <h3 className="font-semibold text-stone-900">
                    Đến đúng giờ, cùng nhau thưởng thức
                  </h3>
                  <p className="mt-1.5 text-stone-600">
                    Nếu đến muộn, vui lòng liên hệ nhân viên. Sau{' '}
                    {noshowGraceMinutes} phút, nhà hàng có thể xử lý theo chính
                    sách không đến.
                  </p>
                </div>

                <div>
                  <h3 className="font-semibold text-stone-900">
                    Thay đổi kế hoạch?
                  </h3>
                  <p className="mt-1.5 text-stone-600">
                    Hệ thống sẽ hiển thị chính xác khoản hoàn cọc để bạn xem
                    trước khi xác nhận hủy.
                  </p>
                  <ul className="mt-3 space-y-1.5 rounded-xl bg-cream/70 p-3.5 text-xs text-stone-700">
                    {policyTiers.map((tier) => (
                      <li
                        key={tier.condition}
                        className="flex items-center justify-between gap-3"
                      >
                        <span>{tier.condition}</span>
                        <span className="shrink-0 font-semibold text-brand-dark">
                          {tier.refund_label}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="border-t border-stone-100 pt-4 text-xs text-stone-500 space-y-1">
                  {editCutoffText &&
                    selectedReservation &&
                    (selectedReservation.status === 'pending_deposit' ||
                      selectedReservation.status === 'confirmed') && (
                      <p>Chỉnh sửa món trước {editCutoffText}.</p>
                    )}
                  <p>Cọc được trừ trực tiếp vào hóa đơn dùng bữa.</p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setShowContactInfo((prev) => !prev)}
                aria-expanded={showContactInfo}
                className="mt-6 inline-flex min-h-[42px] w-full items-center justify-center rounded-xl bg-brand-soft px-4 py-2.5 text-sm font-medium text-brand-dark transition-colors hover:bg-brand-muted"
              >
                {showContactInfo ? 'Ẩn thông tin liên hệ' : 'Liên hệ nhân viên'}
              </button>

              {showContactInfo && (
                <div className="mt-3 space-y-1 rounded-xl border border-brand-muted bg-cream/60 p-4 text-xs text-stone-700">
                  <p className="font-semibold text-brand-dark">
                    Nhà hàng Ẩm thực Vườn Phố
                  </p>
                  <p>Địa chỉ: TP. Hồ Chí Minh (1 cơ sở)</p>
                  <p>Hotline lễ tân: 028 3899 4567 (10:00–22:00)</p>
                  <p>Email hỗ trợ: lienhe@vuonpho.vn</p>
                </div>
              )}
            </aside>
          </div>
        </>
      )}

      {/* Modal xác nhận hủy đặt chỗ & xem trước mức hoàn cọc (FR-09) */}
      {cancelModalOpen && selectedReservation && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-950/45 p-4 backdrop-blur-[1px]"
          role="presentation"
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="cancel-modal-title"
            data-testid="cancel-reservation-modal"
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-stone-200 bg-white p-6 shadow-xl"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-cancel-text">
                  Xác nhận hủy đặt chỗ
                </p>
                <h2
                  id="cancel-modal-title"
                  className="mt-1 font-serif text-2xl font-semibold text-brand-dark"
                >
                  Đơn {selectedReservation.code}
                </h2>
              </div>
              <button
                type="button"
                onClick={handleCloseCancelModal}
                disabled={cancelMutation.isPending}
                aria-label="Đóng hộp thoại hủy đặt chỗ"
                className="rounded-lg px-2 py-1 text-sm text-stone-400 hover:bg-stone-100 hover:text-stone-700"
              >
                ✕
              </button>
            </div>

            {cancelPreviewQuery.isLoading && (
              <div className="my-6 rounded-xl bg-cream/60 p-6 text-center text-sm text-stone-600">
                Đang tính mức hoàn cọc theo chính sách hiện hành...
              </div>
            )}

            {cancelPreviewQuery.isError && (
              <div
                role="alert"
                className="my-5 rounded-xl border border-cancel-text/25 bg-cancel-bg/60 p-4 text-xs text-cancel-text"
              >
                {extractApiError(cancelPreviewQuery.error).message}
              </div>
            )}

            {preview && (
              <div className="mt-5 space-y-4">
                <div className="rounded-xl border border-stone-200/80 bg-cream/50 px-4 py-3 text-xs text-stone-700">
                  <p className="font-semibold text-stone-900">
                    {formatShortDate(preview.booking_date)} ·{' '}
                    {preview.start_time}–{preview.end_time} (GMT+7)
                  </p>
                  <p className="mt-0.5 text-stone-500">
                    {preview.area_name} · Bàn {preview.table_code} · Trạng thái:{' '}
                    {preview.status_label}
                  </p>
                </div>

                {/* Bảng tính mức hoàn cọc */}
                <dl className="divide-y divide-stone-100 rounded-xl border border-stone-200/80 px-4 text-sm">
                  <div className="flex items-center justify-between gap-4 py-3">
                    <dt className="text-stone-500">Còn lại trước giờ hẹn</dt>
                    <dd
                      data-testid="cancel-preview-remaining"
                      className="font-medium text-stone-900"
                    >
                      {preview.remaining_label}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-4 py-3">
                    <dt className="text-stone-500">Tiền cọc đã thanh toán</dt>
                    <dd className="font-medium text-stone-900">
                      {formatVND(preview.deposit_paid)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-4 py-3">
                    <dt className="text-stone-500">Mức hoàn cọc áp dụng</dt>
                    <dd
                      data-testid="cancel-preview-tier"
                      className="font-semibold text-brand-dark"
                    >
                      {preview.refund_tier_label}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-4 py-3">
                    <dt className="font-semibold text-stone-900">
                      Số tiền dự kiến hoàn
                    </dt>
                    <dd
                      data-testid="cancel-preview-refund-amount"
                      className="text-base font-bold text-brand"
                    >
                      {formatVND(preview.refund_amount)}
                    </dd>
                  </div>
                  {preview.retained_amount > 0 && (
                    <div className="flex items-center justify-between gap-4 py-3 text-xs">
                      <dt className="text-stone-500">Phần cọc không hoàn</dt>
                      <dd className="font-semibold text-cancel-text">
                        {formatVND(preview.retained_amount)}
                      </dd>
                    </div>
                  )}
                </dl>

                {/* Cảnh báo mất cọc khi hủy sát giờ (< 2h) hoặc thông báo tạo yêu cầu hoàn */}
                {preview.is_forfeiting_deposit ? (
                  <div
                    role="alert"
                    data-testid="cancel-forfeit-warning"
                    className="rounded-xl border border-cancel-text/30 bg-cancel-bg/80 px-4 py-3 text-xs leading-relaxed text-cancel-text"
                  >
                    {preview.notice}
                  </div>
                ) : (
                  <div className="rounded-xl border border-brand-muted bg-brand-soft/65 px-4 py-3 text-xs leading-relaxed text-stone-700">
                    {preview.notice}
                  </div>
                )}

                {/* 3 mốc chính sách hoàn cọc đối chiếu */}
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                    Chính sách hoàn cọc áp dụng
                  </p>
                  <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-3">
                    {preview.policy.tiers.map((tier) => {
                      const matched =
                        tier.refund_percent === preview.refund_percent;
                      return (
                        <div
                          key={tier.condition}
                          className={`rounded-xl border px-3 py-2 text-xs ${
                            matched
                              ? 'border-brand bg-brand-soft/75 text-brand-dark'
                              : 'border-stone-200/70 bg-white text-stone-500'
                          }`}
                        >
                          <p className="font-semibold">{tier.refund_label}</p>
                          <p className="mt-0.5 text-[11px] leading-snug">
                            {tier.condition}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Ô nhập lý do hủy (tùy chọn) */}
                {preview.can_cancel && (
                  <div>
                    <label
                      htmlFor="cancel-reason-input"
                      className="block text-xs font-medium text-stone-700"
                    >
                      Lý do hủy (không bắt buộc)
                    </label>
                    <textarea
                      id="cancel-reason-input"
                      data-testid="cancel-reason-input"
                      rows={3}
                      maxLength={500}
                      value={cancelReason}
                      onChange={(event) => setCancelReason(event.target.value)}
                      placeholder="VD: Thay đổi lịch trình gia đình, sẽ đặt lại dịp khác..."
                      className="mt-1.5 w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                  </div>
                )}
              </div>
            )}

            {cancelMutation.isError && (
              <div
                role="alert"
                className="mt-4 rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-4 py-3 text-xs text-cancel-text"
              >
                {extractApiError(cancelMutation.error).message}
              </div>
            )}

            <div className="mt-6 flex flex-wrap justify-end gap-3">
              <button
                type="button"
                onClick={handleCloseCancelModal}
                disabled={cancelMutation.isPending}
                className="inline-flex min-h-[40px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-60"
              >
                Giữ lại đặt chỗ
              </button>
              <button
                type="button"
                data-testid="confirm-cancel-btn"
                disabled={
                  cancelPreviewQuery.isLoading ||
                  cancelMutation.isPending ||
                  !preview?.can_cancel
                }
                onClick={() => {
                  if (!preview?.can_cancel) return;
                  cancelMutation.mutate({
                    reservationId: selectedReservation.id,
                    reason: cancelReason,
                  });
                }}
                className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-cancel-text px-5 py-2 text-sm font-medium text-white transition-colors hover:bg-[#772e24] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {cancelMutation.isPending
                  ? 'Đang hủy đơn...'
                  : 'Xác nhận hủy đặt chỗ'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
