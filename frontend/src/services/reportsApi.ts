import { httpClient } from '../lib/http';
import type {
  OperationalReportFilterParams,
  OperationalReportResponse,
} from '../types/reports';

export async function fetchOperationalReport(
  params: OperationalReportFilterParams = {},
): Promise<OperationalReportResponse> {
  const queryParams: Record<string, string | number> = {};
  if (params.date_from) queryParams.date_from = params.date_from;
  if (params.date_to) queryParams.date_to = params.date_to;
  if (params.group_by) queryParams.group_by = params.group_by;
  if (params.area_id !== undefined) queryParams.area_id = params.area_id;
  if (params.source) queryParams.source = params.source;

  const response = await httpClient.get<OperationalReportResponse>(
    '/api/v1/reports/overview',
    { params: queryParams },
  );
  return response.data;
}
