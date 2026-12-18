import { useQuery } from '@tanstack/react-query';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import { fetchDepositTransactionByRef } from '../services/paymentsApi';

/**
 * Trang tiếp nhận khi khách quay về từ cổng VNPay Sandbox (`VNPAY_RETURN_URL`).
 *
 * Bảo mật (FR-07):
 * - KHÔNG bao giờ chốt đơn hoặc báo "đã đặt thành công" chỉ dựa vào tham số query
 *   `vnp_ResponseCode` trên trình duyệt (vì người dùng có thể sửa URL).
 * - Trạng thái chính thức luôn đọc từ CSDL server (được xác thực HMAC-SHA512 ở US-25).
 */
export function PaymentReturnPage() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const txnRef = (searchParams.get('vnp_TxnRef') ?? '').trim();
  const responseCode = (searchParams.get('vnp_ResponseCode') ?? '').trim();
  const hasTxnRef = txnRef.length > 0 && txnRef.length <= 64;

  const txnQuery = useQuery({
    queryKey: ['deposit-transaction-ref', txnRef],
    queryFn: () => fetchDepositTransactionByRef(txnRef),
    enabled: isAuthenticated && hasTxnRef,
    retry: 0,
  });

  const txn = txnQuery.data ?? null;

  let heading = 'Đã quay về từ cổng VNPay Sandbox';
  let description =
    'Hệ thống chưa xác nhận đơn chỉ từ liên kết quay về của trình duyệt. Trạng thái chính thức sẽ được cập nhật sau khi cổng thanh toán gửi callback và xác thực chữ ký HMAC-SHA512 (US-25).';
  let badgeText = 'Chờ xác thực';
  let badgeClass = 'bg-hold-bg text-hold-text';

  if (txn?.status === 'success') {
    heading = 'Đã ghi nhận tiền cọc thành công';
    description = `Giao dịch ${txn.txn_ref} cho đơn ${txn.reservation_code} đã được hệ thống xác nhận.`;
    badgeText = txn.status_label;
    badgeClass = 'bg-emerald-100 text-emerald-900';
  } else if (txn?.status === 'failed') {
    heading = 'Thanh toán cọc chưa thành công';
    description =
      'Đơn đặt chỗ của bạn vẫn được giữ tạm thời ở trạng thái Chờ cọc nếu còn trong thời hạn giữ bàn. Bạn có thể quay lại để thử thanh toán lại.';
    badgeText = txn.status_label;
    badgeClass = 'bg-cancel-bg text-cancel-text';
  } else if (responseCode === '24') {
    heading = 'Bạn đã hủy thao tác thanh toán';
    description =
      'Chưa có khoản cọc nào được ghi nhận. Nếu vẫn còn thời gian giữ bàn, bạn có thể quay lại trang đặt cọc để tiếp tục.';
    badgeText = 'Đã hủy trên cổng';
    badgeClass = 'bg-stone-100 text-stone-700';
  } else if (responseCode && responseCode !== '00') {
    heading = 'Giao dịch chưa hoàn tất trên cổng Sandbox';
    description = `Cổng VNPay Sandbox trả về mã phản hồi ${responseCode}. Đơn đặt chỗ vẫn giữ trạng thái Chờ cọc nếu còn hạn giữ bàn.`;
    badgeText = 'Chưa hoàn tất';
    badgeClass = 'bg-cancel-bg text-cancel-text';
  } else if (responseCode === '00') {
    heading = 'Đã quay về từ cổng VNPay Sandbox';
    description =
      'Cổng thanh toán đã chuyển bạn quay lại. Giao dịch đang chờ hệ thống xác thực chữ ký HMAC-SHA512 để cập nhật trạng thái đơn (không tự xác nhận từ URL trình duyệt).';
    badgeText = txn?.status_label ?? 'Chờ xác thực';
    badgeClass = 'bg-hold-bg text-hold-text';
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

        {hasTxnRef && (
          <dl className="divide-y divide-stone-100 rounded-xl border border-stone-200/80 bg-cream/40 px-4 text-sm">
            <div className="flex items-center justify-between gap-4 py-3">
              <dt className="text-stone-500">Mã giao dịch</dt>
              <dd className="font-mono font-semibold text-stone-900">
                {txnRef}
              </dd>
            </div>
            {txn && (
              <>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-stone-500">Mã đơn đặt chỗ</dt>
                  <dd className="font-mono font-semibold text-stone-900">
                    {txn.reservation_code}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-stone-500">Số tiền cọc</dt>
                  <dd className="font-semibold text-brand">
                    {formatVND(txn.amount)}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-stone-500">Thời điểm tạo (GMT+7)</dt>
                  <dd className="text-stone-800">
                    {formatDateTimeGMT7(txn.created_at)}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-stone-500">Trạng thái trên hệ thống</dt>
                  <dd className="font-semibold text-stone-900">
                    {txn.status_label}
                  </dd>
                </div>
              </>
            )}
          </dl>
        )}

        {isAuthenticated && hasTxnRef && txnQuery.isLoading && (
          <p className="text-xs text-stone-500">
            Đang tải trạng thái giao dịch từ hệ thống...
          </p>
        )}

        {isAuthenticated && hasTxnRef && txnQuery.isError && (
          <div
            role="alert"
            className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-4 py-3 text-xs text-cancel-text"
          >
            {extractApiError(txnQuery.error).message}
          </div>
        )}

        {!isAuthenticated && (
          <div className="rounded-xl border border-brand/20 bg-brand-soft/60 px-4 py-3 text-xs text-stone-700">
            Vui lòng đăng nhập lại tài khoản đặt bàn để kiểm tra chi tiết trạng
            thái giao dịch trên hệ thống.
          </div>
        )}

        <div className="flex flex-wrap gap-3 pt-1">
          {txn ? (
            <Link
              to={`/booking/${txn.reservation_id}/confirm`}
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Quay lại trang đặt cọc
            </Link>
          ) : !isAuthenticated ? (
            <Link
              to={`/login?next=${loginNext}`}
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Đăng nhập để xem trạng thái
            </Link>
          ) : null}

          <Link
            to="/my-bookings"
            className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 hover:bg-stone-50"
          >
            Đặt chỗ của tôi
          </Link>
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
