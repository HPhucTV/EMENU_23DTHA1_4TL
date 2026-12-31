import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { formatCountdownMMSS } from '../components/HoldCountdownBanner';
import { VnpayQrPanel } from '../components/VnpayQrPanel';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  createDepositPayment,
  fetchPaymentMode,
  fetchReservationDepositTransactions,
  isSafeSandboxRedirectUrl,
  redirectToPaymentGateway,
} from '../services/paymentsApi';
import {
  confirmReservationPreorder,
  fetchReservationPreDepositSummary,
} from '../services/reservationsApi';
import type {
  DepositCreateResponse,
  DepositTransactionStatus,
} from '../types/payments';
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

function getTxnStatusBadgeClass(status: DepositTransactionStatus): string {
  switch (status) {
    case 'success':
      return 'bg-emerald-100 text-emerald-900';
    case 'failed':
      return 'bg-cancel-bg text-cancel-text';
    case 'pending':
      return 'bg-hold-bg text-hold-text';
    case 'need_refund':
    case 'manual_refund':
      return 'bg-amber-100 text-amber-900';
    default:
      return 'bg-stone-100 text-stone-700';
  }
}

type DepositMethodOption = 'all' | 'qr' | 'vnbank';

const DEPOSIT_METHOD_OPTIONS: Array<{
  id: DepositMethodOption;
  title: string;
  badge: string;
  description: string;
  bankCode?: string;
}> = [
  {
    id: 'all',
    title: 'Cổng VNPay Sandbox (QR / ATM / Thẻ)',
    badge: 'Khuyên dùng',
    description:
      'Chuyển sang cổng VNPay Sandbox và chọn linh hoạt VNPAY-QR hoặc thẻ ATM thử nghiệm (NCB).',
  },
  {
    id: 'qr',
    title: 'Quét mã QR · VNPAY-QR Sandbox',
    badge: 'Mã QR',
    description:
      'Hiển thị mã QR ngay trên màn hình để quét bằng điện thoại hoặc mở thẳng cổng VNPAY-QR Sandbox.',
    bankCode: 'VNPAYQR',
  },
  {
    id: 'vnbank',
    title: 'Thẻ ATM / Ngân hàng nội địa (NCB Test)',
    badge: 'ATM nội địa',
    description:
      'Đi thẳng tới bước chọn ngân hàng nội địa trên VNPay Sandbox (nhập thẻ thử nghiệm tại VNPay, không nhập trên website).',
    bankCode: 'VNBANK',
  },
];

