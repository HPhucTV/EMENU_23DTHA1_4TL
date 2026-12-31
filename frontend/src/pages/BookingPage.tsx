import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import {
  formatCountdownMMSS,
  HoldCountdownBanner,
} from '../components/HoldCountdownBanner';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/authApi';
import { checkAvailability, fetchPublicAreas } from '../services/availabilityApi';
import {
  createReservationHold,
  extractReservationConflict,
  fetchMyReservations,
  fetchReservationDetail,
} from '../services/reservationsApi';
import type {
  AlternativeAreaSuggestion,
  AvailableTableItem,
  NearbyTimeSlotSuggestion,
} from '../types/availability';
import type {
  ReservationConflictPayload,
  ReservationDetail,
} from '../types/reservations';

const MAX_ADVANCE_DAYS = 30;
const MAX_NOTE_LENGTH = 500;
const DEFAULT_MIN_DEPOSIT_PER_GUEST_VND = 50_000;
const DAY_LABELS_VI = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
const QUICK_GUEST_OPTIONS = [2, 4, 6, 8];
const QUICK_NOTE_CHIPS = [
  'Sinh nhật',
  'Cần ghế trẻ em',
  'Vị trí yên tĩnh',
  'Gần sân vườn thoáng mát',
];
const GARDEN_HERO_IMAGE =
  'https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=1000&q=80';

type TimePeriodFilter = 'all' | 'lunch' | 'afternoon' | 'dinner';

const TIME_PERIOD_TABS: Array<{ id: TimePeriodFilter; label: string }> = [
  { id: 'all', label: 'Tất cả' },
  { id: 'lunch', label: 'Trưa' },
  { id: 'afternoon', label: 'Chiều' },
  { id: 'dinner', label: 'Tối' },
];

function getTodayYmdGMT7(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Ho_Chi_Minh',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === 'year')?.value ?? '2026';
  const m = parts.find((p) => p.type === 'month')?.value ?? '12';
  const d = parts.find((p) => p.type === 'day')?.value ?? '07';
  return `${y}-${m}-${d}`;
}

function getCurrentHourGMT7(): number {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Ho_Chi_Minh',
    hour: '2-digit',
    hour12: false,
  }).formatToParts(new Date());
  return Number(parts.find((p) => p.type === 'hour')?.value ?? '12');
}

