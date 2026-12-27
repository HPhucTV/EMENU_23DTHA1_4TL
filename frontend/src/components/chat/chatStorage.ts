import type { ChatDishCard } from '../../types/chat';
import type { DraftSelectedDish } from '../../types/menu';
import type { ReservationCartResponse } from '../../types/reservations';

export const CHAT_SESSION_STORAGE_KEY = 'emenu_chat_session_id_v1';
export const DRAFT_DISHES_STORAGE_KEY = 'emenu_draft_dishes_v1';
export const DRAFT_DISHES_UPDATED_EVENT = 'emenu:draft-dishes-updated';
export const RESERVATION_CART_UPDATED_EVENT = 'emenu:reservation-cart-updated';
export const MAX_DISH_QUANTITY = 20;

export function readStoredSessionId(): string | null {
  if (typeof window === 'undefined') {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(CHAT_SESSION_STORAGE_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

export function writeStoredSessionId(sessionId: string | null): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    if (sessionId) {
      window.localStorage.setItem(CHAT_SESSION_STORAGE_KEY, sessionId);
    } else {
      window.localStorage.removeItem(CHAT_SESSION_STORAGE_KEY);
    }
  } catch {
    // Bỏ qua nếu trình duyệt chặn storage
  }
}

export function readDraftQuantities(): Record<number, number> {
  if (typeof window === 'undefined') {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(DRAFT_DISHES_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as DraftSelectedDish[];
    if (!Array.isArray(parsed)) return {};
    const map: Record<number, number> = {};
    for (const entry of parsed) {
      if (entry?.dish?.id && typeof entry.quantity === 'number') {
        map[entry.dish.id] = entry.quantity;
      }
    }
    return map;
  } catch {
    return {};
  }
}

export function addDishCardToDraftTray(
  card: ChatDishCard,
  maxQuantity: number = MAX_DISH_QUANTITY,
): { quantity: number; reachedMax: boolean } {
  if (typeof window === 'undefined') {
    return { quantity: 1, reachedMax: false };
  }
  let entries: DraftSelectedDish[] = [];
  try {
    const raw = window.localStorage.getItem(DRAFT_DISHES_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as DraftSelectedDish[];
      if (Array.isArray(parsed)) {
        entries = parsed;
      }
    }
  } catch {
    entries = [];
  }

  let nextQuantity = 1;
  let reachedMax = false;
  const existingIdx = entries.findIndex((item) => item?.dish?.id === card.id);
  if (existingIdx >= 0) {
    const currentQty = entries[existingIdx].quantity || 0;
    if (currentQty >= maxQuantity) {
      return { quantity: currentQty, reachedMax: true };
    }
    nextQuantity = Math.min(maxQuantity, currentQty + 1);
    reachedMax = nextQuantity >= maxQuantity;
    entries[existingIdx] = {
      ...entries[existingIdx],
      quantity: nextQuantity,
    };
  } else {
    entries.push({
      dish: {
        id: card.id,
        code: card.code,
        category_id: 0,
        category_name: card.category,
        name: card.name,
        description: null,
        price_vnd: card.price,
        price_formatted: card.price_formatted,
        currency: 'VND',
        image_url: card.image_url,
        tags: card.tags,
        status: 'available',
        status_label: 'Đang bán',
        can_add_to_order: true,
      },
      quantity: 1,
    });
  }

  try {
    window.localStorage.setItem(
      DRAFT_DISHES_STORAGE_KEY,
      JSON.stringify(entries),
    );
    window.dispatchEvent(new CustomEvent(DRAFT_DISHES_UPDATED_EVENT));
  } catch {
    // Bỏ qua nếu trình duyệt chặn storage
  }
  return { quantity: nextQuantity, reachedMax };
}

export function dispatchReservationCartUpdated(
  cart: ReservationCartResponse,
): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.dispatchEvent(
      new CustomEvent<ReservationCartResponse>(RESERVATION_CART_UPDATED_EVENT, {
        detail: cart,
      }),
    );
  } catch {
    // Bỏ qua nếu môi trường không hỗ trợ CustomEvent
  }
}

export function extractReservationIdFromLocation(
  pathname: string,
  search: string,
): number | null {
  try {
    const params = new URLSearchParams(search);
    const fromQuery = params.get('reservation_id');
    if (fromQuery) {
      const parsed = Number(fromQuery);
      if (Number.isInteger(parsed) && parsed >= 1) {
        return parsed;
      }
    }
  } catch {
    // Bỏ qua nếu query không hợp lệ
  }

  const confirmMatch = pathname.match(/^\/booking\/(\d+)\/confirm\/?$/);
  if (confirmMatch) {
    const parsed = Number(confirmMatch[1]);
    if (Number.isInteger(parsed) && parsed >= 1) {
      return parsed;
    }
  }
  return null;
}

export function isHoldStillActive(
  holdExpiresAt: string | null,
  fallbackSeconds: number,
): boolean {
  if (holdExpiresAt) {
    const ms = Date.parse(holdExpiresAt);
    if (!Number.isNaN(ms)) {
      return ms > Date.now();
    }
  }
  return fallbackSeconds > 0;
}
