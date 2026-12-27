import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ENV } from '../config/env';
import { useAuth } from '../context/AuthContext';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  cancelOpsReservation,
  checkInOpsReservation,
  completeOpsReservation,
  fetchOpsOverdueCheckins,
  fetchOpsReassignOptions,
  fetchOpsReservationDetail,
  fetchOpsReservations,
  markOpsReservationNoShow,
  reassignOpsReservation,
} from '../services/reservationsApi';
import { fetchAreas } from '../services/tablesApi';
import type { DepositTransactionStatus } from '../types/payments';
import type {
  NotificationStatus,
  OpsCancelReservationPayload,
  OpsCancelReservationResponse,
  OpsReassignReservationPayload,
  OpsReassignReservationResponse,
  OpsReservationActionResponse,
  OpsReservationFilterParams,
  OpsReservationListItem,
  ReservationAuditLogItem,
  ReservationStatus,
} from '../types/reservations';

const STATUS_TABS: Array<{
  value: '' | ReservationStatus;
  label: string;
}> = [
  { value: '', label: 'Tất cả' },
  { value: 'confirmed', label: 'Đã xác nhận' },
  { value: 'checked_in', label: 'Đã đến' },
  { value: 'pending_deposit', label: 'Chờ cọc' },
  { value: 'completed', label: 'Hoàn thành' },
  { value: 'cancelled', label: 'Đã hủy' },
  { value: 'no_show', label: 'Không đến' },
  { value: 'expired', label: 'Hết hạn' },
];

const PAGE_SIZE = 10;
const TERMINAL_STATUSES = new Set<ReservationStatus>([
  'completed',
  'cancelled',
  'no_show',
  'expired',
]);

function getTodayGMT7Ymd(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: ENV.TIMEZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === 'year')?.value ?? '2026';
  const m = parts.find((p) => p.type === 'month')?.value ?? '12';
  const d = parts.find((p) => p.type === 'day')?.value ?? '01';
  return `${y}-${m}-${d}`;
}

