import { httpClient } from '../lib/http';
import type {
  AreaActionResponse,
  AreaLayoutResponse,
  AreaLayoutUpdateResponse,
  AreaListResponse,
  AreaPayload,
  TableActionResponse,
  TableListResponse,
  TablePayload,
  TablePositionUpdate,
  TableStatusMapResponse,
} from '../types/tables';

export async function fetchAreas(
  includeInactive = true,
): Promise<AreaListResponse> {
  const { data } = await httpClient.get<AreaListResponse>('/api/v1/tables/areas', {
    params: { include_inactive: includeInactive },
  });
  return data;
}

export async function createArea(
  payload: AreaPayload,
): Promise<AreaActionResponse> {
  const { data } = await httpClient.post<AreaActionResponse>(
    '/api/v1/tables/areas',
    payload,
  );
  return data;
}

export async function updateArea(
  areaId: number,
  payload: Partial<AreaPayload>,
): Promise<AreaActionResponse> {
  const { data } = await httpClient.patch<AreaActionResponse>(
    `/api/v1/tables/areas/${areaId}`,
    payload,
  );
  return data;
}

export async function deactivateArea(
  areaId: number,
): Promise<AreaActionResponse> {
  const { data } = await httpClient.delete<AreaActionResponse>(
    `/api/v1/tables/areas/${areaId}`,
  );
  return data;
}

export async function fetchTables(params?: {
  area_id?: number;
  status_filter?: string;
  can_combine?: boolean;
  q?: string;
  include_deleted?: boolean;
}): Promise<TableListResponse> {
  const { data } = await httpClient.get<TableListResponse>('/api/v1/tables', {
    params,
  });
  return data;
}

export async function createTable(
  payload: TablePayload,
): Promise<TableActionResponse> {
  const { data } = await httpClient.post<TableActionResponse>(
    '/api/v1/tables',
    payload,
  );
  return data;
}

export async function updateTable(
  tableId: number,
  payload: Partial<TablePayload>,
): Promise<TableActionResponse> {
  const { data } = await httpClient.patch<TableActionResponse>(
    `/api/v1/tables/${tableId}`,
    payload,
  );
  return data;
}

export async function softDeleteTable(
  tableId: number,
): Promise<TableActionResponse> {
  const { data } = await httpClient.delete<TableActionResponse>(
    `/api/v1/tables/${tableId}`,
  );
  return data;
}

export async function restoreTable(
  tableId: number,
): Promise<TableActionResponse> {
  const { data } = await httpClient.patch<TableActionResponse>(
    `/api/v1/tables/${tableId}/restore`,
  );
  return data;
}

export async function fetchAreaLayout(
  areaId: number,
): Promise<AreaLayoutResponse> {
  const { data } = await httpClient.get<AreaLayoutResponse>(
    `/api/v1/tables/areas/${areaId}/layout`,
  );
  return data;
}

export async function fetchTableStatusMap(params: {
  date?: string;
  time?: string;
  area_id?: number;
}): Promise<TableStatusMapResponse> {
  const { data } = await httpClient.get<TableStatusMapResponse>(
    '/api/v1/tables/status-map',
    { params },
  );
  return data;
}

export async function updateAreaLayout(
  areaId: number,
  positions: TablePositionUpdate[],
): Promise<AreaLayoutUpdateResponse> {
  const { data } = await httpClient.put<AreaLayoutUpdateResponse>(
    `/api/v1/tables/areas/${areaId}/layout`,
    { positions },
  );
  return data;
}
