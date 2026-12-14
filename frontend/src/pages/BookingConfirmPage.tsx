import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { formatCountdownMMSS } from '../components/HoldCountdownBanner';
import { formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  confirmReservationPreorder,
  fetchReservationPreDepositSummary,
} from '../services/reservationsApi';
import type { ReservationPreDepositSummaryResponse } from '../types/reservations';

function formatYmdToVi(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function maskPhoneDisplay(phone: string | null): string {
  if (!phone) return '—';
  const trimmed = phone.trim();
  if (trimmed.length < 7) return trimmed;
  return `${trimmed.slice(0, 2)}•• ••• ${trimmed.slice(-3)}`;
}

function computeRemainingSeconds(
  holdExpiresAt: string | null,
  fallback: number,
): number {
  if (holdExpiresAt) {
    const ms = Date.parse(holdExpiresAt);
    if (!Number.isNaN(ms)) {
      return Math.max(0, Math.ceil((ms - Date.now()) / 1000));
    }
  }
  return Math.max(0, fallback);
}

export function BookingConfirmPage() {
  const { reservationId: rawId } = useParams();
  const reservationId = Number(rawId);
  const isValidId = Number.isInteger(reservationId) && reservationId >= 1;
  const queryClient = useQueryClient();

  const [acceptedPolicy, setAcceptedPolicy] = useState(false);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [confirmMessage, setConfirmMessage] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [, setCountdownTick] = useState(0);

  const summaryQuery = useQuery({
    queryKey: ['reservation-predeposit-summary', reservationId],
    queryFn: () => fetchReservationPreDepositSummary(reservationId),
    enabled: isValidId,
    retry: 0,
  });

  const summary: ReservationPreDepositSummaryResponse | null =
    summaryQuery.data ?? null;
  const remainingSeconds =
    summary && summary.reservation_status === 'pending_deposit'
      ? computeRemainingSeconds(
          summary.hold_expires_at,
          summary.remaining_hold_seconds,
        )
      : 0;

  useEffect(() => {
    if (!summary || summary.reservation_status !== 'pending_deposit') {
      return;
    }

    const initial = computeRemainingSeconds(
      summary.hold_expires_at,
      summary.remaining_hold_seconds,
    );
    if (initial <= 0) {
      return;
    }

    const timerId = window.setInterval(() => {
      const left = computeRemainingSeconds(
        summary.hold_expires_at,
        summary.remaining_hold_seconds,
      );
      setCountdownTick((tick) => tick + 1);
      if (left <= 0) {
        window.clearInterval(timerId);
        void queryClient.invalidateQueries({
          queryKey: ['reservation-predeposit-summary', reservationId],
        });
      }
    }, 1000);

    return () => window.clearInterval(timerId);
  }, [summary, reservationId, queryClient]);

  const confirmMutation = useMutation({
    mutationFn: () =>
      confirmReservationPreorder(reservationId, {
        accepted_cancellation_policy: acceptedPolicy,
      }),
    onSuccess: (updated) => {
      setConfirmError(null);
      setPolicyError(null);
      setConfirmMessage(
        updated.message ||
          `Đã chốt đơn ${updated.reservation_code} với mức cọc ${updated.deposit_required_formatted}.`,
      );
      queryClient.setQueryData(
        ['reservation-predeposit-summary', reservationId],
        updated,
      );
    },
    onError: (error) => {
      setConfirmMessage(null);
      setConfirmError(extractApiError(error).message);
      void queryClient.invalidateQueries({
        queryKey: ['reservation-predeposit-summary', reservationId],
      });
    },
  });

  const handleConfirmAndProceedDeposit = () => {
    setConfirmError(null);
    if (!acceptedPolicy) {
      setPolicyError(
        'Vui lòng tích đồng ý chính sách đặt cọc, hủy đặt chỗ và bảo vệ dữ liệu cá nhân trước khi tiếp tục.',
      );
      return;
    }
    setPolicyError(null);
    confirmMutation.mutate();
  };

  if (!isValidId) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-12 text-center">
        <h1 className="font-serif text-3xl font-semibold text-brand">
          Không tìm thấy đơn đặt bàn
        </h1>
        <p className="mt-2 text-sm text-stone-600">
          Liên kết xác nhận đơn đặt chỗ không hợp lệ.
        </p>
        <Link
          to="/booking"
          className="mt-5 inline-flex rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
        >
          ← Quay lại đặt bàn
        </Link>
      </div>
    );
  }

  if (summaryQuery.isLoading) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <div className="h-10 w-80 animate-pulse rounded-xl bg-brand-soft" />
        <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
          <div className="h-96 animate-pulse rounded-2xl bg-white lg:col-span-7" />
          <div className="h-96 animate-pulse rounded-2xl bg-white lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (summaryQuery.isError || !summary) {
    const err = summaryQuery.isError
      ? extractApiError(summaryQuery.error)
      : { message: 'Không thể tải thông tin đơn đặt chỗ.' };
    return (
      <div className="mx-auto max-w-3xl px-4 py-12">
        <div
          role="alert"
          className="rounded-2xl border border-cancel-text/25 bg-cancel-bg/70 p-6 text-center text-cancel-text"
        >
          <p className="font-serif text-2xl font-semibold">
            Không thể mở trang xác nhận đơn
          </p>
          <p className="mt-2 text-sm">{err.message}</p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <button
              type="button"
              onClick={() => void summaryQuery.refetch()}
              className="rounded-xl border border-cancel-text/30 bg-white px-4 py-2 text-sm font-semibold text-cancel-text hover:bg-stone-50"
            >
              Thử lại
            </button>
            <Link
              to="/booking"
              className="rounded-xl bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Đặt bàn mới →
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const isExpired =
    summary.reservation_status === 'expired' ||
    (summary.reservation_status === 'pending_deposit' && remainingSeconds <= 0);
  const isAlreadyConfirmedDeposit = summary.reservation_status === 'confirmed';

  return (
    <div className="mx-auto max-w-6xl overflow-x-clip px-4 py-8 sm:px-6 sm:py-10">
      {/* Tiêu đề & Thanh 3 bước giống Figma 04_xac_nhan_va_dat_coc.png */}
      <header>
        <h1 className="font-serif text-3xl font-semibold text-brand sm:text-5xl">
          Chỉ còn một bước để hẹn nhau
        </h1>

        <ol
          aria-label="Các bước đặt bàn"
          className="mt-6 grid grid-cols-3 gap-3 text-xs sm:gap-4 sm:text-sm"
        >
          <li className="border-b-2 border-brand pb-2.5 font-medium text-brand">
            ✓ Chọn bàn
          </li>
          <li className="border-b-2 border-brand pb-2.5 font-medium text-brand">
            ✓ Chọn món trước
          </li>
          <li className="border-b-2 border-brand pb-2.5 font-semibold text-brand">
            03 Xác nhận &amp; đặt cọc
          </li>
        </ol>
      </header>

      {/* Bố cục 2 cột giống Figma 04_xac_nhan_va_dat_coc.png */}
      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Cột trái (7 cột): Đồng hồ giữ bàn, Thông tin liên hệ, Phương thức & Chính sách hủy */}
        <section className="space-y-6 rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm sm:p-7 lg:col-span-7">
          {/* Thanh giữ bàn đếm ngược */}
          {summary.reservation_status === 'pending_deposit' && !isExpired ? (
            <div
              role="status"
              data-testid="confirm-hold-timer-bar"
              className="flex items-center justify-between gap-3 rounded-xl bg-hold-bg px-4 py-3 text-hold-text"
            >
              <span className="text-sm font-medium">
                Bàn đang được giữ cho bạn
              </span>
              <span
                data-testid="confirm-countdown-mmss"
                className="font-mono text-lg font-bold tracking-wide"
              >
                {formatCountdownMMSS(remainingSeconds)}
              </span>
            </div>
          ) : isExpired ? (
            <div
              role="alert"
              data-testid="confirm-hold-expired-banner"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cancel-text/25 bg-cancel-bg/80 px-4 py-3 text-sm text-cancel-text"
            >
              <span>
                Đơn <strong>{summary.reservation_code}</strong> đã hết thời gian
                giữ bàn tạm thời. Mời bạn đặt lại khung giờ mới.
              </span>
              <Link
                to="/booking"
                className="rounded-lg bg-brand px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-brand-dark"
              >
                Đặt bàn mới
              </Link>
            </div>
          ) : (
            <div className="flex items-center justify-between rounded-xl bg-brand-soft px-4 py-3 text-sm font-medium text-brand">
              <span>Trạng thái đơn: {summary.status_label}</span>
              <span className="font-mono font-bold">
                {summary.reservation_code}
              </span>
            </div>
          )}

          {/* Thông tin liên hệ */}
          <div className="space-y-3">
            <h2 className="font-serif text-2xl font-semibold text-stone-900">
              Thông tin liên hệ
            </h2>
            <div className="space-y-3">
              <div>
                <p className="text-xs font-medium text-stone-500">Họ và tên</p>
                <div className="mt-1 rounded-xl bg-cream px-4 py-3 text-sm font-medium text-stone-800">
                  {summary.customer_name || 'Khách hàng Vườn Phố'}
                </div>
              </div>
              <div>
                <p className="text-xs font-medium text-stone-500">
                  Số điện thoại
                </p>
                <div className="mt-1 rounded-xl bg-cream px-4 py-3 text-sm font-medium text-stone-800">
                  {maskPhoneDisplay(summary.customer_phone)}
                </div>
              </div>
              <div>
                <p className="text-xs font-medium text-stone-500">
                  Email xác nhận
                </p>
                <div className="mt-1 rounded-xl bg-cream px-4 py-3 text-sm font-medium text-stone-800">
                  {summary.customer_email || '—'}
                </div>
              </div>
            </div>
          </div>

          {/* Phương thức đặt cọc */}
          <div className="space-y-3">
            <h2 className="font-serif text-2xl font-semibold text-stone-900">
              Phương thức đặt cọc
            </h2>
            <div className="rounded-xl border border-brand/20 bg-brand-soft/60 p-4">
              <div className="flex items-center gap-2.5">
                <span
                  aria-hidden="true"
                  className="flex h-4 w-4 items-center justify-center rounded-full border-2 border-brand"
                >
                  <span className="h-2 w-2 rounded-full bg-brand" />
                </span>
                <span className="text-sm font-semibold text-stone-900">
                  Thanh toán trực tuyến · Sandbox
                </span>
              </div>
              <p className="mt-1.5 pl-6 text-xs text-stone-600">
                Bạn sẽ được chuyển sang cổng thanh toán thử nghiệm để hoàn tất
                khoản đặt cọc (triển khai kết nối cổng ở Sprint 4 — US-24).
              </p>
            </div>
          </div>

          {/* Chính sách hủy & hoàn cọc (AC #4 & TC-S3-32) */}
          <div className="space-y-3" data-testid="cancellation-policy-section">
            <h2 className="font-serif text-2xl font-semibold text-stone-900">
              Chính sách hủy &amp; hoàn cọc
            </h2>
            <dl className="divide-y divide-stone-100 rounded-xl border border-stone-200/80 bg-cream/40 px-4 text-sm">
              {summary.cancellation_policy.tiers.map((tier) => (
                <div
                  key={tier.condition}
                  className="flex items-center justify-between gap-4 py-3"
                >
                  <dt className="text-stone-600">{tier.condition}</dt>
                  <dd className="shrink-0 font-semibold text-stone-900">
                    {tier.refund_label}
                  </dd>
                </div>
              ))}
            </dl>
            <div className="space-y-1 text-xs leading-relaxed text-stone-500">
              {summary.cancellation_policy.notes.map((noteLine) => (
                <p key={noteLine}>{noteLine}</p>
              ))}
            </div>
          </div>
        </section>

        {/* Cột phải (5 cột): Bữa tối tại Vườn Phố — Giá chốt, Tổng tiền & Số tiền cọc */}
        <aside className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm sm:p-6 lg:sticky lg:top-24 lg:col-span-5">
          <div className="space-y-4">
            <div className="border-b border-stone-200/80 pb-4">
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-serif text-2xl font-semibold text-stone-900">
                  Bữa hẹn tại Vườn Phố
                </h2>
                <span className="rounded-full bg-brand-soft px-2.5 py-0.5 font-mono text-[11px] font-semibold text-brand">
                  {summary.reservation_code}
                </span>
              </div>
              <p className="mt-1.5 text-sm font-medium text-stone-700">
                {formatYmdToVi(summary.booking_date)} • {summary.start_time}–
                {summary.end_time}
              </p>
              <p className="mt-0.5 text-xs text-stone-500">
                {summary.guest_count} khách • Bàn {summary.table_code} •{' '}
                {summary.area_name}
              </p>
              {summary.note && (
                <p className="mt-2 rounded-lg bg-cream px-3 py-1.5 text-xs text-stone-600">
                  Lời nhắn bàn: <span className="italic">{summary.note}</span>
                </p>
              )}
            </div>

            {/* Danh sách món đã chốt giá (hoặc ghi chú đặt bàn không món) */}
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-stone-500">
                  {summary.has_preorder_food
                    ? `Món đặt trước (${summary.total_quantity} phần)`
                    : 'Đặt bàn không kèm món trước'}
                </span>
                {summary.can_edit_items && !isExpired && (
                  <Link
                    to={`/menu?reservation_id=${summary.reservation_id}`}
                    className="text-xs font-semibold text-brand hover:underline"
                  >
                    {summary.has_preorder_food ? 'Chỉnh sửa món' : '+ Thêm món'}
                  </Link>
                )}
              </div>

              {summary.items.length > 0 ? (
                <ul
                  data-testid="confirm-items-list"
                  className="max-h-64 space-y-2.5 overflow-y-auto pr-1 text-sm"
                >
                  {summary.items.map((item) => (
                    <li
                      key={item.id}
                      className="flex items-start justify-between gap-3"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="font-medium text-stone-800">
                          <span className="font-semibold text-brand">
                            {item.quantity} ×
                          </span>{' '}
                          {item.dish_name}
                        </p>
                        <p className="text-[11px] text-stone-500">
                          Giá chốt: {formatVND(item.unit_price_locked)}
                          {item.note ? ` · ${item.note}` : ''}
                        </p>
                      </div>
                      <span className="whitespace-nowrap font-semibold text-stone-900">
                        {formatVND(item.line_total)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <div
                  data-testid="no-preorder-food-notice"
                  className="rounded-xl border border-dashed border-stone-200 bg-cream/70 px-4 py-3 text-xs text-stone-600"
                >
                  Bạn không đặt món trước — đơn đặt bàn vẫn hoàn toàn hợp lệ.
                  Khoản cọc được áp dụng theo mức tối thiểu mỗi khách và sẽ trừ
                  vào hóa đơn khi dùng bữa.
                </div>
              )}
            </div>

            {/* Tổng tiền món & Ô nổi bật Tiền cọc hôm nay (giống Figma 04) */}
            <div className="space-y-3 border-t border-stone-200/80 pt-4">
              <div className="flex items-center justify-between text-sm">
                <span className="text-stone-600">Tạm tính món</span>
                <span
                  data-testid="confirm-food-total"
                  className="text-base font-semibold text-stone-900"
                >
                  {formatVND(summary.total_food_amount)}
                </span>
              </div>

              <div
                data-testid="confirm-deposit-box"
                className="rounded-xl border border-brand/15 bg-brand-soft/80 p-4"
              >
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand">
                  {summary.deposit_rule_type === 'percentage_of_food'
                    ? `Đặt cọc hôm nay · ${summary.deposit_percent_with_food}%`
                    : `Đặt cọc tối thiểu · ${summary.guest_count} khách`}
                </p>
                <p
                  data-testid="confirm-deposit-amount"
                  className="mt-1 font-serif text-3xl font-bold text-brand"
                >
                  {formatVND(summary.deposit_required)}
                </p>
                <p className="mt-1 text-[11px] text-stone-600">
                  {summary.deposit_rule_label}
                </p>
              </div>
            </div>

            {/* Checkbox đồng ý chính sách hủy & bảo vệ dữ liệu (TC-S3-32) */}
            <label className="flex cursor-pointer items-start gap-2.5 text-xs leading-relaxed text-stone-700">
              <input
                type="checkbox"
                data-testid="policy-agree-checkbox"
                checked={acceptedPolicy}
                onChange={(e) => {
                  setAcceptedPolicy(e.target.checked);
                  if (e.target.checked) {
                    setPolicyError(null);
                  }
                }}
                className="mt-0.5 h-4 w-4 rounded border-stone-300 text-brand focus:ring-brand"
              />
              <span>
                Tôi đã đọc và đồng ý chính sách đặt cọc, hủy đặt chỗ và bảo vệ
                dữ liệu cá nhân.
              </span>
            </label>

            {policyError && (
              <div
                role="alert"
                data-testid="policy-validation-error"
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-3.5 py-2.5 text-xs font-medium text-cancel-text"
              >
                {policyError}
              </div>
            )}

            {confirmError && (
              <div
                role="alert"
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-3.5 py-2.5 text-xs font-medium text-cancel-text"
              >
                {confirmError}
              </div>
            )}

            {confirmMessage && (
              <div
                role="status"
                data-testid="preorder-confirmed-banner"
                className="space-y-1 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-xs text-emerald-950"
              >
                <p className="font-semibold">✓ Đã chốt giá món &amp; tiền cọc!</p>
                <p>{confirmMessage}</p>
                <p className="text-[11px] text-emerald-800">
                  Bước chuyển sang cổng thanh toán Sandbox (VNPay/MoMo/PayOS) sẽ
                  kết nối tiếp tại Sprint 4 (US-24).
                </p>
              </div>
            )}

            <div>
              <button
                type="button"
                data-testid="confirm-deposit-cta"
                disabled={
                  isExpired ||
                  isAlreadyConfirmedDeposit ||
                  confirmMutation.isPending
                }
                onClick={handleConfirmAndProceedDeposit}
                className="flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span>
                  {confirmMutation.isPending
                    ? 'Đang chốt đơn & khóa giá...'
                    : `Đặt cọc ${formatVND(summary.deposit_required)}`}
                </span>
                <span aria-hidden="true">→</span>
              </button>
              <p className="mt-2 text-center text-[11px] text-stone-500">
                Không lưu thông tin thẻ trên website.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
