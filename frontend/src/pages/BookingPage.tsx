import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/authApi';
import { checkAvailability, fetchPublicAreas } from '../services/availabilityApi';
import {
  createReservationHold,
  extractReservationConflict,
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
const DAY_LABELS_VI = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
const GARDEN_HERO_IMAGE =
  'https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=1000&q=80';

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

function formatYmdToVi(ymd: string): string {
  const [y, m, d] = ymd.split('-');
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

function formatCountdownMMSS(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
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
    // Nếu đã quá 18:00 GMT+7 thì gợi ý sẵn ngày mai để luôn có khung giờ trống ngay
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

  const [selectedDate, setSelectedDate] = useState<string>(defaultDateYmd);
  const [stripOffsetDays, setStripOffsetDays] = useState<number>(0);
  const [guests, setGuests] = useState<number>(initialGuests);
  const [selectedAreaId, setSelectedAreaId] = useState<number | null>(
    initialAreaId,
  );
  const [selectedTime, setSelectedTime] = useState<string | null>(initialTime);
  const [selectedTableId, setSelectedTableId] = useState<number | null>(null);
  const [note, setNote] = useState<string>('');
  const [activeHold, setActiveHold] = useState<ReservationDetail | null>(null);
  const [holdSuccessMessage, setHoldSuccessMessage] = useState<string | null>(
    null,
  );
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);
  const [holdConflict, setHoldConflict] =
    useState<ReservationConflictPayload | null>(null);
  const [holdGenericError, setHoldGenericError] = useState<string | null>(null);
  const syncedExpiredHoldIdRef = useRef<number | null>(null);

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

  const holdMutation = useMutation({
    mutationFn: createReservationHold,
    onSuccess: (response) => {
      setHoldConflict(null);
      setHoldGenericError(null);
      setActiveHold(response.reservation);
      setHoldSuccessMessage(response.message);
      setRemainingSeconds(
        computeRemainingHoldSeconds(response.reservation),
      );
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

  // Khi đồng hồ đếm ngược chạm 00:00 -> đồng bộ trạng thái Hết hạn từ server & làm mới danh sách bàn trống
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

  // Khi đổi ngày/số khách/khu vực mà chưa chọn giờ, tự gợi ý chọn khung giờ trống đầu tiên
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
  };

  const handleSelectDate = (nextDate: string) => {
    setSelectedDate(nextDate);
    setSelectedTime(null);
    setSelectedTableId(null);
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
    setSelectedTime(slot.start_time);
    if (slot.area_id !== null) {
      setSelectedAreaId(slot.area_id);
    }
    setSelectedTableId(slot.recommended_table.id);
    clearHoldFeedback();
  };

  const handleCreateHold = () => {
    if (!activeTable || !activeSlot || holdMutation.isPending) {
      return;
    }
    clearHoldFeedback();
    holdMutation.mutate({
      date: selectedDate,
      time: activeSlot.start_time,
      guests,
      table_id: activeTable.id,
      area_id: selectedAreaId,
      note: note.trim() || null,
      source: searchParams.has('date') || searchParams.has('time') ? 'chat' : 'web',
    });
  };

  const handleResetHold = () => {
    setActiveHold(null);
    setHoldSuccessMessage(null);
    setRemainingSeconds(0);
    clearHoldFeedback();
    void queryClient.invalidateQueries({ queryKey: ['table-availability'] });
  };

  // Bảo toàn toàn bộ ngày/giờ/số khách/khu vực khi khách vãng lai nhấn chuyển sang trang Đăng nhập (TC-S3-15)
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
    const returnPath = `/booking?${params.toString()}`;
    return `/login?next=${encodeURIComponent(returnPath)}`;
  }, [selectedDate, guests, selectedTime, selectedAreaId]);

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

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      {/* Tiêu đề & Thanh tiến trình 3 bước giống Figma 03_dat_ban.png */}
      <header>
        <h1 className="font-serif text-4xl font-semibold text-brand sm:text-5xl">
          Đặt một cuộc hẹn ngon
        </h1>

        <ol
          aria-label="Các bước đặt bàn"
          className="mt-6 grid grid-cols-3 gap-4 text-xs sm:text-sm"
        >
          <li className="border-b-2 border-brand pb-2.5 font-semibold text-brand">
            01 Chọn bàn
          </li>
          <li className="border-b border-stone-200 pb-2.5 text-stone-500">
            02 Chọn món trước
          </li>
          <li className="border-b border-stone-200 pb-2.5 text-stone-500">
            03 Xác nhận &amp; đặt cọc
          </li>
        </ol>
      </header>

      {/* Bố cục 2 cột giống Figma */}
      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Cột trái: Form chọn ngày, số khách, khu vực, khung giờ trống */}
        <section className="space-y-6 rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm sm:p-7 lg:col-span-7">
          <h2 className="font-serif text-3xl font-semibold text-brand">
            Cuộc hẹn của bạn
          </h2>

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
                  className="rounded-md border border-stone-200 px-2 py-0.5 hover:bg-stone-100 disabled:opacity-35"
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
                  className="rounded-md border border-stone-200 px-2 py-0.5 hover:bg-stone-100 disabled:opacity-35"
                >
                  ›
                </button>
              </div>
            </div>

            <div className="grid grid-cols-7 gap-1.5 sm:gap-2">
              {dateStrip.map((day) => {
                const isSelected = day.ymd === selectedDate;
                return (
                  <button
                    key={day.ymd}
                    type="button"
                    onClick={() => handleSelectDate(day.ymd)}
                    aria-pressed={isSelected}
                    className={`flex flex-col items-center rounded-xl py-2.5 text-center transition-colors ${
                      isSelected
                        ? 'bg-brand text-white shadow-sm'
                        : 'bg-cream text-stone-700 hover:bg-brand-soft'
                    }`}
                  >
                    <span
                      className={`text-[11px] font-medium ${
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
                <strong>{availability?.rules.max_advance_days ?? 30} ngày</strong>{' '}
                • Giờ Việt Nam (GMT+7)
              </p>
              <label className="inline-flex items-center gap-2 text-xs text-stone-600">
                <span>Chọn ngày khác:</span>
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
                  className="rounded-lg border border-stone-200 bg-cream px-2.5 py-1 text-xs font-medium text-stone-800 focus:border-brand focus:outline-none"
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
              <div className="flex items-center justify-between rounded-xl bg-cream px-3 py-2.5">
                <button
                  type="button"
                  onClick={() => {
                    setGuests((g) => Math.max(1, g - 1));
                    clearHoldFeedback();
                  }}
                  disabled={guests <= 1}
                  aria-label="Giảm số khách"
                  className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-stone-700 shadow-sm hover:bg-brand-soft disabled:opacity-40"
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
                  className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-stone-700 shadow-sm hover:bg-brand-soft disabled:opacity-40"
                >
                  +
                </button>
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
                className="w-full rounded-xl bg-cream px-3.5 py-3 text-sm font-medium text-stone-800 focus:outline-none focus:ring-2 focus:ring-brand/20"
              >
                <option value="">Tất cả khu vực</option>
                {(areasQuery.data?.items ?? []).map((area) => (
                  <option key={area.id} value={area.id}>
                    {area.name} ({area.active_table_count} bàn)
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* 04 Chọn giờ đến (bước 30 phút, lượt 90 phút) */}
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
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 p-4 text-sm text-cancel-text"
              >
                <p className="font-semibold">{apiError.message}</p>
                {selectedTime && (
                  <button
                    type="button"
                    onClick={() => setSelectedTime(null)}
                    className="mt-2 text-xs font-semibold underline"
                  >
                    Xem toàn bộ khung giờ hợp lệ trong ngày
                  </button>
                )}
              </div>
            ) : availability ? (
              <>
                <div
                  role="group"
                  aria-label="Khung giờ phục vụ"
                  className="grid grid-cols-3 gap-2.5 sm:grid-cols-4"
                >
                  {availability.slots.map((slot) => {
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
                          className={`w-full rounded-xl px-2 py-2.5 text-sm font-semibold transition-colors ${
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

                {activeSlot && (
                  <p className="text-xs text-stone-600">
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

                {/* Hộp gợi ý khu vực / khung giờ gần nhất khi hết bàn (AC #4) */}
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
                                className="rounded-lg border border-brand/30 bg-white px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand hover:text-white transition-colors"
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
                                className="rounded-lg border border-brand/30 bg-white px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand hover:text-white transition-colors"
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

          {/* 05 Lời nhắn cho nhà hàng */}
          <div className="space-y-2">
            <label
              htmlFor="booking-note-input"
              className="block text-xs font-semibold uppercase tracking-[0.12em] text-stone-700"
            >
              05 &nbsp;Lời nhắn cho nhà hàng
            </label>
            <textarea
              id="booking-note-input"
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Ví dụ: sinh nhật, ghế trẻ em, vị trí ngồi yên tĩnh..."
              className="w-full rounded-xl bg-cream px-3.5 py-3 text-sm text-stone-800 placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-brand/20"
            />
          </div>
        </section>

        {/* Cột phải: Thẻ bàn gợi ý & danh sách bàn trống phù hợp giống Figma 03_dat_ban.png */}
        <aside className="overflow-hidden rounded-2xl border border-stone-200/80 bg-white shadow-sm lg:sticky lg:top-24 lg:col-span-5">
          <div className="aspect-[16/9] w-full overflow-hidden bg-brand-soft">
            <img
              src={GARDEN_HERO_IMAGE}
              alt="Không gian Nhà hàng Ẩm thực Vườn Phố"
              className="h-full w-full object-cover"
            />
          </div>

          <div className="space-y-5 p-6">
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
              <h3 className="mt-1 font-serif text-3xl font-semibold text-stone-900">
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
                  <p className="font-semibold text-brand">
                    {activeTable.code} · Bàn {activeTable.capacity} khách
                  </p>
                  <p className="mt-0.5 text-xs text-stone-600">
                    {activeTable.area_name} / {activeSlot.start_time}–
                    {activeSlot.end_time}
                  </p>
                </div>

                {availability && availability.available_tables.length > 1 && (
                  <div className="space-y-1.5">
                    <p className="text-xs font-medium text-stone-500">
                      Hoặc chọn bàn trống khác phù hợp ({availability.available_tables.length} bàn):
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {availability.available_tables.slice(0, 6).map((tbl) => {
                        const isPicked = tbl.id === activeTable.id;
                        return (
                          <button
                            key={tbl.id}
                            type="button"
                            onClick={() => setSelectedTableId(tbl.id)}
                            className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition-colors ${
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
                Chọn một khung giờ còn bàn hoặc nhấn vào gợi ý khu vực / khung giờ gần nhất bên trái để tiếp tục.
              </div>
            )}

            <div className="space-y-1.5 border-t border-stone-200/80 pt-4 text-sm">
              <p className="font-semibold text-stone-900">
                {formatYmdToVi(selectedDate)} • {guests} khách
                {activeSlot
                  ? ` • ${activeSlot.start_time}–${activeSlot.end_time}`
                  : ''}
              </p>
              <p className="text-xs leading-relaxed text-stone-500">
                Bàn sẽ được giữ tạm{' '}
                <strong>{availability?.rules.temp_hold_minutes ?? 10} phút</strong>{' '}
                sau khi bạn xác nhận giữ chỗ.
                {!isAuthenticated
                  ? ' Bạn cần đăng nhập để xác nhận giữ bàn.'
                  : ''}
              </p>
            </div>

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
                      {holdConflict.alternative_tables.slice(0, 4).map((tbl) => (
                        <button
                          key={tbl.id}
                          type="button"
                          onClick={() => handleApplyAlternativeTable(tbl)}
                          className="rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                        >
                          Chọn bàn {tbl.code} ({tbl.capacity} chỗ · {tbl.area_name})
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
                        {holdConflict.suggestions.alternative_areas.map((alt) => (
                          <button
                            key={alt.area_id}
                            type="button"
                            onClick={() => handleApplyAlternativeArea(alt)}
                            className="rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                          >
                            {alt.area_name} ({alt.recommended_table.code})
                          </button>
                        ))}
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
                        {holdConflict.suggestions.nearby_time_slots.map((near) => (
                          <button
                            key={`${near.date}-${near.start_time}-${near.area_id}`}
                            type="button"
                            onClick={() => handleApplyNearbySlot(near)}
                            className="rounded-lg border border-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                          >
                            {near.start_time}–{near.end_time} (
                            {formatYmdToVi(near.date)})
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
              </div>
            )}

            {activeHold && (
              <div
                role="status"
                data-testid="active-hold-card"
                className={`space-y-3 rounded-xl border p-4 text-xs ${
                  activeHold.status === 'expired'
                    ? 'border-cancel-text/30 bg-cancel-bg/60 text-cancel-text'
                    : 'border-emerald-200 bg-emerald-50/90 text-emerald-950'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-sm font-bold">
                    {activeHold.code}
                  </span>
                  <span
                    data-testid="hold-status-badge"
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      activeHold.status === 'expired'
                        ? 'bg-cancel-text/15 text-cancel-text'
                        : 'bg-brand text-white'
                    }`}
                  >
                    {activeHold.status_label}
                  </span>
                </div>

                {activeHold.status === 'pending_deposit' ? (
                  <>
                    <div className="flex items-center justify-between rounded-lg bg-white/80 px-3 py-2">
                      <span className="font-medium text-stone-700">
                        Thời gian giữ bàn còn lại
                      </span>
                      <span
                        data-testid="hold-countdown-timer"
                        className="font-mono text-base font-bold text-brand"
                      >
                        {formatCountdownMMSS(remainingSeconds)}
                      </span>
                    </div>
                    <div className="space-y-1 text-stone-700">
                      <p>
                        Bàn <strong>{activeHold.table_code}</strong> (
                        {activeHold.area_name}) •{' '}
                        <strong>
                          {activeHold.start_time}–{activeHold.end_time}
                        </strong>{' '}
                        ngày <strong>{formatYmdToVi(activeHold.booking_date)}</strong>
                      </p>
                      <p>
                        Cọc tối thiểu dự kiến:{' '}
                        <strong className="text-brand">
                          {activeHold.deposit_required_formatted}
                        </strong>{' '}
                        ({activeHold.guest_count} khách)
                      </p>
                      {holdSuccessMessage && (
                        <p className="text-[11px] text-emerald-800">
                          {holdSuccessMessage}
                        </p>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Link
                        to="/menu"
                        className="inline-flex flex-1 items-center justify-center rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
                      >
                        Xem thực đơn đặt món →
                      </Link>
                      <button
                        type="button"
                        onClick={handleResetHold}
                        className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                      >
                        Đặt bàn khác
                      </button>
                    </div>
                  </>
                ) : (
                  <div className="space-y-2">
                    <p className="font-medium">
                      Đã hết thời gian giữ bàn tạm thời ({activeHold.temp_hold_minutes} phút).
                      Bàn {activeHold.table_code} đã được tự động giải phóng — mời bạn chọn lại khung giờ mới.
                    </p>
                    <button
                      type="button"
                      onClick={handleResetHold}
                      className="w-full rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
                    >
                      Đặt lại bàn mới
                    </button>
                  </div>
                )}
              </div>
            )}

            <div>
              {!isAuthenticated ? (
                <Link
                  to={loginRedirectUrl}
                  data-testid="login-to-hold-link"
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                >
                  <span>Đăng nhập để giữ bàn</span>
                  <span aria-hidden="true">→</span>
                </Link>
              ) : (
                <button
                  type="button"
                  data-testid="confirm-hold-button"
                  disabled={
                    !activeTable ||
                    !activeSlot ||
                    holdMutation.isPending ||
                    activeHold?.status === 'pending_deposit'
                  }
                  onClick={handleCreateHold}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span>
                    {holdMutation.isPending
                      ? 'Đang giữ bàn...'
                      : activeHold?.status === 'pending_deposit'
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
    </div>
  );
}
