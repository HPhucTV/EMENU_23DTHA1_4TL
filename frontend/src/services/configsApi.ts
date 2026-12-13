import { httpClient } from '../lib/http';
import type {
  BusinessConfigListResponse,
  BusinessConfigUpdatePayload,
  BusinessConfigUpdateResponse,
  ConfigAuditLogListResponse,
} from '../types/configs';

export async function fetchBusinessConfigs(): Promise<BusinessConfigListResponse> {
  const response = await httpClient.get<BusinessConfigListResponse>('/api/v1/configs');
  return response.data;
}

export async function updateBusinessConfigs(
  payload: BusinessConfigUpdatePayload,
): Promise<BusinessConfigUpdateResponse> {
  const response = await httpClient.put<BusinessConfigUpdateResponse>(
    '/api/v1/configs',
    payload,
  );
  return response.data;
}

export async function resetBusinessConfigs(
  reason?: string,
): Promise<BusinessConfigUpdateResponse> {
  const response = await httpClient.post<BusinessConfigUpdateResponse>(
    '/api/v1/configs/reset-defaults',
    reason ? { reason } : {},
  );
  return response.data;
}

export async function fetchConfigAuditLogs(limit = 20): Promise<ConfigAuditLogListResponse> {
  const response = await httpClient.get<ConfigAuditLogListResponse>(
    '/api/v1/configs/audit-logs',
    { params: { limit } },
  );
  return response.data;
}
