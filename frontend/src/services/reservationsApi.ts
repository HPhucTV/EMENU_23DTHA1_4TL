import axios from 'axios';
import { httpClient } from '../lib/http';
import type {
  AvailabilitySuggestions,
  AvailableTableItem,
} from '../types/availability';
import type {
  OpsCancelReservationPayload,
  OpsCancelReservationResponse,
  OpsOverdueCheckinListResponse,
  OpsReassignOptionsResponse,
  OpsReassignReservationPayload,
  OpsReassignReservationResponse,
  OpsReservationActionResponse,
  OpsReservationFilterParams,
  OpsReservationFullDetailResponse,
  OpsReservationListResponse,
  OpsStatusActionPayload,
  PreorderConfirmPayload,
  ReservationActionResponse,
  ReservationCancelPayload,
  ReservationCancelPreviewResponse,
  ReservationCancelResponse,
  ReservationCartResponse,
  ReservationConflictPayload,
  ReservationDetail,
  ReservationHoldCreatePayload,
  ReservationItemAddPayload,
  ReservationItemUpdatePayload,
  ReservationListResponse,
  ReservationNotificationListResponse,
  ReservationPreDepositSummaryResponse,
  ReservationStatus,
} from '../types/reservations';

export async function createReservationHold(
  payload: ReservationHoldCreatePayload,
): Promise<ReservationActionResponse> {
  const response = await httpClient.post<ReservationActionResponse>(
    '/api/v1/reservations',
    payload,
  );
  return response.data;
}

export async function fetchReservationDetail(
  reservationId: number,
): Promise<ReservationDetail> {
  const response = await httpClient.get<ReservationDetail>(
    `/api/v1/reservations/${reservationId}`,
  );
  return response.data;
}

export async function fetchMyReservations(
  status?: ReservationStatus,
): Promise<ReservationListResponse> {
  const response = await httpClient.get<ReservationListResponse>(
    '/api/v1/reservations/me',
    {
      params: status ? { status } : undefined,
    },
  );
  return response.data;
}

export async function fetchReservationCart(
  reservationId: number,
): Promise<ReservationCartResponse> {
  const response = await httpClient.get<ReservationCartResponse>(
    `/api/v1/reservations/${reservationId}/items`,
  );
  return response.data;
}

export async function addReservationCartItem(
  reservationId: number,
  payload: ReservationItemAddPayload,
): Promise<ReservationCartResponse> {
  const response = await httpClient.post<ReservationCartResponse>(
    `/api/v1/reservations/${reservationId}/items`,
    payload,
  );
  return response.data;
}

export async function updateReservationCartItem(
  reservationId: number,
  itemId: number,
  payload: ReservationItemUpdatePayload,
): Promise<ReservationCartResponse> {
  const response = await httpClient.patch<ReservationCartResponse>(
    `/api/v1/reservations/${reservationId}/items/${itemId}`,
    payload,
  );
  return response.data;
}

export async function deleteReservationCartItem(
  reservationId: number,
  itemId: number,
): Promise<ReservationCartResponse> {
  const response = await httpClient.delete<ReservationCartResponse>(
    `/api/v1/reservations/${reservationId}/items/${itemId}`,
  );
  return response.data;
}

export async function fetchReservationPreDepositSummary(
  reservationId: number,
): Promise<ReservationPreDepositSummaryResponse> {
  const response = await httpClient.get<ReservationPreDepositSummaryResponse>(
    `/api/v1/reservations/${reservationId}/summary`,
  );
  return response.data;
}

export async function confirmReservationPreorder(
  reservationId: number,
  payload: PreorderConfirmPayload = {},
): Promise<ReservationPreDepositSummaryResponse> {
  const response = await httpClient.post<ReservationPreDepositSummaryResponse>(
    `/api/v1/reservations/${reservationId}/confirm-preorder`,
    payload,
  );
  return response.data;
}

export async function fetchReservationCancelPreview(
  reservationId: number,
): Promise<ReservationCancelPreviewResponse> {
  const response = await httpClient.get<ReservationCancelPreviewResponse>(
    `/api/v1/reservations/${reservationId}/cancel-preview`,
  );
  return response.data;
}

export async function cancelReservation(
  reservationId: number,
  payload: ReservationCancelPayload = {},
): Promise<ReservationCancelResponse> {
  const response = await httpClient.post<ReservationCancelResponse>(
    `/api/v1/reservations/${reservationId}/cancel`,
    payload,
  );
  return response.data;
}

export async function fetchReservationNotifications(
  reservationId: number,
): Promise<ReservationNotificationListResponse> {
  const response = await httpClient.get<ReservationNotificationListResponse>(
    `/api/v1/reservations/${reservationId}/notifications`,
  );
  return response.data;
}

