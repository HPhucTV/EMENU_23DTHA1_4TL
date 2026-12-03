import {
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { extractApiError } from '../services/authApi';
import { fetchAreaLayout, updateAreaLayout } from '../services/tablesApi';
import type { AreaItem, TableItem } from '../types/tables';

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

  const layoutQuery = useQuery({
    queryKey: ['ops-area-layout', selectedAreaId],
    queryFn: () => fetchAreaLayout(selectedAreaId!),
    enabled: selectedAreaId !== null,
  });

  const tables = useMemo(
    () => layoutQuery.data?.items ?? [],
    [layoutQuery.data],
  );

  // Khi đổi khu vực hoặc nhận dữ liệu mới từ server (lúc không có thay đổi nháp)
  useEffect(() => {
    if (!layoutQuery.data) {
      return;
    }
    const initial: Record<number, Point> = {};
    for (const tbl of layoutQuery.data.items) {
      initial[tbl.id] = {
        x: Math.max(MIN_X, Math.min(MAX_X, tbl.pos_x)),
        y: Math.max(MIN_Y, Math.min(MAX_Y, tbl.pos_y)),
      };
    }
    setDraftPositions(initial);
    setHasUnsavedChanges(false);

    setSelectedTableId((prev) => {
      if (prev && layoutQuery.data.items.some((t) => t.id === prev)) {
        return prev;
      }
      return layoutQuery.data.items[0]?.id ?? null;
    });
  }, [layoutQuery.data]);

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
    table: TableItem,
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
    table: TableItem,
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

  const activeCount = tables.filter((t) => t.status === 'active').length;
  const inactiveCount = tables.filter((t) => t.status === 'inactive').length;
  const combinableCount = tables.filter((t) => t.can_combine).length;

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
      {/* Thanh điều khiển sơ đồ theo khu vực giống Figma 07_so_do_ban.png */}
      <div className="flex flex-col gap-3 rounded-2xl border border-stone-200/80 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <label
              htmlFor="floor-area-select"
              className="text-xs font-semibold uppercase tracking-wider text-stone-500"
            >
              Khu vực:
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
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-stone-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-brand-soft border border-brand/30" />
              Hoạt động · {activeCount}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-stone-200 border border-stone-300" />
              Ngưng · {inactiveCount}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-hold-bg border border-amber-300" />
              Có thể ghép · {combinableCount}
            </span>
          </div>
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

      {isManager && isEditingLayout && (
        <div
          role="status"
          className="rounded-xl border border-brand/25 bg-brand-soft/60 px-4 py-2.5 text-xs text-brand"
        >
          <strong>Đang ở chế độ kéo thả:</strong> Nhấn giữ và kéo từng bàn đến vị trí thực tế trên sơ đồ (hoặc dùng phím mũi tên / nhập tọa độ bên phải), sau đó bấm{' '}
          <strong>Lưu vị trí</strong> để cập nhật cho toàn bộ nhân viên.
        </div>
      )}

      {/* Bố cục 2 cột giống Figma 07_so_do_ban.png */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 xl:items-start">
        {/* Cột trái: Canvas sơ đồ bàn trực quan */}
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
              Khu vực {layoutQuery.data?.area_name ?? ''}
            </div>

            {/* Lối đi minh họa ở giữa giống Figma */}
            <div className="pointer-events-none absolute inset-y-8 left-1/2 flex w-14 -translate-x-1/2 items-end justify-center rounded-lg bg-amber-100/35 pb-2">
              <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-stone-400">
                Lối đi
              </span>
            </div>

            {layoutQuery.isLoading ? (
              <div className="flex h-full items-center justify-center text-sm text-stone-500">
                Đang tải sơ đồ khu vực...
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
                const isInactive = tbl.status === 'inactive';
                const chairs = getChairCounts(tbl.capacity);

                return (
                  <div
                    key={tbl.id}
                    role="button"
                    tabIndex={0}
                    data-testid={`floor-table-${tbl.id}`}
                    aria-label={`Bàn ${tbl.code}, ${tbl.capacity} chỗ, ${tbl.status_label}`}
                    onPointerDown={(e) => handlePointerDown(e, tbl)}
                    onKeyDown={(e) => handleTableKeyDown(e, tbl)}
                    onClick={() => setSelectedTableId(tbl.id)}
                    style={{
                      left: `${pos.x}px`,
                      top: `${pos.y}px`,
                      width: `${TABLE_CARD_WIDTH}px`,
                      touchAction: isEditingLayout ? 'none' : 'auto',
                    }}
                    className={`absolute flex flex-col items-center transition-shadow ${
                      isManager && isEditingLayout
                        ? isDragging
                          ? 'z-30 cursor-grabbing scale-[1.03]'
                          : 'z-10 cursor-grab hover:z-20'
                        : 'z-10 cursor-pointer'
                    }`}
                  >
                    {/* Ghế phía trên bàn */}
                    <div className="mb-1.5 flex items-center justify-center gap-2">
                      {Array.from({ length: chairs.top }).map((_, idx) => (
                        <span
                          key={`top-${idx}`}
                          className={`h-2 w-7 rounded-full ${
                            isInactive
                              ? 'bg-stone-300'
                              : isSelected
                                ? 'bg-brand'
                                : 'bg-brand-muted'
                          }`}
                        />
                      ))}
                    </div>

                    {/* Mặt bàn */}
                    <div
                      className={`w-full rounded-xl border px-3 py-3 text-center transition-all ${
                        isInactive
                          ? 'border-stone-300 bg-stone-200/90 text-stone-600'
                          : isSelected
                            ? 'border-brand bg-brand text-white shadow-md ring-2 ring-brand/25'
                            : 'border-brand/20 bg-brand-soft text-brand hover:border-brand/50'
                      }`}
                    >
                      <div className="flex items-center justify-center gap-1.5">
                        <span className="font-semibold tracking-wide">
                          {tbl.code}
                        </span>
                        {tbl.can_combine && (
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              isSelected && !isInactive
                                ? 'bg-white/20 text-white'
                                : 'bg-hold-bg text-hold-text'
                            }`}
                          >
                            Ghép
                          </span>
                        )}
                      </div>
                      <p
                        className={`mt-0.5 text-xs ${
                          isSelected && !isInactive
                            ? 'text-emerald-100'
                            : 'text-stone-600'
                        }`}
                      >
                        {tbl.capacity} chỗ
                      </p>
                    </div>

                    {/* Ghế phía dưới bàn */}
                    <div className="mt-1.5 flex items-center justify-center gap-2">
                      {Array.from({ length: chairs.bottom }).map((_, idx) => (
                        <span
                          key={`bot-${idx}`}
                          className={`h-2 w-7 rounded-full ${
                            isInactive
                              ? 'bg-stone-300'
                              : isSelected
                                ? 'bg-brand'
                                : 'bg-brand-muted'
                          }`}
                        />
                      ))}
                    </div>

                    <span className="mt-1 text-[11px] font-medium text-stone-500">
                      {isInactive ? 'Ngưng' : 'Hoạt động'}
                    </span>
                  </div>
                );
              })
            )}
          </div>

          <p className="mt-3 text-xs text-stone-500">
            {isManager
              ? 'Chế độ Quản lý: có thể bấm "Chỉnh sửa sơ đồ" để kéo thả vị trí bàn và lưu bố trí theo từng khu vực.'
              : 'Chế độ Nhân viên: chỉ xem sơ đồ bố trí bàn thực tế, không chỉnh sửa vị trí.'}
          </p>
        </div>

        {/* Cột phải: Panel chi tiết bàn đang chọn giống Figma 07_so_do_ban.png */}
        <aside className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-4">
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
                <p className="mt-1 text-xs font-semibold uppercase tracking-[0.14em] text-stone-500">
                  {selectedTable.status_label} · {selectedTable.capacity} chỗ
                </p>
              </div>

              <dl className="space-y-3 text-sm">
                <div>
                  <dt className="text-xs text-stone-500">Khu vực</dt>
                  <dd className="font-semibold text-stone-900">
                    {selectedTable.area_name}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-stone-500">Khả năng ghép bàn</dt>
                  <dd className="font-semibold text-stone-900">
                    {selectedTable.can_combine
                      ? 'Có thể ghép cho đoàn đông'
                      : 'Bàn đơn cố định'}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-stone-500">Nhận đặt chỗ mới</dt>
                  <dd
                    className={`font-semibold ${
                      selectedTable.can_accept_new_orders
                        ? 'text-emerald-700'
                        : 'text-cancel-text'
                    }`}
                  >
                    {selectedTable.can_accept_new_orders
                      ? 'Sẵn sàng nhận đơn'
                      : 'Ngưng nhận đơn mới'}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-stone-500">Đơn đặt chỗ tương lai</dt>
                  <dd className="font-semibold text-stone-900">
                    {selectedTable.future_reservation_count} đơn
                  </dd>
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
          )}
        </aside>
      </div>
    </div>
  );
}
