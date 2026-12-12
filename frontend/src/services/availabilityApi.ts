import { httpClient } from '../lib/http';
import type {
  AvailabilityCheckResponse,
  AvailabilityQueryParams,
} from '../types/availability';
import type { AreaListResponse } from '../types/tables';

export async function fetchPublicAreas(): Promise<AreaListResponse> {
  const { data } = await httpClient.get<AreaListResponse>(
    '/api/v1/tables/public/areas',
  );
  return data;
}

export async function checkAvailability(
  params: AvailabilityQueryParams,
): Promise<AvailabilityCheckResponse> {
  const query: Record<string, string | number> = {
    date: params.date,
    guests: params.guests,
  };
  if (params.time && params.time.trim()) {
    query.time = params.time.trim();
  }
  if (typeof params.area_id === 'number') {
    query.area_id = params.area_id;
  }

  const { data } = await httpClient.get<AvailabilityCheckResponse>(
    '/api/v1/availability',
    { params: query },
  );
  return data;
}
