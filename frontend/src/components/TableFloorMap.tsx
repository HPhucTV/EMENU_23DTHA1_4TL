import {
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { extractApiError } from '../services/authApi';
import {
  fetchTableStatusMap,
  updateAreaLayout,
} from '../services/tablesApi';
import type {
  AreaItem,
  TableItem,
  TableOperationalStatus,
  TableStatusItem,
} from '../types/tables';
import { formatCountdownMMSS } from './HoldCountdownBanner';

const CANVAS_WIDTH = 800;
const CANVAS_HEIGHT = 520;
const TABLE_CARD_WIDTH = 156;
const TABLE_CARD_HEIGHT = 96;
const GRID_STEP = 10;
const MIN_X = 16;
const MAX_X = CANVAS_WIDTH - TABLE_CARD_WIDTH - 16;
const MIN_Y = 24;
const MAX_Y = CANVAS_HEIGHT - TABLE_CARD_HEIGHT - 24;

interface Point {
  x: number;
  y: number;
}

interface TableFloorMapProps {
  areas: AreaItem[];
  isManager: boolean;
  onEditTableInfo?: (table: TableItem) => void;
  onFeedback?: (feedback: { type: 'success' | 'error'; text: string }) => void;
}

interface StatusStyleSpec {
  label: string;
  shortLabel: string;
  cardClass: string;
  selectedClass: string;
  chairClass: string;
  capacityClass: string;
  combineBadgeClass: string;
  dotClass: string;
  subtitleClass: string;
}

const STATUS_STYLE_MAP: Record<TableOperationalStatus, StatusStyleSpec> = {
  available: {
    label: 'Trống',
    shortLabel: 'Trống',
    cardClass: 'border-brand/20 bg-brand-soft text-brand hover:border-brand/50',
    selectedClass: 'border-brand ring-2 ring-brand/30 shadow-md',
    chairClass: 'bg-brand-muted',
    capacityClass: 'text-stone-600',
    combineBadgeClass: 'bg-white/80 text-brand',
    dotClass: 'border border-brand/35 bg-brand-soft',
    subtitleClass: 'text-brand',
  },
  holding: {
    label: 'Đang giữ',
    shortLabel: 'Đang giữ',
    cardClass:
      'border-amber-300 bg-hold-bg text-hold-text hover:border-amber-500',
    selectedClass: 'border-amber-600 ring-2 ring-amber-300/70 shadow-md',
    chairClass: 'bg-amber-200',
    capacityClass: 'text-amber-800/80',
    combineBadgeClass: 'bg-white/80 text-amber-800',
    dotClass: 'border border-amber-400 bg-hold-bg',
    subtitleClass: 'text-amber-700',
  },
  booked: {
    label: 'Đã đặt',
    shortLabel: 'Đã đặt',
    cardClass: 'border-sky-300 bg-sky-50 text-sky-900 hover:border-sky-500',
    selectedClass: 'border-sky-700 ring-2 ring-sky-300/75 shadow-md',
    chairClass: 'bg-sky-200',
    capacityClass: 'text-sky-800/80',
    combineBadgeClass: 'bg-white/80 text-sky-800',
    dotClass: 'border border-sky-400 bg-sky-100',
    subtitleClass: 'text-sky-800',
  },
  occupied: {
    label: 'Đang phục vụ',
    shortLabel: 'Đang phục vụ',
    cardClass: 'border-brand bg-brand text-white hover:bg-brand-dark',
    selectedClass: 'border-brand-dark ring-2 ring-brand/40 shadow-md',
    chairClass: 'bg-brand',
    capacityClass: 'text-emerald-100',
    combineBadgeClass: 'bg-white/20 text-white',
    dotClass: 'bg-brand',
    subtitleClass: 'text-emerald-900',
  },
  inactive: {
    label: 'Ngưng sử dụng',
    shortLabel: 'Ngưng sử dụng',
    cardClass: 'border-stone-300 bg-stone-200/90 text-stone-600',
    selectedClass: 'border-stone-500 ring-2 ring-stone-300 shadow-md',
    chairClass: 'bg-stone-300',
    capacityClass: 'text-stone-500',
    combineBadgeClass: 'bg-stone-100 text-stone-600',
    dotClass: 'border border-stone-400 bg-stone-200',
    subtitleClass: 'text-stone-500',
  },
};

const STATUS_ORDER: TableOperationalStatus[] = [
  'available',
  'holding',
  'booked',
  'occupied',
  'inactive',
];

function getTodayYmdGMT7(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Ho_Chi_Minh',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === 'year')?.value ?? '2026';
  const m = parts.find((p) => p.type === 'month')?.value ?? '12';
  const d = parts.find((p) => p.type === 'day')?.value ?? '17';
  return `${y}-${m}-${d}`;
}

function formatYmdToVi(ymd: string): string {
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function clampAndSnap(value: number, min: number, max: number): number {
  const snapped = Math.round(value / GRID_STEP) * GRID_STEP;
  return Math.max(min, Math.min(max, snapped));
}

function getChairCounts(capacity: number): { top: number; bottom: number } {
  const capped = Math.max(2, Math.min(capacity, 8));
  const top = Math.ceil(capped / 2);
  const bottom = Math.floor(capped / 2);
  return { top, bottom };
}

export function TableFloorMap({
  areas,
  isManager,
  onEditTableInfo,
  onFeedback,
}: TableFloorMapProps) {
  const queryClient = useQueryClient();
  const canvasRef = useRef<HTMLDivElement | null>(null);

  const [selectedAreaId, setSelectedAreaId] = useState<number | null>(
    areas[0]?.id ?? null,
  );
  const [selectedDate, setSelectedDate] = useState<string>(() =>
    getTodayYmdGMT7(),
  );
  const [selectedTime, setSelectedTime] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<
    TableOperationalStatus | 'all'
  >('all');

  const [isEditingLayout, setIsEditingLayout] = useState(false);
  const [draftPositions, setDraftPositions] = useState<Record<number, Point>>(
    {},
  );
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
  const [selectedTableId, setSelectedTableId] = useState<number | null>(null);
  const [draggingState, setDraggingState] = useState<{
    tableId: number;
    pointerId: number;
    offsetX: number;
    offsetY: number;
  } | null>(null);

  // Đồng bộ khu vực mặc định khi danh sách khu vực tải xong
  useEffect(() => {
    if (areas.length === 0) {
      setSelectedAreaId(null);
      return;
    }
    const stillExists = areas.some((a) => a.id === selectedAreaId);
    if (!stillExists) {
      setSelectedAreaId(areas[0].id);
    }
  }, [areas, selectedAreaId]);

  const statusMapQuery = useQuery({
    queryKey: [
      'ops-table-status-map',
      selectedAreaId,
      selectedDate,
      selectedTime || 'default',
    ],
    queryFn: () =>
      fetchTableStatusMap({
        area_id: selectedAreaId!,
        date: selectedDate,
        ...(selectedTime ? { time: selectedTime } : {}),
      }),
    enabled: selectedAreaId !== null,
    placeholderData: keepPreviousData,
    refetchInterval: isEditingLayout ? false : 30_000,
    retry: 1,
  });

  const statusMap = statusMapQuery.data;
  const tables: TableStatusItem[] = useMemo(
    () => statusMap?.items ?? [],
    [statusMap],
  );

  // Đồng bộ tọa độ khi đổi khu vực hoặc nhận dữ liệu mới từ server (khi không có thay đổi nháp)
  useEffect(() => {
    if (!statusMap || hasUnsavedChanges) {
      return;
    }
    const initial: Record<number, Point> = {};
    for (const tbl of statusMap.items) {
      initial[tbl.id] = {
        x: Math.max(MIN_X, Math.min(MAX_X, tbl.pos_x)),
        y: Math.max(MIN_Y, Math.min(MAX_Y, tbl.pos_y)),
      };
    }
    setDraftPositions(initial);

    setSelectedTableId((prev) => {
      if (prev && statusMap.items.some((t) => t.id === prev)) {
        return prev;
      }
      return statusMap.items[0]?.id ?? null;
    });
  }, [statusMap, hasUnsavedChanges]);

  const saveLayoutMutation = useMutation({
    mutationFn: async () => {
      if (selectedAreaId === null) {
        throw new Error('Chưa chọn khu vực.');
      }
      const positions = tables.map((tbl) => {
        const pt = draftPositions[tbl.id] ?? { x: tbl.pos_x, y: tbl.pos_y };
        return {
          table_id: tbl.id,
          pos_x: pt.x,
          pos_y: pt.y,
        };
      });
      return updateAreaLayout(selectedAreaId, positions);
    },
    onSuccess: async (res) => {
      setHasUnsavedChanges(false);
      setIsEditingLayout(false);
      onFeedback?.({ type: 'success', text: res.message });
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['ops-table-status-map', selectedAreaId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['ops-area-layout', selectedAreaId],
        }),
        queryClient.invalidateQueries({ queryKey: ['ops-tables'] }),
      ]);
    },
    onError: (err) => {
      onFeedback?.({
        type: 'error',
        text: extractApiError(err).message,
      });
    },
  });

  const handleAreaChange = (nextAreaId: number) => {
    setSelectedAreaId(nextAreaId);
    setIsEditingLayout(false);
    setHasUnsavedChanges(false);
    setDraggingState(null);
    setStatusFilter('all');
  };

  const handleCancelEdit = () => {
    const restored: Record<number, Point> = {};
    for (const tbl of tables) {
      restored[tbl.id] = {
        x: Math.max(MIN_X, Math.min(MAX_X, tbl.pos_x)),
        y: Math.max(MIN_Y, Math.min(MAX_Y, tbl.pos_y)),
      };
    }
    setDraftPositions(restored);
    setHasUnsavedChanges(false);
    setIsEditingLayout(false);
    setDraggingState(null);
  };

  const handleAutoArrangeGrid = () => {
    if (!isManager || !isEditingLayout) {
      return;
    }
    const arranged: Record<number, Point> = {};
    tables.forEach((tbl, index) => {
      const col = index % 3;
      const row = Math.floor(index / 3);
      arranged[tbl.id] = {
        x: clampAndSnap(80 + col * 240, MIN_X, MAX_X),
        y: clampAndSnap(60 + row * 150, MIN_Y, MAX_Y),
      };
    });
    setDraftPositions(arranged);
    setHasUnsavedChanges(true);
  };

  const updateSinglePosition = (tableId: number, x: number, y: number) => {
    if (!isManager || !isEditingLayout) {
      return;
    }
    setDraftPositions((prev) => ({
      ...prev,
      [tableId]: {
        x: clampAndSnap(x, MIN_X, MAX_X),
        y: clampAndSnap(y, MIN_Y, MAX_Y),
      },
    }));
    setHasUnsavedChanges(true);
  };

  const handlePointerDown = (
    event: ReactPointerEvent<HTMLDivElement>,
    table: TableStatusItem,
  ) => {
    setSelectedTableId(table.id);
    if (!isManager || !isEditingLayout) {
      return;
    }
    const canvasRect = canvasRef.current?.getBoundingClientRect();
    if (!canvasRect) {
      return;
    }
    const currentPos = draftPositions[table.id] ?? {
      x: table.pos_x,
      y: table.pos_y,
    };
    const pointerX = event.clientX - canvasRect.left;
    const pointerY = event.clientY - canvasRect.top;

    if (typeof event.currentTarget.setPointerCapture === 'function') {
      try {
        event.currentTarget.setPointerCapture(event.pointerId);
      } catch {
        // Bỏ qua trong môi trường test jsdom
      }
    }

    setDraggingState({
      tableId: table.id,
      pointerId: event.pointerId,
      offsetX: pointerX - currentPos.x,
      offsetY: pointerY - currentPos.y,
    });
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!draggingState || !isManager || !isEditingLayout) {
      return;
    }
    const canvasRect = canvasRef.current?.getBoundingClientRect();
    if (!canvasRect) {
      return;
    }
    const nextX = event.clientX - canvasRect.left - draggingState.offsetX;
    const nextY = event.clientY - canvasRect.top - draggingState.offsetY;
    updateSinglePosition(draggingState.tableId, nextX, nextY);
  };

  const handlePointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!draggingState) {
      return;
    }
    if (typeof event.currentTarget.releasePointerCapture === 'function') {
      try {
        event.currentTarget.releasePointerCapture(draggingState.pointerId);
      } catch {
        // Bỏ qua nếu pointer chưa được capture
      }
    }
    setDraggingState(null);
  };

  const handleTableKeyDown = (
    event: KeyboardEvent<HTMLDivElement>,
    table: TableStatusItem,
  ) => {
    if (!isManager || !isEditingLayout) {
      return;
    }
    const pos = draftPositions[table.id] ?? { x: table.pos_x, y: table.pos_y };
    const step = event.shiftKey ? 20 : GRID_STEP;
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      updateSinglePosition(table.id, pos.x - step, pos.y);
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      updateSinglePosition(table.id, pos.x + step, pos.y);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      updateSinglePosition(table.id, pos.x, pos.y - step);
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      updateSinglePosition(table.id, pos.x, pos.y + step);
    }
  };

  const selectedTable = useMemo(
    () => tables.find((t) => t.id === selectedTableId) ?? null,
    [tables, selectedTableId],
  );

  const selectedPosition = selectedTable
    ? draftPositions[selectedTable.id] ?? {
        x: selectedTable.pos_x,
        y: selectedTable.pos_y,
      }
    : null;

  const activeTimeValue = selectedTime || statusMap?.start_time || '';
  const activeSlotLabel = statusMap
    ? `${statusMap.start_time}–${statusMap.end_time}`
    : '';
  const timeSlotOptions = useMemo(() => {
    const base = statusMap?.time_slots ?? [];
    if (
      activeTimeValue &&
      statusMap &&
      !base.some((s) => s.start_time === activeTimeValue)
    ) {
      return [
        {
          start_time: activeTimeValue,
          end_time: statusMap.end_time,
          label: `${activeTimeValue}–${statusMap.end_time}`,
        },
        ...base,
      ];
    }
    return base;
  }, [statusMap, activeTimeValue]);

  const counts = statusMap?.counts ?? {
    available: 0,
    holding: 0,
    booked: 0,
    occupied: 0,
    inactive: 0,
  };

  if (areas.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-stone-200 bg-white p-10 text-center">
        <p className="font-serif text-2xl font-semibold text-brand">
          Chưa có khu vực bàn ăn
        </p>
        <p className="mt-2 text-sm text-stone-600">
          {isManager
            ? 'Hãy tạo ít nhất một khu vực và bàn ăn để bắt đầu sắp xếp sơ đồ trực quan.'
            : 'Quản lý chưa khai báo khu vực bàn ăn cho nhà hàng.'}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Thanh điều khiển: Ngày · Khung giờ · Khu vực + Nút Chỉnh sửa (Figma 07_so_do_ban.png) */}
      <div className="flex flex-col gap-3 rounded-2xl border border-stone-200/80 bg-white p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 lg:flex lg:flex-wrap lg:items-center">
            <label className="flex items-center gap-2 rounded-xl border border-stone-200 bg-cream px-3 py-1.5 text-sm">
              <span className="sr-only">Chọn ngày xem trạng thái bàn</span>
              <input
                type="date"
                aria-label="Chọn ngày xem trạng thái bàn"
                data-testid="floor-date-input"
                value={selectedDate}
                onChange={(e) => {
                  if (e.target.value) {
                    setSelectedDate(e.target.value);
                  }
                }}
                className="w-full bg-transparent text-sm font-semibold text-stone-800 focus:outline-none"
              />
            </label>

            <label className="flex items-center gap-2 rounded-xl border border-stone-200 bg-cream px-3 py-1.5 text-sm">
              <span className="sr-only">Chọn khung giờ xem trạng thái bàn</span>
              <select
                aria-label="Chọn khung giờ xem trạng thái bàn"
                data-testid="floor-time-select"
                value={activeTimeValue}
                onChange={(e) => setSelectedTime(e.target.value)}
                disabled={timeSlotOptions.length === 0}
                className="w-full bg-transparent text-sm font-semibold text-stone-800 focus:outline-none disabled:opacity-60"
              >
                {timeSlotOptions.length === 0 ? (
                  <option value="">Đang tải giờ...</option>
                ) : (
                  timeSlotOptions.map((slot) => (
                    <option key={slot.start_time} value={slot.start_time}>
                      {slot.label}
                    </option>
                  ))
                )}
              </select>
            </label>

            <select
              id="floor-area-select"
              aria-label="Chọn khu vực sơ đồ bàn"
              value={selectedAreaId ?? ''}
              onChange={(e) => handleAreaChange(Number(e.target.value))}
              className="rounded-xl border border-stone-200 bg-cream px-3.5 py-2 text-sm font-semibold text-stone-800 focus:border-brand focus:outline-none"
            >
              {areas.map((area) => (
                <option key={area.id} value={area.id}>
                  {area.name} ({area.total_table_count} bàn)
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => void statusMapQuery.refetch()}
              disabled={statusMapQuery.isFetching}
              className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 transition-colors hover:bg-stone-100 disabled:opacity-50"
            >
              {statusMapQuery.isFetching ? 'Đang tải...' : 'Làm mới'}
            </button>
          </div>

          {/* Nút chỉnh sửa sơ đồ — CHỈ QUẢN LÝ; Nhân viên chỉ xem */}
          <div className="flex flex-wrap items-center gap-2">
            {!isManager ? (
              <span
                data-testid="floor-readonly-badge"
                className="inline-flex items-center rounded-xl border border-stone-200 bg-cream px-3.5 py-2 text-xs font-semibold text-stone-600"
              >
                Chế độ chỉ xem (Nhân viên)
              </span>
            ) : !isEditingLayout ? (
              <button
                type="button"
                onClick={() => setIsEditingLayout(true)}
                className="rounded-xl bg-brand px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
              >
                Chỉnh sửa sơ đồ
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={handleAutoArrangeGrid}
                  className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                >
                  Xếp lưới gọn
                </button>
                <button
                  type="button"
                  onClick={handleCancelEdit}
                  disabled={saveLayoutMutation.isPending}
                  className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-600 hover:bg-stone-100"
                >
                  Hủy thay đổi
                </button>
                <button
                  type="button"
                  onClick={() => saveLayoutMutation.mutate()}
                  disabled={
                    saveLayoutMutation.isPending || tables.length === 0
                  }
                  className="rounded-xl bg-brand px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-brand-dark disabled:opacity-60"
                >
                  {saveLayoutMutation.isPending
                    ? 'Đang lưu...'
                    : hasUnsavedChanges
                      ? 'Lưu vị trí *'
                      : 'Lưu vị trí'}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Chú giải & bộ đếm 5 trạng thái (bấm để lọc nhanh bàn trên sơ đồ) */}
        <div
          className="flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 pt-3 text-xs"
          aria-label="Bộ đếm 5 trạng thái bàn"
        >
          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            {STATUS_ORDER.map((statusKey) => {
              const spec = STATUS_STYLE_MAP[statusKey];
              const isActiveFilter = statusFilter === statusKey;
              return (
                <button
                  key={statusKey}
                  type="button"
                  data-testid={`status-legend-${statusKey}`}
                  aria-pressed={isActiveFilter}
                  onClick={() =>
                    setStatusFilter((prev) =>
                      prev === statusKey ? 'all' : statusKey,
                    )
                  }
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-1 font-medium transition-colors ${
                    isActiveFilter
                      ? 'bg-brand/10 font-semibold text-brand ring-1 ring-brand/30'
                      : 'text-stone-600 hover:bg-stone-100'
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`h-2.5 w-2.5 rounded-sm ${spec.dotClass}`}
                  />
                  <span>
                    {spec.label} · {counts[statusKey]}
                  </span>
                </button>
              );
            })}
            {statusFilter !== 'all' && (
              <button
                type="button"
                onClick={() => setStatusFilter('all')}
                className="text-xs font-semibold text-brand hover:underline"
              >
                Hiện tất cả
              </button>
            )}
          </div>

          {statusMap && (
            <span className="text-[11px] text-stone-400">
              {formatYmdToVi(statusMap.date)} · {activeSlotLabel} (lượt{' '}
              {statusMap.serving_duration_minutes}p · GMT+7)
            </span>
          )}
        </div>
      </div>

      {statusMapQuery.isError && (
        <div
          role="alert"
          className="rounded-xl border border-cancel-text/25 bg-cancel-bg/70 px-4 py-3 text-xs font-medium text-cancel-text"
        >
          {extractApiError(statusMapQuery.error).message}
        </div>
      )}

      {isManager && isEditingLayout && (
        <div
          role="status"
          className="rounded-xl border border-brand/25 bg-brand-soft/60 px-4 py-2.5 text-xs text-brand"
        >
          <strong>Đang ở chế độ kéo thả:</strong> Nhấn giữ và kéo từng bàn đến
          vị trí thực tế trên sơ đồ (hoặc dùng phím mũi tên / nhập tọa độ bên
          phải), sau đó bấm <strong>Lưu vị trí</strong> để cập nhật cho toàn bộ
          nhân viên.
        </div>
      )}

      {/* Bố cục 2 cột giống Figma 07_so_do_ban.png */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 xl:items-start">
        {/* Cột trái: Canvas sơ đồ bàn trực quan 5 màu */}
        <div className="overflow-x-auto rounded-2xl border border-stone-200/80 bg-white p-4 shadow-sm xl:col-span-8">
          <div
            ref={canvasRef}
            data-testid="floor-map-canvas"
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            style={{
              width: `${CANVAS_WIDTH}px`,
              height: `${CANVAS_HEIGHT}px`,
              backgroundImage: isEditingLayout
                ? 'radial-gradient(circle, rgba(30, 67, 50, 0.14) 1px, transparent 1px)'
                : undefined,
              backgroundSize: isEditingLayout ? '20px 20px' : undefined,
            }}
            className="relative mx-auto select-none overflow-hidden rounded-xl border border-stone-200/70 bg-cream/40"
          >
            {/* Tên khu vực góc trên trái giống Figma */}
            <div className="pointer-events-none absolute left-4 top-3 text-[11px] font-semibold uppercase tracking-[0.18em] text-stone-400">
              Khu vực {statusMap?.area_name ?? ''}
            </div>

            {/* Lối đi minh họa ở giữa giống Figma */}
            <div className="pointer-events-none absolute inset-y-8 left-1/2 flex w-14 -translate-x-1/2 items-end justify-center rounded-lg bg-amber-100/35 pb-2">
              <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-stone-400">
                Lối đi
              </span>
            </div>

            {statusMapQuery.isLoading ? (
              <div className="flex h-full items-center justify-center text-sm text-stone-500">
                Đang tải trạng thái bàn theo khung giờ...
              </div>
            ) : tables.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-sm text-stone-500">
                <p>Khu vực này chưa có bàn nào.</p>
                {isManager && (
                  <p className="mt-1 text-xs">
                    Chuyển sang tab Danh sách bàn để thêm bàn vào khu vực này.
                  </p>
                )}
              </div>
            ) : (
              tables.map((tbl) => {
                const pos = draftPositions[tbl.id] ?? {
                  x: tbl.pos_x,
                  y: tbl.pos_y,
                };
                const isSelected = tbl.id === selectedTableId;
                const isDragging = draggingState?.tableId === tbl.id;
                const style =
                  STATUS_STYLE_MAP[tbl.operational_status] ??
                  STATUS_STYLE_MAP.available;
                const isDimmed =
                  statusFilter !== 'all' &&
                  tbl.operational_status !== statusFilter;
                const chairs = getChairCounts(tbl.capacity);

                return (
                  <div
                    key={tbl.id}
                    role="button"
                    tabIndex={0}
                    data-testid={`floor-table-${tbl.id}`}
                    data-operational-status={tbl.operational_status}
                    aria-label={`Bàn ${tbl.code}, ${tbl.capacity} chỗ, ${tbl.operational_status_label}`}
                    onPointerDown={(e) => handlePointerDown(e, tbl)}
                    onKeyDown={(e) => handleTableKeyDown(e, tbl)}
                    onClick={() => setSelectedTableId(tbl.id)}
                    style={{
                      left: `${pos.x}px`,
                      top: `${pos.y}px`,
                      width: `${TABLE_CARD_WIDTH}px`,
                      touchAction: isEditingLayout ? 'none' : 'auto',
                    }}
                    className={`absolute flex flex-col items-center transition-all ${
                      isDimmed ? 'opacity-35' : 'opacity-100'
                    } ${
                      isManager && isEditingLayout
                        ? isDragging
                          ? 'z-30 cursor-grabbing scale-[1.03]'
                          : 'z-10 cursor-grab hover:z-20'
                        : isSelected
                          ? 'z-20 cursor-pointer'
                          : 'z-10 cursor-pointer'
                    }`}
                  >
                    {/* Ghế phía trên bàn */}
                    <div className="mb-1.5 flex items-center justify-center gap-2">
                      {Array.from({ length: chairs.top }).map((_, idx) => (
                        <span
                          key={`top-${idx}`}
                          className={`h-2 w-7 rounded-full ${style.chairClass}`}
                        />
                      ))}
                    </div>

                    {/* Mặt bàn */}
                    <div
                      className={`w-full rounded-xl border px-3 py-3 text-center transition-all ${style.cardClass} ${
                        isSelected ? style.selectedClass : ''
                      }`}
                    >
                      <div className="flex items-center justify-center gap-1.5">
                        <span className="font-semibold tracking-wide">
                          {tbl.code}
                        </span>
                        {tbl.can_combine && (
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${style.combineBadgeClass}`}
                          >
                            Ghép
                          </span>
                        )}
                      </div>
                      <p className={`mt-0.5 text-xs ${style.capacityClass}`}>
                        {tbl.capacity} chỗ
                      </p>
                    </div>

                    {/* Ghế phía dưới bàn */}
                    <div className="mt-1.5 flex items-center justify-center gap-2">
                      {Array.from({ length: chairs.bottom }).map((_, idx) => (
                        <span
                          key={`bot-${idx}`}
                          className={`h-2 w-7 rounded-full ${style.chairClass}`}
                        />
                      ))}
                    </div>

                    <span className="mt-1 text-[11px] font-medium text-stone-600">
                      {tbl.operational_status_label}
                    </span>
                  </div>
                );
              })
            )}
          </div>

          <p className="mt-3 text-xs text-stone-500">
            Trạng thái cập nhật theo đơn đặt chỗ thực tế (tự động làm mới mỗi 30
            giây).{' '}
            {isManager
              ? 'Chế độ Quản lý: có thể bấm "Chỉnh sửa sơ đồ" để kéo thả vị trí bàn.'
              : 'Chế độ Nhân viên: chỉ xem sơ đồ và trạng thái bàn, không chỉnh sửa bố trí.'}
          </p>
        </div>

        {/* Cột phải: Panel chi tiết bàn & đơn đặt chỗ hiện tại giống Figma 07_so_do_ban.png */}
        <aside
          data-testid="floor-table-detail-panel"
          className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-4"
        >
          {!selectedTable ? (
            <div className="py-8 text-center text-sm text-stone-500">
              Chọn một bàn trên sơ đồ để xem thông tin chi tiết.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="border-b border-stone-200/80 pb-4">
                <h2 className="font-serif text-3xl font-semibold text-brand">
                  Bàn {selectedTable.code}
                </h2>
                <p
                  data-testid="detail-operational-status"
                  className={`mt-1 text-xs font-semibold uppercase tracking-[0.14em] ${
                    STATUS_STYLE_MAP[selectedTable.operational_status]
                      .subtitleClass
                  }`}
                >
                  {selectedTable.operational_status_label} ·{' '}
                  {selectedTable.capacity} chỗ
                </p>
              </div>

              <dl className="space-y-3 text-sm">
                <div>
                  <dt className="text-xs text-stone-500">Khu vực</dt>
                  <dd className="font-semibold text-stone-900">
                    {selectedTable.area_name}
                  </dd>
                </div>

                {selectedTable.current_reservation ? (
                  <>
                    <div>
                      <dt className="text-xs text-stone-500">
                        Đặt chỗ hiện tại
                      </dt>
                      <dd className="font-mono font-semibold text-stone-900">
                        {selectedTable.current_reservation.code}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-stone-500">Khách</dt>
                      <dd className="font-semibold text-stone-900">
                        {selectedTable.current_reservation.customer_name ||
                          'Khách hàng'}{' '}
                        · {selectedTable.current_reservation.guest_count} người
                      </dd>
                      {selectedTable.current_reservation.customer_phone && (
                        <p className="text-xs text-stone-500">
                          SĐT:{' '}
                          {selectedTable.current_reservation.customer_phone}
                        </p>
                      )}
                    </div>
                    <div>
                      <dt className="text-xs text-stone-500">Khung giờ</dt>
                      <dd className="font-semibold text-stone-900">
                        {selectedTable.current_reservation.start_time}–
                        {selectedTable.current_reservation.end_time}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-stone-500">Tiền cọc</dt>
                      <dd className="font-semibold text-stone-900">
                        {selectedTable.current_reservation.deposit_status_label}
                      </dd>
                      {selectedTable.current_reservation.status ===
                        'pending_deposit' &&
                        selectedTable.current_reservation
                          .remaining_hold_seconds > 0 && (
                          <p className="mt-0.5 text-xs font-semibold text-amber-700">
                            Còn giữ chỗ:{' '}
                            <span className="font-mono">
                              {formatCountdownMMSS(
                                selectedTable.current_reservation
                                  .remaining_hold_seconds,
                              )}
                            </span>
                          </p>
                        )}
                    </div>
                    {selectedTable.current_reservation.note && (
                      <div>
                        <dt className="text-xs text-stone-500">Ghi chú</dt>
                        <dd className="rounded-lg bg-cream px-3 py-2 text-xs italic text-stone-700">
                          {selectedTable.current_reservation.note}
                        </dd>
                      </div>
                    )}
                  </>
                ) : selectedTable.operational_status === 'inactive' ? (
                  <div className="rounded-xl border border-stone-200 bg-stone-100/80 px-3.5 py-3 text-xs text-stone-600">
                    Bàn hiện đang <strong>Ngưng sử dụng</strong>, không nhận đơn
                    đặt chỗ mới.
                  </div>
                ) : (
                  <div className="rounded-xl border border-brand/15 bg-brand-soft/60 px-3.5 py-3 text-xs text-brand">
                    Bàn đang <strong>Trống</strong> trong khung giờ{' '}
                    <strong>{activeSlotLabel || 'đang xem'}</strong>. Sẵn sàng
                    nhận đặt chỗ hoặc xếp khách.
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3 border-t border-stone-100 pt-3">
                  <div>
                    <dt className="text-xs text-stone-500">Đơn trong ngày</dt>
                    <dd className="font-semibold text-stone-900">
                      {selectedTable.day_reservation_count} đơn
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-stone-500">Ghép bàn</dt>
                    <dd className="font-semibold text-stone-900">
                      {selectedTable.can_combine ? 'Có thể ghép' : 'Bàn đơn'}
                    </dd>
                  </div>
                </div>

                <div>
                  <dt className="text-xs text-stone-500">Vị trí trên sơ đồ</dt>
                  <dd className="font-mono text-xs font-semibold text-stone-700">
                    X: {selectedPosition?.x ?? selectedTable.pos_x}px · Y:{' '}
                    {selectedPosition?.y ?? selectedTable.pos_y}px
                  </dd>
                </div>
              </dl>

              {/* Tinh chỉnh tọa độ chính xác khi Quản lý đang ở chế độ chỉnh sửa */}
              {isManager && isEditingLayout && selectedPosition && (
                <div className="space-y-2 rounded-xl border border-stone-200 bg-cream/70 p-3.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-stone-600">
                    Tinh chỉnh tọa độ (px)
                  </p>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label
                        htmlFor="pos-x-input"
                        className="block text-[11px] text-stone-500"
                      >
                        Tọa độ X
                      </label>
                      <input
                        id="pos-x-input"
                        type="number"
                        min={MIN_X}
                        max={MAX_X}
                        step={GRID_STEP}
                        value={selectedPosition.x}
                        onChange={(e) =>
                          updateSinglePosition(
                            selectedTable.id,
                            Number(e.target.value) || MIN_X,
                            selectedPosition.y,
                          )
                        }
                        className="mt-1 w-full rounded-lg border border-stone-200 bg-white px-2.5 py-1.5 text-sm"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="pos-y-input"
                        className="block text-[11px] text-stone-500"
                      >
                        Tọa độ Y
                      </label>
                      <input
                        id="pos-y-input"
                        type="number"
                        min={MIN_Y}
                        max={MAX_Y}
                        step={GRID_STEP}
                        value={selectedPosition.y}
                        onChange={(e) =>
                          updateSinglePosition(
                            selectedTable.id,
                            selectedPosition.x,
                            Number(e.target.value) || MIN_Y,
                          )
                        }
                        className="mt-1 w-full rounded-lg border border-stone-200 bg-white px-2.5 py-1.5 text-sm"
                      />
                    </div>
                  </div>
                </div>
              )}

              <div className="space-y-2 pt-1">
                {selectedTable.current_reservation ? (
                  <Link
                    to="/ops/reservations"
                    className="flex w-full items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                  >
                    Xem danh sách đặt chỗ →
                  </Link>
                ) : selectedTable.operational_status === 'available' ? (
                  <Link
                    to={`/booking?date=${encodeURIComponent(selectedDate)}${activeTimeValue ? `&time=${encodeURIComponent(activeTimeValue)}` : ''}&area_id=${selectedTable.area_id}`}
                    className="flex w-full items-center justify-center rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark"
                  >
                    Tạo đặt bàn khung này →
                  </Link>
                ) : null}

                {isManager && onEditTableInfo && (
                  <button
                    type="button"
                    onClick={() => onEditTableInfo(selectedTable)}
                    className="w-full rounded-xl border border-brand/30 bg-brand-soft px-4 py-2.5 text-sm font-semibold text-brand transition-colors hover:bg-brand-muted"
                  >
                    Sửa thông tin bàn {selectedTable.code}
                  </button>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
