import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { ENV } from '../config/env';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import { fetchOperationalReport } from '../services/reportsApi';
import { fetchAreas } from '../services/tablesApi';
import type {
  OperationalReportFilterParams,
  ReportGroupBy,
  ReportPeriodSeriesItem,
  ReportStatusBreakdownItem,
} from '../types/reports';
import type { ReservationSource, ReservationStatus } from '../types/reservations';

const MAX_RANGE_DAYS = 365;

const STATUS_COLORS: Record<ReservationStatus, string> = {
  completed: '#1E4332',
  confirmed: '#059669',
  checked_in: '#0284C7',
  pending_deposit: '#D97706',
  cancelled: '#E11D48',
  no_show: '#EA580C',
  expired: '#9CA3AF',
};

const STATUS_BADGE_CLASSES: Record<ReservationStatus, string> = {
  completed: 'bg-brand-soft text-brand border border-brand/20',
  confirmed: 'bg-emerald-50 text-emerald-800 border border-emerald-200',
  checked_in: 'bg-sky-50 text-sky-800 border border-sky-200',
  pending_deposit: 'bg-amber-50 text-amber-800 border border-amber-200',
  cancelled: 'bg-rose-50 text-rose-700 border border-rose-200',
  no_show: 'bg-orange-50 text-orange-800 border border-orange-200',
  expired: 'bg-stone-100 text-stone-600 border border-stone-200',
};

function getTodayGMT7Ymd(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: ENV.TIMEZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === 'year')?.value ?? '2026';
  const m = parts.find((p) => p.type === 'month')?.value ?? '12';
  const d = parts.find((p) => p.type === 'day')?.value ?? '30';
  return `${y}-${m}-${d}`;
}

