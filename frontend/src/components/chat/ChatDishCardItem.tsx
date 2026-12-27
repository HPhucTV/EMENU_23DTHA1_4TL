import { useState } from 'react';
import { Link } from 'react-router-dom';
import { resolveMenuImageUrl } from '../../services/menuApi';
import type { ChatDishCard } from '../../types/chat';

export interface ChatDishCardItemProps {
  card: ChatDishCard;
  addedQuantity: number;
  maxQuantity: number;
  attachedReservationId: number | null;
  attachedReservationCode: string | null;
  isAdding: boolean;
  isLocked: boolean;
  errorMessage: string | null;
  onAddDish: (card: ChatDishCard) => void;
}

export function ChatDishCardItem({
  card,
  addedQuantity,
  maxQuantity,
  attachedReservationId,
  attachedReservationCode,
  isAdding,
  isLocked,
  errorMessage,
  onAddDish,
}: ChatDishCardItemProps) {
  const [imageFailed, setImageFailed] = useState(false);
  const imageUrl = imageFailed ? null : resolveMenuImageUrl(card.image_url);
  const reachedMax = addedQuantity >= maxQuantity;
  const menuLink =
    attachedReservationId !== null
      ? `/menu?reservation_id=${attachedReservationId}`
      : '/menu';

  const buttonLabel = isAdding
    ? 'Đang thêm...'
    : addedQuantity > 0
      ? `Đã thêm (${addedQuantity})`
      : '+ Thêm vào đơn';

  return (
    <div
      data-testid={`chat-dish-card-${card.id}`}
      className="rounded-xl border border-stone-200 bg-cream-subtle/60 p-2.5 space-y-2"
    >
      <div className="flex items-center gap-2.5">
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={card.name}
            onError={() => setImageFailed(true)}
            className="h-14 w-14 rounded-lg object-cover shrink-0 border border-stone-200"
          />
        ) : (
          <div className="h-14 w-14 rounded-lg bg-brand-soft text-brand flex items-center justify-center text-xs font-serif font-semibold shrink-0">
            VP
          </div>
        )}

        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold text-stone-900 line-clamp-2 leading-snug">
            {card.name}
          </p>
          <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-semibold text-brand">
              {card.price_formatted}
            </span>
            <span className="text-[10px] text-emerald-700 font-medium">
              • Đang bán
            </span>
          </div>
          {card.tags.length > 0 && (
            <p className="text-[10px] text-stone-500 truncate mt-0.5">
              {card.tags.join(' • ')}
            </p>
          )}
        </div>

        <div className="flex flex-col items-end gap-1 shrink-0">
          <button
            type="button"
            data-testid={`chat-dish-add-btn-${card.id}`}
            disabled={isAdding || isLocked || reachedMax}
            onClick={() => onAddDish(card)}
            className="rounded-lg bg-brand px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-brand-dark transition-colors disabled:opacity-50"
          >
            {buttonLabel}
          </button>
          {addedQuantity > 0 && (
            <Link
              to={menuLink}
              className="text-[10px] font-medium text-brand hover:underline"
            >
              {attachedReservationCode ? 'Xem giỏ đơn →' : 'Mở Thực đơn →'}
            </Link>
          )}
        </div>
      </div>

      {errorMessage && (
        <p
          role="alert"
          data-testid={`chat-dish-error-${card.id}`}
          className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700"
        >
          {errorMessage}
        </p>
      )}
    </div>
  );
}