function formatYmdToVi(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function getStatusBadgeClass(status: ReservationStatus): string {
  switch (status) {
    case 'confirmed':
      return 'bg-emerald-50 text-emerald-800 border border-emerald-200';
    case 'checked_in':
      return 'bg-sky-50 text-sky-800 border border-sky-200';
    case 'pending_deposit':
      return 'bg-amber-50 text-amber-800 border border-amber-200';
    case 'completed':
      return 'bg-stone-100 text-stone-700 border border-stone-200';
    case 'cancelled':
      return 'bg-rose-50 text-rose-700 border border-rose-200';
    case 'no_show':
      return 'bg-orange-50 text-orange-800 border border-orange-200';
    case 'expired':
      return 'bg-stone-100 text-stone-500 border border-stone-200';
  }
}

function getTxnBadgeClass(status: DepositTransactionStatus): string {
  switch (status) {
    case 'success':
    case 'refunded':
      return 'bg-emerald-50 text-emerald-800';
    case 'pending':
      return 'bg-amber-50 text-amber-800';
    case 'need_refund':
    case 'manual_refund':
      return 'bg-orange-50 text-orange-800';
    case 'failed':
      return 'bg-rose-50 text-rose-700';
  }
}

function getNotifBadgeClass(status: NotificationStatus): string {
  switch (status) {
    case 'sent':
      return 'bg-emerald-50 text-emerald-800';
    case 'pending':
      return 'bg-amber-50 text-amber-800';
    case 'failed':
      return 'bg-rose-50 text-rose-700';
    case 'skipped':
      return 'bg-stone-100 text-stone-600';
  }
}

const AUDIT_FIELD_LABELS: Record<string, string> = {
  table_code: 'Bàn',
  area_name: 'Khu vực',
  booking_date: 'Ngày',
  start_time: 'Giờ vào',
  end_time: 'Giờ ra',
  status: 'Trạng thái',
  deposit_paid: 'Đã cọc',
  refund_percent: 'Hoàn cọc (%)',
  policy_refund_percent: 'Chính sách (%)',
  refund_amount: 'Tiền hoàn',
  is_exception: 'Ngoại lệ',
  cancel_reason: 'Lý do hủy',
};

const AUDIT_HIDDEN_KEYS = new Set([
  'table_id',
  'area_id',
  'start_at',
  'end_at',
  'cancelled_at',
]);

function formatCompactJson(value: Record<string, unknown> | null): string | null {
  if (!value || Object.keys(value).length === 0) return null;
  const visibleEntries = Object.entries(value).filter(
    ([k]) => !AUDIT_HIDDEN_KEYS.has(k),
  );
  const sourceEntries =
    visibleEntries.length > 0 ? visibleEntries : Object.entries(value);
  const entries = sourceEntries.slice(0, 6).map(([k, v]) => {
    const label = AUDIT_FIELD_LABELS[k] ?? k;
    if (v === null || v === undefined) return `${label}: —`;
    if (typeof v === 'boolean') return `${label}: ${v ? 'Có' : 'Không'}`;
    if (typeof v === 'object') return `${label}: ${JSON.stringify(v)}`;
    return `${label}: ${String(v)}`;
  });
  return entries.join(' · ');
}

function formatAuditTransition(log: ReservationAuditLogItem): string | null {
  const oldStr = formatCompactJson(log.old_value);
  const newStr = formatCompactJson(log.new_value);
  if (oldStr && newStr) {
    return `Trước: ${oldStr} → Sau: ${newStr}`;
  }
  if (newStr) {
    return `Chi tiết: ${newStr}`;
  }
  if (oldStr) {
    return `Giá trị cũ: ${oldStr}`;
  }
  return null;
}

export function OperationsReservationsPage() {
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const isManager = user?.role === 'manager';
  const todayYmd = useMemo(() => getTodayGMT7Ymd(), []);

  const initialDate = searchParams.get('date') ?? todayYmd;
  const initialResIdParam = Number(searchParams.get('reservation_id') ?? '');
  const initialSelectedId =
    Number.isInteger(initialResIdParam) && initialResIdParam >= 1
      ? initialResIdParam
      : null;

  const [selectedDate, setSelectedDate] = useState<string>(initialDate);
  const [statusFilter, setStatusFilter] = useState<'' | ReservationStatus>('');
  const [areaIdFilter, setAreaIdFilter] = useState<string>('');
  const [codeFilter, setCodeFilter] = useState<string>('');
  const [phoneFilter, setPhoneFilter] = useState<string>('');
  const [overdueOnly, setOverdueOnly] = useState<boolean>(false);
  const [page, setPage] = useState<number>(1);
  const [selectedReservationId, setSelectedReservationId] = useState<
    number | null
  >(initialSelectedId);
  const [detailTab, setDetailTab] = useState<'overview' | 'audit'>('overview');
  const [actionFeedback, setActionFeedback] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmModal, setConfirmModal] = useState<{
    type: 'complete' | 'no_show';
    reservation: OpsReservationListItem;
  } | null>(null);
  const [actionNote, setActionNote] = useState<string>('');

  // State modal Đổi bàn / giờ (US-33)
  const [reassignModal, setReassignModal] =
    useState<OpsReservationListItem | null>(null);
  const [reassignDate, setReassignDate] = useState<string>('');
  const [reassignTime, setReassignTime] = useState<string>('');
  const [reassignTableId, setReassignTableId] = useState<string>('');
  const [reassignReason, setReassignReason] = useState<string>('');
  const [reassignError, setReassignError] = useState<string | null>(null);

  // State modal Hủy đơn bởi Nhân viên / Ngoại lệ Quản lý (US-33)
  const [cancelModal, setCancelModal] =
    useState<OpsReservationListItem | null>(null);
  const [cancelReason, setCancelReason] = useState<string>('');
  const [cancelIsException, setCancelIsException] = useState<boolean>(false);
  const [cancelOverridePercent, setCancelOverridePercent] =
    useState<string>('100');
  const [cancelError, setCancelError] = useState<string | null>(null);

  const filterParams: OpsReservationFilterParams = useMemo(
    () => ({
      date: selectedDate || undefined,
      status: statusFilter || undefined,
      area_id: areaIdFilter ? Number(areaIdFilter) : undefined,
      code: codeFilter.trim() || undefined,
      phone: phoneFilter.trim() || undefined,
      overdue_only: overdueOnly || undefined,
      page,
      page_size: PAGE_SIZE,
    }),
    [
      selectedDate,
      statusFilter,
      areaIdFilter,
      codeFilter,
      phoneFilter,
      overdueOnly,
      page,
    ],
  );

  const areasQuery = useQuery({
    queryKey: ['ops-areas-list'],
    queryFn: () => fetchAreas(false),
  });

  const listQuery = useQuery({
    queryKey: ['ops-reservations', filterParams],
    queryFn: () => fetchOpsReservations(filterParams),
    refetchInterval: 30_000,
  });

  const overdueQuery = useQuery({
    queryKey: ['ops-overdue-checkins', selectedDate, areaIdFilter],
    queryFn: () =>
      fetchOpsOverdueCheckins({
        date: selectedDate || undefined,
        area_id: areaIdFilter ? Number(areaIdFilter) : undefined,
      }),
    refetchInterval: 30_000,
  });

  const listItems = listQuery.data?.items ?? [];

  useEffect(() => {
    if (listItems.length === 0) {
      if (selectedReservationId !== null && initialSelectedId === null) {
        setSelectedReservationId(null);
      }
      return;
    }
    const stillInList = listItems.some((item) => item.id === selectedReservationId);
    if (!stillInList) {
      setSelectedReservationId(listItems[0].id);
    }
  }, [listItems, selectedReservationId, initialSelectedId]);

  const detailQuery = useQuery({
    queryKey: ['ops-reservation-detail', selectedReservationId],
    queryFn: () => fetchOpsReservationDetail(selectedReservationId as number),
    enabled: selectedReservationId !== null,
  });

  const reassignOptionsQuery = useQuery({
    queryKey: [
      'ops-reassign-options',
      reassignModal?.id,
      reassignDate,
      reassignTime,
    ],
    queryFn: () =>
      fetchOpsReassignOptions(reassignModal!.id, {
        date: reassignDate || undefined,
        time: reassignTime || undefined,
      }),
    enabled: reassignModal !== null,
    placeholderData: keepPreviousData,
  });

  const handleTransitionSuccess = (response: OpsReservationActionResponse) => {
    setActionError(null);
    setActionFeedback(response.message);
    setConfirmModal(null);
    setActionNote('');
    setSelectedReservationId(response.detail.reservation.id);
    queryClient.setQueryData(
      ['ops-reservation-detail', response.detail.reservation.id],
      response.detail,
    );
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['ops-reservations'] }),
      queryClient.invalidateQueries({ queryKey: ['ops-overdue-checkins'] }),
      queryClient.invalidateQueries({ queryKey: ['ops-table-status-map'] }),
    ]);
  };

  const handleTransitionError = (error: unknown) => {
    setActionFeedback(null);
    setActionError(extractApiError(error).message);
    setConfirmModal(null);
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['ops-reservations'] }),
      queryClient.invalidateQueries({ queryKey: ['ops-overdue-checkins'] }),
      selectedReservationId !== null
        ? queryClient.invalidateQueries({
            queryKey: ['ops-reservation-detail', selectedReservationId],
          })
        : Promise.resolve(),
    ]);
  };

  const checkInMutation = useMutation({
    mutationFn: ({
      reservationId,
      note,
    }: {
      reservationId: number;
      note?: string;
    }) => checkInOpsReservation(reservationId, note ? { note } : {}),
    onSuccess: handleTransitionSuccess,
    onError: handleTransitionError,
  });

  const completeMutation = useMutation({
    mutationFn: ({
      reservationId,
      note,
    }: {
      reservationId: number;
      note?: string;
    }) => completeOpsReservation(reservationId, note ? { note } : {}),
    onSuccess: handleTransitionSuccess,
    onError: handleTransitionError,
  });

  const noShowMutation = useMutation({
    mutationFn: ({
      reservationId,
      note,
    }: {
      reservationId: number;
      note?: string;
    }) => markOpsReservationNoShow(reservationId, note ? { note } : {}),
    onSuccess: handleTransitionSuccess,
    onError: handleTransitionError,
  });

  const reassignMutation = useMutation({
    mutationFn: ({
      reservationId,
      payload,
    }: {
      reservationId: number;
      payload: OpsReassignReservationPayload;
    }) => reassignOpsReservation(reservationId, payload),
    onSuccess: (response: OpsReassignReservationResponse) => {
      setReassignError(null);
      setActionError(null);
      setActionFeedback(response.message);
      setReassignModal(null);
      setReassignReason('');
      setSelectedReservationId(response.detail.reservation.id);
      queryClient.setQueryData(
        ['ops-reservation-detail', response.detail.reservation.id],
        response.detail,
      );
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: ['ops-reservations'] }),
        queryClient.invalidateQueries({ queryKey: ['ops-overdue-checkins'] }),
        queryClient.invalidateQueries({ queryKey: ['ops-table-status-map'] }),
      ]);
    },
    onError: (error: unknown) => {
      setReassignError(extractApiError(error).message);
      void queryClient.invalidateQueries({
        queryKey: ['ops-reassign-options'],
      });
    },
  });

  const cancelOpsMutation = useMutation({
    mutationFn: ({
      reservationId,
      payload,
    }: {
      reservationId: number;
      payload: OpsCancelReservationPayload;
    }) => cancelOpsReservation(reservationId, payload),
    onSuccess: (response: OpsCancelReservationResponse) => {
      setCancelError(null);
      setActionError(null);
      setActionFeedback(response.message);
      setCancelModal(null);
      setCancelReason('');
      setCancelIsException(false);
      setCancelOverridePercent('100');
      setSelectedReservationId(response.detail.reservation.id);
      queryClient.setQueryData(
        ['ops-reservation-detail', response.detail.reservation.id],
        response.detail,
      );
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: ['ops-reservations'] }),
        queryClient.invalidateQueries({ queryKey: ['ops-overdue-checkins'] }),
        queryClient.invalidateQueries({ queryKey: ['ops-table-status-map'] }),
      ]);
    },
    onError: (error: unknown) => {
      setCancelError(extractApiError(error).message);
    },
  });

  const isMutating =
    checkInMutation.isPending ||
    completeMutation.isPending ||
    noShowMutation.isPending ||
    reassignMutation.isPending ||
    cancelOpsMutation.isPending;

  const areas = areasQuery.data?.items ?? [];
  const summary = listQuery.data?.summary;
  const totalFiltered = listQuery.data?.total ?? 0;
  const totalPages = listQuery.data?.total_pages ?? 1;
  const currentPage = listQuery.data?.page ?? page;
  const detail = detailQuery.data ?? null;
  const overdueItems = overdueQuery.data?.items ?? [];
  const graceMinutes =
    overdueQuery.data?.noshow_grace_minutes ??
    summary?.noshow_grace_minutes ??
    15;

  const hasCustomFilter = Boolean(
    selectedDate !== todayYmd ||
      statusFilter ||
      areaIdFilter ||
      codeFilter.trim() ||
      phoneFilter.trim() ||
      overdueOnly,
  );

  const handleResetFilters = () => {
    setSelectedDate(todayYmd);
    setStatusFilter('');
    setAreaIdFilter('');
    setCodeFilter('');
    setPhoneFilter('');
    setOverdueOnly(false);
    setPage(1);
  };

  const handleOpenConfirmModal = (
    type: 'complete' | 'no_show',
    reservation: OpsReservationListItem,
  ) => {
    setActionError(null);
    setActionFeedback(null);
    setActionNote('');
    setSelectedReservationId(reservation.id);
    setConfirmModal({ type, reservation });
  };

  const handleOpenReassignModal = (reservation: OpsReservationListItem) => {
    setActionError(null);
    setActionFeedback(null);
    setReassignError(null);
    setReassignDate(reservation.booking_date);
    setReassignTime(reservation.start_time);
    setReassignTableId(String(reservation.table_id));
    setReassignReason('');
    setReassignModal(reservation);
  };

  const handleSubmitReassign = () => {
    if (!reassignModal) return;
    setReassignError(null);
    const parsedTableId = Number(reassignTableId);
    if (!Number.isInteger(parsedTableId) || parsedTableId < 1) {
      setReassignError('Vui lòng chọn bàn hợp lệ.');
      return;
    }
    const isCheckedIn = reassignModal.status === 'checked_in';
    const payload: OpsReassignReservationPayload = {
      table_id: parsedTableId,
      ...(isCheckedIn
        ? {}
        : {
            date: reassignDate || reassignModal.booking_date,
            time: reassignTime || reassignModal.start_time,
          }),
      reason: reassignReason.trim() || undefined,
    };
    reassignMutation.mutate({
      reservationId: reassignModal.id,
      payload,
    });
  };

  const handleOpenCancelModal = (reservation: OpsReservationListItem) => {
    setActionError(null);
    setActionFeedback(null);
    setCancelError(null);
    setCancelReason('');
    setCancelIsException(false);
    setCancelOverridePercent('100');
    setCancelModal(reservation);
  };

  const handleSubmitOpsCancel = () => {
    if (!cancelModal) return;
    const trimmedReason = cancelReason.trim();
    if (trimmedReason.length < 3) {
      setCancelError(
        'Vui lòng nhập lý do hủy đơn (tối thiểu 3 ký tự) để lưu nhật ký.',
      );
      return;
    }

    let parsedOverride: number | undefined;
    if (isManager && cancelIsException) {
      const pct = Number(cancelOverridePercent);
      if (!Number.isInteger(pct) || pct < 0 || pct > 100) {
        setCancelError('Tỷ lệ hoàn cọc ngoại lệ phải là số nguyên từ 0 đến 100%.');
        return;
      }
      parsedOverride = pct;
    }

    setCancelError(null);
    cancelOpsMutation.mutate({
      reservationId: cancelModal.id,
      payload: {
        reason: trimmedReason,
        is_exception: isManager ? cancelIsException : false,
        override_refund_percent: parsedOverride,
      },
    });
  };

  const handleConfirmModalSubmit = () => {
    if (!confirmModal) return;
    const trimmed = actionNote.trim();
    const args = {
      reservationId: confirmModal.reservation.id,
      note: trimmed || undefined,
    };
    if (confirmModal.type === 'complete') {
      completeMutation.mutate(args);
    } else {
      noShowMutation.mutate(args);
    }
  };

  const listHeading = selectedDate
    ? selectedDate === todayYmd
      ? 'Các cuộc hẹn hôm nay'
      : `Các cuộc hẹn ngày ${formatYmdToVi(selectedDate)}`
    : 'Tất cả cuộc hẹn';

  const dateSubtitle = selectedDate
    ? selectedDate === todayYmd
      ? 'Trong ngày hôm nay'
      : `Ngày ${formatYmdToVi(selectedDate)}`
    : 'Toàn bộ các ngày';

  return (
    <div className="space-y-6">
      {/* Tiêu đề & CTA xem sơ đồ bàn bám sát Figma 06_quan_ly_dat_cho */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-semibold tracking-tight text-brand sm:text-4xl">
            Quản lý đặt chỗ
          </h1>
          <p className="mt-1.5 text-sm text-stone-600">
            Nắm rõ từng cuộc hẹn, sẵn sàng đón từng vị khách.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => {
              void listQuery.refetch();
              void overdueQuery.refetch();
              if (selectedReservationId !== null) {
                void detailQuery.refetch();
              }
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-700 hover:border-brand hover:text-brand transition-colors"
          >
            Làm mới
          </button>
          <Link
            to="/ops/tables"
            className="inline-flex items-center gap-2 rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-dark transition-colors"
          >
            <span>Xem sơ đồ bàn</span>
            <span aria-hidden="true">→</span>
          </Link>
        </div>
      </div>

      {/* 4 Thẻ KPI tổng quan giống Figma */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium text-stone-500">Tổng đặt chỗ</p>
          <p
            data-testid="kpi-total-count"
            className="mt-2 font-serif text-3xl font-semibold text-brand"
          >
            {summary?.total_count ?? 0}
          </p>
          <p className="mt-1 text-xs text-stone-500">{dateSubtitle}</p>
        </div>

        <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium text-stone-500">Đã xác nhận</p>
          <p
            data-testid="kpi-confirmed-count"
            className="mt-2 font-serif text-3xl font-semibold text-brand"
          >
            {summary?.confirmed_count ?? 0}
          </p>
          <p className="mt-1 text-xs text-stone-500">
            {summary && summary.overdue_checkin_count > 0 ? (
              <span className="font-medium text-amber-700">
                {summary.overdue_checkin_count} đơn trễ quá {graceMinutes} phút
              </span>
            ) : (
              'Đang chờ khách đến'
            )}
          </p>
        </div>

        <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium text-stone-500">Đang phục vụ</p>
          <p
            data-testid="kpi-checkedin-count"
            className="mt-2 font-serif text-3xl font-semibold text-brand"
          >
            {summary?.checked_in_count ?? 0}
          </p>
          <p className="mt-1 text-xs text-stone-500">Đã check-in</p>
        </div>

        <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium text-stone-500">Tiền cọc đã nhận</p>
          <p
            data-testid="kpi-deposit-paid"
            className="mt-2 font-serif text-3xl font-semibold text-brand"
          >
            {formatVND(summary?.total_deposit_paid ?? 0)}
          </p>
          <p className="mt-1 text-xs text-stone-500">
            {summary?.successful_deposit_count ?? 0} giao dịch thành công
          </p>
        </div>
      </div>

      {/* Nhắc xử lý đơn Đã xác nhận quá 15 phút chưa check-in (US-32 AC #2) */}
      {overdueItems.length > 0 && (
        <div
          role="alert"
          data-testid="overdue-checkin-alert"
          className="rounded-2xl border border-amber-300 bg-amber-50/90 p-4 sm:p-5 shadow-sm space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-amber-950">
                Nhắc xử lý: Có {overdueItems.length} đơn đã quá {graceMinutes}{' '}
                phút sau giờ hẹn nhưng chưa check-in
              </p>
              <p className="mt-0.5 text-xs text-amber-800">
                Vui lòng liên hệ khách, thực hiện Check-in nếu khách vừa đến
                hoặc đánh dấu Không đến để giải phóng bàn.
              </p>
            </div>
            <button
              type="button"
              data-testid="toggle-overdue-only-btn"
              onClick={() => {
                setOverdueOnly((prev) => !prev);
                setStatusFilter('');
                setPage(1);
              }}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${
                overdueOnly
                  ? 'bg-amber-900 text-white'
                  : 'border border-amber-400 bg-white text-amber-900 hover:bg-amber-100'
              }`}
            >
              {overdueOnly ? 'Hiển thị tất cả đơn' : 'Chỉ xem đơn quá hạn'}
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            {overdueItems.slice(0, 6).map((ov) => (
              <button
                key={ov.id}
                type="button"
                onClick={() => {
                  setSelectedReservationId(ov.id);
                  setDetailTab('overview');
                  setActionError(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors ${
                  selectedReservationId === ov.id
                    ? 'border-amber-700 bg-amber-200/80 text-amber-950'
                    : 'border-amber-200 bg-white text-amber-900 hover:border-amber-400'
                }`}
              >
                <span className="font-mono font-semibold">{ov.code}</span>
                <span>· Bàn {ov.table_code}</span>
                <span className="font-semibold text-orange-700">
                  (Trễ {ov.overdue_minutes}p)
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Phản hồi sau thao tác Check-in / Hoàn thành / Không đến */}
      {actionFeedback && (
        <div
          role="status"
          data-testid="ops-action-feedback"
          className="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          <span>✓ {actionFeedback}</span>
          <button
            type="button"
            onClick={() => setActionFeedback(null)}
            className="text-xs font-semibold text-emerald-800 hover:underline"
          >
            Đóng
          </button>
        </div>
      )}

      {actionError && (
        <div
          role="alert"
          data-testid="ops-action-error"
          className="flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <span>{actionError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            className="text-xs font-semibold text-rose-800 hover:underline"
          >
            Đóng
          </button>
        </div>
      )}

      {/* Bố cục 2 cột: Danh sách & Bộ lọc (trái) + Chi tiết đơn (phải) */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
        {/* Cột trái: Bộ lọc + Bảng đơn đặt chỗ */}
        <section className="xl:col-span-7 space-y-3">
          <div className="rounded-2xl border border-stone-200/80 bg-white p-5 sm:p-6 shadow-sm space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-serif text-xl font-semibold text-stone-900">
                {listHeading}
              </h2>
              {hasCustomFilter && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="text-xs font-medium text-brand hover:underline"
                >
                  Đặt lại bộ lọc
                </button>
              )}
            </div>

            {/* Thanh lọc 5 tiêu chí AC: Ngày, Khu vực, Mã đơn, Số điện thoại + Trạng thái bên dưới */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label
                  htmlFor="ops-filter-date"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
                >
                  Ngày hẹn
                </label>
                <input
                  id="ops-filter-date"
                  type="date"
                  value={selectedDate}
                  onChange={(e) => {
                    setSelectedDate(e.target.value);
                    setPage(1);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
                />
                <div className="mt-1 flex items-center gap-2 text-[11px]">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDate(todayYmd);
                      setPage(1);
                    }}
                    className={`hover:underline ${
                      selectedDate === todayYmd
                        ? 'font-semibold text-brand'
                        : 'text-stone-500'
                    }`}
                  >
                    Hôm nay
                  </button>
                  <span className="text-stone-300">•</span>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDate('');
                      setPage(1);
                    }}
                    className={`hover:underline ${
                      selectedDate === ''
                        ? 'font-semibold text-brand'
                        : 'text-stone-500'
                    }`}
                  >
                    Tất cả ngày
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor="ops-filter-area"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
                >
                  Khu vực
                </label>
                <select
                  id="ops-filter-area"
                  value={areaIdFilter}
                  onChange={(e) => {
                    setAreaIdFilter(e.target.value);
                    setPage(1);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
                >
                  <option value="">Tất cả khu vực</option>
                  {areas.map((area) => (
                    <option key={area.id} value={String(area.id)}>
                      {area.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="ops-filter-code"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
                >
                  Mã đơn
                </label>
                <input
                  id="ops-filter-code"
                  type="text"
                  value={codeFilter}
                  onChange={(e) => {
                    setCodeFilter(e.target.value);
                    setPage(1);
                  }}
                  placeholder="VD: VP-261223..."
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-brand focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="ops-filter-phone"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
                >
                  Số điện thoại
                </label>
                <input
                  id="ops-filter-phone"
                  type="text"
                  value={phoneFilter}
                  onChange={(e) => {
                    setPhoneFilter(e.target.value);
                    setPage(1);
                  }}
                  placeholder="VD: 0901234567"
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-brand focus:bg-white focus:outline-none"
                />
              </div>
            </div>

            {/* Nhóm nút lọc trạng thái kiểu Figma */}
            <div
              className="flex flex-wrap gap-2"
              role="tablist"
              aria-label="Lọc theo trạng thái đơn đặt chỗ"
            >
              {STATUS_TABS.map((tab) => {
                const isActive = statusFilter === tab.value;
                return (
                  <button
                    key={tab.value || 'all'}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => {
                      setStatusFilter(tab.value);
                      setOverdueOnly(false);
                      setPage(1);
                    }}
                    className={`rounded-xl px-3.5 py-2 text-xs font-medium transition-colors ${
                      isActive
                        ? 'bg-brand text-white shadow-sm'
                        : 'bg-brand-soft/60 text-stone-700 hover:bg-brand-soft'
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {/* Bảng đơn đặt chỗ */}
            {listQuery.isLoading ? (
              <div className="space-y-3 py-4">
                {[1, 2, 3, 4].map((idx) => (
                  <div
                    key={idx}
                    className="h-12 animate-pulse rounded-xl bg-stone-100"
                  />
                ))}
              </div>
            ) : listQuery.isError ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
              >
                {extractApiError(listQuery.error).message}
              </div>
            ) : listItems.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-stone-200 bg-cream/40 px-6 py-10 text-center">
                <p className="font-serif text-lg font-semibold text-stone-800">
                  Không tìm thấy đơn đặt chỗ phù hợp
                </p>
                <p className="mt-1 text-sm text-stone-500">
                  Thử đổi ngày hẹn, bỏ bớt bộ lọc khu vực/trạng thái hoặc kiểm tra lại mã đơn và số điện thoại.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedDate('');
                    setStatusFilter('');
                    setAreaIdFilter('');
                    setCodeFilter('');
                    setPhoneFilter('');
                    setOverdueOnly(false);
                    setPage(1);
                  }}
                  className="mt-4 inline-flex rounded-xl border border-brand px-4 py-2 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
                >
                  Xem tất cả đơn đặt chỗ
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto -mx-2 px-2">
                <table className="w-full min-w-[580px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-stone-200 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                      <th className="py-2.5 pr-3">Mã đặt chỗ</th>
                      <th className="py-2.5 px-3">Khách</th>
                      <th className="py-2.5 px-3">Giờ / Bàn</th>
                      <th className="py-2.5 px-3">Trạng thái</th>
                      <th className="py-2.5 pl-3 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {listItems.map((item) => {
                      const isSelected = item.id === selectedReservationId;
                      return (
                        <tr
                          key={item.id}
                          onClick={() => {
                            setSelectedReservationId(item.id);
                          }}
                          className={`cursor-pointer transition-colors ${
                            isSelected
                              ? 'bg-brand-soft/75'
                              : 'hover:bg-cream/70'
                          }`}
                        >
                          <td className="py-3.5 pr-3 font-medium text-stone-900 whitespace-nowrap">
                            <div>{item.code}</div>
                            {!selectedDate && (
                              <div className="text-[11px] font-normal text-stone-500">
                                {formatYmdToVi(item.booking_date)}
                              </div>
                            )}
                          </td>
                          <td className="py-3.5 px-3">
                            <div className="font-medium text-stone-900">
                              {item.customer_name || 'Khách đặt bàn'}
                            </div>
                            <div className="text-xs text-stone-500">
                              {item.customer_phone || '—'}
                            </div>
                          </td>
                          <td className="py-3.5 px-3 whitespace-nowrap">
                            <div className="font-medium text-stone-800">
                              {item.start_time} / {item.table_code}
                            </div>
                            <div className="text-xs text-stone-500">
                              {item.area_name} · {item.guest_count} khách
                            </div>
                          </td>
                          <td className="py-3.5 px-3 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${getStatusBadgeClass(
                                item.status,
                              )}`}
                            >
                              {item.status_label}
                            </span>
                            {item.is_overdue_checkin && (
                              <div className="mt-1 text-[11px] font-semibold text-amber-700">
                                Trễ {item.overdue_minutes} phút
                              </div>
                            )}
                          </td>
                          <td className="py-3.5 pl-3 text-right whitespace-nowrap">
                            {item.status === 'confirmed' ? (
                              <button
                                type="button"
                                data-testid={`row-checkin-btn-${item.id}`}
                                disabled={isMutating}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setActionError(null);
                                  setActionFeedback(null);
                                  setSelectedReservationId(item.id);
                                  checkInMutation.mutate({
                                    reservationId: item.id,
                                  });
                                }}
                                className="rounded-lg bg-brand/10 px-2.5 py-1 text-xs font-semibold text-brand hover:bg-brand hover:text-white transition-colors disabled:opacity-50"
                              >
                                Check-in
                              </button>
                            ) : item.status === 'checked_in' ? (
                              <button
                                type="button"
                                data-testid={`row-complete-btn-${item.id}`}
                                disabled={isMutating}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleOpenConfirmModal('complete', item);
                                }}
                                className="rounded-lg bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-800 hover:bg-sky-700 hover:text-white transition-colors disabled:opacity-50"
                              >
                                Hoàn thành
                              </button>
                            ) : (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedReservationId(item.id);
                                  setDetailTab('overview');
                                }}
                                className={`text-xs font-semibold transition-colors ${
                                  isSelected
                                    ? 'text-brand underline'
                                    : 'text-stone-600 hover:text-brand'
                                }`}
                              >
                                Chi tiết
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Phân trang khớp bố cục Figma */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-100 pt-4 text-xs text-stone-500">
              <span>
                Hiển thị {listItems.length} / {totalFiltered} đặt chỗ
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={currentPage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded-lg px-2.5 py-1 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                  aria-label="Trang trước"
                >
                  ‹
                </button>
                {Array.from({ length: totalPages }, (_, idx) => idx + 1)
                  .slice(Math.max(0, currentPage - 3), Math.max(5, currentPage + 2))
                  .map((pNum) => (
                    <button
                      key={pNum}
                      type="button"
                      onClick={() => setPage(pNum)}
                      className={`min-w-[28px] rounded-lg px-2 py-1 font-medium transition-colors ${
                        pNum === currentPage
                          ? 'bg-brand text-white'
                          : 'text-stone-600 hover:bg-stone-100'
                      }`}
                    >
                      {pNum}
                    </button>
                  ))}
                <button
                  type="button"
                  disabled={currentPage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="rounded-lg px-2.5 py-1 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                  aria-label="Trang sau"
                >
                  ›
                </button>
              </div>
            </div>
          </div>

          {summary && (
            <p className="px-1 text-xs text-stone-500">
              Phân bổ trạng thái trong phạm vi: {summary.completed_count} hoàn thành,{' '}
              {summary.pending_deposit_count} chờ cọc, {summary.cancelled_count} đã hủy,{' '}
              {summary.no_show_count} không đến, {summary.expired_count} hết hạn.
            </p>
          )}
        </section>

        {/* Cột phải: Bảng chi tiết đầy đủ đơn đặt chỗ (Khách, Bàn, Món, Khoản cọc, Lịch sử thay đổi) */}
        <aside className="xl:col-span-5">
          <div className="rounded-2xl border border-stone-200/80 bg-white p-5 sm:p-6 shadow-sm">
            {selectedReservationId === null ? (
              <div className="py-12 text-center">
                <p className="font-serif text-lg font-semibold text-stone-800">
                  Chọn một đơn đặt chỗ để xem chi tiết
                </p>
                <p className="mt-1.5 text-sm text-stone-500">
                  Hiển thị đầy đủ thông tin khách hàng, bàn, món đặt trước, khoản cọc và lịch sử thay đổi.
                </p>
              </div>
            ) : detailQuery.isLoading ? (
              <div className="space-y-4 py-4">
                <div className="h-7 w-48 animate-pulse rounded-lg bg-stone-100" />
                <div className="h-4 w-64 animate-pulse rounded-lg bg-stone-100" />
                <div className="h-28 animate-pulse rounded-xl bg-stone-100" />
                <div className="h-36 animate-pulse rounded-xl bg-stone-100" />
              </div>
            ) : detailQuery.isError || !detail ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
              >
                {detailQuery.isError
                  ? extractApiError(detailQuery.error).message
                  : 'Không thể tải thông tin chi tiết đơn đặt chỗ.'}
              </div>
            ) : (
              <div className="space-y-5">
                {/* Header chi tiết đơn giống Figma */}
                <div className="border-b border-stone-100 pb-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h2
                        data-testid="detail-reservation-code"
                        className="font-serif text-2xl font-semibold text-brand"
                      >
                        {detail.reservation.code}
                      </h2>
                      <p className="mt-1 text-xs text-stone-600">
                        <span className="font-medium text-stone-900">
                          {detail.reservation.status_label}
                        </span>
                        {' · '}
                        {detail.deposit_summary.deposit_paid > 0
                          ? `Đã cọc ${formatVND(detail.deposit_summary.deposit_paid)}`
                          : `Cọc yêu cầu ${formatVND(detail.deposit_summary.deposit_required)}`}
                        {' · '}
                        Nguồn: {detail.reservation.source_label}
                      </p>
                    </div>
                    <span
                      className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${getStatusBadgeClass(
                        detail.reservation.status,
                      )}`}
                    >
                      {detail.reservation.status_label}
                    </span>
                  </div>

                  {detail.reservation.is_overdue_checkin && (
                    <div
                      data-testid="detail-overdue-warning"
                      className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-medium text-amber-900"
                    >
                      Nhắc xử lý: Khách đã trễ {detail.reservation.overdue_minutes}{' '}
                      phút so với giờ hẹn ({detail.reservation.start_time}, quá mốc{' '}
                      {detail.reservation.noshow_grace_minutes ?? graceMinutes} phút)
                      và chưa check-in.
                    </div>
                  )}

                  {(detail.reservation.checked_in_at ||
                    detail.reservation.completed_at) && (
                    <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-stone-500">
                      {detail.reservation.checked_in_at && (
                        <span>
                          Đã check-in:{' '}
                          <strong className="text-stone-700">
                            {formatDateTimeGMT7(detail.reservation.checked_in_at)}
                          </strong>
                        </span>
                      )}
                      {detail.reservation.completed_at && (
                        <span>
                          Hoàn thành:{' '}
                          <strong className="text-stone-700">
                            {formatDateTimeGMT7(detail.reservation.completed_at)}
                          </strong>
                        </span>
                      )}
                    </div>
                  )}

                  {/* Khối nút thao tác vận hành Check-in / Hoàn thành / Không đến / Đổi bàn-giờ / Hủy đơn (US-32, US-33) */}
                  {(() => {
                    const isTerminal =
                      detail.reservation.is_terminal ??
                      TERMINAL_STATUSES.has(detail.reservation.status);
                    const canCheckIn =
                      detail.reservation.can_check_in ??
                      detail.reservation.status === 'confirmed';
                    const canComplete =
                      detail.reservation.can_complete ??
                      detail.reservation.status === 'checked_in';
                    const canMarkNoShow =
                      detail.reservation.can_mark_no_show ??
                      detail.reservation.status === 'confirmed';
                    const canReassign =
                      detail.reservation.can_reassign ??
                      !isTerminal;
                    const canCancelByOps =
                      detail.reservation.can_cancel_by_ops ??
                      (detail.reservation.status === 'pending_deposit' ||
                        detail.reservation.status === 'confirmed');

                    if (isTerminal) {
                      return (
                        <div
                          data-testid="terminal-status-lock-notice"
                          className="mt-3 rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-xs text-stone-600"
                        >
                          Đơn đang ở trạng thái cuối (
                          <strong className="text-stone-800">
                            {detail.reservation.status_label}
                          </strong>
                          ) — không thể thao tác thay đổi trạng thái.
                        </div>
                      );
                    }

                    return (
                      <div className="mt-4 space-y-2">
                        {detail.reservation.status === 'pending_deposit' && (
                          <div className="rounded-xl border border-amber-200/80 bg-amber-50/50 px-3.5 py-2.5 text-xs text-amber-900">
                            Đơn đang chờ khách thanh toán cọc — chỉ có thể check-in
                            hoặc đánh dấu Không đến sau khi đơn chuyển sang Đã xác nhận.
                          </div>
                        )}

                        {canCheckIn && (
                          <button
                            type="button"
                            data-testid="ops-checkin-btn"
                            disabled={isMutating}
                            onClick={() => {
                              setActionError(null);
                              setActionFeedback(null);
                              checkInMutation.mutate({
                                reservationId: detail.reservation.id,
                              });
                            }}
                            className="w-full rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-dark transition-colors disabled:opacity-50"
                          >
                            {checkInMutation.isPending
                              ? 'Đang check-in...'
                              : 'Check-in khách'}
                          </button>
                        )}

                        {canComplete && (
                          <button
                            type="button"
                            data-testid="ops-complete-btn"
                            disabled={isMutating}
                            onClick={() =>
                              handleOpenConfirmModal(
                                'complete',
                                detail.reservation,
                              )
                            }
                            className="w-full rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-dark transition-colors disabled:opacity-50"
                          >
                            {completeMutation.isPending
                              ? 'Đang hoàn thành...'
                              : 'Hoàn thành phục vụ'}
                          </button>
                        )}

                        {/* Hàng nút Đổi bàn / giờ & Hủy đơn bám sát Figma 06_quan_ly_dat_cho */}
                        {(canReassign || canCancelByOps) && (
                          <div className="flex flex-wrap gap-2">
                            {canReassign && (
                              <button
                                type="button"
                                data-testid="ops-reassign-btn"
                                disabled={isMutating}
                                onClick={() =>
                                  handleOpenReassignModal(detail.reservation)
                                }
                                className="flex-1 rounded-xl border border-brand/30 bg-brand-soft/60 px-3.5 py-2 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors disabled:opacity-50"
                              >
                                Đổi bàn / giờ
                              </button>
                            )}
                            {canCancelByOps && (
                              <button
                                type="button"
                                data-testid="ops-cancel-btn"
                                disabled={isMutating}
                                onClick={() =>
                                  handleOpenCancelModal(detail.reservation)
                                }
                                className="flex-1 rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition-colors disabled:opacity-50"
                              >
                                Hủy đơn
                              </button>
                            )}
                          </div>
                        )}

                        {canMarkNoShow && (
                          <button
                            type="button"
                            data-testid="ops-noshow-btn"
                            disabled={isMutating}
                            onClick={() =>
                              handleOpenConfirmModal(
                                'no_show',
                                detail.reservation,
                              )
                            }
                            className={`w-full rounded-xl px-4 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
                              detail.reservation.is_overdue_checkin
                                ? 'border border-orange-300 bg-orange-50 text-orange-900 hover:bg-orange-100'
                                : 'border border-stone-200 bg-white text-stone-700 hover:border-orange-300 hover:text-orange-800'
                            }`}
                          >
                            Đánh dấu Không đến (No-show)
                          </button>
                        )}
                      </div>
                    );
                  })()}

                  {/* Chuyển tab Thông tin chi tiết / Lịch sử thay đổi */}
                  <div className="mt-4 flex gap-2">
                    <button
                      type="button"
                      onClick={() => setDetailTab('overview')}
                      className={`flex-1 rounded-xl px-3 py-2 text-xs font-semibold transition-colors ${
                        detailTab === 'overview'
                          ? 'bg-brand text-white'
                          : 'bg-brand-soft/70 text-brand hover:bg-brand-soft'
                      }`}
                    >
                      Thông tin đơn
                    </button>
                    <button
                      type="button"
                      onClick={() => setDetailTab('audit')}
                      className={`flex-1 rounded-xl px-3 py-2 text-xs font-semibold transition-colors ${
                        detailTab === 'audit'
                          ? 'bg-brand text-white'
                          : 'bg-brand-soft/70 text-brand hover:bg-brand-soft'
                      }`}
                    >
                      Xem nhật ký ({detail.audit_logs.length})
                    </button>
                  </div>
                </div>

                {detailTab === 'overview' ? (
                  <div className="space-y-5 text-sm">
                    {/* 1. Khách hàng */}
                    <div className="space-y-1">
                      <p className="text-xs font-medium text-stone-400">Khách hàng</p>
                      <p className="font-semibold text-stone-900">
                        {detail.customer.full_name || 'Chưa cập nhật tên'}
                      </p>
                      <p className="text-xs text-stone-600">
                        SĐT: {detail.customer.phone || '—'}
                        {detail.customer.email ? ` · ${detail.customer.email}` : ''}
                      </p>
                    </div>

                    {/* 2. Thời gian & Vị trí bàn */}
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div className="space-y-1">
                        <p className="text-xs font-medium text-stone-400">Thời gian</p>
                        <p className="font-semibold text-stone-900">
                          {detail.reservation.start_time}–{detail.reservation.end_time} ·{' '}
                          {detail.reservation.guest_count} khách
                        </p>
                        <p className="text-xs text-stone-500">
                          Ngày {formatYmdToVi(detail.reservation.booking_date)} (GMT+7)
                        </p>
                      </div>

                      <div className="space-y-1">
                        <p className="text-xs font-medium text-stone-400">Vị trí bàn</p>
                        <p className="font-semibold text-stone-900">
                          {detail.table.table_code} · {detail.table.area_name}
                        </p>
                        <p className="text-xs text-stone-500">
                          Sức chứa {detail.table.table_capacity} chỗ
                          {detail.table.can_combine ? ' · Có thể ghép' : ''}
                        </p>
                      </div>
                    </div>

                    {/* Ghi chú của khách / lý do hủy (giống khung màu kem Figma) */}
                    {detail.reservation.note && (
                      <div className="rounded-xl bg-[#F7F1E8] px-4 py-3 text-xs leading-relaxed text-[#7A562C]">
                        <span className="font-semibold">Ghi chú khách:</span>{' '}
                        {detail.reservation.note}
                      </div>
                    )}

                    {detail.reservation.cancel_reason && (
                      <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs leading-relaxed text-rose-800">
                        <span className="font-semibold">Lý do hủy:</span>{' '}
                        {detail.reservation.cancel_reason}
                      </div>
                    )}

                    {/* 3. Món đặt trước */}
                    <div className="space-y-2.5 border-t border-stone-100 pt-4">
                      <div className="flex items-baseline justify-between">
                        <p className="text-xs font-medium text-stone-400">
                          Món đặt trước
                        </p>
                        <p className="text-xs font-semibold text-stone-800">
                          {detail.items.length} món ·{' '}
                          {formatVND(detail.deposit_summary.total_food_amount)}
                        </p>
                      </div>

                      {detail.items.length === 0 ? (
                        <p className="rounded-xl bg-cream/60 px-3.5 py-2.5 text-xs text-stone-500">
                          Đặt bàn không kèm món đặt trước (áp dụng mức cọc tối thiểu theo số khách).
                        </p>
                      ) : (
                        <ul className="divide-y divide-stone-100 rounded-xl border border-stone-100 bg-cream/30">
                          {detail.items.map((dish) => (
                            <li key={dish.id} className="px-3.5 py-2.5">
                              <div className="flex items-start justify-between gap-2">
                                <div>
                                  <p className="text-xs font-semibold text-stone-900">
                                    {dish.quantity} × {dish.dish_name}
                                  </p>
                                  <p className="text-[11px] text-stone-500">
                                    Giá chốt: {formatVND(dish.unit_price_locked)}
                                    {dish.dish_code ? ` · ${dish.dish_code}` : ''}
                                  </p>
                                  {dish.note && (
                                    <p className="mt-0.5 text-[11px] italic text-amber-800">
                                      Ghi chú: {dish.note}
                                    </p>
                                  )}
                                </div>
                                <span className="text-xs font-semibold text-stone-900 whitespace-nowrap">
                                  {formatVND(dish.line_total)}
                                </span>
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    {/* 4. Khoản cọc & Giao dịch */}
                    <div className="space-y-2.5 border-t border-stone-100 pt-4">
                      <p className="text-xs font-medium text-stone-400">
                        Khoản cọc & giao dịch
                      </p>
                      <div className="grid grid-cols-2 gap-2 rounded-xl bg-cream/60 p-3 text-xs">
                        <div>
                          <span className="text-stone-500">Cọc yêu cầu:</span>
                          <p className="font-semibold text-stone-900">
                            {formatVND(detail.deposit_summary.deposit_required)}
                          </p>
                        </div>
                        <div>
                          <span className="text-stone-500">Đã thanh toán:</span>
                          <p className="font-semibold text-emerald-800">
                            {formatVND(detail.deposit_summary.deposit_paid)}
                          </p>
                        </div>
                        <div>
                          <span className="text-stone-500">Đã/Chờ hoàn cọc:</span>
                          <p className="font-semibold text-stone-900">
                            {formatVND(detail.deposit_summary.refund_amount)}
                          </p>
                        </div>
                        <div>
                          <span className="text-stone-500">Còn lại (món đặt trước):</span>
                          <p className="font-semibold text-stone-900">
                            {formatVND(detail.deposit_summary.remaining_food_balance)}
                          </p>
                        </div>
                      </div>

                      {detail.deposit_summary.transactions.length === 0 ? (
                        <p className="text-xs text-stone-500">
                          Chưa phát sinh giao dịch thanh toán cọc.
                        </p>
                      ) : (
                        <ul className="space-y-2">
                          {detail.deposit_summary.transactions.map((txn) => (
                            <li
                              key={txn.id}
                              className="rounded-xl border border-stone-100 px-3 py-2 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono text-[11px] font-semibold text-stone-800">
                                  {txn.txn_ref}
                                </span>
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${getTxnBadgeClass(
                                    txn.status,
                                  )}`}
                                >
                                  {txn.status_label}
                                </span>
                              </div>
                              <div className="mt-1 flex flex-wrap items-center justify-between gap-1 text-[11px] text-stone-500">
                                <span>
                                  {txn.txn_type === 'refund' ? 'Hoàn cọc' : 'Đặt cọc'} ·{' '}
                                  {txn.provider_label}
                                  {txn.hmac_verified ? ' · HMAC ✓' : ''}
                                </span>
                                <span className="font-semibold text-stone-800">
                                  {formatVND(txn.amount)}
                                </span>
                              </div>
                              <p className="mt-0.5 text-[11px] text-stone-400">
                                {formatDateTimeGMT7(txn.processed_at || txn.created_at)}
                              </p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    {/* Liên kết nhanh */}
                    <div className="flex flex-wrap gap-2 border-t border-stone-100 pt-4">
                      <button
                        type="button"
                        onClick={() => setDetailTab('audit')}
                        className="flex-1 rounded-xl bg-brand-soft/80 px-3.5 py-2.5 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
                      >
                        Xem lịch sử thay đổi ({detail.audit_logs.length})
                      </button>
                      <Link
                        to="/ops/tables"
                        className="flex-1 rounded-xl border border-stone-200 px-3.5 py-2.5 text-center text-xs font-semibold text-stone-700 hover:border-brand hover:text-brand transition-colors"
                      >
                        Mở sơ đồ bàn →
                      </Link>
                    </div>
                  </div>
                ) : (
                  /* 5. Lịch sử thay đổi (Audit Log) & Thông báo Email */
                  <div className="space-y-5">
                    <div className="space-y-3">
                      <p className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                        Lịch sử thay đổi ({detail.audit_logs.length})
                      </p>

                      {detail.audit_logs.length === 0 ? (
                        <p className="rounded-xl bg-cream/60 px-4 py-3 text-xs text-stone-500">
                          Chưa có nhật ký thay đổi nào được ghi nhận cho đơn này.
                        </p>
                      ) : (
                        <ol className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
                          {detail.audit_logs.map((log) => {
                            const transitionText = formatAuditTransition(log);
                            return (
                              <li
                                key={log.id}
                                className="rounded-xl border border-stone-100 bg-cream/30 p-3 text-xs space-y-1"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="font-semibold text-stone-900">
                                    {log.action_label}
                                  </span>
                                  <span className="text-[11px] text-stone-400">
                                    {formatDateTimeGMT7(log.created_at)}
                                  </span>
                                </div>
                                <p className="text-[11px] text-stone-600">
                                  Thực hiện: <span className="font-medium">{log.actor_name || 'Hệ thống tự động'}</span> ({log.actor_role_label})
                                </p>
                                {log.reason && (
                                  <p className="text-[11px] text-stone-700 leading-relaxed">
                                    {log.reason}
                                  </p>
                                )}
                                {transitionText && (
                                  <p className="rounded-lg bg-white/80 px-2.5 py-1.5 font-mono text-[10px] text-stone-500 break-words">
                                    {transitionText}
                                  </p>
                                )}
                              </li>
                            );
                          })}
                        </ol>
                      )}
                    </div>

                    {/* Nhật ký Email / SMS gửi khách */}
                    <div className="space-y-2.5 border-t border-stone-100 pt-4">
                      <p className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                        Thông báo Email / SMS ({detail.notifications.length})
                      </p>
                      {detail.notifications.length === 0 ? (
                        <p className="text-xs text-stone-500">
                          Chưa có thông báo nào được gửi cho đơn này.
                        </p>
                      ) : (
                        <ul className="space-y-2">
                          {detail.notifications.map((notif) => (
                            <li
                              key={notif.id}
                              className="rounded-xl border border-stone-100 px-3 py-2 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-medium text-stone-900">
                                  {notif.event_label}
                                </span>
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${getNotifBadgeClass(
                                    notif.status,
                                  )}`}
                                >
                                  {notif.status_label}
                                </span>
                              </div>
                              <p className="mt-0.5 text-[11px] text-stone-500">
                                {notif.recipient || '—'} · Thử lại {notif.retry_count}/{notif.max_retries}
                                {notif.sent_at ? ` · ${formatDateTimeGMT7(notif.sent_at)}` : ''}
                              </p>
                              {notif.error_message && (
                                <p className="mt-0.5 text-[11px] text-rose-700">
                                  Lỗi: {notif.error_message}
                                </p>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Hộp thoại xác nhận cho thao tác chuyển trạng thái cuối: Hoàn thành / Không đến */}
      {confirmModal && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="ops-status-confirm-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <div>
              <h3 className="font-serif text-xl font-semibold text-stone-900">
                {confirmModal.type === 'complete'
                  ? 'Xác nhận hoàn thành phục vụ'
                  : 'Xác nhận đánh dấu Không đến'}
              </h3>
              <p className="mt-1.5 text-sm text-stone-600 leading-relaxed">
                {confirmModal.type === 'complete' ? (
                  <>
                    Đơn{' '}
                    <strong className="font-mono text-stone-900">
                      {confirmModal.reservation.code}
                    </strong>{' '}
                    (Bàn {confirmModal.reservation.table_code}) sẽ chuyển sang{' '}
                    <strong>Hoàn thành</strong> (trạng thái cuối, không thể sửa)
                    và giải phóng bàn ngay.
                  </>
                ) : (
                  <>
                    Đơn{' '}
                    <strong className="font-mono text-stone-900">
                      {confirmModal.reservation.code}
                    </strong>{' '}
                    (Bàn {confirmModal.reservation.table_code}, hẹn lúc{' '}
                    {confirmModal.reservation.start_time}) sẽ chuyển sang{' '}
                    <strong>Không đến</strong> (trạng thái cuối), giải phóng bàn
                    và áp dụng hoàn cọc <strong>0%</strong> (
                    {formatVND(confirmModal.reservation.deposit_paid)}).
                  </>
                )}
              </p>
            </div>

            {confirmModal.type === 'no_show' &&
              (confirmModal.reservation.is_overdue_checkin ? (
                <div className="rounded-xl border border-orange-200 bg-orange-50 px-3.5 py-2.5 text-xs text-orange-900">
                  Đơn này đã trễ{' '}
                  <strong>{confirmModal.reservation.overdue_minutes} phút</strong>{' '}
                  so với giờ hẹn (vượt mốc nhắc{' '}
                  {confirmModal.reservation.noshow_grace_minutes ?? graceMinutes}{' '}
                  phút).
                </div>
              ) : (
                <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
                  Lưu ý: Đơn này chưa quá mốc ân hạn{' '}
                  {confirmModal.reservation.noshow_grace_minutes ?? graceMinutes}{' '}
                  phút sau giờ hẹn. Vui lòng chắc chắn khách không đến trước khi
                  xác nhận.
                </div>
              ))}

            <div>
              <label
                htmlFor="ops-action-note"
                className="block text-xs font-medium text-stone-600 mb-1"
              >
                {confirmModal.type === 'complete'
                  ? 'Ghi chú phục vụ (tùy chọn)'
                  : 'Lý do / ghi chú (tùy chọn)'}
              </label>
              <textarea
                id="ops-action-note"
                rows={2}
                maxLength={500}
                value={actionNote}
                onChange={(e) => setActionNote(e.target.value)}
                placeholder={
                  confirmModal.type === 'complete'
                    ? 'VD: Khách đã thanh toán đủ hóa đơn tại bàn...'
                    : 'VD: Đã gọi điện 2 lần sau 15 phút không liên lạc được...'
                }
                className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
              />
            </div>

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                disabled={isMutating}
                onClick={() => {
                  setConfirmModal(null);
                  setActionNote('');
                }}
                className="rounded-xl border border-stone-200 px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50"
              >
                Quay lại
              </button>
              <button
                type="button"
                data-testid="ops-modal-confirm-btn"
                disabled={isMutating}
                onClick={handleConfirmModalSubmit}
                className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition-colors disabled:opacity-50 ${
                  confirmModal.type === 'complete'
                    ? 'bg-brand hover:bg-brand-dark'
                    : 'bg-orange-700 hover:bg-orange-800'
                }`}
              >
                {isMutating
                  ? 'Đang xử lý...'
                  : confirmModal.type === 'complete'
                    ? 'Xác nhận Hoàn thành'
                    : 'Xác nhận Không đến'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Đổi bàn / khung giờ (FR-08 — US-33) */}
      {reassignModal && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="ops-reassign-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4"
        >
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div>
              <h3 className="font-serif text-xl font-semibold text-stone-900">
                Đổi bàn / khung giờ
              </h3>
              <p className="mt-1 text-xs text-stone-600">
                Đơn{' '}
                <strong className="font-mono text-stone-900">
                  {reassignModal.code}
                </strong>{' '}
                · Hiện tại: <strong>Bàn {reassignModal.table_code}</strong> (
                {reassignModal.area_name}) · {reassignModal.start_time}–
                {reassignModal.end_time} ngày{' '}
                {formatYmdToVi(reassignModal.booking_date)} ·{' '}
                {reassignModal.guest_count} khách
              </p>
            </div>

            {reassignModal.status === 'checked_in' && (
              <div className="rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-xs text-sky-900">
                Khách đã check-in (Đã đến): chỉ hỗ trợ chuyển sang bàn khác trong
                cùng khung giờ hiện tại.
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="ops-reassign-date"
                  className="block text-xs font-medium text-stone-600 mb-1"
                >
                  Ngày hẹn mới
                </label>
                <input
                  id="ops-reassign-date"
                  type="date"
                  disabled={reassignModal.status === 'checked_in' || isMutating}
                  value={reassignDate}
                  onChange={(e) => {
                    setReassignDate(e.target.value);
                    setReassignError(null);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none disabled:opacity-60"
                />
              </div>

              <div>
                <label
                  htmlFor="ops-reassign-time"
                  className="block text-xs font-medium text-stone-600 mb-1"
                >
                  Khung giờ mới (GMT+7)
                </label>
                <select
                  id="ops-reassign-time"
                  disabled={reassignModal.status === 'checked_in' || isMutating}
                  value={reassignTime}
                  onChange={(e) => {
                    setReassignTime(e.target.value);
                    setReassignError(null);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none disabled:opacity-60"
                >
                  {(
                    reassignOptionsQuery.data?.available_time_slots ?? [
                      reassignTime || reassignModal.start_time,
                    ]
                  ).map((slot) => (
                    <option key={slot} value={slot}>
                      {slot}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label
                htmlFor="ops-reassign-table"
                className="block text-xs font-medium text-stone-600 mb-1"
              >
                Chọn bàn mới (kiểm tra trùng lịch thực tế)
              </label>
              {reassignOptionsQuery.isLoading ? (
                <div className="h-10 animate-pulse rounded-xl bg-stone-100" />
              ) : reassignOptionsQuery.isError ? (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                  {extractApiError(reassignOptionsQuery.error).message}
                </div>
              ) : (
                <select
                  id="ops-reassign-table"
                  disabled={isMutating}
                  value={reassignTableId}
                  onChange={(e) => {
                    setReassignTableId(e.target.value);
                    setReassignError(null);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
                >
                  {(reassignOptionsQuery.data?.tables ?? []).map((tbl) => {
                    const suffix = !tbl.is_available
                      ? ` — Không khả dụng (${tbl.conflict_reason ?? 'Đã bận'})`
                      : tbl.is_current_table
                        ? ' (Bàn hiện tại — Trống)'
                        : ' — Trống';
                    return (
                      <option
                        key={tbl.table_id}
                        value={String(tbl.table_id)}
                        disabled={!tbl.is_available}
                      >
                        {tbl.code} · {tbl.area_name} ({tbl.capacity} chỗ)
                        {suffix}
                      </option>
                    );
                  })}
                </select>
              )}
              <p className="mt-1 text-[11px] text-stone-500">
                Hệ thống tự chặn bàn/giờ trùng lịch, ghi nhật ký thay đổi và gửi
                email thông báo tới khách hàng.
              </p>
            </div>

            <div>
              <label
                htmlFor="ops-reassign-reason"
                className="block text-xs font-medium text-stone-600 mb-1"
              >
                Lý do đổi bàn / giờ (tùy chọn)
              </label>
              <textarea
                id="ops-reassign-reason"
                rows={2}
                maxLength={500}
                value={reassignReason}
                onChange={(e) => setReassignReason(e.target.value)}
                placeholder="VD: Khách xin chuyển sang phòng máy lạnh hoặc dời lịch muộn 30 phút..."
                className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
              />
            </div>

            {reassignError && (
              <div
                role="alert"
                data-testid="ops-reassign-error"
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
              >
                {reassignError}
              </div>
            )}

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                disabled={isMutating}
                onClick={() => {
                  setReassignModal(null);
                  setReassignError(null);
                }}
                className="rounded-xl border border-stone-200 px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50"
              >
                Hủy
              </button>
              <button
                type="button"
                data-testid="ops-reassign-submit-btn"
                disabled={isMutating || reassignOptionsQuery.isLoading}
                onClick={handleSubmitReassign}
                className="rounded-xl bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark transition-colors disabled:opacity-50"
              >
                {reassignMutation.isPending
                  ? 'Đang cập nhật...'
                  : 'Xác nhận đổi bàn / giờ'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Hủy đơn bởi Nhân viên (theo chính sách) / Ngoại lệ Quản lý (FR-08 — US-33) */}
      {cancelModal && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="ops-cancel-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4"
        >
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div>
              <h3 className="font-serif text-xl font-semibold text-stone-900">
                Hủy đơn đặt chỗ
              </h3>
              <p className="mt-1 text-sm text-stone-600 leading-relaxed">
                Đơn{' '}
                <strong className="font-mono text-stone-900">
                  {cancelModal.code}
                </strong>{' '}
                (Bàn {cancelModal.table_code} · {cancelModal.start_time} ngày{' '}
                {formatYmdToVi(cancelModal.booking_date)}) sẽ chuyển sang{' '}
                <strong>Đã hủy</strong> (trạng thái cuối) và giải phóng bàn ngay.
              </p>
            </div>

            <div className="rounded-xl bg-cream/60 p-3.5 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-stone-500">Tiền cọc đã thanh toán:</span>
                <strong className="text-stone-900">
                  {formatVND(cancelModal.deposit_paid)}
                </strong>
              </div>
              <p className="text-stone-600 leading-relaxed">
                Chính sách hoàn cọc chuẩn: trước 24h hoàn 100%, từ 2h–24h hoàn
                50%, dưới 2h hoàn 0%.
              </p>
            </div>

            {isManager ? (
              <div
                data-testid="ops-exception-cancel-section"
                className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 space-y-3"
              >
                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input
                    id="ops-cancel-exception-checkbox"
                    data-testid="ops-exception-checkbox"
                    type="checkbox"
                    checked={cancelIsException}
                    onChange={(e) => {
                      setCancelIsException(e.target.checked);
                      setCancelError(null);
                    }}
                    className="mt-0.5 h-4 w-4 rounded border-amber-400 text-brand focus:ring-brand"
                  />
                  <span className="text-xs text-amber-950">
                    <strong className="block">
                      Hủy ngoại lệ đơn đã cọc (Quyền Quản lý)
                    </strong>
                    Cho phép điều chỉnh tỷ lệ hoàn cọc ngoài khung giờ chính sách
                    (VD: sự cố nhà hàng, bất khả kháng) và bắt buộc ghi rõ lý do.
                  </span>
                </label>

                {cancelIsException && (
                  <div className="space-y-2 border-t border-amber-200/80 pt-2.5">
                    <label
                      htmlFor="ops-cancel-override-percent"
                      className="block text-xs font-medium text-amber-950"
                    >
                      Tỷ lệ hoàn cọc ngoại lệ (0–100%)
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      {(['100', '50', '0'] as const).map((preset) => (
                        <button
                          key={preset}
                          type="button"
                          onClick={() => setCancelOverridePercent(preset)}
                          className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                            cancelOverridePercent === preset
                              ? 'bg-brand text-white'
                              : 'border border-amber-300 bg-white text-amber-900 hover:bg-amber-100'
                          }`}
                        >
                          Hoàn {preset}%
                        </button>
                      ))}
                      <input
                        id="ops-cancel-override-percent"
                        data-testid="ops-override-refund-input"
                        type="number"
                        min={0}
                        max={100}
                        value={cancelOverridePercent}
                        onChange={(e) =>
                          setCancelOverridePercent(e.target.value)
                        }
                        className="w-20 rounded-lg border border-amber-300 bg-white px-2.5 py-1 text-xs font-semibold text-stone-900 focus:border-brand focus:outline-none"
                      />
                    </div>
                    {cancelModal.deposit_paid > 0 && (
                      <p className="text-xs text-amber-900">
                        Tiền hoàn dự kiến:{' '}
                        <strong>
                          {formatVND(
                            Math.round(
                              (cancelModal.deposit_paid *
                                Math.min(
                                  100,
                                  Math.max(
                                    0,
                                    Number(cancelOverridePercent) || 0,
                                  ),
                                )) /
                                100,
                            ),
                          )}
                        </strong>
                      </p>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <div
                data-testid="ops-staff-policy-notice"
                className="rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-xs text-stone-600"
              >
                Nhân viên hủy đơn sẽ áp dụng đúng chính sách hoàn cọc chuẩn. Hủy
                ngoại lệ đơn đã cọc cần tài khoản <strong>Quản lý</strong> thực
                hiện.
              </div>
            )}

            <div>
              <label
                htmlFor="ops-cancel-reason"
                className="block text-xs font-medium text-stone-700 mb-1"
              >
                Lý do hủy đơn <span className="text-rose-600">*</span>
              </label>
              <textarea
                id="ops-cancel-reason"
                data-testid="ops-cancel-reason-input"
                rows={3}
                maxLength={500}
                value={cancelReason}
                onChange={(e) => {
                  setCancelReason(e.target.value);
                  setCancelError(null);
                }}
                placeholder="VD: Khách gọi điện báo hủy do thay đổi kế hoạch / Sự cố khu vực sân vườn mưa lớn..."
                className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
              />
            </div>

            {cancelError && (
              <div
                role="alert"
                data-testid="ops-cancel-error"
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
              >
                {cancelError}
              </div>
            )}

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                disabled={isMutating}
                onClick={() => {
                  setCancelModal(null);
                  setCancelError(null);
                }}
                className="rounded-xl border border-stone-200 px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50"
              >
                Quay lại
              </button>
              <button
                type="button"
                data-testid="ops-cancel-submit-btn"
                disabled={isMutating}
                onClick={handleSubmitOpsCancel}
                className="rounded-xl bg-rose-700 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-800 transition-colors disabled:opacity-50"
              >
                {cancelOpsMutation.isPending
                  ? 'Đang hủy đơn...'
                  : cancelIsException && isManager
                    ? 'Xác nhận Hủy ngoại lệ'
                    : 'Xác nhận Hủy đơn'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