function shiftYmdDays(ymd: string, deltaDays: number): string {
  const [y, m, d] = ymd.split('-').map(Number);
  const utc = new Date(Date.UTC(y, m - 1, d + deltaDays));
  const yy = utc.getUTCFullYear();
  const mm = String(utc.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(utc.getUTCDate()).padStart(2, '0');
  return `${yy}-${mm}-${dd}`;
}

function diffYmdDays(fromYmd: string, toYmd: string): number {
  const [y1, m1, d1] = fromYmd.split('-').map(Number);
  const [y2, m2, d2] = toYmd.split('-').map(Number);
  const t1 = Date.UTC(y1, m1 - 1, d1);
  const t2 = Date.UTC(y2, m2 - 1, d2);
  return Math.round((t2 - t1) / 86_400_000);
}

function formatYmdVi(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatCompactVndAxis(amount: number): string {
  if (amount >= 1_000_000) {
    const m = amount / 1_000_000;
    return `${Number.isInteger(m) ? m : m.toFixed(1)}tr`;
  }
  if (amount >= 1_000) {
    return `${Math.round(amount / 1_000)}k`;
  }
  return `${amount}`;
}

function StatusDonutChart({
  items,
  total,
}: {
  items: ReportStatusBreakdownItem[];
  total: number;
}) {
  const radius = 64;
  const strokeWidth = 22;
  const circumference = 2 * Math.PI * radius;

  const nonZeroItems = items.filter((item) => item.count > 0);
  let cumulativeFraction = 0;

  return (
    <div
      data-testid="chart-status-donut"
      className="flex flex-col items-center gap-6 sm:flex-row sm:items-center"
    >
      <div className="relative h-44 w-44 shrink-0">
        <svg
          viewBox="0 0 180 180"
          role="img"
          aria-label={`Biểu đồ tròn phân bổ ${total} đơn đặt chỗ theo trạng thái`}
          className="h-full w-full -rotate-90"
        >
          <circle
            cx="90"
            cy="90"
            r={radius}
            fill="none"
            stroke="#F1EFEA"
            strokeWidth={strokeWidth}
          />
          {total > 0 &&
            nonZeroItems.map((item) => {
              const fraction = item.count / total;
              const dashLength = fraction * circumference;
              const dashOffset = -cumulativeFraction * circumference;
              cumulativeFraction += fraction;
              return (
                <circle
                  key={item.status}
                  cx="90"
                  cy="90"
                  r={radius}
                  fill="none"
                  stroke={STATUS_COLORS[item.status]}
                  strokeWidth={strokeWidth}
                  strokeDasharray={`${dashLength} ${circumference}`}
                  strokeDashoffset={dashOffset}
                >
                  <title>
                    {item.status_label}: {item.count} đơn ({item.percentage}%)
                  </title>
                </circle>
              );
            })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-serif text-3xl font-semibold text-brand">
            {total}
          </span>
          <span className="text-[11px] font-medium text-stone-500">
            Tổng đơn
          </span>
        </div>
      </div>

      <div className="w-full flex-1 space-y-2.5">
        {items.map((item) => (
          <div key={item.status} className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <span
                  aria-hidden="true"
                  className="inline-block h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: STATUS_COLORS[item.status] }}
                />
                <span className="font-medium text-stone-800">
                  {item.status_label}
                </span>
              </div>
              <span className="font-semibold text-stone-900 tabular-nums">
                {item.count} đơn ({item.percentage}%)
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-stone-100">
              <div
                className="h-full rounded-full transition-all"
                style={{
                  width: `${Math.min(100, item.percentage)}%`,
                  backgroundColor: STATUS_COLORS[item.status],
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function DepositRevenueBarChart({
  series,
}: {
  series: ReportPeriodSeriesItem[];
}) {
  const maxVal = Math.max(
    1,
    ...series.map((row) =>
      Math.max(row.deposit_collected_vnd, row.refund_total_vnd),
    ),
  );
  const svgHeight = 220;
  const padTop = 16;
  const padBottom = 38;
  const padLeft = 48;
  const padRight = 14;
  const plotHeight = svgHeight - padTop - padBottom;
  const slotWidth = Math.max(32, Math.min(64, Math.floor(560 / Math.max(1, series.length))));
  const svgWidth = Math.max(340, padLeft + padRight + series.length * slotWidth);
  const barWidth = Math.max(8, Math.min(18, Math.floor((slotWidth - 10) / 2)));
  const labelEvery = series.length > 14 ? Math.ceil(series.length / 10) : 1;

  const gridTicks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div data-testid="chart-deposit-revenue" className="space-y-3">
      <div className="flex flex-wrap items-center gap-4 text-xs text-stone-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-brand" />
          Tiền cọc đã thu (VNĐ)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
          Hoàn cọc (VNĐ)
        </span>
      </div>

      <div className="overflow-x-auto pb-1">
        <svg
          width={svgWidth}
          height={svgHeight}
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          role="img"
          aria-label="Biểu đồ doanh thu tiền cọc và hoàn cọc theo thời gian"
          className="min-w-full"
        >
          {gridTicks.map((tick) => {
            const y = padTop + plotHeight * (1 - tick);
            const val = Math.round(maxVal * tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={svgWidth - padRight}
                  y2={y}
                  stroke="#E7E5E4"
                  strokeDasharray={tick === 0 ? undefined : '3 3'}
                />
                <text
                  x={padLeft - 6}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="10"
                  fill="#78716C"
                >
                  {formatCompactVndAxis(val)}
                </text>
              </g>
            );
          })}

          {series.map((row, idx) => {
            const cx = padLeft + idx * slotWidth + slotWidth / 2;
            const depH = (row.deposit_collected_vnd / maxVal) * plotHeight;
            const refH = (row.refund_total_vnd / maxVal) * plotHeight;
            const showLabel =
              idx % labelEvery === 0 || idx === series.length - 1;
            return (
              <g key={row.period_key}>
                <rect
                  x={cx - barWidth - 1.5}
                  y={padTop + plotHeight - depH}
                  width={barWidth}
                  height={Math.max(depH > 0 ? 2 : 0, depH)}
                  rx={3}
                  fill="#1E4332"
                >
                  <title>
                    {row.period_label} — Thu cọc:{' '}
                    {formatVND(row.deposit_collected_vnd)}
                  </title>
                </rect>
                <rect
                  x={cx + 1.5}
                  y={padTop + plotHeight - refH}
                  width={barWidth}
                  height={Math.max(refH > 0 ? 2 : 0, refH)}
                  rx={3}
                  fill="#E11D48"
                >
                  <title>
                    {row.period_label} — Hoàn cọc:{' '}
                    {formatVND(row.refund_total_vnd)}
                  </title>
                </rect>
                {showLabel && (
                  <text
                    x={cx}
                    y={svgHeight - 14}
                    textAnchor="middle"
                    fontSize="10"
                    fill="#57534E"
                  >
                    {row.period_label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function ReservationTrendBarChart({
  series,
}: {
  series: ReportPeriodSeriesItem[];
}) {
  const maxCount = Math.max(
    1,
    ...series.map((row) => row.total_reservations),
  );
  const svgHeight = 220;
  const padTop = 16;
  const padBottom = 38;
  const padLeft = 36;
  const padRight = 14;
  const plotHeight = svgHeight - padTop - padBottom;
  const slotWidth = Math.max(30, Math.min(60, Math.floor(560 / Math.max(1, series.length))));
  const svgWidth = Math.max(340, padLeft + padRight + series.length * slotWidth);
  const barWidth = Math.max(12, Math.min(26, slotWidth - 12));
  const labelEvery = series.length > 14 ? Math.ceil(series.length / 10) : 1;

  const yTicks = Array.from(
    new Set([0, Math.ceil(maxCount / 2), maxCount]),
  ).sort((a, b) => a - b);

  return (
    <div data-testid="chart-reservation-trend" className="space-y-3">
      <div className="flex flex-wrap items-center gap-4 text-xs text-stone-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-brand" />
          Hoàn thành
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
          Xác nhận / Đã đến / Chờ
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
          Đã hủy
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-orange-500" />
          Không đến
        </span>
      </div>

      <div className="overflow-x-auto pb-1">
        <svg
          width={svgWidth}
          height={svgHeight}
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          role="img"
          aria-label="Biểu đồ xu hướng số lượng đơn đặt chỗ theo kỳ"
          className="min-w-full"
        >
          {yTicks.map((val) => {
            const y = padTop + plotHeight * (1 - val / maxCount);
            return (
              <g key={val}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={svgWidth - padRight}
                  y2={y}
                  stroke="#E7E5E4"
                  strokeDasharray={val === 0 ? undefined : '3 3'}
                />
                <text
                  x={padLeft - 6}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="10"
                  fill="#78716C"
                >
                  {val}
                </text>
              </g>
            );
          })}

          {series.map((row, idx) => {
            const x = padLeft + idx * slotWidth + (slotWidth - barWidth) / 2;
            const cx = padLeft + idx * slotWidth + slotWidth / 2;
            const otherActive =
              row.confirmed_count +
              row.checked_in_count +
              row.pending_deposit_count +
              row.expired_count;

            const segments = [
              { count: row.completed_count, fill: '#1E4332' },
              { count: otherActive, fill: '#10B981' },
              { count: row.cancelled_count, fill: '#E11D48' },
              { count: row.no_show_count, fill: '#EA580C' },
            ];

            let currentBottom = padTop + plotHeight;
            const showLabel =
              idx % labelEvery === 0 || idx === series.length - 1;

            return (
              <g key={row.period_key}>
                {segments.map((seg, sIdx) => {
                  if (seg.count <= 0) return null;
                  const segH = (seg.count / maxCount) * plotHeight;
                  const y = currentBottom - segH;
                  currentBottom = y;
                  return (
                    <rect
                      key={sIdx}
                      x={x}
                      y={y}
                      width={barWidth}
                      height={segH}
                      fill={seg.fill}
                    >
                      <title>
                        {row.period_label}: {row.total_reservations} đơn (Hoàn
                        thành: {row.completed_count}, Hủy: {row.cancelled_count}
                        , Không đến: {row.no_show_count}, Ngoài giờ:{' '}
                        {row.off_hours_count})
                      </title>
                    </rect>
                  );
                })}
                {showLabel && (
                  <text
                    x={cx}
                    y={svgHeight - 14}
                    textAnchor="middle"
                    fontSize="10"
                    fill="#57534E"
                  >
                    {row.period_label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const todayYmd = useMemo(() => getTodayGMT7Ymd(), []);
  const defaultFromYmd = useMemo(() => shiftYmdDays(todayYmd, -29), [todayYmd]);

  const [dateFrom, setDateFrom] = useState<string>(defaultFromYmd);
  const [dateTo, setDateTo] = useState<string>(todayYmd);
  const [groupBy, setGroupBy] = useState<'' | ReportGroupBy>('');
  const [areaId, setAreaId] = useState<string>('');
  const [source, setSource] = useState<'' | ReservationSource>('');
  const [onlyActivePeriods, setOnlyActivePeriods] = useState<boolean>(true);

  const rangeValidationError = useMemo(() => {
    if (!dateFrom || !dateTo) {
      return 'Vui lòng chọn đầy đủ ngày bắt đầu và ngày kết thúc.';
    }
    const diff = diffYmdDays(dateFrom, dateTo);
    if (diff < 0) {
      return 'Ngày bắt đầu không được lớn hơn ngày kết thúc.';
    }
    if (diff > MAX_RANGE_DAYS) {
      return 'Khoảng thời gian báo cáo tối đa là 1 năm (365 ngày). Vui lòng thu hẹp khoảng thời gian.';
    }
    return null;
  }, [dateFrom, dateTo]);

  const filterParams: OperationalReportFilterParams = useMemo(
    () => ({
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      group_by: groupBy || undefined,
      area_id: areaId ? Number(areaId) : undefined,
      source: source || undefined,
    }),
    [dateFrom, dateTo, groupBy, areaId, source],
  );

  const areasQuery = useQuery({
    queryKey: ['reports-areas-list'],
    queryFn: () => fetchAreas(false),
  });

  const reportQuery = useQuery({
    queryKey: ['ops-operational-report', filterParams],
    queryFn: () => fetchOperationalReport(filterParams),
    enabled: rangeValidationError === null,
    retry: 0,
  });

  const applyPreset = (preset: '7d' | '30d' | 'month' | 'quarter') => {
    if (preset === '7d') {
      setDateFrom(shiftYmdDays(todayYmd, -6));
      setDateTo(todayYmd);
      return;
    }
    if (preset === '30d') {
      setDateFrom(shiftYmdDays(todayYmd, -29));
      setDateTo(todayYmd);
      return;
    }
    const [y, m] = todayYmd.split('-').map(Number);
    if (preset === 'month') {
      const mm = String(m).padStart(2, '0');
      setDateFrom(`${y}-${mm}-01`);
      setDateTo(todayYmd);
      return;
    }
    const qStartMonth = Math.floor((m - 1) / 3) * 3 + 1;
    setDateFrom(`${y}-${String(qStartMonth).padStart(2, '0')}-01`);
    setDateTo(todayYmd);
  };

  const handleResetFilters = () => {
    setDateFrom(defaultFromYmd);
    setDateTo(todayYmd);
    setGroupBy('');
    setAreaId('');
    setSource('');
  };

  const areas = areasQuery.data?.items ?? [];
  const report = reportQuery.data ?? null;
  const visiblePeriodRows = useMemo(() => {
    if (!report) return [];
    if (!onlyActivePeriods) return report.time_series;
    const nonZero = report.time_series.filter(
      (row) =>
        row.total_reservations > 0 ||
        row.deposit_collected_vnd > 0 ||
        row.refund_total_vnd > 0,
    );
    return nonZero.length > 0 ? nonZero : report.time_series;
  }, [report, onlyActivePeriods]);

  return (
    <div className="space-y-6">
      {/* Tiêu đề & nút làm mới */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <span className="inline-flex items-center rounded-full bg-brand-soft px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-brand">
            Chỉ Quản lý • FR-12 (GMT+7)
          </span>
          <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-brand sm:text-4xl">
            Báo cáo thống kê vận hành
          </h1>
          <p className="mt-1.5 text-sm text-stone-600">
            Theo dõi số đơn theo trạng thái, tỷ lệ hủy/không đến, doanh thu cọc
            và đơn đặt ngoài giờ làm việc.
          </p>
        </div>

        <button
          type="button"
          disabled={rangeValidationError !== null || reportQuery.isFetching}
          onClick={() => void reportQuery.refetch()}
          className="inline-flex items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-700 hover:border-brand hover:text-brand transition-colors disabled:opacity-50"
        >
          {reportQuery.isFetching ? 'Đang tải...' : 'Làm mới dữ liệu'}
        </button>
      </div>

      {/* Bộ lọc khoảng thời gian & khu vực/nguồn */}
      <section className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => applyPreset('7d')}
              className="rounded-xl bg-brand-soft/70 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
            >
              7 ngày qua
            </button>
            <button
              type="button"
              onClick={() => applyPreset('30d')}
              className="rounded-xl bg-brand-soft/70 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
            >
              30 ngày qua
            </button>
            <button
              type="button"
              onClick={() => applyPreset('month')}
              className="rounded-xl bg-brand-soft/70 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
            >
              Tháng này
            </button>
            <button
              type="button"
              onClick={() => applyPreset('quarter')}
              className="rounded-xl bg-brand-soft/70 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
            >
              Quý này
            </button>
          </div>

          <button
            type="button"
            onClick={handleResetFilters}
            className="text-xs font-medium text-brand hover:underline"
          >
            Đặt lại bộ lọc
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label
              htmlFor="report-date-from"
              className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
            >
              Từ ngày
            </label>
            <input
              id="report-date-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="report-date-to"
              className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
            >
              Đến ngày
            </label>
            <input
              id="report-date-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="report-group-by"
              className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
            >
              Nhóm biểu đồ
            </label>
            <select
              id="report-group-by"
              value={groupBy}
              onChange={(e) =>
                setGroupBy(e.target.value as '' | ReportGroupBy)
              }
              className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
            >
              <option value="">Tự động theo khoảng ngày</option>
              <option value="day">Theo ngày</option>
              <option value="week">Theo tuần</option>
              <option value="month">Theo tháng</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="report-area"
              className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
            >
              Khu vực
            </label>
            <select
              id="report-area"
              value={areaId}
              onChange={(e) => setAreaId(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
            >
              <option value="">Tất cả khu vực</option>
              {areas.map((area) => (
                <option key={area.id} value={String(area.id)}>
                  {area.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="report-source"
              className="block text-[11px] font-semibold uppercase tracking-wider text-stone-500 mb-1"
            >
              Nguồn đặt chỗ
            </label>
            <select
              id="report-source"
              value={source}
              onChange={(e) =>
                setSource(e.target.value as '' | ReservationSource)
              }
              className="w-full rounded-xl border border-stone-200 bg-cream/40 px-3 py-2 text-sm text-stone-800 focus:border-brand focus:bg-white focus:outline-none"
            >
              <option value="">Tất cả nguồn</option>
              <option value="web">Website</option>
              <option value="chat">Trợ lý AI</option>
              <option value="phone">Điện thoại</option>
            </select>
          </div>
        </div>

        {rangeValidationError && (
          <div
            role="alert"
            data-testid="reports-range-error"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            {rangeValidationError}
          </div>
        )}
      </section>

      {/* Nội dung báo cáo */}
      {rangeValidationError ? null : reportQuery.isLoading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            {[1, 2, 3, 4, 5].map((i) => (
              <div
                key={i}
                className="h-28 animate-pulse rounded-2xl bg-white border border-stone-200/70"
              />
            ))}
          </div>
          <div className="h-72 animate-pulse rounded-2xl bg-white border border-stone-200/70" />
        </div>
      ) : reportQuery.isError ? (
        <div
          role="alert"
          data-testid="reports-api-error"
          className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800"
        >
          {extractApiError(reportQuery.error).message}
        </div>
      ) : !report ? null : (
        <>
          {/* 5 Thẻ KPI tổng hợp */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
              <p className="text-xs font-medium text-stone-500">Tổng số đơn</p>
              <p
                data-testid="kpi-report-total"
                className="mt-2 font-serif text-3xl font-semibold text-brand"
              >
                {report.summary.total_reservations}
              </p>
              <p className="mt-1 text-xs text-stone-500">
                {report.summary.total_guests} lượt khách ·{' '}
                {report.summary.completed_count} hoàn thành
              </p>
            </div>

            <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
              <p className="text-xs font-medium text-stone-500">Tỷ lệ hủy</p>
              <p
                data-testid="kpi-report-cancel-rate"
                className="mt-2 font-serif text-3xl font-semibold text-rose-700"
              >
                {report.summary.cancellation_rate_percent}%
              </p>
              <p className="mt-1 text-xs text-stone-500">
                {report.summary.cancelled_count} /{' '}
                {report.summary.total_reservations} đơn đã hủy
              </p>
            </div>

            <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
              <p className="text-xs font-medium text-stone-500">
                Tỷ lệ không đến (No-show)
              </p>
              <p
                data-testid="kpi-report-noshow-rate"
                className="mt-2 font-serif text-3xl font-semibold text-orange-700"
              >
                {report.summary.no_show_rate_percent}%
              </p>
              <p className="mt-1 text-xs text-stone-500">
                {report.summary.no_show_count} /{' '}
                {report.summary.no_show_denominator} đơn xác nhận đã qua giờ hẹn
              </p>
            </div>

            <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
              <p className="text-xs font-medium text-stone-500">
                Doanh thu cọc ròng
              </p>
              <p
                data-testid="kpi-report-net-deposit"
                className="mt-2 font-serif text-2xl font-semibold text-brand"
              >
                {formatVND(report.summary.net_deposit_vnd)}
              </p>
              <p className="mt-1 text-xs text-stone-500">
                Thu: {formatVND(report.summary.deposit_collected_vnd)} · Hoàn:{' '}
                {formatVND(report.summary.refund_total_vnd)}
              </p>
            </div>

            <div className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-sm">
              <p className="text-xs font-medium text-stone-500">
                Đặt ngoài giờ làm việc
              </p>
              <p
                data-testid="kpi-report-off-hours"
                className="mt-2 font-serif text-3xl font-semibold text-brand"
              >
                {report.summary.off_hours_count}
              </p>
              <p className="mt-1 text-xs text-stone-500">
                {report.summary.off_hours_rate_percent}% ngoài khung{' '}
                {report.opening_hour}–{report.closing_hour}
              </p>
            </div>
          </section>

          {!report.has_data ? (
            <div
              data-testid="reports-empty-state"
              className="rounded-2xl border border-dashed border-stone-300 bg-white px-6 py-12 text-center shadow-sm"
            >
              <p className="font-serif text-xl font-semibold text-stone-800">
                Không có dữ liệu trong khoảng thời gian đã chọn
              </p>
              <p className="mt-1.5 text-sm text-stone-500">
                {report.empty_message ||
                  `Chưa phát sinh đơn đặt chỗ từ ${formatYmdVi(report.date_from)} đến ${formatYmdVi(report.date_to)}.`}
              </p>
              <button
                type="button"
                onClick={handleResetFilters}
                className="mt-4 inline-flex rounded-xl border border-brand px-4 py-2 text-xs font-semibold text-brand hover:bg-brand-soft transition-colors"
              >
                Quay về 30 ngày gần nhất
              </button>
            </div>
          ) : (
            <>
              {/* Khối Biểu đồ trực quan (AC #3) */}
              <section
                data-testid="reports-charts-section"
                className="grid grid-cols-1 gap-6 xl:grid-cols-12"
              >
                <div className="xl:col-span-5 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                  <div>
                    <h2 className="font-serif text-xl font-semibold text-stone-900">
                      Phân bổ đơn theo trạng thái
                    </h2>
                    <p className="text-xs text-stone-500 mt-0.5">
                      Từ {formatYmdVi(report.date_from)} đến{' '}
                      {formatYmdVi(report.date_to)} ({report.days_count} ngày)
                    </p>
                  </div>
                  <StatusDonutChart
                    items={report.status_breakdown}
                    total={report.summary.total_reservations}
                  />
                </div>

                <div className="xl:col-span-7 space-y-6">
                  <div className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <div>
                        <h2 className="font-serif text-xl font-semibold text-stone-900">
                          Doanh thu cọc &amp; hoàn cọc
                        </h2>
                        <p className="text-xs text-stone-500 mt-0.5">
                          Đã hoàn: {formatVND(report.summary.refund_completed_vnd)}{' '}
                          · Chờ hoàn: {formatVND(report.summary.refund_pending_vnd)}{' '}
                          · Giá trị món đặt trước:{' '}
                          {formatVND(report.summary.total_food_preorder_vnd)}
                        </p>
                      </div>
                    </div>
                    <DepositRevenueBarChart series={report.time_series} />
                  </div>

                  <div className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                    <div>
                      <h2 className="font-serif text-xl font-semibold text-stone-900">
                        Xu hướng đơn đặt chỗ theo kỳ
                      </h2>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Đánh giá tỷ trọng hoàn thành, hủy và không đến theo từng
                        mốc thời gian
                      </p>
                    </div>
                    <ReservationTrendBarChart series={report.time_series} />
                  </div>
                </div>
              </section>

              {/* Khối Bảng số liệu chi tiết (AC #3) */}
              <section
                data-testid="reports-tables-section"
                className="space-y-6"
              >
                <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
                  {/* Bảng 1: Chi tiết 7 trạng thái */}
                  <div className="xl:col-span-7 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                    <h2 className="font-serif text-xl font-semibold text-stone-900">
                      Bảng thống kê theo trạng thái đơn
                    </h2>
                    <div className="overflow-x-auto">
                      <table
                        data-testid="table-status-breakdown"
                        className="w-full min-w-[480px] border-collapse text-left text-sm"
                      >
                        <thead>
                          <tr className="border-b border-stone-200 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                            <th className="py-2.5 pr-3">Trạng thái</th>
                            <th className="py-2.5 px-3 text-right">Số đơn</th>
                            <th className="py-2.5 px-3 text-right">Tỷ trọng</th>
                            <th className="py-2.5 px-3 text-right">Thu cọc</th>
                            <th className="py-2.5 pl-3 text-right">Hoàn cọc</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-stone-100">
                          {report.status_breakdown.map((row) => (
                            <tr key={row.status}>
                              <td className="py-3 pr-3">
                                <span
                                  className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_BADGE_CLASSES[row.status]}`}
                                >
                                  {row.status_label}
                                </span>
                              </td>
                              <td className="py-3 px-3 text-right font-semibold text-stone-900 tabular-nums">
                                {row.count}
                              </td>
                              <td className="py-3 px-3 text-right text-stone-600 tabular-nums">
                                {row.percentage}%
                              </td>
                              <td className="py-3 px-3 text-right font-medium text-emerald-800 tabular-nums">
                                {formatVND(row.deposit_collected_vnd)}
                              </td>
                              <td className="py-3 pl-3 text-right font-medium text-rose-700 tabular-nums">
                                {formatVND(row.refund_total_vnd)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                        <tfoot>
                          <tr className="border-t-2 border-stone-200 font-semibold text-stone-900">
                            <td className="py-3 pr-3">Tổng cộng</td>
                            <td className="py-3 px-3 text-right tabular-nums">
                              {report.summary.total_reservations}
                            </td>
                            <td className="py-3 px-3 text-right tabular-nums">
                              100%
                            </td>
                            <td className="py-3 px-3 text-right text-brand tabular-nums">
                              {formatVND(report.summary.deposit_collected_vnd)}
                            </td>
                            <td className="py-3 pl-3 text-right text-rose-700 tabular-nums">
                              {formatVND(report.summary.refund_total_vnd)}
                            </td>
                          </tr>
                        </tfoot>
                      </table>
                    </div>
                  </div>

                  {/* Bảng 2: Đơn đặt ngoài giờ theo nguồn */}
                  <div className="xl:col-span-5 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                    <div>
                      <h2 className="font-serif text-xl font-semibold text-stone-900">
                        Đặt bàn ngoài giờ theo kênh
                      </h2>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Đơn tạo trước {report.opening_hour} hoặc từ{' '}
                        {report.closing_hour} trở đi (GMT+7)
                      </p>
                    </div>
                    <div className="overflow-x-auto">
                      <table
                        data-testid="table-source-breakdown"
                        className="w-full min-w-[320px] border-collapse text-left text-sm"
                      >
                        <thead>
                          <tr className="border-b border-stone-200 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                            <th className="py-2.5 pr-3">Nguồn đặt</th>
                            <th className="py-2.5 px-2 text-right">Tổng</th>
                            <th className="py-2.5 px-2 text-right">Trong giờ</th>
                            <th className="py-2.5 pl-2 text-right">Ngoài giờ</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-stone-100">
                          {report.source_breakdown.map((src) => (
                            <tr key={src.source}>
                              <td className="py-3 pr-3 font-medium text-stone-900">
                                {src.source_label}
                              </td>
                              <td className="py-3 px-2 text-right font-semibold text-stone-900 tabular-nums">
                                {src.total_count}
                              </td>
                              <td className="py-3 px-2 text-right text-stone-600 tabular-nums">
                                {src.in_hours_count}
                              </td>
                              <td className="py-3 pl-2 text-right font-semibold text-brand tabular-nums">
                                {src.off_hours_count} ({src.off_hours_rate_percent}
                                %)
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>

                {/* Bảng 3: Chi tiết theo từng kỳ */}
                <div className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h2 className="font-serif text-xl font-semibold text-stone-900">
                        Bảng chi tiết theo thời gian
                      </h2>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Cập nhật lúc {formatDateTimeGMT7(report.generated_at)}{' '}
                        (GMT+7)
                      </p>
                    </div>

                    <label className="inline-flex items-center gap-2 text-xs text-stone-600 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={onlyActivePeriods}
                        onChange={(e) => setOnlyActivePeriods(e.target.checked)}
                        className="h-4 w-4 rounded border-stone-300 text-brand focus:ring-brand"
                      />
                      Chỉ hiển thị kỳ có phát sinh đơn
                    </label>
                  </div>

                  <div className="overflow-x-auto">
                    <table
                      data-testid="table-period-series"
                      className="w-full min-w-[760px] border-collapse text-left text-sm"
                    >
                      <thead>
                        <tr className="border-b border-stone-200 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                          <th className="py-2.5 pr-3">Kỳ</th>
                          <th className="py-2.5 px-2 text-right">Tổng đơn</th>
                          <th className="py-2.5 px-2 text-right">Hoàn thành</th>
                          <th className="py-2.5 px-2 text-right">Hủy (%)</th>
                          <th className="py-2.5 px-2 text-right">
                            Không đến (%)
                          </th>
                          <th className="py-2.5 px-2 text-right">Ngoài giờ</th>
                          <th className="py-2.5 px-2 text-right">Thu cọc</th>
                          <th className="py-2.5 px-2 text-right">Hoàn cọc</th>
                          <th className="py-2.5 pl-2 text-right">Cọc ròng</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100">
                        {visiblePeriodRows.map((row) => (
                          <tr key={row.period_key}>
                            <td className="py-3 pr-3 font-medium text-stone-900 whitespace-nowrap">
                              {row.period_label}
                            </td>
                            <td className="py-3 px-2 text-right font-semibold text-stone-900 tabular-nums">
                              {row.total_reservations}
                            </td>
                            <td className="py-3 px-2 text-right text-emerald-800 tabular-nums">
                              {row.completed_count}
                            </td>
                            <td className="py-3 px-2 text-right text-rose-700 tabular-nums">
                              {row.cancelled_count} (
                              {row.cancellation_rate_percent}%)
                            </td>
                            <td className="py-3 px-2 text-right text-orange-700 tabular-nums">
                              {row.no_show_count} ({row.no_show_rate_percent}%)
                            </td>
                            <td className="py-3 px-2 text-right text-stone-700 tabular-nums">
                              {row.off_hours_count}
                            </td>
                            <td className="py-3 px-2 text-right text-emerald-800 tabular-nums whitespace-nowrap">
                              {formatVND(row.deposit_collected_vnd)}
                            </td>
                            <td className="py-3 px-2 text-right text-rose-700 tabular-nums whitespace-nowrap">
                              {formatVND(row.refund_total_vnd)}
                            </td>
                            <td className="py-3 pl-2 text-right font-semibold text-brand tabular-nums whitespace-nowrap">
                              {formatVND(row.net_deposit_vnd)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