function addDaysYmd(ymd: string, days: number): string {
  const [y, m, d] = ymd.split('-').map(Number);
  const utc = new Date(Date.UTC(y, m - 1, d + days));
  const yy = utc.getUTCFullYear();
  const mm = String(utc.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(utc.getUTCDate()).padStart(2, '0');
  return `${yy}-${mm}-${dd}`;
}

function diffDaysYmd(fromYmd: string, toYmd: string): number {
  const [y1, m1, d1] = fromYmd.split('-').map(Number);
  const [y2, m2, d2] = toYmd.split('-').map(Number);
  const utc1 = Date.UTC(y1, m1 - 1, d1);
  const utc2 = Date.UTC(y2, m2 - 1, d2);
  return Math.round((utc2 - utc1) / 86_400_000);
}

function computeAlignedStripOffset(todayYmd: string, targetYmd: string): number {
  const diff = diffDaysYmd(todayYmd, targetYmd);
  if (Number.isNaN(diff) || diff <= 0) {
    return 0;
  }
  const pageStart = Math.floor(diff / 7) * 7;
  return Math.max(0, Math.min(pageStart, MAX_ADVANCE_DAYS - 6));
}

function formatYmdToVi(ymd: string): string {
  const [y, m, d] = ymd.split('-');
  if (!y || !m || !d) return ymd;
  return `${d}/${m}/${y}`;
}

function getWeekdayLabel(ymd: string): string {
  const [y, m, d] = ymd.split('-').map(Number);
  const utc = new Date(Date.UTC(y, m - 1, d));
  return DAY_LABELS_VI[utc.getUTCDay()];
}

function getMonthYearLabel(ymd: string): string {
  const [y, m] = ymd.split('-').map(Number);
  return `Tháng ${m}, ${y}`;
}

function classifySlotPeriod(startTime: string): Exclude<TimePeriodFilter, 'all'> {
  const [hourStr] = startTime.split(':');
  const hour = Number(hourStr);
  if (hour < 14) return 'lunch';
  if (hour < 17) return 'afternoon';
  return 'dinner';
}

function formatVndAmount(amount: number): string {
  return `${amount.toLocaleString('vi-VN')} VNĐ`;
}

function computeRemainingHoldSeconds(hold: ReservationDetail | null): number {
  if (!hold || hold.status !== 'pending_deposit') {
    return 0;
  }
  if (hold.hold_expires_at) {
    const expiresMs = Date.parse(hold.hold_expires_at);
    if (!Number.isNaN(expiresMs)) {
      return Math.max(0, Math.ceil((expiresMs - Date.now()) / 1000));
    }
  }
  return Math.max(0, hold.remaining_hold_seconds);
}

export function BookingPage() {
  const { isAuthenticated } = useAuth();
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const todayYmd = useMemo(() => getTodayYmdGMT7(), []);
  const maxDateYmd = useMemo(
    () => addDaysYmd(todayYmd, MAX_ADVANCE_DAYS),
    [todayYmd],
  );
  const defaultDateYmd = useMemo(() => {
    const fromUrl = searchParams.get('date');
    if (fromUrl && /^\d{4}-\d{2}-\d{2}$/.test(fromUrl)) {
      return fromUrl;
    }
    return getCurrentHourGMT7() >= 18 ? addDaysYmd(todayYmd, 1) : todayYmd;
  }, [searchParams, todayYmd]);

  const initialGuests = useMemo(() => {
    const raw = Number(searchParams.get('guests') ?? '4');
    if (Number.isInteger(raw) && raw >= 1 && raw <= 30) {
      return raw;
    }
    return 4;
  }, [searchParams]);

  const initialAreaId = useMemo(() => {
    const raw = searchParams.get('area_id');
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isInteger(parsed) && parsed >= 1 ? parsed : null;
  }, [searchParams]);

  const initialTime = useMemo(() => {
    const raw = searchParams.get('time');
    return raw && /^\d{2}:\d{2}$/.test(raw) ? raw : null;
  }, [searchParams]);

  const initialNote = useMemo(() => {
    const raw = searchParams.get('note');
    return raw ? raw.slice(0, MAX_NOTE_LENGTH) : '';
  }, [searchParams]);

  const [selectedDate, setSelectedDate] = useState<string>(defaultDateYmd);
  const [stripOffsetDays, setStripOffsetDays] = useState<number>(() =>
    computeAlignedStripOffset(todayYmd, defaultDateYmd),
  );
  const [guests, setGuests] = useState<number>(initialGuests);
  const [selectedAreaId, setSelectedAreaId] = useState<number | null>(
    initialAreaId,
  );
  const [selectedTime, setSelectedTime] = useState<string | null>(initialTime);
  const [periodFilter, setPeriodFilter] = useState<TimePeriodFilter>('all');
  const [selectedTableId, setSelectedTableId] = useState<number | null>(null);
  const [note, setNote] = useState<string>(initialNote);
  const [formValidationError, setFormValidationError] = useState<string | null>(
    null,
  );
  const [activeHold, setActiveHold] = useState<ReservationDetail | null>(null);
  const [dismissedRestore, setDismissedRestore] = useState<boolean>(false);
  const [holdSuccessMessage, setHoldSuccessMessage] = useState<string | null>(
    null,
  );
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);
  const [holdConflict, setHoldConflict] =
    useState<ReservationConflictPayload | null>(null);
  const [holdGenericError, setHoldGenericError] = useState<string | null>(null);
  const syncedExpiredHoldIdRef = useRef<number | null>(null);
  const prevSearchRef = useRef<string>(searchParams.toString());

  // Đồng bộ lại biểu mẫu khi người dùng mở liên kết đặt bàn pre-fill mới ngay trong lúc đang ở /booking (US-35)
  useEffect(() => {
    const currentSearch = searchParams.toString();
    if (currentSearch === prevSearchRef.current) {
      return;
    }
    prevSearchRef.current = currentSearch;

    const fromDate = searchParams.get('date');
    if (fromDate && /^\d{4}-\d{2}-\d{2}$/.test(fromDate)) {
      setSelectedDate(fromDate);
      setStripOffsetDays(computeAlignedStripOffset(todayYmd, fromDate));
    }

    const rawGuests = searchParams.get('guests');
    if (rawGuests !== null) {
      const parsedGuests = Number(rawGuests);
      if (Number.isInteger(parsedGuests) && parsedGuests >= 1 && parsedGuests <= 30) {
        setGuests(parsedGuests);
      }
    }

    const rawAreaId = searchParams.get('area_id');
    if (rawAreaId === null) {
      setSelectedAreaId(null);
    } else {
      const parsedArea = Number(rawAreaId);
      setSelectedAreaId(
        Number.isInteger(parsedArea) && parsedArea >= 1 ? parsedArea : null,
      );
    }

    const rawTime = searchParams.get('time');
    if (rawTime && /^\d{2}:\d{2}$/.test(rawTime)) {
      setSelectedTime(rawTime);
    } else if (rawTime === null) {
      setSelectedTime(null);
    }

    const rawNote = searchParams.get('note');
    if (rawNote !== null) {
      setNote(rawNote.slice(0, MAX_NOTE_LENGTH));
    }

    setSelectedTableId(null);
    setPeriodFilter('all');
    setHoldConflict(null);
    setHoldGenericError(null);
    setFormValidationError(null);
  }, [searchParams, todayYmd]);

  const areasQuery = useQuery({
    queryKey: ['public-booking-areas'],
    queryFn: fetchPublicAreas,
    retry: 1,
  });

  const availabilityQuery = useQuery({
    queryKey: [
      'table-availability',
      selectedDate,
      guests,
      selectedTime,
      selectedAreaId,
    ],
    queryFn: () =>
      checkAvailability({
        date: selectedDate,
        guests,
        time: selectedTime,
        area_id: selectedAreaId,
      }),
    retry: 0,
  });

  // Tự động khôi phục đơn đang giữ chỗ (Chờ cọc) khi khách đã đăng nhập tải lại trang
  const myPendingHoldsQuery = useQuery({
    queryKey: ['my-pending-holds'],
    queryFn: () => fetchMyReservations('pending_deposit'),
    enabled: isAuthenticated && activeHold === null && !dismissedRestore,
    retry: 0,
  });

  useEffect(() => {
    if (activeHold !== null || dismissedRestore || !myPendingHoldsQuery.data) {
      return;
    }
    const liveHold = myPendingHoldsQuery.data.items.find(
      (item) =>
        item.status === 'pending_deposit' &&
        computeRemainingHoldSeconds(item) > 0,
    );
    if (liveHold) {
      setActiveHold(liveHold);
      setRemainingSeconds(computeRemainingHoldSeconds(liveHold));
      setHoldSuccessMessage(
        `Đang tiếp tục giữ bàn ${liveHold.table_code} (${liveHold.area_name}) cho cuộc hẹn của bạn.`,
      );
    }
  }, [activeHold, dismissedRestore, myPendingHoldsQuery.data]);

  const holdMutation = useMutation({
    mutationFn: createReservationHold,
    onSuccess: (response) => {
      syncedExpiredHoldIdRef.current = null;
      setHoldConflict(null);
      setHoldGenericError(null);
      setFormValidationError(null);
      setDismissedRestore(false);
      setActiveHold(response.reservation);
      setHoldSuccessMessage(response.message);
      setRemainingSeconds(computeRemainingHoldSeconds(response.reservation));
      void queryClient.invalidateQueries({ queryKey: ['table-availability'] });
    },
    onError: (error) => {
      const conflict = extractReservationConflict(error);
      if (conflict) {
        setHoldConflict(conflict);
        setHoldGenericError(null);
        void queryClient.invalidateQueries({
          queryKey: ['table-availability'],
        });
        return;
      }
      setHoldConflict(null);
      setHoldGenericError(extractApiError(error).message);
    },
  });

  // Đồng hồ đếm ngược 10 phút theo thời gian thực cho đơn đang Chờ cọc
  useEffect(() => {
    if (!activeHold || activeHold.status !== 'pending_deposit') {
      setRemainingSeconds(0);
      return;
    }

    const syncTick = () => {
      const next = computeRemainingHoldSeconds(activeHold);
      setRemainingSeconds(next);
      return next;
    };

    const initialRemaining = syncTick();
    if (initialRemaining <= 0) {
      return;
    }

    const timerId = window.setInterval(() => {
      const left = syncTick();
      if (left <= 0) {
        window.clearInterval(timerId);
      }
    }, 1000);

    return () => window.clearInterval(timerId);
  }, [activeHold]);

  // Khi đồng hồ chạm 00:00 -> đồng bộ trạng thái Hết hạn từ server & làm mới danh sách bàn trống
  useEffect(() => {
    if (
      !activeHold ||
      activeHold.status !== 'pending_deposit' ||
      remainingSeconds > 0 ||
      syncedExpiredHoldIdRef.current === activeHold.id
    ) {
      return;
    }
    syncedExpiredHoldIdRef.current = activeHold.id;

    let cancelled = false;
    void fetchReservationDetail(activeHold.id)
      .then((fresh) => {
        if (cancelled) return;
        if (fresh.status === 'expired') {
          setActiveHold(fresh);
        } else {
          setActiveHold({
            ...fresh,
            status: 'expired',
            status_label: 'Hết hạn',
            remaining_hold_seconds: 0,
          });
        }
        void queryClient.invalidateQueries({
          queryKey: ['table-availability'],
        });
      })
      .catch(() => {
        if (!cancelled) {
          setActiveHold((prev) =>
            prev
              ? {
                  ...prev,
                  status: 'expired',
                  status_label: 'Hết hạn',
                  remaining_hold_seconds: 0,
                }
              : null,
          );
          void queryClient.invalidateQueries({
            queryKey: ['table-availability'],
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeHold, remainingSeconds, queryClient]);

  const availability = availabilityQuery.data;
  const apiError = availabilityQuery.isError
    ? extractApiError(availabilityQuery.error)
    : null;

  // Khi đổi ngày/số khách/khu vực mà chưa chọn giờ, tự gợi ý khung giờ trống đầu tiên
  useEffect(() => {
    if (!availability || selectedTime !== null) {
      return;
    }
    const firstAvailable = availability.slots.find((slot) => slot.is_available);
    if (firstAvailable) {
      setSelectedTime(firstAvailable.start_time);
    }
  }, [availability, selectedTime]);

  // Đồng bộ bàn gợi ý (best-fit) khi danh sách bàn trống thay đổi
  useEffect(() => {
    if (!availability) {
      return;
    }
    if (availability.available_tables.length === 0) {
      setSelectedTableId(null);
      return;
    }
    const stillValid = availability.available_tables.some(
      (tbl) => tbl.id === selectedTableId,
    );
    if (!stillValid) {
      setSelectedTableId(
        availability.recommended_table?.id ??
          availability.available_tables[0].id,
      );
    }
  }, [availability, selectedTableId]);

  const dateStrip = useMemo(() => {
    const startOffset = Math.max(
      0,
      Math.min(stripOffsetDays, MAX_ADVANCE_DAYS - 6),
    );
    return Array.from({ length: 7 }, (_, idx) => {
      const ymd = addDaysYmd(todayYmd, startOffset + idx);
      return {
        ymd,
        dayNumber: Number(ymd.split('-')[2]),
        weekday: getWeekdayLabel(ymd),
      };
    });
  }, [todayYmd, stripOffsetDays]);

  const visibleSlots = useMemo(() => {
    if (!availability) return [];
    if (periodFilter === 'all') return availability.slots;
    return availability.slots.filter(
      (slot) => classifySlotPeriod(slot.start_time) === periodFilter,
    );
  }, [availability, periodFilter]);

  const fullSlotLabels = useMemo(() => {
    if (!availability) return [];
    return availability.slots
      .filter((s) => s.status === 'full')
      .map((s) => s.start_time);
  }, [availability]);

  const activeTable = useMemo(() => {
    if (!availability) {
      return null;
    }
    return (
      availability.available_tables.find((t) => t.id === selectedTableId) ??
      availability.recommended_table
    );
  }, [availability, selectedTableId]);

  const activeSlot = useMemo(() => {
    if (!availability || !selectedTime) {
      return null;
    }
    return (
      availability.slots.find((s) => s.start_time === selectedTime) ?? null
    );
  }, [availability, selectedTime]);

  const clearHoldFeedback = () => {
    setHoldConflict(null);
    setHoldGenericError(null);
    setFormValidationError(null);
  };

  const handleSelectDate = (nextDate: string) => {
    setSelectedDate(nextDate);
    setStripOffsetDays(computeAlignedStripOffset(todayYmd, nextDate));
    setSelectedTime(null);
    setSelectedTableId(null);
    setPeriodFilter('all');
    clearHoldFeedback();
  };

  const handleApplyAlternativeArea = (alt: AlternativeAreaSuggestion) => {
    setSelectedAreaId(alt.area_id);
    setSelectedTableId(alt.recommended_table.id);
    clearHoldFeedback();
  };

  const handleApplyAlternativeTable = (table: AvailableTableItem) => {
    setSelectedAreaId(table.area_id);
    setSelectedTableId(table.id);
    clearHoldFeedback();
  };

  const handleApplyNearbySlot = (slot: NearbyTimeSlotSuggestion) => {
    setSelectedDate(slot.date);
    setStripOffsetDays(computeAlignedStripOffset(todayYmd, slot.date));
    setSelectedTime(slot.start_time);
    setPeriodFilter('all');
    if (slot.area_id !== null) {
      setSelectedAreaId(slot.area_id);
    }
    setSelectedTableId(slot.recommended_table.id);
    clearHoldFeedback();
  };

  const handleToggleQuickNoteChip = (chip: string) => {
    setFormValidationError(null);
    setNote((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return chip;
      if (trimmed.toLowerCase().includes(chip.toLowerCase())) {
        return trimmed;
      }
      const next = `${trimmed}, ${chip}`;
      return next.length <= MAX_NOTE_LENGTH ? next : prev;
    });
  };

  const handleCreateHold = () => {
    if (holdMutation.isPending || activeHold?.status === 'pending_deposit') {
      return;
    }
    clearHoldFeedback();

    if (note.trim().length > MAX_NOTE_LENGTH) {
      setFormValidationError(
        `Lời nhắn cho nhà hàng tối đa ${MAX_NOTE_LENGTH} ký tự (hiện tại ${note.trim().length} ký tự).`,
      );
      return;
    }

    if (!activeSlot) {
      setFormValidationError(
        'Vui lòng chọn một khung giờ đến còn bàn trống trước khi giữ bàn.',
      );
      return;
    }

    if (!activeTable || activeSlot.status !== 'available') {
      setFormValidationError(
        `Khung giờ ${activeSlot.start_time} hiện đã hết bàn phù hợp. Vui lòng chọn khung giờ còn bàn hoặc nhấn gợi ý thay thế.`,
      );
      return;
    }

    holdMutation.mutate({
      date: selectedDate,
      time: activeSlot.start_time,
      guests,
      table_id: activeTable.id,
      area_id: selectedAreaId,
      note: note.trim() || null,
      source:
        searchParams.has('date') || searchParams.has('time') ? 'chat' : 'web',
    });
  };

  const handleResetHold = () => {
    syncedExpiredHoldIdRef.current = null;
    setActiveHold(null);
    setDismissedRestore(true);
    setHoldSuccessMessage(null);
    setRemainingSeconds(0);
    clearHoldFeedback();
    void queryClient.invalidateQueries({ queryKey: ['table-availability'] });
  };

  // Bảo toàn toàn bộ ngày/giờ/số khách/khu vực/ghi chú khi chuyển sang Đăng nhập (TC-S3-15)
  const loginRedirectUrl = useMemo(() => {
    const params = new URLSearchParams();
    params.set('date', selectedDate);
    params.set('guests', String(guests));
    if (selectedTime) {
      params.set('time', selectedTime);
    }
    if (selectedAreaId !== null) {
      params.set('area_id', String(selectedAreaId));
    }
    if (note.trim()) {
      params.set('note', note.trim().slice(0, MAX_NOTE_LENGTH));
    }
    const returnPath = `/booking?${params.toString()}`;
    return `/login?next=${encodeURIComponent(returnPath)}`;
  }, [selectedDate, guests, selectedTime, selectedAreaId, note]);

  const hasSuggestions = Boolean(
    availability &&
      (availability.suggestions.message ||
        availability.suggestions.alternative_areas.length > 0 ||
        availability.suggestions.nearby_time_slots.length > 0 ||
        availability.suggestions.combinable_table_hint),
  );

  const selectedAreaLabel = useMemo(() => {
    if (selectedAreaId === null) {
      return activeTable?.area_name ?? 'Nhà hàng Vườn Phố';
    }
    return (
      areasQuery.data?.items.find((a) => a.id === selectedAreaId)?.name ??
      availability?.area_name ??
      'Nhà hàng Vườn Phố'
    );
  }, [selectedAreaId, areasQuery.data, availability, activeTable]);

  const estimatedMinDepositVnd = guests * DEFAULT_MIN_DEPOSIT_PER_GUEST_VND;
  const noteLength = note.length;
  const isNoteOverLimit = note.trim().length > MAX_NOTE_LENGTH;
  const isHoldingActive = activeHold?.status === 'pending_deposit';

  return (
    <div className="mx-auto max-w-6xl overflow-x-clip px-4 pb-28 pt-6 sm:px-6 sm:py-10 lg:pb-10">
      {/* Tiêu đề & Thanh tiến trình khớp Figma 03_dat_ban.png (Desktop) & 08_dat_ban_dien_thoai.png (Mobile) */}
      <header>
        <h1 className="font-serif text-3xl font-semibold leading-tight text-brand sm:text-5xl">
          Đặt một cuộc hẹn ngon
        </h1>

        {/* Thanh bước gọn cho Mobile giống Figma 08_dat_ban_dien_thoai.png */}
        <div className="mt-4 sm:hidden" aria-label="Tiến trình đặt bàn">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider">
            <span className={isHoldingActive ? 'text-stone-500' : 'text-brand'}>
              01 Chọn bàn
            </span>
            <span className="text-stone-300">/</span>
            <span className={isHoldingActive ? 'text-brand' : 'text-stone-400'}>
              02 Chọn món
            </span>
            <span className="text-stone-300">/</span>
            <span className="text-stone-400">03 Cọc</span>
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1">
            <span className="h-0.5 rounded-full bg-brand" />
            <span
              className={`h-0.5 rounded-full ${
                isHoldingActive ? 'bg-brand' : 'bg-stone-200'
              }`}
            />
            <span className="h-0.5 rounded-full bg-stone-200" />
          </div>
        </div>

        {/* Thanh 3 bước Desktop giống Figma 03_dat_ban.png */}
        <ol
          aria-label="Các bước đặt bàn"
          className="mt-6 hidden grid-cols-3 gap-4 text-sm sm:grid"
        >
          <li
            className={`pb-2.5 ${
              !isHoldingActive
                ? 'border-b-2 border-brand font-semibold text-brand'
                : 'border-b-2 border-emerald-600 font-medium text-emerald-800'
            }`}
          >
            01 Chọn bàn
          </li>
          <li
            className={`pb-2.5 ${
              isHoldingActive
                ? 'border-b-2 border-brand font-semibold text-brand'
                : 'border-b border-stone-200 text-stone-500'
            }`}
          >
            02 Chọn món trước
          </li>
          <li className="border-b border-stone-200 pb-2.5 text-stone-500">
            03 Xác nhận &amp; đặt cọc
          </li>
        </ol>
      </header>

      {/* Banner đếm ngược giữ chỗ nổi bật ở đầu trang khi có đơn Chờ cọc hoặc vừa Hết hạn */}
      {activeHold && (
        <HoldCountdownBanner
          hold={activeHold}
          remainingSeconds={remainingSeconds}
          successMessage={holdSuccessMessage}
          onReset={handleResetHold}
          variant="banner"
        />
      )}

      {/* Bố cục 2 cột Responsive (Mobile 1 cột, Desktop 12 cột 7/5 giống Figma) */}
      <div className="mt-6 grid grid-cols-1 gap-6 sm:mt-8 sm:gap-8 lg:grid-cols-12 lg:items-start">
        {/* Cột trái: Form chọn ngày, số khách, khu vực, khung giờ & ghi chú */}
        <section className="min-w-0 space-y-6 rounded-2xl border border-stone-200/80 bg-white p-4 shadow-sm sm:p-7 lg:col-span-7">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-serif text-2xl font-semibold text-brand sm:text-3xl">
              Cuộc hẹn của bạn
            </h2>
            {availability && (
              <span className="rounded-full bg-brand-soft px-2.5 py-1 text-xs font-semibold text-brand">
                Còn {availability.total_available_slots} khung giờ trống
              </span>
            )}
          </div>

          {/* 01 Chọn ngày */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-[0.12em] text-stone-700">
                01 &nbsp;Chọn ngày
              </span>
              <div className="flex items-center gap-2 text-xs text-stone-600">
                <span className="font-medium">
                  {getMonthYearLabel(dateStrip[0].ymd)}
                </span>
                <button
                  type="button"
                  disabled={stripOffsetDays <= 0}
                  onClick={() =>
                    setStripOffsetDays((prev) => Math.max(0, prev - 7))
                  }
                  aria-label="Tuần trước"
                  className="flex h-8 w-8 items-center justify-center rounded-md border border-stone-200 text-sm hover:bg-stone-100 disabled:opacity-35"
                >
                  ‹
                </button>
                <button
                  type="button"
                  disabled={stripOffsetDays >= MAX_ADVANCE_DAYS - 6}
                  onClick={() =>
                    setStripOffsetDays((prev) =>
                      Math.min(MAX_ADVANCE_DAYS - 6, prev + 7),
                    )
                  }
                  aria-label="Tuần kế tiếp"
                  className="flex h-8 w-8 items-center justify-center rounded-md border border-stone-200 text-sm hover:bg-stone-100 disabled:opacity-35"
                >
                  ›
                </button>
              </div>
            </div>

            <div className="grid grid-cols-7 gap-1 sm:gap-2">
              {dateStrip.map((day) => {
                const isSelected = day.ymd === selectedDate;
                return (
                  <button
                    key={day.ymd}
                    type="button"
                    onClick={() => handleSelectDate(day.ymd)}
                    aria-pressed={isSelected}
                    className={`flex min-h-[54px] flex-col items-center justify-center rounded-xl py-2 text-center transition-colors ${
                      isSelected
                        ? 'bg-brand text-white shadow-sm'
                        : 'bg-cream text-stone-700 hover:bg-brand-soft'
                    }`}
                  >
                    <span
                      className={`text-[10px] font-medium sm:text-[11px] ${
                        isSelected ? 'text-emerald-100' : 'text-stone-500'
                      }`}
                    >
                      {day.weekday}
                    </span>
                    <span className="mt-0.5 text-sm font-semibold sm:text-base">
                      {day.dayNumber}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-stone-500">
                Đặt trước từ{' '}
                <strong>{availability?.rules.min_advance_hours ?? 2} giờ</strong>{' '}
                đến{' '}
                <strong>
                  {availability?.rules.max_advance_days ?? 30} ngày
                </strong>{' '}
                • Giờ Việt Nam (GMT+7)
              </p>
              <label className="inline-flex items-center gap-2 text-xs text-stone-600">
                <span className="shrink-0">Chọn ngày khác:</span>
                <input
                  type="date"
                  aria-label="Chọn ngày dùng bữa"
                  value={selectedDate}
                  min={todayYmd}
                  max={maxDateYmd}
                  onChange={(e) => {
                    if (e.target.value) {
                      handleSelectDate(e.target.value);
                    }
                  }}
                  className="min-h-[36px] rounded-lg border border-stone-200 bg-cream px-2.5 py-1 text-xs font-medium text-stone-800 focus:border-brand focus:outline-none"
                />
              </label>
            </div>
          </div>

          {/* 02 Số khách & 03 Khu vực yêu thích */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <span className="block text-xs font-semibold uppercase tracking-[0.12em] text-stone-700">
                02 &nbsp;Số khách
              </span>
              <div className="flex min-h-[48px] items-center justify-between rounded-xl bg-cream px-3 py-2">
                <button
                  type="button"
                  onClick={() => {
                    setGuests((g) => Math.max(1, g - 1));
                    clearHoldFeedback();
                  }}
                  disabled={guests <= 1}
                  aria-label="Giảm số khách"
                  className="flex h-9 w-9 items-center justify-center rounded-lg bg-white text-base font-medium text-stone-700 shadow-sm hover:bg-brand-soft disabled:opacity-40"
                >
                  −
                </button>
                <span
                  data-testid="guest-count-label"
                  className="text-sm font-semibold text-stone-900"
                >
                  {guests} khách
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setGuests((g) => Math.min(30, g + 1));
                    clearHoldFeedback();
                  }}
                  disabled={guests >= 30}
                  aria-label="Tăng số khách"
                  className="flex h-9 w-9 items-center justify-center rounded-lg bg-white text-base font-medium text-stone-700 shadow-sm hover:bg-brand-soft disabled:opacity-40"
                >
                  +
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {QUICK_GUEST_OPTIONS.map((count) => {
                  const active = guests === count;
                  return (
                    <button
                      key={count}
                      type="button"
                      onClick={() => {
                        setGuests(count);
                        clearHoldFeedback();
                      }}
                      className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        active
                          ? 'bg-brand/15 font-semibold text-brand'
                          : 'bg-stone-100 text-stone-600 hover:bg-brand-soft'
                      }`}
                    >
                      {count} người
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2">
              <label
                htmlFor="booking-area-select"
                className="block text-xs font-semibold uppercase tracking-[0.12em] text-stone-700"
              >
                03 &nbsp;Khu vực yêu thích
              </label>
              <select
                id="booking-area-select"
                aria-label="Khu vực yêu thích"
                value={selectedAreaId ?? ''}
                onChange={(e) => {
                  const val = e.target.value;
                  setSelectedAreaId(val ? Number(val) : null);
                  clearHoldFeedback();
                }}
                className="min-h-[48px] w-full rounded-xl bg-cream px-3.5 py-3 text-sm font-medium text-stone-800 focus:outline-none focus:ring-2 focus:ring-brand/20"
              >
                <option value="">Tất cả khu vực</option>
                {(areasQuery.data?.items ?? []).map((area) => (
                  <option key={area.id} value={area.id}>
                    {area.name} ({area.active_table_count} bàn)
                  </option>
                ))}
              </select>
              {areasQuery.isError && (
                <p className="text-[11px] text-cancel-text">
                  Không tải được danh sách khu vực.{' '}
                  <button
                    type="button"
                    onClick={() => void areasQuery.refetch()}
                    className="font-semibold underline"
                  >
                    Thử lại
                  </button>
                </p>
              )}
            </div>
          </div>

          {/* 04 Chọn giờ đến (bước 30 phút, lượt 90 phút, lọc nhanh buổi Trưa/Chiều/Tối) */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-[0.12em] text-stone-700">
                04 &nbsp;Chọn giờ đến
              </span>
              {availability && (
                <span className="text-xs text-stone-500">
                  Bước {availability.rules.slot_step_minutes} phút • Lượt{' '}
                  {availability.rules.serving_duration_minutes} phút
                </span>
              )}
            </div>

            {/* Lọc nhanh theo buổi để chọn giờ thuận tiện trên điện thoại */}
            {availability && availability.slots.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div
                  role="tablist"
                  aria-label="Lọc khung giờ theo buổi"
                  className="inline-flex rounded-xl bg-cream p-1"
                >
                  {TIME_PERIOD_TABS.map((tab) => {
                    const isTabActive = periodFilter === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={isTabActive}
                        onClick={() => setPeriodFilter(tab.id)}
                        className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                          isTabActive
                            ? 'bg-white font-semibold text-brand shadow-sm'
                            : 'text-stone-600 hover:text-brand'
                        }`}
                      >
                        {tab.label}
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-[11px] text-stone-500">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-brand-soft border border-brand/20" />
                    Còn bàn
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-brand" />
                    Đang chọn
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-stone-200" />
                    Đã hết chỗ
                  </span>
                </div>
              </div>
            )}

            {availabilityQuery.isLoading ? (
              <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-4">
                {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                  <div
                    key={n}
                    className="h-12 animate-pulse rounded-xl bg-brand-soft/70"
                  />
                ))}
              </div>
            ) : apiError ? (
              <div
                role="alert"
                data-testid="availability-api-error"
                className="space-y-2 rounded-xl border border-cancel-text/25 bg-cancel-bg/70 p-4 text-sm text-cancel-text"
              >
                <p className="font-semibold">{apiError.message}</p>
                <div className="flex flex-wrap gap-3 text-xs">
                  {selectedTime && (
                    <button
                      type="button"
                      onClick={() => setSelectedTime(null)}
                      className="font-semibold underline"
                    >
                      Xem toàn bộ khung giờ hợp lệ trong ngày
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void availabilityQuery.refetch()}
                    className="font-semibold underline"
                  >
                    Thử tải lại
                  </button>
                </div>
              </div>
            ) : availability ? (
              <>
                {visibleSlots.length > 0 ? (
                  <div
                    role="group"
                    aria-label="Khung giờ phục vụ"
                    className="grid grid-cols-3 gap-2 sm:grid-cols-4 sm:gap-2.5"
                  >
                    {visibleSlots.map((slot) => {
                      const isSelected = slot.start_time === selectedTime;
                      const isUnavailableWindow =
                        slot.status === 'unavailable_window';
                      const isFull = slot.status === 'full';

                      return (
                        <div
                          key={slot.start_time}
                          className="flex flex-col items-center"
                        >
                          <button
                            type="button"
                            disabled={isUnavailableWindow}
                            data-testid={`slot-btn-${slot.start_time}`}
                            aria-pressed={isSelected}
                            onClick={() => {
                              setSelectedTime(slot.start_time);
                              clearHoldFeedback();
                            }}
                            className={`min-h-[44px] w-full rounded-xl px-2 py-2.5 text-sm font-semibold transition-colors ${
                              isUnavailableWindow
                                ? 'cursor-not-allowed bg-stone-100 text-stone-400'
                                : isSelected && !isFull
                                  ? 'bg-brand text-white shadow-sm'
                                  : isSelected && isFull
                                    ? 'border border-amber-400 bg-hold-bg text-hold-text'
                                    : isFull
                                      ? 'bg-stone-200/75 text-stone-500 hover:bg-stone-200'
                                      : 'bg-brand-soft/80 text-stone-800 hover:bg-brand-muted'
                            }`}
                          >
                            {slot.start_time}
                          </button>
                          {isFull && (
                            <span className="mt-1 text-[11px] text-stone-500">
                              Hết bàn
                            </span>
                          )}
                          {isUnavailableWindow && (
                            <span className="mt-1 text-[10px] text-stone-400">
                              &lt; {availability.rules.min_advance_hours}h
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="rounded-xl bg-cream p-4 text-center text-xs text-stone-600">
                    Không có khung giờ phục vụ trong buổi này.{' '}
                    <button
                      type="button"
                      onClick={() => setPeriodFilter('all')}
                      className="font-semibold text-brand underline"
                    >
                      Xem tất cả khung giờ
                    </button>
                  </div>
                )}

                <div className="space-y-1 text-xs text-stone-600">
                  {activeSlot && (
                    <p>
                      Thời lượng dùng bàn:{' '}
                      <strong>
                        {availability.rules.serving_duration_minutes} phút
                      </strong>{' '}
                      • Khung giờ đã chọn:{' '}
                      <strong>
                        {activeSlot.start_time}–{activeSlot.end_time}
                      </strong>
                    </p>
                  )}
                  {fullSlotLabels.length > 0 && (
                    <p className="text-[11px] text-stone-500">
                      {fullSlotLabels.slice(0, 3).join(', ')}
                      {fullSlotLabels.length > 3 ? '...' : ''} đã hết bàn · Mỗi
                      lượt phục vụ {availability.rules.serving_duration_minutes}{' '}
                      phút
                    </p>
                  )}
                </div>

                {/* Hộp gợi ý khu vực / khung giờ gần nhất khi hết bàn (AC #4 US-17 & US-19) */}
                {hasSuggestions && (
                  <div
                    role="status"
                    data-testid="availability-suggestions-box"
                    className="space-y-3 rounded-2xl border border-amber-200 bg-hold-bg/60 p-4 text-sm text-hold-text"
                  >
                    <p className="font-semibold">
                      {availability.suggestions.message ||
                        'Khung giờ đã chọn hiện hết bàn phù hợp. Mời bạn chọn gợi ý gần nhất:'}
                    </p>

                    {availability.suggestions.alternative_areas.length > 0 && (
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-wider text-stone-700">
                          Khu vực khác còn bàn lúc {availability.requested_time}:
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {availability.suggestions.alternative_areas.map(
                            (alt) => (
                              <button
                                key={alt.area_id}
                                type="button"
                                onClick={() => handleApplyAlternativeArea(alt)}
                                className="min-h-[36px] rounded-lg border border-brand/30 bg-white px-3 py-1.5 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                              >
                                {alt.area_name} ({alt.available_table_count} bàn
                                · gợi ý {alt.recommended_table.code})
                              </button>
                            ),
                          )}
                        </div>
                      </div>
                    )}

                    {availability.suggestions.nearby_time_slots.length > 0 && (
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-wider text-stone-700">
                          Khung giờ gần nhất còn bàn:
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {availability.suggestions.nearby_time_slots.map(
                            (near) => (
                              <button
                                key={`${near.date}-${near.start_time}-${near.area_id}`}
                                type="button"
                                onClick={() => handleApplyNearbySlot(near)}
                                className="min-h-[36px] rounded-lg border border-brand/30 bg-white px-3 py-1.5 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                              >
                                {near.start_time}–{near.end_time} (
                                {formatYmdToVi(near.date)} · {near.area_name})
                              </button>
                            ),
                          )}
                        </div>
                      </div>
                    )}

                    {availability.suggestions.combinable_table_hint && (
                      <p className="rounded-lg bg-white/80 px-3 py-2 text-xs text-stone-700">
                        {availability.suggestions.combinable_table_hint.message}
                      </p>
                    )}
                  </div>
                )}
              </>
            ) : null}
          </div>

          {/* 05 Lời nhắn cho nhà hàng (kèm gợi ý nhanh & đếm ký tự) */}
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor="booking-note-input"
                className="block text-xs font-semibold uppercase tracking-[0.12em] text-stone-700"
              >
                05 &nbsp;Lời nhắn cho nhà hàng
              </label>
              <span
                className={`text-[11px] font-medium ${
                  isNoteOverLimit ? 'text-cancel-text' : 'text-stone-400'
                }`}
              >
                {noteLength}/{MAX_NOTE_LENGTH}
              </span>
            </div>
            <textarea
              id="booking-note-input"
              rows={3}
              value={note}
              onChange={(e) => {
                setNote(e.target.value);
                if (formValidationError) {
                  setFormValidationError(null);
                }
              }}
              placeholder="Ví dụ: sinh nhật, ghế trẻ em, vị trí ngồi yên tĩnh..."
              className={`w-full rounded-xl bg-cream px-3.5 py-3 text-sm text-stone-800 placeholder:text-stone-400 focus:outline-none focus:ring-2 ${
                isNoteOverLimit
                  ? 'border border-cancel-text/50 focus:ring-cancel-text/20'
                  : 'focus:ring-brand/20'
              }`}
            />
            <div className="flex flex-wrap gap-1.5">
              {QUICK_NOTE_CHIPS.map((chip) => (
                <button
                  key={chip}
                  type="button"
                  onClick={() => handleToggleQuickNoteChip(chip)}
                  className="rounded-full border border-stone-200 bg-white px-2.5 py-1 text-[11px] font-medium text-stone-600 transition-colors hover:border-brand/40 hover:bg-brand-soft/60 hover:text-brand"
                >
                  + {chip}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Cột phải: Thẻ tóm tắt bàn gợi ý, ghi chú, giữ chỗ 10p & nút CTA */}
        <aside className="min-w-0 overflow-hidden rounded-2xl border border-stone-200/80 bg-white shadow-sm lg:sticky lg:top-24 lg:col-span-5">
          <div className="hidden aspect-[16/9] w-full overflow-hidden bg-brand-soft sm:block">
            <img
              src={GARDEN_HERO_IMAGE}
              alt="Không gian Nhà hàng Ẩm thực Vườn Phố"
              className="h-full w-full object-cover"
            />
          </div>

          <div className="space-y-5 p-5 sm:p-6">
            <div>
              <p
                className={`text-[11px] font-semibold uppercase tracking-[0.16em] ${
                  activeTable ? 'text-brand' : 'text-hold-text'
                }`}
              >
                {availabilityQuery.isLoading
                  ? 'Đang kiểm tra bàn trống...'
                  : activeTable
                    ? `Còn ${availability?.available_tables.length ?? 0} bàn phù hợp`
                    : 'Hết bàn khung giờ này'}
              </p>
              <h3 className="mt-1 font-serif text-2xl font-semibold text-stone-900 sm:text-3xl">
                Hẹn bạn tại {selectedAreaLabel}
              </h3>
              <p className="mt-1 text-sm text-stone-500">
                Một góc xanh cho bữa ăn ấm cúng cùng người thân.
              </p>
            </div>

            {activeTable && activeSlot ? (
              <div className="space-y-3">
                <div
                  data-testid="recommended-table-card"
                  className="rounded-xl border border-brand/20 bg-brand-soft/80 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-semibold text-brand">
                      {activeTable.code} · Bàn {activeTable.capacity} khách
                    </p>
                    {activeTable.can_combine && (
                      <span className="rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-medium text-brand">
                        Hỗ trợ ghép bàn
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-stone-600">
                    {activeTable.area_name} / {activeSlot.start_time}–
                    {activeSlot.end_time}
                  </p>
                </div>

                {availability && availability.available_tables.length > 1 && (
                  <div className="space-y-1.5">
                    <p className="text-xs font-medium text-stone-500">
                      Hoặc chọn bàn trống khác phù hợp (
                      {availability.available_tables.length} bàn):
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {availability.available_tables.slice(0, 6).map((tbl) => {
                        const isPicked = tbl.id === activeTable.id;
                        return (
                          <button
                            key={tbl.id}
                            type="button"
                            onClick={() => setSelectedTableId(tbl.id)}
                            className={`min-h-[34px] rounded-lg border px-2.5 py-1 text-xs font-semibold transition-colors ${
                              isPicked
                                ? 'border-brand bg-brand text-white'
                                : 'border-stone-200 bg-white text-stone-700 hover:border-brand/50'
                            }`}
                          >
                            {tbl.code} ({tbl.capacity} chỗ)
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-stone-200 bg-cream/70 p-4 text-xs text-stone-600">
                Chọn một khung giờ còn bàn hoặc nhấn vào gợi ý khu vực / khung
                giờ gần nhất bên trái để tiếp tục.
              </div>
            )}

            {/* Tóm tắt chi tiết ngày, giờ, lượt phục vụ, ghi chú & cọc dự kiến (TC-S3-16) */}
            <div className="space-y-2 border-t border-stone-200/80 pt-4 text-sm">
              <p className="font-semibold text-stone-900">
                {formatYmdToVi(selectedDate)} • {guests} khách
                {activeSlot
                  ? ` • ${activeSlot.start_time}–${activeSlot.end_time}`
                  : ''}
              </p>
              <p className="text-xs text-stone-600">
                Lượt phục vụ:{' '}
                <strong>
                  {availability?.rules.serving_duration_minutes ?? 90} phút
                </strong>{' '}
                • Cọc tối thiểu dự kiến:{' '}
                <strong className="text-brand">
                  {formatVndAmount(estimatedMinDepositVnd)}
                </strong>
              </p>

              {note.trim() && (
                <div
                  data-testid="summary-note-preview"
                  className="rounded-lg bg-cream px-3 py-2 text-xs text-stone-700"
                >
                  <span className="font-semibold text-stone-800">
                    Lời nhắn:{' '}
                  </span>
                  <span className="break-words">{note.trim()}</span>
                </div>
              )}

              <p className="text-xs leading-relaxed text-stone-500">
                Bàn sẽ được giữ tạm{' '}
                <strong>
                  {availability?.rules.temp_hold_minutes ?? 10} phút
                </strong>{' '}
                sau khi bạn xác nhận giữ chỗ.
                {!isAuthenticated
                  ? ' Bạn cần đăng nhập để xác nhận giữ bàn.'
                  : ''}
              </p>
            </div>

            {formValidationError && (
              <div
                role="alert"
                data-testid="booking-validation-error"
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-3.5 py-2.5 text-xs font-medium text-cancel-text"
              >
                {formValidationError}
              </div>
            )}

            {holdGenericError && (
              <div
                role="alert"
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-3.5 py-2.5 text-xs font-medium text-cancel-text"
              >
                {holdGenericError}
              </div>
            )}

            {holdConflict && (
              <div
                role="alert"
                data-testid="hold-conflict-alert"
                className="space-y-2.5 rounded-xl border border-amber-300 bg-hold-bg/80 p-3.5 text-xs text-hold-text"
              >
                <p className="font-semibold">{holdConflict.message}</p>

                {holdConflict.alternative_tables.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-700">
                      Bàn trống khác cùng khung giờ:
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {holdConflict.alternative_tables
                        .slice(0, 4)
                        .map((tbl) => (
                          <button
                            key={tbl.id}
                            type="button"
                            onClick={() => handleApplyAlternativeTable(tbl)}
                            className="min-h-[34px] rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                          >
                            Chọn bàn {tbl.code} ({tbl.capacity} chỗ ·{' '}
                            {tbl.area_name})
                          </button>
                        ))}
                    </div>
                  </div>
                )}

                {holdConflict.suggestions &&
                  holdConflict.suggestions.alternative_areas.length > 0 && (
                    <div className="space-y-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-700">
                        Khu vực khác còn bàn:
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {holdConflict.suggestions.alternative_areas.map(
                          (alt) => (
                            <button
                              key={alt.area_id}
                              type="button"
                              onClick={() => handleApplyAlternativeArea(alt)}
                              className="min-h-[34px] rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                            >
                              {alt.area_name} ({alt.recommended_table.code})
                            </button>
                          ),
                        )}
                      </div>
                    </div>
                  )}

                {holdConflict.suggestions &&
                  holdConflict.suggestions.nearby_time_slots.length > 0 && (
                    <div className="space-y-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-700">
                        Khung giờ gần nhất:
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {holdConflict.suggestions.nearby_time_slots.map(
                          (near) => (
                            <button
                              key={`${near.date}-${near.start_time}-${near.area_id}`}
                              type="button"
                              onClick={() => handleApplyNearbySlot(near)}
                              className="min-h-[34px] rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                            >
                              {near.start_time}–{near.end_time} (
                              {formatYmdToVi(near.date)})
                            </button>
                          ),
                        )}
                      </div>
                    </div>
                  )}
              </div>
            )}

            {activeHold && (
              <HoldCountdownBanner
                hold={activeHold}
                remainingSeconds={remainingSeconds}
                successMessage={holdSuccessMessage}
                onReset={handleResetHold}
                variant="card"
              />
            )}

            <div>
              {!isAuthenticated ? (
                <Link
                  to={loginRedirectUrl}
                  data-testid="login-to-hold-link"
                  className="flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                >
                  <span>Đăng nhập để giữ bàn</span>
                  <span aria-hidden="true">→</span>
                </Link>
              ) : (
                <button
                  type="button"
                  data-testid="confirm-hold-button"
                  disabled={
                    availabilityQuery.isLoading ||
                    holdMutation.isPending ||
                    isHoldingActive
                  }
                  onClick={handleCreateHold}
                  className="flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span>
                    {holdMutation.isPending
                      ? 'Đang giữ bàn...'
                      : isHoldingActive && activeHold
                        ? `Đang giữ bàn ${activeHold.table_code}`
                        : 'Giữ bàn & chọn món'}
                  </span>
                  <span aria-hidden="true">→</span>
                </button>
              )}
              <p className="mt-2 text-center text-[11px] text-stone-500">
                Không bắt buộc đặt món trước
              </p>
            </div>
          </div>
        </aside>
      </div>

      {/* Thanh hành động ghim đáy cho Mobile (< lg) bám Figma 08_dat_ban_dien_thoai.png (TC-S3-19) */}
      <div
        data-testid="mobile-sticky-booking-bar"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-stone-200 bg-white/95 px-4 py-3 shadow-[0_-4px_20px_rgba(0,0,0,0.06)] backdrop-blur lg:hidden"
      >
        <div className="mx-auto flex max-w-xl items-center justify-between gap-3">
          <div className="min-w-0">
            {activeHold && activeHold.status === 'pending_deposit' ? (
              <>
                <p className="truncate text-xs font-semibold text-brand">
                  Đang giữ {activeHold.table_code} •{' '}
                  <span className="font-mono">
                    {formatCountdownMMSS(remainingSeconds)}
                  </span>
                </p>
                <p className="truncate text-[11px] text-stone-500">
                  {activeHold.code} · {activeHold.start_time}–
                  {activeHold.end_time}
                </p>
              </>
            ) : activeTable && activeSlot ? (
              <>
                <p className="truncate text-xs font-semibold text-stone-900">
                  Bàn {activeTable.code} • {guests} khách
                </p>
                <p className="truncate text-[11px] text-stone-500">
                  {formatYmdToVi(selectedDate)} · {activeSlot.start_time}–
                  {activeSlot.end_time}
                </p>
              </>
            ) : (
              <>
                <p className="truncate text-xs font-semibold text-hold-text">
                  Chưa chọn khung giờ trống
                </p>
                <p className="truncate text-[11px] text-stone-500">
                  {formatYmdToVi(selectedDate)} · {guests} khách
                </p>
              </>
            )}
          </div>

          {!isAuthenticated ? (
            <Link
              to={loginRedirectUrl}
              className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
            >
              Đăng nhập giữ bàn →
            </Link>
          ) : isHoldingActive && activeHold ? (
            <Link
              to={`/menu?reservation_id=${activeHold.id}`}
              className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
            >
              Chọn món →
            </Link>
          ) : (
            <button
              type="button"
              disabled={availabilityQuery.isLoading || holdMutation.isPending}
              onClick={handleCreateHold}
              className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
            >
              {holdMutation.isPending ? 'Đang giữ...' : 'Giữ bàn →'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
