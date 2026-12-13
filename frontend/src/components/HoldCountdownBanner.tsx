import { Link } from 'react-router-dom';
import type { ReservationDetail } from '../types/reservations';

export function formatCountdownMMSS(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function formatYmdToVi(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

interface HoldCountdownBannerProps {
  hold: ReservationDetail;
  remainingSeconds: number;
  successMessage?: string | null;
  onReset: () => void;
  variant?: 'banner' | 'card';
}

export function HoldCountdownBanner({
  hold,
  remainingSeconds,
  successMessage,
  onReset,
  variant = 'card',
}: HoldCountdownBannerProps) {
  const isExpired = hold.status === 'expired';
  const totalHoldSeconds = Math.max(60, (hold.temp_hold_minutes || 10) * 60);
  const progressPercent = isExpired
    ? 0
    : Math.min(100, Math.max(0, Math.round((remainingSeconds / totalHoldSeconds) * 100)));
  const isUrgent = !isExpired && remainingSeconds > 0 && remainingSeconds <= 120;

  if (variant === 'banner') {
    return (
      <div
        role="status"
        data-testid="hold-countdown-banner"
        className={`mt-5 rounded-2xl border p-4 shadow-sm transition-colors ${
          isExpired
            ? 'border-cancel-text/30 bg-cancel-bg/80 text-cancel-text'
            : isUrgent
              ? 'border-amber-300 bg-hold-bg/90 text-hold-text'
              : 'border-emerald-200 bg-emerald-50/90 text-emerald-950'
        }`}
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-bold tracking-wide">
                {hold.code}
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  isExpired
                    ? 'bg-cancel-text/15 text-cancel-text'
                    : isUrgent
                      ? 'bg-amber-600 text-white'
                      : 'bg-brand text-white'
                }`}
              >
                {hold.status_label}
              </span>
              <span className="text-xs font-medium text-stone-700">
                Bàn {hold.table_code} ({hold.area_name}) • {hold.start_time}–{hold.end_time} ({formatYmdToVi(hold.booking_date)})
              </span>
            </div>
            <p className="text-xs text-stone-600">
              {isExpired
                ? `Đã hết thời gian giữ bàn tạm thời (${hold.temp_hold_minutes} phút). Bàn ${hold.table_code} đã được giải phóng.`
                : isUrgent
                  ? 'Sắp hết thời gian giữ bàn! Vui lòng hoàn tất chọn món hoặc đặt cọc ngay.'
                  : 'Bàn đang được giữ độc quyền cho bạn. Hoàn tất chọn món và đặt cọc trước khi đồng hồ về 00:00.'}
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-3">
            {!isExpired ? (
              <div className="rounded-xl bg-white/90 px-3 py-1.5 text-center shadow-sm">
                <span className="block text-[10px] font-medium uppercase tracking-wider text-stone-500">
                  Giữ chỗ còn
                </span>
                <span className="font-mono text-lg font-bold leading-tight text-brand">
                  {formatCountdownMMSS(remainingSeconds)}
                </span>
              </div>
            ) : (
              <button
                type="button"
                onClick={onReset}
                className="min-h-[40px] rounded-xl bg-brand px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
              >
                Đặt lại bàn mới
              </button>
            )}
          </div>
        </div>

        {!isExpired && (
          <div
            aria-hidden="true"
            className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-white/80"
          >
            <div
              className={`h-full rounded-full transition-all duration-700 ${
                isUrgent ? 'bg-amber-600' : 'bg-brand'
              }`}
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      role="status"
      data-testid="active-hold-card"
      className={`space-y-3 rounded-xl border p-4 text-xs ${
        isExpired
          ? 'border-cancel-text/30 bg-cancel-bg/60 text-cancel-text'
          : isUrgent
            ? 'border-amber-300 bg-hold-bg/80 text-hold-text'
            : 'border-emerald-200 bg-emerald-50/90 text-emerald-950'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-sm font-bold">{hold.code}</span>
        <span
          data-testid="hold-status-badge"
          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
            isExpired
              ? 'bg-cancel-text/15 text-cancel-text'
              : isUrgent
                ? 'bg-amber-600 text-white'
                : 'bg-brand text-white'
          }`}
        >
          {hold.status_label}
        </span>
      </div>

      {!isExpired ? (
        <>
          <div className="space-y-2 rounded-lg bg-white/85 px-3 py-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium text-stone-700">
                Thời gian giữ bàn còn lại
              </span>
              <span
                data-testid="hold-countdown-timer"
                className={`font-mono text-base font-bold ${
                  isUrgent ? 'text-amber-700' : 'text-brand'
                }`}
              >
                {formatCountdownMMSS(remainingSeconds)}
              </span>
            </div>
            <div
              aria-hidden="true"
              className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200/80"
            >
              <div
                className={`h-full rounded-full transition-all duration-700 ${
                  isUrgent ? 'bg-amber-600' : 'bg-brand'
                }`}
                style={{ width: `${progressPercent}%` }}
              />
            </div>
          </div>

          <div className="space-y-1 text-stone-700">
            <p>
              Bàn <strong>{hold.table_code}</strong> ({hold.area_name}) •{' '}
              <strong>
                {hold.start_time}–{hold.end_time}
              </strong>{' '}
              ngày <strong>{formatYmdToVi(hold.booking_date)}</strong>
            </p>
            <p>
              Cọc tối thiểu dự kiến:{' '}
              <strong className="text-brand">
                {hold.deposit_required_formatted}
              </strong>{' '}
              ({hold.guest_count} khách)
            </p>
            {hold.note && (
              <p className="text-stone-600">
                Ghi chú: <span className="italic">{hold.note}</span>
              </p>
            )}
            {successMessage && (
              <p className="text-[11px] text-emerald-800">{successMessage}</p>
            )}
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <Link
              to={`/menu?reservation_id=${hold.id}`}
              className="inline-flex min-h-[40px] flex-1 items-center justify-center rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
            >
              Chọn món đặt trước →
            </Link>
            <Link
              to={`/booking/${hold.id}/confirm`}
              className="inline-flex min-h-[40px] items-center justify-center rounded-lg border border-brand/30 bg-white px-3 py-2 text-xs font-semibold text-brand transition-colors hover:bg-brand-soft"
            >
              Đặt cọc ngay
            </Link>
            <button
              type="button"
              onClick={onReset}
              className="min-h-[40px] rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100"
            >
              Đặt bàn khác
            </button>
          </div>
        </>
      ) : (
        <div className="space-y-2.5">
          <p className="font-medium leading-relaxed">
            Đã hết thời gian giữ bàn tạm thời ({hold.temp_hold_minutes} phút).
            Bàn {hold.table_code} đã được tự động giải phóng — mời bạn chọn lại
            khung giờ mới.
          </p>
          <button
            type="button"
            data-testid="rebook-after-expire-btn"
            onClick={onReset}
            className="min-h-[40px] w-full rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark"
          >
            Đặt lại bàn mới
          </button>
        </div>
      )}
    </div>
  );
}