export function BookingConfirmPage() {
  const { reservationId: rawId } = useParams();
  const reservationId = Number(rawId);
  const isValidId = Number.isInteger(reservationId) && reservationId >= 1;
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [paymentMethod, setPaymentMethod] =
    useState<DepositMethodOption>('all');
  const [acceptedPolicy, setAcceptedPolicy] = useState(false);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [depositError, setDepositError] = useState<string | null>(null);
  const [depositPhase, setDepositPhase] = useState<
    'idle' | 'confirming' | 'creating'
  >('idle');
  const [createdPayment, setCreatedPayment] =
    useState<DepositCreateResponse | null>(null);
  const [qrPayment, setQrPayment] = useState<DepositCreateResponse | null>(
    null,
  );
  const [isRedirecting, setIsRedirecting] = useState(false);
  const [, setCountdownTick] = useState(0);

  const paymentModeQuery = useQuery({
    queryKey: ['payment-mode'],
    queryFn: fetchPaymentMode,
    staleTime: 60_000,
    retry: 0,
  });

  const isTransferLocked = Boolean(
    paymentModeQuery.data?.payment_transfer_locked,
  );

  const summaryQuery = useQuery({
    queryKey: ['reservation-predeposit-summary', reservationId],
    queryFn: () => fetchReservationPreDepositSummary(reservationId),
    enabled: isValidId,
    retry: 0,
    refetchInterval: (query) =>
      qrPayment && query.state.data?.reservation_status === 'pending_deposit'
        ? 5_000
        : false,
  });

  const transactionsQuery = useQuery({
    queryKey: ['reservation-deposit-transactions', reservationId],
    queryFn: () => fetchReservationDepositTransactions(reservationId),
    enabled: isValidId && Boolean(summaryQuery.data),
    retry: 0,
    refetchInterval: qrPayment ? 5_000 : false,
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

  // Nếu khách nhấn Back từ cổng VNPay Sandbox (bfcache), mở lại nút thao tác để thử lại
  useEffect(() => {
    const handlePageShow = (event: PageTransitionEvent) => {
      if (event.persisted) {
        setIsRedirecting(false);
        setDepositPhase('idle');
        void queryClient.invalidateQueries({
          queryKey: ['reservation-predeposit-summary', reservationId],
        });
        void queryClient.invalidateQueries({
          queryKey: ['reservation-deposit-transactions', reservationId],
        });
      }
    };
    window.addEventListener('pageshow', handlePageShow);
    return () => window.removeEventListener('pageshow', handlePageShow);
  }, [queryClient, reservationId]);

  const depositMutation = useMutation({
    mutationFn: async ({
      currentSummary,
      method,
    }: {
      currentSummary: ReservationPreDepositSummaryResponse;
      method: DepositMethodOption;
    }) => {
      if (!currentSummary.preorder_confirmed) {
        setDepositPhase('confirming');
        const updatedSummary = await confirmReservationPreorder(reservationId, {
          accepted_cancellation_policy: true,
        });
        queryClient.setQueryData(
          ['reservation-predeposit-summary', reservationId],
          updatedSummary,
        );
      }

      setDepositPhase('creating');
      const selectedOption = DEPOSIT_METHOD_OPTIONS.find(
        (opt) => opt.id === method,
      );
      const paymentResult = await createDepositPayment({
        reservation_id: reservationId,
        accepted_cancellation_policy: true,
        provider: 'vnpay',
        ...(selectedOption?.bankCode
          ? { bank_code: selectedOption.bankCode }
          : {}),
        locale: 'vn',
      });
      return { paymentResult, method };
    },
    onSuccess: ({ paymentResult, method }) => {
      setDepositError(null);
      setPolicyError(null);
      setDepositPhase('idle');

      // Chế độ tạm khóa chuyển khoản: server đã xác nhận đơn thành công trực tiếp
      if (paymentResult.auto_confirmed) {
        setCreatedPayment(paymentResult);
        setQrPayment(null);
        setIsRedirecting(false);
        void Promise.all([
          queryClient.invalidateQueries({
            queryKey: ['reservation-predeposit-summary', reservationId],
          }),
          queryClient.invalidateQueries({
            queryKey: ['reservation-deposit-transactions', reservationId],
          }),
          queryClient.invalidateQueries({
            queryKey: ['my-reservations'],
          }),
        ]);
        navigate(
          `/payment/vnpay-return?vnp_TxnRef=${encodeURIComponent(paymentResult.transaction.txn_ref)}`,
        );
        return;
      }

      if (!isSafeSandboxRedirectUrl(paymentResult.payment_url)) {
        setCreatedPayment(null);
        setQrPayment(null);
        setIsRedirecting(false);
        setDepositError(
          'Liên kết cổng thanh toán trả về không thuộc môi trường VNPay Sandbox an toàn. Vui lòng thử lại hoặc liên hệ quản trị viên.',
        );
        return;
      }

      setCreatedPayment(paymentResult);
      void queryClient.invalidateQueries({
        queryKey: ['reservation-deposit-transactions', reservationId],
      });

      if (method === 'qr') {
        setQrPayment(paymentResult);
        setIsRedirecting(false);
        return;
      }

      setQrPayment(null);
      setIsRedirecting(true);
      redirectToPaymentGateway(paymentResult.payment_url);
    },
    onError: (error) => {
      setDepositPhase('idle');
      setIsRedirecting(false);
      setCreatedPayment(null);
      setQrPayment(null);
      setDepositError(extractApiError(error).message);
      void queryClient.invalidateQueries({
        queryKey: ['reservation-predeposit-summary', reservationId],
      });
      void queryClient.invalidateQueries({
        queryKey: ['reservation-deposit-transactions', reservationId],
      });
    },
  });

  const handleConfirmAndProceedDeposit = () => {
    setDepositError(null);
    if (!acceptedPolicy) {
      setPolicyError(
        'Vui lòng tích đồng ý chính sách đặt cọc, hủy đặt chỗ và bảo vệ dữ liệu cá nhân trước khi tiếp tục.',
      );
      return;
    }
    if (!summary) {
      return;
    }
    setPolicyError(null);
    depositMutation.mutate({ currentSummary: summary, method: paymentMethod });
  };

  const handleOpenGatewayFromQr = (paymentUrl: string) => {
    if (!isSafeSandboxRedirectUrl(paymentUrl)) {
      setDepositError(
        'Liên kết cổng thanh toán không thuộc môi trường VNPay Sandbox an toàn.',
      );
      return;
    }
    setIsRedirecting(true);
    redirectToPaymentGateway(paymentUrl);
  };

  const handleManualCheckStatus = () => {
    void Promise.all([summaryQuery.refetch(), transactionsQuery.refetch()]);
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
  const isPayableStatus =
    summary.reservation_status === 'pending_deposit' && !isExpired;
  const isBusy = depositMutation.isPending || isRedirecting;
  const transactions = transactionsQuery.data?.items ?? [];

  let ctaLabel = isTransferLocked
    ? 'Xác nhận đặt bàn ngay'
    : paymentMethod === 'qr'
      ? `Tạo mã QR đặt cọc ${formatVND(summary.deposit_required)}`
      : `Đặt cọc ${formatVND(summary.deposit_required)}`;
  if (depositPhase === 'confirming') {
    ctaLabel = 'Đang chốt đơn & khóa giá...';
  } else if (depositPhase === 'creating') {
    ctaLabel = isTransferLocked
      ? 'Đang xác nhận đặt bàn...'
      : paymentMethod === 'qr'
        ? 'Đang tạo mã QR VNPay Sandbox...'
        : 'Đang tạo giao dịch đặt cọc...';
  } else if (isRedirecting) {
    ctaLabel = 'Đang chuyển sang VNPay Sandbox...';
  }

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

          {/* Phương thức đặt cọc (tạm khóa chuyển khoản -> xác nhận trực tiếp, hoặc VNPay Sandbox) */}
          <div className="space-y-3">
            <h2 className="font-serif text-2xl font-semibold text-stone-900">
              Phương thức đặt cọc
            </h2>
            {isTransferLocked ? (
              <div
                data-testid="payment-transfer-locked-banner"
                className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    aria-hidden="true"
                    className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-2 border-brand"
                  >
                    <span className="h-2 w-2 rounded-full bg-brand" />
                  </span>
                  <span className="text-sm font-semibold text-stone-900">
                    Xác nhận đặt bàn trực tiếp (không cần chuyển khoản)
                  </span>
                  <span className="ml-auto rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-900">
                    Tạm khóa chuyển khoản
                  </span>
                </div>
                <p className="pl-6 text-xs leading-relaxed text-stone-700">
                  {paymentModeQuery.data?.notice ||
                    'Chức năng chuyển khoản / cổng thanh toán VNPay đang tạm khóa. Sau khi đồng ý chính sách và nhấn xác nhận, đơn đặt bàn sẽ được xác nhận thành công ngay lập tức.'}
                </p>
                <div className="pl-6 flex flex-wrap gap-2 text-[11px] text-stone-400">
                  <span className="rounded-lg border border-stone-200 bg-white/70 px-2.5 py-1 line-through">
                    Quét mã VNPAY-QR (Tạm khóa)
                  </span>
                  <span className="rounded-lg border border-stone-200 bg-white/70 px-2.5 py-1 line-through">
                    Chuyển khoản / Thẻ ATM (Tạm khóa)
                  </span>
                </div>
              </div>
            ) : (
              <>
                <div
                  role="radiogroup"
                  aria-label="Chọn phương thức đặt cọc VNPay Sandbox"
                  className="space-y-2.5"
                >
                  {DEPOSIT_METHOD_OPTIONS.map((option) => {
                    const isSelected = paymentMethod === option.id;
                    return (
                      <button
                        key={option.id}
                        type="button"
                        role="radio"
                        aria-checked={isSelected}
                        data-testid={`payment-method-${option.id}`}
                        disabled={!isPayableStatus || isBusy}
                        onClick={() => {
                          setPaymentMethod(option.id);
                          if (option.id !== 'qr') {
                            setQrPayment(null);
                          }
                          setDepositError(null);
                        }}
                        className={`w-full rounded-xl border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                          isSelected
                            ? 'border-brand bg-brand-soft/60 shadow-sm'
                            : 'border-stone-200 bg-white hover:border-brand/40 hover:bg-cream/50'
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <span
                            aria-hidden="true"
                            className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-2 ${
                              isSelected ? 'border-brand' : 'border-stone-300'
                            }`}
                          >
                            {isSelected && (
                              <span className="h-2 w-2 rounded-full bg-brand" />
                            )}
                          </span>
                          <span className="text-sm font-semibold text-stone-900">
                            {option.title}
                          </span>
                          <span className="ml-auto shrink-0 rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-medium text-brand border border-brand/15">
                            {option.badge}
                          </span>
                        </div>
                        <p className="mt-1.5 pl-6 text-xs leading-relaxed text-stone-600">
                          {option.description}
                        </p>
                      </button>
                    );
                  })}
                </div>
                <p className="text-[11px] leading-relaxed text-stone-500">
                  Môi trường thử nghiệm VNPay Sandbox (không thu tiền thật). Khi
                  thanh toán thẻ ATM trên cổng VNPay, chọn ngân hàng{' '}
                  <strong>NCB</strong> và sử dụng thẻ test do VNPay cấp. Website
                  tuyệt đối không thu thập hay lưu trữ số thẻ.
                </p>
              </>
            )}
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

          {/* Lịch sử giao dịch đặt cọc đã tạo (chỉ hiển thị khi đã có giao dịch) */}
          {transactions.length > 0 && (
            <div
              className="space-y-3 border-t border-stone-100 pt-5"
              data-testid="deposit-transactions-history"
            >
              <h2 className="font-serif text-xl font-semibold text-stone-900">
                Giao dịch đặt cọc gần nhất
              </h2>
              <ul className="space-y-2.5">
                {transactions.slice(0, 5).map((txn) => (
                  <li
                    key={txn.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-stone-200/80 bg-cream/40 px-4 py-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <p className="font-mono font-semibold text-stone-900">
                        {txn.txn_ref}
                      </p>
                      <p className="text-stone-500">
                        {txn.provider_label} •{' '}
                        {formatDateTimeGMT7(txn.created_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span className="font-semibold text-stone-900">
                        {formatVND(txn.amount)}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${getTxnStatusBadgeClass(txn.status)}`}
                      >
                        {txn.status_label}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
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
                disabled={!isPayableStatus || isBusy}
                onChange={(e) => {
                  setAcceptedPolicy(e.target.checked);
                  if (e.target.checked) {
                    setPolicyError(null);
                  }
                }}
                className="mt-0.5 h-4 w-4 rounded border-stone-300 text-brand focus:ring-brand disabled:opacity-50"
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

            {depositError && (
              <div
                role="alert"
                data-testid="deposit-error-banner"
                className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-3.5 py-2.5 text-xs font-medium text-cancel-text"
              >
                {depositError}
              </div>
            )}

            {qrPayment && summary.reservation_status === 'pending_deposit' && (
              <VnpayQrPanel
                payment={qrPayment}
                reservationCode={summary.reservation_code}
                remainingSeconds={remainingSeconds}
                isCheckingStatus={
                  summaryQuery.isFetching || transactionsQuery.isFetching
                }
                onOpenGateway={handleOpenGatewayFromQr}
                onCheckStatus={handleManualCheckStatus}
                onClose={() => {
                  setQrPayment(null);
                  setCreatedPayment(null);
                }}
              />
            )}

            {summary.reservation_status === 'confirmed' && (
              <div
                role="status"
                data-testid="confirm-payment-success-banner"
                className="space-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-950"
              >
                <p className="font-semibold text-sm">
                  ✓ Đơn đặt chỗ {summary.reservation_code} đã được xác nhận!
                </p>
                <p>
                  Khoản tiền cọc đã được ghi nhận thành công. Hẹn gặp bạn tại
                  Nhà hàng Ẩm thực Vườn Phố.
                </p>
                <Link
                  to="/my-bookings"
                  className="inline-flex rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-dark"
                >
                  Xem Đặt chỗ của tôi →
                </Link>
              </div>
            )}

            {createdPayment && !qrPayment && (
              <div
                role="status"
                data-testid="payment-redirect-banner"
                className="space-y-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-xs text-emerald-950"
              >
                <p className="font-semibold">
                  ✓ Đã tạo giao dịch đặt cọc — đang chuyển sang{' '}
                  {createdPayment.provider_label}...
                </p>
                <p>
                  Mã giao dịch:{' '}
                  <span className="font-mono font-semibold">
                    {createdPayment.transaction.txn_ref}
                  </span>{' '}
                  • Số tiền:{' '}
                  <span className="font-semibold">
                    {formatVND(createdPayment.transaction.amount)}
                  </span>{' '}
                  • Trạng thái:{' '}
                  <span className="font-semibold">
                    {createdPayment.transaction.status_label}
                  </span>
                </p>
                <p className="text-[11px] text-emerald-800">
                  Thời điểm tạo:{' '}
                  {formatDateTimeGMT7(createdPayment.transaction.created_at)}
                </p>
                <a
                  href={createdPayment.payment_url}
                  data-testid="payment-redirect-fallback-link"
                  rel="noopener noreferrer"
                  className="inline-block pt-0.5 text-[11px] font-semibold text-brand underline hover:text-brand-dark"
                >
                  Nhấn vào đây nếu trình duyệt không tự chuyển hướng →
                </a>
              </div>
            )}

            {!qrPayment && (
              <div>
                <button
                  type="button"
                  data-testid="confirm-deposit-cta"
                  disabled={!isPayableStatus || isBusy}
                  onClick={handleConfirmAndProceedDeposit}
                  className="flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span>{ctaLabel}</span>
                  <span aria-hidden="true">→</span>
                </button>
                <p className="mt-2 text-center text-[11px] text-stone-500">
                  Không lưu thông tin thẻ trên website.
                </p>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
