import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  fetchDepositTransactionByRef,
  verifyVnpayReturnCallback,
} from '../services/paymentsApi';
import type {
  DepositTransactionDetail,
  PaymentReturnResponse,
} from '../types/payments';

/**
 * Trang tiếp nhận khi khách quay về từ cổng VNPay Sandbox (`VNPAY_RETURN_URL` — US-24 & US-25).
 *
 * Bảo mật (FR-07):
 * - KHÔNG bao giờ chốt đơn hoặc báo "đã đặt thành công" chỉ dựa vào tham số query
 *   `vnp_ResponseCode` trên trình duyệt.
 * - Khi URL có `vnp_SecureHash`, chuyển nguyên query string về `GET /api/v1/payments/vnpay/return`
 *   để Back-end xác thực chữ ký HMAC-SHA512 và xử lý idempotent chung với `/vnpay/ipn`.
 * - Khi thiếu chữ ký, chỉ hiển thị trạng thái thực tế từ CSDL (nếu đã đăng nhập) hoặc cảnh báo.
 */
export function PaymentReturnPage() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();

  const rawSearch = location.search;
  const txnRef = (searchParams.get('vnp_TxnRef') ?? '').trim();
  const hasTxnRef = txnRef.length > 0 && txnRef.length <= 64;
  const hasSecureHash =
    (searchParams.get('vnp_SecureHash') ?? '').trim().length > 0;

  const verifyQuery = useQuery({
    queryKey: ['vnpay-return-verify', rawSearch],
    queryFn: () => verifyVnpayReturnCallback(rawSearch),
    enabled: hasSecureHash,
    staleTime: Number.POSITIVE_INFINITY,
    retry: 0,
    refetchOnWindowFocus: false,
  });

  const fallbackTxnQuery = useQuery({
    queryKey: ['deposit-transaction-ref', txnRef],
    queryFn: () => fetchDepositTransactionByRef(txnRef),
    enabled: !hasSecureHash && isAuthenticated && hasTxnRef,
    retry: 0,
  });

  const verified: PaymentReturnResponse | null = verifyQuery.data ?? null;
  const fallbackTxn: DepositTransactionDetail | null =
    fallbackTxnQuery.data ?? null;

  useEffect(() => {
    const resId = verified?.reservation_id;
    if (!resId) return;
    void queryClient.invalidateQueries({
      queryKey: ['reservation-predeposit-summary', resId],
    });
    void queryClient.invalidateQueries({
      queryKey: ['reservation-deposit-transactions', resId],
    });
    void queryClient.invalidateQueries({
      queryKey: ['my-reservations'],
    });
  }, [verified?.reservation_id, verified?.outcome, queryClient]);

  if ((hasSecureHash && verifyQuery.isLoading) || fallbackTxnQuery.isLoading) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
        <div
          role="status"
          data-testid="payment-return-loading"
          className="space-y-4 rounded-2xl border border-stone-200/80 bg-white p-8 text-center shadow-sm"
        >
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-brand-soft border-t-brand" />
          <h1 className="font-serif text-2xl font-semibold text-stone-900">
            {hasSecureHash
              ? 'Đang xác thực kết quả thanh toán...'
              : 'Đang tải kết quả đặt bàn...'}
          </h1>
          <p className="text-sm text-stone-600">
            {hasSecureHash
              ? 'Hệ thống đang kiểm tra chữ ký HMAC-SHA512 từ cổng VNPay Sandbox. Vui lòng giữ nguyên trang trong giây lát.'
              : 'Đang kiểm tra trạng thái xác nhận đơn đặt chỗ từ máy chủ.'}
          </p>
        </div>
      </div>
    );
  }

  let heading = 'Đã quay về từ cổng VNPay Sandbox';
  let description =
    'Liên kết quay về thiếu chữ ký xác thực HMAC-SHA512. Hệ thống không tự xác nhận đơn chỉ từ tham số trình duyệt.';
  let badgeText = 'Chờ xác thực';
  let badgeClass = 'bg-hold-bg text-hold-text';
  let isConfirmed = false;
  let isLate = false;
  let needsRefund = false;
  let canRetry = false;
  let isExpiredOrCancelled = false;

  const displayTxnRef =
    verified?.txn_ref ?? fallbackTxn?.txn_ref ?? (hasTxnRef ? txnRef : null);
  const displayProviderTxnId =
    verified?.provider_txn_id ?? fallbackTxn?.provider_txn_id ?? null;
  const displayReservationId =
    verified?.reservation_id ?? fallbackTxn?.reservation_id ?? null;
  const displayReservationCode =
    verified?.reservation_code ?? fallbackTxn?.reservation_code ?? null;
  const displayAmount = verified?.amount ?? fallbackTxn?.amount ?? null;
  const displayTimestamp =
    verified?.processed_at ??
    verified?.created_at ??
    fallbackTxn?.processed_at ??
    fallbackTxn?.created_at ??
    null;
  const displayTimestampLabel =
    verified?.processed_at || fallbackTxn?.processed_at
      ? 'Thời điểm xác nhận (GMT+7)'
      : 'Thời điểm tạo (GMT+7)';
  const displayTxnStatusLabel =
    verified?.transaction_status_label ?? fallbackTxn?.status_label ?? null;
  const displayResponseCode =
    verified?.response_code ?? fallbackTxn?.response_code ?? null;

  if (verifyQuery.isError) {
    heading = 'Chưa thể xác thực kết quả thanh toán';
    description = extractApiError(verifyQuery.error).message;
    badgeText = 'Lỗi kết nối';
    badgeClass = 'bg-cancel-bg text-cancel-text';
  } else if (verified) {
    isLate = verified.is_late_callback;
    needsRefund = verified.needs_refund;
    canRetry = verified.can_retry;
    isExpiredOrCancelled =
      verified.reservation_status === 'expired' ||
      verified.reservation_status === 'cancelled';

    switch (verified.outcome) {
      case 'confirmed':
      case 'confirmed_late':
        isConfirmed = true;
        heading = 'Đặt bàn đã được xác nhận';
        description = verified.message;
        badgeText = 'Đã xác nhận';
        badgeClass = 'bg-emerald-100 text-emerald-900';
        break;
      case 'need_refund':
        heading = 'Đã nhận thanh toán — cần hoàn cọc';
        description = verified.message;
        badgeText = 'Cần hoàn cọc';
        badgeClass = 'bg-amber-100 text-amber-900';
        break;
      case 'failed':
        heading =
          verified.response_code === '24'
            ? 'Bạn đã hủy thao tác thanh toán'
            : 'Thanh toán cọc chưa thành công';
        description = canRetry
          ? `${verified.message} Đơn đặt chỗ vẫn đang được giữ ở trạng thái Chờ cọc — bạn có thể thử thanh toán lại ngay.`
          : `${verified.message} Thời gian giữ bàn tạm thời đã hết, mời bạn đặt lại khung giờ mới.`;
        badgeText =
          verified.response_code === '24' ? 'Đã hủy trên cổng' : 'Thất bại';
        badgeClass =
          verified.response_code === '24'
            ? 'bg-stone-100 text-stone-700'
            : 'bg-cancel-bg text-cancel-text';
        break;
      case 'invalid_signature':
        heading = 'Không thể xác thực kết quả thanh toán';
        description = verified.message;
        badgeText = 'Sai chữ ký';
        badgeClass = 'bg-cancel-bg text-cancel-text';
        break;
      case 'amount_mismatch':
        heading = 'Số tiền thanh toán không khớp';
        description = verified.message;
        badgeText = 'Sai số tiền';
        badgeClass = 'bg-cancel-bg text-cancel-text';
        break;
      case 'not_found':
        heading = 'Không tìm thấy giao dịch đặt cọc';
        description = verified.message;
        badgeText = 'Không tìm thấy';
        badgeClass = 'bg-stone-100 text-stone-700';
        break;
      default:
        heading = 'Không thể xác thực kết quả thanh toán';
        description = verified.message;
        badgeText = 'Không hợp lệ';
        badgeClass = 'bg-cancel-bg text-cancel-text';
        break;
    }
  } else if (fallbackTxn) {
    if (fallbackTxn.status === 'success') {
      isConfirmed = true;
      heading = 'Đặt bàn đã được xác nhận';
      description = `Giao dịch ${fallbackTxn.txn_ref} cho đơn ${fallbackTxn.reservation_code} đã được hệ thống ghi nhận thành công.`;
      badgeText = 'Đã xác nhận';
      badgeClass = 'bg-emerald-100 text-emerald-900';
    } else if (
      fallbackTxn.status === 'need_refund' ||
      fallbackTxn.status === 'manual_refund'
    ) {
      needsRefund = true;
      heading = 'Đã nhận thanh toán — cần hoàn cọc';
      description = `Giao dịch ${fallbackTxn.txn_ref} đang được đánh dấu ${fallbackTxn.status_label.toLowerCase()} để xử lý hoàn tiền.`;
      badgeText = fallbackTxn.status_label;
      badgeClass = 'bg-amber-100 text-amber-900';
    } else if (fallbackTxn.status === 'failed') {
      canRetry = true;
      heading = 'Thanh toán cọc chưa thành công';
      description =
        'Giao dịch trước đó chưa thành công. Bạn có thể quay lại trang đặt cọc để thử lại nếu đơn vẫn còn hạn giữ bàn.';
      badgeText = fallbackTxn.status_label;
      badgeClass = 'bg-cancel-bg text-cancel-text';
    }
  }

  const loginNext = encodeURIComponent(`${location.pathname}${location.search}`);

  return (
    <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
      <div
        data-testid="payment-return-card"
        className="space-y-6 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm sm:p-8"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand">
              VNPay Sandbox · Đặt cọc trực tuyến
            </p>
            <h1 className="font-serif text-3xl font-semibold text-stone-900">
              {heading}
            </h1>
          </div>
          <span
            data-testid="payment-return-badge"
            className={`rounded-full px-3 py-1 text-xs font-semibold ${badgeClass}`}
          >
            {badgeText}
          </span>
        </div>

        <p className="text-sm leading-relaxed text-stone-600">{description}</p>

        {/* Hộp mã đặt chỗ nổi bật khi xác nhận thành công (AC #1) */}
        {isConfirmed && displayReservationCode && (
          <div
            data-testid="confirmed-reservation-code-box"
            className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-5 text-center"
          >
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-emerald-800">
              Mã đặt chỗ của bạn
            </p>
            <p
              data-testid="confirmed-reservation-code"
              className="mt-1 font-mono text-2xl font-bold tracking-wider text-brand sm:text-3xl"
            >
              {displayReservationCode}
            </p>
            <p className="mt-2 text-xs text-emerald-900">
              Vui lòng lưu mã này để xuất trình khi đến nhà hàng. Khoản cọc sẽ
              được trừ trực tiếp vào hóa đơn khi dùng bữa.
            </p>
            {isLate && (
              <p className="mt-1.5 text-[11px] font-medium text-emerald-800">
                ✓ Xác nhận từ callback đến muộn (bàn vẫn còn trống tại thời điểm
                kiểm tra).
              </p>
            )}
          </div>
        )}

        {/* Thông báo hoàn cọc khi callback trễ mất bàn / thanh toán trùng (AC #3) */}
        {needsRefund && (
          <div
            role="status"
            data-testid="payment-need-refund-notice"
            className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-950"
          >
            Hệ thống đã tự động ghi nhận yêu cầu hoàn cọc và xếp hàng thông báo
            qua email cho bạn. Vui lòng giữ lại mã giao dịch bên dưới để đối
            soát với Nhà hàng Ẩm thực Vườn Phố.
          </div>
        )}

        {(displayTxnRef || displayReservationCode || displayAmount !== null) && (
          <dl className="divide-y divide-stone-100 rounded-xl border border-stone-200/80 bg-cream/40 px-4 text-sm">
            {displayTxnRef && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">Mã giao dịch</dt>
                <dd className="font-mono font-semibold text-stone-900">
                  {displayTxnRef}
                </dd>
              </div>
            )}
            {displayProviderTxnId && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">Mã tham chiếu VNPay</dt>
                <dd className="font-mono text-stone-800">
                  {displayProviderTxnId}
                </dd>
              </div>
            )}
            {displayReservationCode && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">Mã đơn đặt chỗ</dt>
                <dd className="font-mono font-semibold text-stone-900">
                  {displayReservationCode}
                </dd>
              </div>
            )}
            {displayAmount !== null && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">
                  {needsRefund ? 'Số tiền cần hoàn' : 'Số tiền cọc'}
                </dt>
                <dd className="font-semibold text-brand">
                  {formatVND(displayAmount)}
                </dd>
              </div>
            )}
            {displayTimestamp && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">{displayTimestampLabel}</dt>
                <dd className="text-stone-800">
                  {formatDateTimeGMT7(displayTimestamp)}
                </dd>
              </div>
            )}
            {displayTxnStatusLabel && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">Trạng thái giao dịch</dt>
                <dd className="font-semibold text-stone-900">
                  {displayTxnStatusLabel}
                </dd>
              </div>
            )}
            {displayResponseCode && !isConfirmed && (
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="text-stone-500">Mã phản hồi VNPay</dt>
                <dd className="font-mono text-stone-700">
                  {displayResponseCode}
                </dd>
              </div>
            )}
          </dl>
        )}

        {!hasSecureHash && isAuthenticated && hasTxnRef && fallbackTxnQuery.isLoading && (
          <p className="text-xs text-stone-500">
            Đang tải trạng thái giao dịch từ hệ thống...
          </p>
        )}

        {!hasSecureHash && isAuthenticated && hasTxnRef && fallbackTxnQuery.isError && (
          <div
            role="alert"
            className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-4 py-3 text-xs text-cancel-text"
          >
            {extractApiError(fallbackTxnQuery.error).message}
          </div>
        )}

        {!hasSecureHash && !isAuthenticated && (
          <div className="rounded-xl border border-brand/20 bg-brand-soft/60 px-4 py-3 text-xs text-stone-700">
            Vui lòng đăng nhập lại tài khoản đặt bàn để kiểm tra chi tiết trạng
            thái giao dịch trên hệ thống.
          </div>
        )}

        <div className="flex flex-wrap gap-3 pt-1">
          {verifyQuery.isError && (
            <button
              type="button"
              onClick={() => void verifyQuery.refetch()}
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Thử xác thực lại
            </button>
          )}

          {canRetry && displayReservationId && (
            <Link
              to={`/booking/${displayReservationId}/confirm`}
              data-testid="payment-retry-link"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Thử thanh toán lại →
            </Link>
          )}

          {!canRetry && (needsRefund || isExpiredOrCancelled) && !isConfirmed && (
            <Link
              to="/booking"
              data-testid="payment-rebook-link"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Đặt bàn mới →
            </Link>
          )}

          {isConfirmed && (
            <Link
              to="/my-bookings"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Xem đặt chỗ của tôi
            </Link>
          )}

          {!hasSecureHash && !isAuthenticated && (
            <Link
              to={`/login?next=${loginNext}`}
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Đăng nhập để xem trạng thái
            </Link>
          )}

          {!isConfirmed && (
            <Link
              to="/my-bookings"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 hover:bg-stone-50"
            >
              Đặt chỗ của tôi
            </Link>
          )}

          <Link
            to="/"
            className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-transparent px-4 py-2.5 text-sm font-medium text-stone-600 hover:text-brand"
          >
            Về trang chủ
          </Link>
        </div>

        <p className="text-[11px] text-stone-400">
          Môi trường thử nghiệm (Sandbox) — không sử dụng tiền thật và không lưu
          thông tin thẻ trên website.
        </p>
      </div>
    </div>
  );
}
