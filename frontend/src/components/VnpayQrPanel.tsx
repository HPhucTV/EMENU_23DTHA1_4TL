import QRCode from 'qrcode';
import { useEffect, useState } from 'react';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import type { DepositCreateResponse } from '../types/payments';
import { formatCountdownMMSS } from './HoldCountdownBanner';

export interface VnpayQrPanelProps {
  payment: DepositCreateResponse;
  reservationCode: string;
  remainingSeconds: number;
  isCheckingStatus: boolean;
  onOpenGateway: (paymentUrl: string) => void;
  onCheckStatus: () => void;
  onClose: () => void;
}

export function VnpayQrPanel({
  payment,
  reservationCode,
  remainingSeconds,
  isCheckingStatus,
  onOpenGateway,
  onCheckStatus,
  onClose,
}: VnpayQrPanelProps) {
  const [qrSvgDataUri, setQrSvgDataUri] = useState<string | null>(null);
  const [qrError, setQrError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setQrError(null);

    QRCode.toString(payment.payment_url, {
      type: 'svg',
      errorCorrectionLevel: 'M',
      margin: 2,
      width: 228,
      color: {
        dark: '#1E4332',
        light: '#FFFFFF',
      },
    })
      .then((svgMarkup) => {
        if (cancelled) return;
        setQrSvgDataUri(
          `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgMarkup)}`,
        );
      })
      .catch(() => {
        if (cancelled) return;
        setQrSvgDataUri(null);
        setQrError(
          'Không thể tạo ảnh mã QR trên trình duyệt. Bạn hãy nhấn nút mở cổng VNPay Sandbox trực tiếp bên dưới.',
        );
      });

    return () => {
      cancelled = true;
    };
  }, [payment.payment_url]);

  const isExpired = remainingSeconds <= 0;

  return (
    <div
      role="region"
      aria-label="Mã QR thanh toán đặt cọc VNPay Sandbox"
      data-testid="vnpay-qr-panel"
      className="space-y-4 rounded-2xl border-2 border-brand/30 bg-white p-5 shadow-md"
    >
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-stone-100 pb-3">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand">
            VNPAY-QR • Sandbox
          </span>
          <h3 className="mt-1.5 font-serif text-xl font-semibold text-stone-900">
            Quét mã QR để đặt cọc
          </h3>
        </div>
        <div className="text-right">
          <p className="text-[11px] font-medium text-stone-500">
            Hiệu lực giữ bàn
          </p>
          <p
            data-testid="vnpay-qr-countdown"
            className={`font-mono text-base font-bold ${
              isExpired ? 'text-cancel-text' : 'text-hold-text'
            }`}
          >
            {isExpired ? '00:00' : formatCountdownMMSS(remainingSeconds)}
          </p>
        </div>
      </div>

      {/* Khung mã QR vector sinh cục bộ từ URL đã ký HMAC-SHA512 */}
      <div className="flex flex-col items-center justify-center rounded-2xl border border-stone-200/80 bg-cream/60 p-4">
        {qrSvgDataUri ? (
          <div className="rounded-xl border border-brand/15 bg-white p-3 shadow-sm">
            <img
              src={qrSvgDataUri}
              alt={`Mã QR thanh toán VNPay Sandbox cho đơn ${reservationCode}`}
              data-testid="vnpay-qr-image"
              width={228}
              height={228}
              className="h-[228px] w-[228px]"
            />
          </div>
        ) : qrError ? (
          <p
            role="alert"
            className="max-w-xs text-center text-xs text-cancel-text"
          >
            {qrError}
          </p>
        ) : (
          <div className="h-[228px] w-[228px] animate-pulse rounded-xl bg-stone-200" />
        )}

        <p className="mt-3 text-center text-xs font-semibold text-brand">
          Số tiền cọc: {formatVND(payment.transaction.amount)}
        </p>
        <p className="mt-0.5 text-center text-[11px] text-stone-500">
          Quét mã bằng điện thoại hoặc mở trực tiếp cổng VNPay Sandbox bên dưới
        </p>
      </div>

      {/* Thông tin giao dịch đặt cọc (không chứa số thẻ) */}
      <dl className="divide-y divide-stone-100 rounded-xl border border-stone-200/80 bg-cream/40 px-3.5 text-xs">
        <div className="flex items-center justify-between gap-2 py-2">
          <dt className="text-stone-500">Mã đặt chỗ</dt>
          <dd className="font-mono font-semibold text-stone-900">
            {reservationCode}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-2 py-2">
          <dt className="text-stone-500">Mã giao dịch</dt>
          <dd
            data-testid="vnpay-qr-txn-ref"
            className="font-mono font-semibold text-stone-900"
          >
            {payment.transaction.txn_ref}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-2 py-2">
          <dt className="text-stone-500">Thời điểm tạo</dt>
          <dd className="text-stone-700">
            {formatDateTimeGMT7(payment.transaction.created_at)}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-2 py-2">
          <dt className="text-stone-500">Trạng thái</dt>
          <dd className="font-semibold text-hold-text">
            {payment.transaction.status_label}
          </dd>
        </div>
      </dl>

      <div className="rounded-xl bg-brand-soft/60 px-3.5 py-2.5 text-[11px] leading-relaxed text-stone-700">
        <p className="font-semibold text-brand">Hướng dẫn thử nghiệm Sandbox:</p>
        <p className="mt-0.5">
          Mã QR dẫn tới trang thanh toán chính thức của{' '}
          <strong>VNPay Sandbox</strong> (chữ ký HMAC-SHA512). Sau khi hoàn tất
          trên VNPay (quét mã hoặc chọn thẻ ATM ngân hàng <strong>NCB</strong>{' '}
          thử nghiệm), hệ thống tự động xác nhận đơn và cấp mã đặt chỗ.
        </p>
      </div>

      <div className="space-y-2">
        <button
          type="button"
          data-testid="vnpay-qr-open-gateway-btn"
          disabled={isExpired}
          onClick={() => onOpenGateway(payment.payment_url)}
          className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span>Mở cổng VNPay Sandbox ngay</span>
          <span aria-hidden="true">→</span>
        </button>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            data-testid="vnpay-qr-check-status-btn"
            disabled={isCheckingStatus}
            onClick={onCheckStatus}
            className="rounded-xl border border-brand/30 bg-brand-soft/50 px-3 py-2 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors disabled:opacity-50"
          >
            {isCheckingStatus
              ? 'Đang kiểm tra...'
              : 'Kiểm tra trạng thái'}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-medium text-stone-600 hover:bg-stone-50 transition-colors"
          >
            Đổi phương thức
          </button>
        </div>
      </div>
    </div>
  );
}
