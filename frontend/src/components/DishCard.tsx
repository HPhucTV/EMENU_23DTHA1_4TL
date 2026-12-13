import { useState } from 'react';
import { formatVND } from '../lib/formatters';
import { resolveMenuImageUrl } from '../services/menuApi';
import type { PublicDishItem } from '../types/menu';

interface DishCardProps {
  dish: PublicDishItem;
  quantity: number;
  maxQuantity?: number;
  editLocked?: boolean;
  onAdd: (dish: PublicDishItem) => void;
  onDecrease: (dishId: number) => void;
  onViewDetail: (dish: PublicDishItem) => void;
}

export function DishCard({
  dish,
  quantity,
  maxQuantity = 20,
  editLocked = false,
  onAdd,
  onDecrease,
  onViewDetail,
}: DishCardProps) {
  const [imageError, setImageError] = useState(false);
  const isOutOfStock = !dish.can_add_to_order || dish.status === 'out_of_stock';
  const resolvedImageUrl = resolveMenuImageUrl(dish.image_url);
  const hasValidImage = Boolean(resolvedImageUrl) && !imageError;

  return (
    <article
      className={`group flex flex-col overflow-hidden rounded-2xl border bg-white transition-all ${
        isOutOfStock
          ? 'border-stone-200/80 bg-stone-50/60'
          : 'border-stone-200/80 shadow-sm hover:border-brand/30 hover:shadow-md'
      }`}
      data-testid={`dish-card-${dish.id}`}
    >
      {/* Khu vực hình ảnh món */}
      <button
        type="button"
        onClick={() => onViewDetail(dish)}
        className="relative aspect-[16/10] w-full overflow-hidden bg-brand-soft text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-brand"
        aria-label={`Xem chi tiết món ${dish.name}`}
      >
        {hasValidImage ? (
          <img
            src={resolvedImageUrl ?? undefined}
            alt={dish.name}
            loading="lazy"
            onError={() => setImageError(true)}
            className={`h-full w-full object-cover transition-transform duration-500 ${
              isOutOfStock
                ? 'grayscale-[35%] opacity-75'
                : 'group-hover:scale-[1.03]'
            }`}
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-brand-soft via-cream to-brand-muted/70 px-4 text-center">
            <span className="font-serif text-xl font-semibold text-brand">
              Vườn Phố
            </span>
            <span className="mt-1 text-xs text-stone-500">
              {dish.category_name}
            </span>
          </div>
        )}

        {/* Nhãn Tạm hết nổi bật cho món out_of_stock (FR-02 / US-09) */}
        {isOutOfStock && (
          <div className="absolute inset-0 flex items-start justify-end bg-stone-900/20 p-3">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300/80 bg-hold-bg px-3 py-1 text-xs font-semibold text-hold-text shadow-sm">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-600" />
              Tạm hết
            </span>
          </div>
        )}

        {/* Nhãn nổi bật đầu tiên nếu món đang bán */}
        {!isOutOfStock && dish.tags.length > 0 && (
          <div className="absolute left-3 top-3">
            <span className="inline-flex rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-medium text-brand backdrop-blur-sm shadow-sm">
              {dish.tags[0]}
            </span>
          </div>
        )}
      </button>

      {/* Nội dung mô tả, giá VNĐ & hành động thêm vào đơn */}
      <div className="flex flex-1 flex-col p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-stone-500">
            {dish.category_name}
          </span>
          {dish.code && (
            <span className="text-[11px] text-stone-400">{dish.code}</span>
          )}
        </div>

        <button
          type="button"
          onClick={() => onViewDetail(dish)}
          className="mt-1 text-left focus:outline-none"
        >
          <h3
            className={`font-serif text-xl font-semibold leading-snug transition-colors ${
              isOutOfStock
                ? 'text-stone-500'
                : 'text-stone-900 group-hover:text-brand'
            }`}
          >
            {dish.name}
          </h3>
        </button>

        <p className="mt-1.5 line-clamp-2 text-sm leading-relaxed text-stone-600">
          {dish.description || 'Món ngon truyền thống chế biến tươi mỗi ngày tại Vườn Phố.'}
        </p>

        {dish.tags.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {dish.tags.slice(0, 3).map((tag) => (
              <span
                key={tag}
                className="rounded-md bg-cream-subtle px-2 py-0.5 text-[11px] text-stone-600"
              >
                {tag}
              </span>
            ))}
          </div>
        )}

        <div className="mt-auto flex items-center justify-between gap-3 pt-4">
          <div>
            <p
              className={`text-base font-semibold sm:text-lg ${
                isOutOfStock ? 'text-stone-400 line-through' : 'text-stone-900'
              }`}
            >
              {formatVND(dish.price_vnd)}
            </p>
          </div>

          {isOutOfStock ? (
            <button
              type="button"
              disabled
              aria-disabled="true"
              className="inline-flex cursor-not-allowed items-center rounded-lg border border-amber-200 bg-hold-bg/80 px-3 py-2 text-xs font-semibold text-hold-text opacity-90"
            >
              Tạm hết
            </button>
          ) : editLocked ? (
            <span className="inline-flex items-center rounded-lg border border-stone-200 bg-stone-100 px-3 py-2 text-xs font-medium text-stone-500">
              {quantity > 0 ? `Đã chọn ×${quantity}` : 'Đã khóa sửa món'}
            </span>
          ) : quantity > 0 ? (
            <div
              className="inline-flex items-center gap-2 rounded-lg bg-brand-soft px-2 py-1 text-sm font-semibold text-brand"
              aria-label={`Số lượng ${dish.name}`}
            >
              <button
                type="button"
                onClick={() => onDecrease(dish.id)}
                className="flex h-7 w-7 items-center justify-center rounded-md transition-colors hover:bg-white"
                aria-label={`Giảm số lượng ${dish.name}`}
              >
                −
              </button>
              <span className="min-w-[1.5rem] text-center">{quantity}</span>
              <button
                type="button"
                onClick={() => onAdd(dish)}
                disabled={quantity >= maxQuantity}
                className="flex h-7 w-7 items-center justify-center rounded-md transition-colors hover:bg-white disabled:cursor-not-allowed disabled:opacity-40"
                aria-label={`Tăng số lượng ${dish.name}`}
              >
                +
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => onAdd(dish)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-soft px-3.5 py-2 text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white sm:text-sm"
            >
              <span aria-hidden="true">+</span>
              <span>Thêm vào đơn</span>
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
