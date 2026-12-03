import { type FormEvent, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { TableFloorMap } from '../components/TableFloorMap';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/authApi';
import {
  createArea,
  createTable,
  deactivateArea,
  fetchAreas,
  fetchTables,
  restoreTable,
  softDeleteTable,
  updateArea,
  updateTable,
} from '../services/tablesApi';
import type {
  AreaItem,
  AreaPayload,
  TableItem,
  TablePayload,
  TableStatus,
} from '../types/tables';

interface AreaFormState {
  name: string;
  code: string;
  description: string;
  sort_order: string;
}

interface TableFormState {
  area_id: string;
  code: string;
  capacity: string;
  can_combine: boolean;
  status: TableStatus;
}

const EMPTY_AREA_FORM: AreaFormState = {
  name: '',
  code: '',
  description: '',
  sort_order: '0',
};

const EMPTY_TABLE_FORM: TableFormState = {
  area_id: '',
  code: '',
  capacity: '4',
  can_combine: false,
  status: 'active',
};

export function TableManagementPage() {
  const { user } = useAuth();
  const isManager = user?.role === 'manager';

  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<'floor_map' | 'tables' | 'areas'>(
    'floor_map',
  );
  const [search, setSearch] = useState('');
  const [areaFilter, setAreaFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [includeDeleted, setIncludeDeleted] = useState<boolean>(isManager);

  const [editingTable, setEditingTable] = useState<TableItem | null>(null);
  const [tableForm, setTableForm] = useState<TableFormState>(EMPTY_TABLE_FORM);
  const [tableFieldErrors, setTableFieldErrors] = useState<
    Record<string, string>
  >({});

  const [editingArea, setEditingArea] = useState<AreaItem | null>(null);
  const [areaForm, setAreaForm] = useState<AreaFormState>(EMPTY_AREA_FORM);
  const [areaFieldErrors, setAreaFieldErrors] = useState<
    Record<string, string>
  >({});

  const [feedback, setFeedback] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  const areasQuery = useQuery({
    queryKey: ['ops-areas'],
    queryFn: () => fetchAreas(true),
  });

  const tablesQuery = useQuery({
    queryKey: [
      'ops-tables',
      search,
      areaFilter,
      statusFilter,
      isManager ? includeDeleted : false,
    ],
    queryFn: () =>
      fetchTables({
        q: search.trim() || undefined,
        area_id: areaFilter === 'all' ? undefined : Number(areaFilter),
        status_filter: statusFilter === 'all' ? undefined : statusFilter,
        include_deleted: isManager ? includeDeleted : false,
      }),
  });

  const activeAreas = useMemo(
    () => (areasQuery.data?.items ?? []).filter((area) => area.is_active),
    [areasQuery.data],
  );

  const invalidateAllTableQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['ops-areas'] }),
      queryClient.invalidateQueries({ queryKey: ['ops-tables'] }),
      queryClient.invalidateQueries({ queryKey: ['ops-area-layout'] }),
    ]);
  };

  // --- Mutations Khu vực ---
  const createAreaMutation = useMutation({
    mutationFn: (payload: AreaPayload) => createArea(payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setAreaForm(EMPTY_AREA_FORM);
      setAreaFieldErrors({});
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setAreaFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const updateAreaMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Partial<AreaPayload>;
    }) => updateArea(id, payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setEditingArea(null);
      setAreaForm(EMPTY_AREA_FORM);
      setAreaFieldErrors({});
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setAreaFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const deactivateAreaMutation = useMutation({
    mutationFn: (id: number) => deactivateArea(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  // --- Mutations Bàn ăn ---
  const createTableMutation = useMutation({
    mutationFn: (payload: TablePayload) => createTable(payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setTableForm((prev) => ({
        ...EMPTY_TABLE_FORM,
        area_id: prev.area_id,
      }));
      setTableFieldErrors({});
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setTableFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const updateTableMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Partial<TablePayload>;
    }) => updateTable(id, payload),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      setEditingTable(null);
      setTableForm(EMPTY_TABLE_FORM);
      setTableFieldErrors({});
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setTableFieldErrors(parsed.fieldErrors);
      setFeedback({ type: 'error', text: parsed.message });
    },
  });

  const deleteTableMutation = useMutation({
    mutationFn: (id: number) => softDeleteTable(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const restoreTableMutation = useMutation({
    mutationFn: (id: number) => restoreTable(id),
    onSuccess: async (res) => {
      setFeedback({ type: 'success', text: res.message });
      await invalidateAllTableQueries();
    },
    onError: (err) => {
      setFeedback({ type: 'error', text: extractApiError(err).message });
    },
  });

  const handleTableSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFeedback(null);

    const errors: Record<string, string> = {};
    const cleanedCode = tableForm.code.trim().toUpperCase();
    const numericCapacity = Number(tableForm.capacity);
    const chosenAreaId = Number(tableForm.area_id || activeAreas[0]?.id || 0);

    if (!cleanedCode) {
      errors.code = 'Mã bàn không được để trống.';
    }
    if (!chosenAreaId || Number.isNaN(chosenAreaId)) {
      errors.area_id = 'Vui lòng chọn khu vực đang hoạt động.';
    }
    if (
      !tableForm.capacity.trim() ||
      Number.isNaN(numericCapacity) ||
      !Number.isInteger(numericCapacity) ||
      numericCapacity < 1
    ) {
      errors.capacity = 'Sức chứa bàn phải là số nguyên từ 1 chỗ trở lên.';
    }

    if (Object.keys(errors).length > 0) {
      setTableFieldErrors(errors);
      setFeedback({ type: 'error', text: Object.values(errors)[0] });
      return;
    }

    const payload: TablePayload = {
      area_id: chosenAreaId,
      code: cleanedCode,
      capacity: numericCapacity,
      can_combine: tableForm.can_combine,
      status: tableForm.status,
    };

    if (editingTable) {
      updateTableMutation.mutate({ id: editingTable.id, payload });
    } else {
      createTableMutation.mutate(payload);
    }
  };

  const handleAreaSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFeedback(null);

    const errors: Record<string, string> = {};
    const trimmedName = areaForm.name.trim();
    const parsedSort = Number(areaForm.sort_order || '0');

    if (!trimmedName) {
      errors.name = 'Tên khu vực không được để trống.';
    }
    if (Number.isNaN(parsedSort) || parsedSort < 0) {
      errors.sort_order = 'Thứ tự hiển thị phải từ 0 trở lên.';
    }

    if (Object.keys(errors).length > 0) {
      setAreaFieldErrors(errors);
      setFeedback({ type: 'error', text: Object.values(errors)[0] });
      return;
    }

    const payload: AreaPayload = {
      name: trimmedName,
      code: areaForm.code.trim().toUpperCase() || null,
      description: areaForm.description.trim() || null,
      sort_order: parsedSort,
    };

    if (editingArea) {
      updateAreaMutation.mutate({ id: editingArea.id, payload });
    } else {
      createAreaMutation.mutate(payload);
    }
  };

  const startEditTable = (tbl: TableItem) => {
    setActiveTab('tables');
    setEditingTable(tbl);
    setTableFieldErrors({});
    setFeedback(null);
    setTableForm({
      area_id: String(tbl.area_id),
      code: tbl.code,
      capacity: String(tbl.capacity),
      can_combine: tbl.can_combine,
      status: tbl.status,
    });
  };

  const cancelEditTable = () => {
    setEditingTable(null);
    setTableForm(EMPTY_TABLE_FORM);
    setTableFieldErrors({});
  };

  const startEditArea = (area: AreaItem) => {
    setActiveTab('areas');
    setEditingArea(area);
    setAreaFieldErrors({});
    setFeedback(null);
    setAreaForm({
      name: area.name,
      code: area.code ?? '',
      description: area.description ?? '',
      sort_order: String(area.sort_order),
    });
  };

  const cancelEditArea = () => {
    setEditingArea(null);
    setAreaForm(EMPTY_AREA_FORM);
    setAreaFieldErrors({});
  };

  const areasData = areasQuery.data;
  const tablesData = tablesQuery.data;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-2">
        <span className="inline-flex w-fit rounded-full bg-brand-soft px-3 py-1 text-xs font-semibold text-brand">
          {isManager
            ? 'FR-04 • US-13 & US-14 • Quản lý Khu vực & Sơ đồ bàn'
            : 'FR-04 • US-13 & US-14 • Quyền Nhân viên (Chỉ xem)'}
        </span>
        <h1 className="font-serif text-3xl font-semibold text-brand sm:text-4xl">
          {isManager ? 'Sơ đồ bàn & Quản lý khu vực' : 'Sơ đồ bàn trực quan'}
        </h1>
        <p className="text-sm text-stone-600">
          {isManager
            ? 'Sắp xếp bố trí bàn trực quan bằng kéo thả theo khu vực, đồng thời khai báo khu vực, mã bàn duy nhất, sức chứa và bàn ghép.'
            : 'Chế độ chỉ xem dành cho Nhân viên theo dõi bố trí bàn thực tế, sức chứa và tình trạng hoạt động theo từng khu vực.'}
        </p>
      </div>

      {/* Thống kê tổng quan */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Khu vực hoạt động</p>
          <p className="mt-1 text-2xl font-semibold text-brand">
            {areasData?.active_count ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Bàn đang hoạt động</p>
          <p className="mt-1 text-2xl font-semibold text-emerald-700">
            {tablesData?.active_count ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">Tổng sức chứa</p>
          <p className="mt-1 text-2xl font-semibold text-stone-900">
            {tablesData?.total_active_capacity ?? 0}{' '}
            <span className="text-sm font-normal text-stone-500">chỗ</span>
          </p>
        </div>
        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
          <p className="text-xs font-medium text-stone-500">
            Ngưng sử dụng / Có thể ghép
          </p>
          <p className="mt-1 text-2xl font-semibold text-stone-700">
            {tablesData?.inactive_count ?? 0}
            <span className="mx-1.5 text-base font-normal text-stone-400">/</span>
            <span className="text-brand">{tablesData?.combinable_count ?? 0}</span>
          </p>
        </div>
      </div>

      {/* Thông báo phản hồi */}
      {feedback && (
        <div
          role={feedback.type === 'error' ? 'alert' : 'status'}
          className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
            feedback.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-cancel-text/30 bg-cancel-bg text-cancel-text'
          }`}
        >
          <span>{feedback.text}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="text-xs font-semibold opacity-75 hover:opacity-100"
          >
            Đóng
          </button>
        </div>
      )}

      {/* Tabs Sơ đồ trực quan / Danh sách bàn / Khu vực */}
      <div
        role="tablist"
        aria-label="Phân mục quản lý bàn"
        className="flex flex-wrap gap-2 border-b border-stone-200 pb-3"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'floor_map'}
          onClick={() => setActiveTab('floor_map')}
          className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === 'floor_map'
              ? 'bg-brand text-white shadow-sm'
              : 'bg-white text-stone-700 hover:bg-brand-soft'
          }`}
        >
          Sơ đồ trực quan
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'tables'}
          onClick={() => setActiveTab('tables')}
          className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === 'tables'
              ? 'bg-brand text-white shadow-sm'
              : 'bg-white text-stone-700 hover:bg-brand-soft'
          }`}
        >
          Danh sách bàn ({tablesData?.total ?? 0})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'areas'}
          onClick={() => setActiveTab('areas')}
          className={`rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === 'areas'
              ? 'bg-brand text-white shadow-sm'
              : 'bg-white text-stone-700 hover:bg-brand-soft'
          }`}
        >
          Khu vực ({areasData?.total ?? 0})
        </button>
      </div>

      {/* ================= TAB SƠ ĐỒ BÀN TRỰC QUAN (US-14) ================= */}
      {activeTab === 'floor_map' && (
        <TableFloorMap
          areas={areasData?.items ?? []}
          isManager={isManager}
          onEditTableInfo={startEditTable}
          onFeedback={setFeedback}
        />
      )}

      {/* ================= TAB DANH SÁCH BÀN ================= */}
      {activeTab === 'tables' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          {/* Form thêm / sửa bàn — chỉ Quản lý */}
          {isManager && (
            <section className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-serif text-2xl font-semibold text-brand">
                  {editingTable
                    ? `Sửa bàn: ${editingTable.code}`
                    : 'Thêm bàn mới'}
                </h2>
                {editingTable && (
                  <button
                    type="button"
                    onClick={cancelEditTable}
                    className="text-xs font-medium text-stone-500 hover:text-stone-800"
                  >
                    Hủy sửa
                  </button>
                )}
              </div>

              <form
                onSubmit={handleTableSubmit}
                className="mt-5 space-y-4"
                noValidate
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="table-code-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Mã bàn (duy nhất) *
                    </label>
                    <input
                      id="table-code-input"
                      type="text"
                      value={tableForm.code}
                      onChange={(e) =>
                        setTableForm((prev) => ({
                          ...prev,
                          code: e.target.value,
                        }))
                      }
                      placeholder="VD: SV-07, T1-05"
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm uppercase focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {tableFieldErrors.code && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {tableFieldErrors.code}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="table-capacity-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Số chỗ ngồi *
                    </label>
                    <input
                      id="table-capacity-input"
                      type="number"
                      min={1}
                      max={50}
                      step={1}
                      value={tableForm.capacity}
                      onChange={(e) =>
                        setTableForm((prev) => ({
                          ...prev,
                          capacity: e.target.value,
                        }))
                      }
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {tableFieldErrors.capacity && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {tableFieldErrors.capacity}
                      </p>
                    )}
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="table-area-select"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Khu vực *
                  </label>
                  <select
                    id="table-area-select"
                    value={
                      tableForm.area_id ||
                      (activeAreas[0] ? String(activeAreas[0].id) : '')
                    }
                    onChange={(e) =>
                      setTableForm((prev) => ({
                        ...prev,
                        area_id: e.target.value,
                      }))
                    }
                    className="mt-1.5 w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  >
                    {activeAreas.length === 0 ? (
                      <option value="">Chưa có khu vực đang hoạt động</option>
                    ) : (
                      activeAreas.map((area) => (
                        <option key={area.id} value={area.id}>
                          {area.name} {area.code ? `(${area.code})` : ''}
                        </option>
                      ))
                    )}
                  </select>
                  {tableFieldErrors.area_id && (
                    <p className="mt-1 text-xs text-cancel-text">
                      {tableFieldErrors.area_id}
                    </p>
                  )}
                </div>

                <div>
                  <label
                    htmlFor="table-status-select"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Trạng thái bàn
                  </label>
                  <select
                    id="table-status-select"
                    value={tableForm.status}
                    onChange={(e) =>
                      setTableForm((prev) => ({
                        ...prev,
                        status: e.target.value as TableStatus,
                      }))
                    }
                    className="mt-1.5 w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  >
                    <option value="active">Đang hoạt động (nhận đơn mới)</option>
                    <option value="inactive">
                      Ngưng sử dụng (không nhận đơn mới)
                    </option>
                  </select>
                </div>

                <label className="flex items-center gap-2.5 rounded-xl border border-stone-200/80 bg-cream/60 px-3.5 py-3 text-sm text-stone-700">
                  <input
                    type="checkbox"
                    checked={tableForm.can_combine}
                    onChange={(e) =>
                      setTableForm((prev) => ({
                        ...prev,
                        can_combine: e.target.checked,
                      }))
                    }
                    className="h-4 w-4 rounded border-stone-300 text-brand focus:ring-brand"
                  />
                  <span>Có thể ghép bàn khi tiếp đoàn khách đông</span>
                </label>

                <div className="flex items-center gap-3 pt-1">
                  <button
                    type="submit"
                    disabled={
                      createTableMutation.isPending ||
                      updateTableMutation.isPending
                    }
                    className="flex-1 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:opacity-60"
                  >
                    {editingTable ? 'Lưu cập nhật bàn' : '+ Thêm bàn mới'}
                  </button>
                  {editingTable && (
                    <button
                      type="button"
                      onClick={cancelEditTable}
                      className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-medium text-stone-600 hover:bg-stone-100"
                    >
                      Hủy
                    </button>
                  )}
                </div>
              </form>
            </section>
          )}

          {/* Danh sách bàn */}
          <section
            className={`space-y-4 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm ${
              isManager ? 'xl:col-span-7' : 'xl:col-span-12'
            }`}
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm mã bàn, tên khu vực..."
                aria-label="Tìm kiếm bàn ăn"
                className="rounded-xl border border-stone-200 px-3.5 py-2 text-sm sm:col-span-5 focus:border-brand focus:outline-none"
              />
              <select
                value={areaFilter}
                onChange={(e) => setAreaFilter(e.target.value)}
                aria-label="Lọc theo khu vực"
                className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm sm:col-span-4"
              >
                <option value="all">Tất cả khu vực</option>
                {(areasData?.items ?? []).map((area) => (
                  <option key={area.id} value={area.id}>
                    {area.name} {!area.is_active ? '(Ngưng)' : ''}
                  </option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Lọc theo trạng thái bàn"
                className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm sm:col-span-3"
              >
                <option value="all">Mọi trạng thái</option>
                <option value="active">Đang hoạt động</option>
                <option value="inactive">Ngưng sử dụng</option>
              </select>
            </div>

            {isManager && (
              <label className="inline-flex items-center gap-2 text-xs text-stone-600">
                <input
                  type="checkbox"
                  checked={includeDeleted}
                  onChange={(e) => setIncludeDeleted(e.target.checked)}
                  className="rounded border-stone-300 text-brand focus:ring-brand"
                />
                Hiển thị cả bàn đã ẩn (xóa mềm)
              </label>
            )}

            {tablesQuery.isLoading ? (
              <p className="py-8 text-center text-sm text-stone-500">
                Đang tải danh sách bàn...
              </p>
            ) : !tablesData || tablesData.items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-stone-200 py-8 text-center text-sm text-stone-500">
                Chưa có bàn ăn nào khớp bộ lọc.
              </p>
            ) : (
              <div className="space-y-3">
                {tablesData.items.map((tbl) => (
                  <div
                    key={tbl.id}
                    data-testid={`table-row-${tbl.id}`}
                    className={`flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between ${
                      tbl.is_deleted
                        ? 'border-stone-200 bg-stone-50/80 opacity-80'
                        : tbl.status === 'inactive'
                          ? 'border-stone-200 bg-stone-50/50'
                          : 'border-stone-200/80 bg-white'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-serif text-xl font-semibold text-brand">
                          {tbl.code}
                        </span>
                        <span className="rounded-full bg-cream-subtle px-2.5 py-0.5 text-xs font-medium text-stone-700">
                          {tbl.capacity} chỗ
                        </span>
                        {tbl.can_combine && (
                          <span className="rounded-full bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand">
                            Có thể ghép
                          </span>
                        )}
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            tbl.is_deleted
                              ? 'bg-cancel-bg text-cancel-text'
                              : tbl.status === 'active'
                                ? 'bg-emerald-50 text-emerald-800'
                                : 'bg-stone-200 text-stone-700'
                          }`}
                        >
                          {tbl.is_deleted ? 'Đã ẩn' : tbl.status_label}
                        </span>
                        {tbl.has_future_reservations && (
                          <span className="rounded-full bg-hold-bg px-2.5 py-0.5 text-[11px] font-semibold text-hold-text">
                            Có {tbl.future_reservation_count} đơn tương lai
                          </span>
                        )}
                      </div>

                      <p className="text-xs text-stone-500">
                        Khu vực: <strong className="text-stone-700">{tbl.area_name}</strong>
                        {' • '}
                        {tbl.can_accept_new_orders
                          ? 'Sẵn sàng nhận đơn đặt chỗ mới'
                          : 'Không nhận đơn đặt chỗ mới'}
                      </p>
                    </div>

                    {isManager && (
                      <div className="flex shrink-0 flex-wrap items-center gap-2">
                        {!tbl.is_deleted && (
                          <>
                            <button
                              type="button"
                              onClick={() => startEditTable(tbl)}
                              className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                            >
                              Sửa
                            </button>
                            {tbl.status === 'active' ? (
                              <button
                                type="button"
                                disabled={
                                  tbl.has_future_reservations ||
                                  updateTableMutation.isPending
                                }
                                title={
                                  tbl.has_future_reservations
                                    ? 'Chặn ngưng sử dụng vì bàn đang có đơn đặt chỗ trong tương lai'
                                    : 'Chuyển bàn sang Ngưng sử dụng'
                                }
                                onClick={() =>
                                  updateTableMutation.mutate({
                                    id: tbl.id,
                                    payload: { status: 'inactive' },
                                  })
                                }
                                className="rounded-lg border border-amber-300 bg-hold-bg/70 px-3 py-1.5 text-xs font-semibold text-hold-text hover:bg-hold-bg disabled:cursor-not-allowed disabled:opacity-50"
                              >
                                Ngưng sử dụng
                              </button>
                            ) : (
                              <button
                                type="button"
                                disabled={updateTableMutation.isPending}
                                onClick={() =>
                                  updateTableMutation.mutate({
                                    id: tbl.id,
                                    payload: { status: 'active' },
                                  })
                                }
                                className="rounded-lg bg-brand-soft px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-muted"
                              >
                                Mở hoạt động
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={
                                tbl.has_future_reservations ||
                                tbl.has_any_reservations ||
                                deleteTableMutation.isPending
                              }
                              title={
                                tbl.has_future_reservations
                                  ? 'Không thể xóa bàn đang có đơn trong tương lai'
                                  : tbl.has_any_reservations
                                    ? 'Bàn đã có lịch sử đơn — chỉ được chuyển Ngưng sử dụng'
                                    : 'Ẩn (xóa mềm) bàn ăn'
                              }
                              onClick={() => deleteTableMutation.mutate(tbl.id)}
                              className="rounded-lg border border-cancel-text/30 bg-cancel-bg/60 px-3 py-1.5 text-xs font-semibold text-cancel-text hover:bg-cancel-bg disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {tbl.has_future_reservations ||
                              tbl.has_any_reservations
                                ? 'Không thể xóa'
                                : 'Ẩn bàn'}
                            </button>
                          </>
                        )}

                        {tbl.is_deleted && (
                          <button
                            type="button"
                            disabled={restoreTableMutation.isPending}
                            onClick={() => restoreTableMutation.mutate(tbl.id)}
                            className="rounded-lg bg-brand-soft px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-muted"
                          >
                            Khôi phục
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================= TAB QUẢN LÝ KHU VỰC ================= */}
      {activeTab === 'areas' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          {isManager && (
            <section className="rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm xl:col-span-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-serif text-2xl font-semibold text-brand">
                  {editingArea
                    ? `Sửa khu vực: ${editingArea.name}`
                    : 'Tạo khu vực mới'}
                </h2>
                {editingArea && (
                  <button
                    type="button"
                    onClick={cancelEditArea}
                    className="text-xs font-medium text-stone-500 hover:text-stone-800"
                  >
                    Hủy sửa
                  </button>
                )}
              </div>

              <form
                onSubmit={handleAreaSubmit}
                className="mt-5 space-y-4"
                noValidate
              >
                <div>
                  <label
                    htmlFor="area-name-input"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Tên khu vực *
                  </label>
                  <input
                    id="area-name-input"
                    type="text"
                    value={areaForm.name}
                    onChange={(e) =>
                      setAreaForm((prev) => ({ ...prev, name: e.target.value }))
                    }
                    placeholder="VD: Sân vườn, Tầng trệt, Phòng riêng VIP"
                    className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  />
                  {areaFieldErrors.name && (
                    <p className="mt-1 text-xs text-cancel-text">
                      {areaFieldErrors.name}
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="area-code-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Mã viết tắt
                    </label>
                    <input
                      id="area-code-input"
                      type="text"
                      value={areaForm.code}
                      onChange={(e) =>
                        setAreaForm((prev) => ({
                          ...prev,
                          code: e.target.value,
                        }))
                      }
                      placeholder="VD: SV, T1, VIP"
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm uppercase focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {areaFieldErrors.code && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {areaFieldErrors.code}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="area-sort-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                    >
                      Thứ tự hiển thị
                    </label>
                    <input
                      id="area-sort-input"
                      type="number"
                      min={0}
                      step={1}
                      value={areaForm.sort_order}
                      onChange={(e) =>
                        setAreaForm((prev) => ({
                          ...prev,
                          sort_order: e.target.value,
                        }))
                      }
                      className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                    />
                    {areaFieldErrors.sort_order && (
                      <p className="mt-1 text-xs text-cancel-text">
                        {areaFieldErrors.sort_order}
                      </p>
                    )}
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="area-desc-input"
                    className="block text-xs font-semibold uppercase tracking-wider text-stone-600"
                  >
                    Mô tả không gian
                  </label>
                  <textarea
                    id="area-desc-input"
                    rows={3}
                    value={areaForm.description}
                    onChange={(e) =>
                      setAreaForm((prev) => ({
                        ...prev,
                        description: e.target.value,
                      }))
                    }
                    placeholder="Đặc điểm không gian, phù hợp nhóm khách..."
                    className="mt-1.5 w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/15"
                  />
                </div>

                <div className="flex items-center gap-3 pt-1">
                  <button
                    type="submit"
                    disabled={
                      createAreaMutation.isPending ||
                      updateAreaMutation.isPending
                    }
                    className="flex-1 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-dark disabled:opacity-60"
                  >
                    {editingArea ? 'Lưu cập nhật khu vực' : '+ Tạo khu vực'}
                  </button>
                  {editingArea && (
                    <button
                      type="button"
                      onClick={cancelEditArea}
                      className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-medium text-stone-600 hover:bg-stone-100"
                    >
                      Hủy
                    </button>
                  )}
                </div>
              </form>
            </section>
          )}

          <section
            className={`space-y-3 rounded-2xl border border-stone-200/80 bg-white p-6 shadow-sm ${
              isManager ? 'xl:col-span-7' : 'xl:col-span-12'
            }`}
          >
            <h2 className="font-serif text-2xl font-semibold text-brand">
              Danh sách khu vực nhà hàng
            </h2>

            {areasQuery.isLoading ? (
              <p className="py-8 text-center text-sm text-stone-500">
                Đang tải khu vực...
              </p>
            ) : !areasData || areasData.items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-stone-200 py-8 text-center text-sm text-stone-500">
                Chưa có khu vực bàn ăn nào.
              </p>
            ) : (
              <div className="space-y-3">
                {areasData.items.map((area) => (
                  <div
                    key={area.id}
                    data-testid={`area-row-${area.id}`}
                    className={`flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between ${
                      !area.is_active
                        ? 'border-stone-200 bg-stone-50/80 opacity-80'
                        : 'border-stone-200/80 bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold text-stone-900">
                          {area.name}
                        </p>
                        {area.code && (
                          <span className="rounded bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-600">
                            {area.code}
                          </span>
                        )}
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            area.is_active
                              ? 'bg-brand-soft text-brand'
                              : 'bg-cancel-bg text-cancel-text'
                          }`}
                        >
                          {area.is_active ? 'Đang hoạt động' : 'Ngưng hoạt động'}
                        </span>
                        {area.future_reservation_count > 0 && (
                          <span className="rounded-full bg-hold-bg px-2.5 py-0.5 text-[11px] font-semibold text-hold-text">
                            {area.future_reservation_count} đơn tương lai
                          </span>
                        )}
                      </div>
                      {area.description && (
                        <p className="mt-1 text-xs text-stone-600">
                          {area.description}
                        </p>
                      )}
                      <p className="mt-1 text-xs text-stone-500">
                        {area.active_table_count}/{area.total_table_count} bàn hoạt động • Tổng sức chứa{' '}
                        <strong className="text-stone-700">
                          {area.total_capacity} chỗ
                        </strong>
                      </p>
                    </div>

                    {isManager && (
                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          type="button"
                          onClick={() => startEditArea(area)}
                          className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          Sửa
                        </button>
                        {area.is_active ? (
                          <button
                            type="button"
                            onClick={() => deactivateAreaMutation.mutate(area.id)}
                            disabled={
                              area.future_reservation_count > 0 ||
                              deactivateAreaMutation.isPending
                            }
                            className="rounded-lg border border-cancel-text/30 bg-cancel-bg/60 px-3 py-1.5 text-xs font-semibold text-cancel-text hover:bg-cancel-bg disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            Ngưng khu vực
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() =>
                              updateAreaMutation.mutate({
                                id: area.id,
                                payload: { is_active: true },
                              })
                            }
                            disabled={updateAreaMutation.isPending}
                            className="rounded-lg bg-brand-soft px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand-muted"
                          >
                            Bật lại
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
