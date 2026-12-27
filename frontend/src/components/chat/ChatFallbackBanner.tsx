import { Link } from 'react-router-dom';

export const STAFF_HOTLINE_DISPLAY = '028-0000-1988';
export const STAFF_HOTLINE_TEL = 'tel:02800001988';

function getFallbackNoticeText(reason: string | null): string {
  if (reason === 'MODEL_TIMEOUT') {
    return 'Hệ thống đang dùng chế độ dự phòng (Trợ lý AI phản hồi quá thời gian chờ). Bạn có thể thao tác trực tiếp tại Thực đơn hoặc biểu mẫu Đặt bàn:';
  }
  return 'Hệ thống đang dùng chế độ dự phòng (AI tạm thời gặp lỗi kết nối). Bạn có thể thao tác trực tiếp tại Thực đơn hoặc biểu mẫu Đặt bàn:';
}

export interface ChatFallbackBannerProps {
  mode: 'fallback' | 'staff_handover';
  fallbackReason?: string | null;
  retryText?: string | null;
  isSending?: boolean;
  menuPath?: string;
  onRetry?: (retryText: string) => void;
}

export function ChatFallbackBanner({
  mode,
  fallbackReason = null,
  retryText = null,
  isSending = false,
  menuPath = '/menu',
  onRetry,
}: ChatFallbackBannerProps) {
  if (mode === 'fallback') {
    return (
      <div
        role="status"
        data-testid="chat-fallback-banner"
        className="rounded-xl bg-hold-bg/80 border border-amber-200 px-3 py-2 text-xs text-hold-text space-y-1.5"
      >
        <p className="font-medium">{getFallbackNoticeText(fallbackReason)}</p>
        <div className="flex flex-wrap gap-2">
          <Link
            to={menuPath}
            className="inline-flex items-center rounded-lg bg-white px-2.5 py-1 font-semibold text-brand border border-brand/20 hover:bg-brand-soft"
          >
            Xem thực đơn →
          </Link>
          <Link
            to="/booking"
            className="inline-flex items-center rounded-lg bg-brand px-2.5 py-1 font-semibold text-white hover:bg-brand-dark"
          >
            Đặt bàn ngay →
          </Link>
          <a
            href={STAFF_HOTLINE_TEL}
            className="inline-flex items-center rounded-lg bg-white px-2.5 py-1 font-semibold text-stone-700 border border-stone-300 hover:border-brand hover:text-brand"
          >
            Hotline: {STAFF_HOTLINE_DISPLAY}
          </a>
          {retryText && onRetry && (
            <button
              type="button"
              disabled={isSending}
              onClick={() => onRetry(retryText)}
              className="inline-flex items-center rounded-lg border border-amber-400 bg-white px-2.5 py-1 font-semibold text-hold-text hover:bg-amber-50 disabled:opacity-50"
            >
              Thử lại
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      data-testid="chat-staff-handover-banner"
      className="rounded-xl bg-brand-soft/75 border border-brand/20 px-3 py-2 text-xs text-brand-dark space-y-1.5"
    >
      <p className="font-medium">Cần nhân viên hỗ trợ xác nhận trực tiếp:</p>
      <div className="flex flex-wrap gap-2">
        <a
          href={STAFF_HOTLINE_TEL}
          className="inline-flex items-center rounded-lg bg-brand px-2.5 py-1 font-semibold text-white hover:bg-brand-dark"
        >
          Gọi nhân viên: {STAFF_HOTLINE_DISPLAY}
        </a>
        <Link
          to={menuPath}
          className="inline-flex items-center rounded-lg bg-white px-2.5 py-1 font-semibold text-brand border border-brand/20 hover:bg-brand-soft"
        >
          Xem thực đơn →
        </Link>
      </div>
    </div>
  );
}