export async function fetchOpsReservations(
  params: OpsReservationFilterParams = {},
): Promise<OpsReservationListResponse> {
  const queryParams: Record<string, string | number | boolean> = {};
  if (params.date) queryParams.date = params.date;
  if (params.status) queryParams.status = params.status;
  if (params.area_id !== undefined) queryParams.area_id = params.area_id;
  if (params.code && params.code.trim()) queryParams.code = params.code.trim();
  if (params.phone && params.phone.trim()) queryParams.phone = params.phone.trim();
  if (params.q && params.q.trim()) queryParams.q = params.q.trim();
  if (params.overdue_only) queryParams.overdue_only = true;
  if (params.page !== undefined) queryParams.page = params.page;
  if (params.page_size !== undefined) queryParams.page_size = params.page_size;

  const response = await httpClient.get<OpsReservationListResponse>(
    '/api/v1/reservations/ops',
    { params: queryParams },
  );
  return response.data;
}

export async function fetchOpsOverdueCheckins(
  params: { date?: string; area_id?: number } = {},
): Promise<OpsOverdueCheckinListResponse> {
  const queryParams: Record<string, string | number> = {};
  if (params.date) queryParams.date = params.date;
  if (params.area_id !== undefined) queryParams.area_id = params.area_id;

  const response = await httpClient.get<OpsOverdueCheckinListResponse>(
    '/api/v1/reservations/ops/overdue-checkins',
    { params: queryParams },
  );
  return response.data;
}

export async function fetchOpsReservationDetail(
  reservationId: number,
): Promise<OpsReservationFullDetailResponse> {
  const response = await httpClient.get<OpsReservationFullDetailResponse>(
    `/api/v1/reservations/ops/${reservationId}`,
  );
  return response.data;
}

export async function checkInOpsReservation(
  reservationId: number,
  payload: OpsStatusActionPayload = {},
): Promise<OpsReservationActionResponse> {
  const response = await httpClient.post<OpsReservationActionResponse>(
    `/api/v1/reservations/ops/${reservationId}/check-in`,
    payload,
  );
  return response.data;
}

export async function completeOpsReservation(
  reservationId: number,
  payload: OpsStatusActionPayload = {},
): Promise<OpsReservationActionResponse> {
  const response = await httpClient.post<OpsReservationActionResponse>(
    `/api/v1/reservations/ops/${reservationId}/complete`,
    payload,
  );
  return response.data;
}

export async function markOpsReservationNoShow(
  reservationId: number,
  payload: OpsStatusActionPayload = {},
): Promise<OpsReservationActionResponse> {
  const response = await httpClient.post<OpsReservationActionResponse>(
    `/api/v1/reservations/ops/${reservationId}/no-show`,
    payload,
  );
  return response.data;
}

export async function fetchOpsReassignOptions(
  reservationId: number,
  params: { date?: string; time?: string } = {},
): Promise<OpsReassignOptionsResponse> {
  const queryParams: Record<string, string> = {};
  if (params.date) queryParams.date = params.date;
  if (params.time) queryParams.time = params.time;

  const response = await httpClient.get<OpsReassignOptionsResponse>(
    `/api/v1/reservations/ops/${reservationId}/reassign-options`,
    { params: queryParams },
  );
  return response.data;
}

export async function reassignOpsReservation(
  reservationId: number,
  payload: OpsReassignReservationPayload,
): Promise<OpsReassignReservationResponse> {
  const response = await httpClient.post<OpsReassignReservationResponse>(
    `/api/v1/reservations/ops/${reservationId}/reassign`,
    payload,
  );
  return response.data;
}

export async function cancelOpsReservation(
  reservationId: number,
  payload: OpsCancelReservationPayload,
): Promise<OpsCancelReservationResponse> {
  const response = await httpClient.post<OpsCancelReservationResponse>(
    `/api/v1/reservations/ops/${reservationId}/cancel`,
    payload,
  );
  return response.data;
}

export function extractReservationConflict(
  error: unknown,
): ReservationConflictPayload | null {
  if (!axios.isAxiosError(error) || error.response?.status !== 409) {
    return null;
  }
  const rawData = error.response.data as
    | {
        code?: string;
        message?: string;
        alternative_tables?: AvailableTableItem[];
        suggestions?: AvailabilitySuggestions;
        detail?: {
          code?: string;
          message?: string;
          alternative_tables?: AvailableTableItem[];
          suggestions?: AvailabilitySuggestions;
        };
      }
    | undefined;
  const source = rawData?.detail ?? rawData;
  if (!source) {
    return null;
  }
  return {
    code: source.code,
    message:
      source.message ||
      'Bàn hoặc khung giờ bạn chọn vừa có người khác giữ chỗ. Vui lòng chọn gợi ý thay thế.',
    alternative_tables: source.alternative_tables ?? [],
    suggestions: source.suggestions ?? null,
  };
}
