import { type FormEvent, useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { formatDateTimeGMT7, formatVND } from '../lib/formatters';
import { extractApiError } from '../services/authApi';
import {
  fetchBusinessConfigs,
  fetchConfigAuditLogs,
  resetBusinessConfigs,
  updateBusinessConfigs,
} from '../services/configsApi';
import type {
  BusinessConfigItem,
  BusinessConfigUpdatePayload,
  BusinessConfigValues,
} from '../types/configs';

const HHMM_PATTERN = /^([01]\d|2[0-3]):([0-5]\d)$/;

type EditableConfigKey = keyof BusinessConfigUpdatePayload;

const DEFAULT_FORM_VALUES: BusinessConfigValues = {
  timezone: 'Asia/Ho_Chi_Minh',
  currency: 'VND',
  opening_hour: '10:00',
  closing_hour: '22:00',
  slot_step_minutes: 30,
  serving_duration_minutes: 90,
  min_advance_hours: 2,
  max_advance_days: 30,
  temp_hold_minutes: 10,
  preorder_edit_cutoff_hours: 2,
  max_quantity_per_dish: 20,
  deposit_percent_with_food: 30,
  deposit_min_per_guest_vnd: 50000,
  refund_full_hours: 24,
  refund_half_hours: 2,
  reminder_first_hours: 24,
  reminder_second_hours: 2,
  sms_reminder_2h_enabled: false,
  noshow_grace_minutes: 15,
};

function parseHhmmToMinutes(value: string): number | null {
  const trimmed = value.trim();
  const match = HHMM_PATTERN.exec(trimmed);
  if (!match) {
    return null;
  }
  return Number(match[1]) * 60 + Number(match[2]);
}

function formatAuditValueSummary(
  values: Record<string, string | number | boolean> | null,
): string {
  if (!values || Object.keys(values).length === 0) {
    return '—';
  }
  return Object.entries(values)
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(', ');
}

export function BusinessConfigPage() {
  const queryClient = useQueryClient();
  const [formValues, setFormValues] = useState<BusinessConfigValues>(DEFAULT_FORM_VALUES);
  const [reason, setReason] = useState('');
  const [confirmingReset, setConfirmingReset] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [feedbackBanner, setFeedbackBanner] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  const configsQuery = useQuery({
    queryKey: ['business-configs'],
    queryFn: fetchBusinessConfigs,
  });

  const auditLogsQuery = useQuery({
    queryKey: ['config-audit-logs'],
    queryFn: () => fetchConfigAuditLogs(15),
  });

  useEffect(() => {
    if (configsQuery.data?.values) {
      setFormValues(configsQuery.data.values);
    }
  }, [configsQuery.data]);

  const invalidateConfigData = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['business-configs'] }),
      queryClient.invalidateQueries({ queryKey: ['config-audit-logs'] }),
    ]);
  };

  const updateMutation = useMutation({
    mutationFn: (payload: BusinessConfigUpdatePayload) => updateBusinessConfigs(payload),
    onSuccess: async (res) => {
      setFormValues(res.config.values);
      setReason('');
      setFieldErrors({});
      setConfirmingReset(false);
      setFeedbackBanner({ type: 'success', text: res.message });
      await invalidateConfigData();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setFieldErrors(parsed.fieldErrors);
      setFeedbackBanner({ type: 'error', text: parsed.message });
    },
  });

  const resetMutation = useMutation({
    mutationFn: (resetReason?: string) => resetBusinessConfigs(resetReason),
    onSuccess: async (res) => {
      setFormValues(res.config.values);
      setReason('');
      setFieldErrors({});
      setConfirmingReset(false);
      setFeedbackBanner({ type: 'success', text: res.message });
      await invalidateConfigData();
    },
    onError: (err) => {
      const parsed = extractApiError(err);
      setFeedbackBanner({ type: 'error', text: parsed.message });
    },
  });

  const handleFieldChange = (
    item: BusinessConfigItem,
    rawValue: string | boolean,
  ) => {
    setFeedbackBanner(null);
    setConfirmingReset(false);
    setFieldErrors((prev) => {
      if (!prev[item.key]) {
        return prev;
      }
      const next = { ...prev };
      delete next[item.key];
      return next;
    });

    setFormValues((prev) => {
      if (item.value_type === 'boolean') {
        return { ...prev, [item.key]: Boolean(rawValue) };
      }
      if (item.value_type === 'integer') {
        const parsed = rawValue === '' ? 0 : Number(rawValue);
        return {
          ...prev,
          [item.key]: Number.isNaN(parsed) ? 0 : Math.trunc(parsed),
        };
      }
      return { ...prev, [item.key]: String(rawValue) };
    });
  };

  const validateClientForm = (): Record<string, string> => {
    const errors: Record<string, string> = {};
    const items = configsQuery.data?.items ?? [];

    for (const item of items) {
      if (!item.editable) {
        continue;
      }
      const val = formValues[item.key as keyof BusinessConfigValues];
      if (item.value_type === 'time') {
        if (typeof val !== 'string' || !HHMM_PATTERN.test(val.trim())) {
          errors[item.key] = `${item.label} phải đúng định dạng HH:MM (ví dụ: ${String(item.default_value)}).`;
        }
      } else if (item.value_type === 'integer') {
        if (typeof val !== 'number' || !Number.isInteger(val)) {
          errors[item.key] = `${item.label} phải là số nguyên hợp lệ.`;
        } else {
          if (item.allowed_values && !item.allowed_values.includes(val)) {
            errors[item.key] = `${item.label} chỉ chấp nhận: ${item.allowed_values.join(', ')}.`;
          }
          if (item.min_value !== null && val < item.min_value) {
            errors[item.key] = `${item.label} phải từ ${item.min_value} trở lên.`;
          }
          if (item.max_value !== null && val > item.max_value) {
            errors[item.key] = `${item.label} không vượt quá ${item.max_value}.`;
          }
        }
      }
    }

    const openMin = parseHhmmToMinutes(formValues.opening_hour);
    const closeMin = parseHhmmToMinutes(formValues.closing_hour);
    if (openMin !== null && closeMin !== null) {
      if (openMin >= closeMin) {
        errors.closing_hour = 'Giờ đóng cửa phải lớn hơn giờ mở cửa phục vụ.';
      } else if (closeMin - openMin < formValues.serving_duration_minutes) {
        errors.serving_duration_minutes =
          'Khoảng thời gian mở cửa phải đủ cho tối thiểu 1 lượt phục vụ.';
      }
    }

    if (formValues.max_advance_days * 24 <= formValues.min_advance_hours) {
      errors.max_advance_days =
        'Số ngày đặt trước tối đa phải lớn hơn thời gian đặt trước tối thiểu.';
    }

    if (formValues.refund_half_hours >= formValues.refund_full_hours) {
      errors.refund_half_hours =
        'Mốc hoàn cọc 50% phải nhỏ hơn mốc hoàn cọc 100%.';
    }

    if (formValues.reminder_second_hours >= formValues.reminder_first_hours) {
      errors.reminder_second_hours =
        'Mốc nhắc lịch lần 2 (sát giờ) phải nhỏ hơn mốc nhắc lịch lần 1.';
    }

    return errors;
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFeedbackBanner(null);

    const errors = validateClientForm();
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      setFeedbackBanner({
        type: 'error',
        text: Object.values(errors)[0],
      });
      return;
    }

    const payload: BusinessConfigUpdatePayload = {
      opening_hour: formValues.opening_hour.trim(),
      closing_hour: formValues.closing_hour.trim(),
      slot_step_minutes: formValues.slot_step_minutes,
      serving_duration_minutes: formValues.serving_duration_minutes,
      min_advance_hours: formValues.min_advance_hours,
      max_advance_days: formValues.max_advance_days,
      temp_hold_minutes: formValues.temp_hold_minutes,
      preorder_edit_cutoff_hours: formValues.preorder_edit_cutoff_hours,
      max_quantity_per_dish: formValues.max_quantity_per_dish,
      deposit_percent_with_food: formValues.deposit_percent_with_food,
      deposit_min_per_guest_vnd: formValues.deposit_min_per_guest_vnd,
      refund_full_hours: formValues.refund_full_hours,
      refund_half_hours: formValues.refund_half_hours,
      reminder_first_hours: formValues.reminder_first_hours,
      reminder_second_hours: formValues.reminder_second_hours,
      sms_reminder_2h_enabled: formValues.sms_reminder_2h_enabled,
      noshow_grace_minutes: formValues.noshow_grace_minutes,
    };

    const trimmedReason = reason.trim();
    if (trimmedReason) {
      payload.reason = trimmedReason;
    }

    updateMutation.mutate(payload);
  };

  const groups = configsQuery.data?.groups ?? [];
  const auditLogs = auditLogsQuery.data?.items ?? [];

  return (
    <div className="space-y-8">
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl sm:text-4xl font-semibold text-stone-900">
            Cài đặt tham số nghiệp vụ
          </h1>
          <p className="text-sm text-stone-600 mt-1">
            Điều chỉnh linh hoạt giờ mở cửa, thời lượng lượt, giữ chỗ, mức cọc, hoàn cọc và nhắc lịch mà không cần sửa mã nguồn (US-20).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700">
            Múi giờ: {formValues.timezone} (GMT+7)
          </span>
          <span className="inline-flex items-center rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700">
            Tiền tệ: {formValues.currency} (VNĐ)
          </span>
        </div>
      </div>

      {/* Cảnh báo bất biến (Non-retroactive) */}
      <div
        role="note"
        className="rounded-2xl border border-amber-300/80 bg-amber-50/90 px-5 py-4 text-sm text-amber-950"
      >
        <p className="font-semibold">
          Nguyên tắc không hồi tố (Chỉ áp dụng cho đơn đặt mới)
        </p>
        <p className="text-xs text-amber-900/90 mt-1 leading-relaxed">
          {configsQuery.data?.non_retroactive_notice ??
            'Mọi thay đổi tham số chỉ áp dụng cho các đơn đặt chỗ tạo mới sau thời điểm lưu. Các đơn đã tạo trước đó giữ nguyên khung giờ phục vụ, hạn giữ chỗ, tiền cọc và giá món đã chốt.'}
        </p>
      </div>

      {/* Thẻ tóm tắt trực tiếp chính sách hiện hành */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-2xl bg-white border border-stone-200/90 p-5">
          <p className="text-xs text-stone-500">Khung giờ & Lượt phục vụ</p>
          <p className="text-lg font-semibold text-stone-900 mt-1.5">
            {formValues.opening_hour} – {formValues.closing_hour} • {formValues.serving_duration_minutes} phút/lượt
          </p>
          <p className="text-xs text-stone-500 mt-1">
            Bước {formValues.slot_step_minutes}p • Đặt trước {formValues.min_advance_hours}h–{formValues.max_advance_days} ngày • Giữ bàn {formValues.temp_hold_minutes}p
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-stone-200/90 p-5">
          <p className="text-xs text-stone-500">Đặt món & Đặt cọc</p>
          <p className="text-lg font-semibold text-brand mt-1.5">
            Cọc {formValues.deposit_percent_with_food}% (có món) / {formatVND(formValues.deposit_min_per_guest_vnd)}/khách
          </p>
          <p className="text-xs text-stone-500 mt-1">
            Sửa món trước {formValues.preorder_edit_cutoff_hours}h • Tối đa {formValues.max_quantity_per_dish} phần/món
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-stone-200/90 p-5">
          <p className="text-xs text-stone-500">Chính sách Hoàn cọc & Nhắc lịch</p>
          <p className="text-lg font-semibold text-stone-900 mt-1.5">
            100% (≥ {formValues.refund_full_hours}h) • 50% ({formValues.refund_half_hours}–&lt;{formValues.refund_full_hours}h) • 0%
          </p>
          <p className="text-xs text-stone-500 mt-1">
            Nhắc trước {formValues.reminder_first_hours}h / {formValues.reminder_second_hours}h (SMS 2h: {formValues.sms_reminder_2h_enabled ? 'Bật' : 'Tắt'})
          </p>
        </div>
      </div>

      {feedbackBanner && (
        <div
          role={feedbackBanner.type === 'error' ? 'alert' : 'status'}
          className={`rounded-2xl border px-4 py-3 text-sm font-medium ${
            feedbackBanner.type === 'success'
              ? 'border-brand/20 bg-brand-soft text-brand'
              : 'border-cancel-text/30 bg-cancel-bg text-cancel-text'
          }`}
        >
          {feedbackBanner.text}
        </div>
      )}

      {configsQuery.isLoading ? (
        <div className="rounded-2xl bg-white border border-stone-200/90 p-8 text-sm text-stone-500">
          Đang tải tham số nghiệp vụ...
        </div>
      ) : configsQuery.isError ? (
        <div
          role="alert"
          className="rounded-2xl border border-cancel-text/30 bg-cancel-bg px-5 py-4 text-sm text-cancel-text"
        >
          Không thể tải cấu hình tham số nghiệp vụ. Vui lòng kiểm tra kết nối hoặc quyền Quản lý.
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-6" noValidate>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            {groups.map((group) => (
              <section
                key={group.group}
                aria-label={group.label}
                className="rounded-2xl bg-white border border-stone-200/90 p-6 space-y-5"
              >
                <div className="border-b border-stone-100 pb-3">
                  <h2 className="font-serif text-xl font-semibold text-stone-900">
                    {group.label}
                  </h2>
                  <p className="text-xs text-stone-500 mt-1">{group.description}</p>
                </div>

                <div className="space-y-4">
                  {group.items.map((item) => {
                    const key = item.key as EditableConfigKey;
                    const inputId = `cfg-${item.key}`;
                    const currentVal = formValues[item.key as keyof BusinessConfigValues];
                    const errMsg = fieldErrors[item.key];

                    if (item.value_type === 'boolean') {
                      const checked = Boolean(currentVal);
                      return (
                        <div
                          key={item.key}
                          className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5 flex items-start justify-between gap-4"
                        >
                          <div>
                            <label
                              htmlFor={inputId}
                              className="text-sm font-medium text-stone-900 block"
                            >
                              {item.label}
                            </label>
                            <p className="text-xs text-stone-500 mt-0.5">
                              {item.description}
                            </p>
                          </div>
                          <input
                            id={inputId}
                            name={String(key)}
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => handleFieldChange(item, e.target.checked)}
                            className="mt-1 h-4 w-4 rounded border-stone-300 text-brand focus:ring-brand"
                          />
                        </div>
                      );
                    }

                    return (
                      <div key={item.key} className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <label
                            htmlFor={inputId}
                            className="text-sm font-medium text-stone-800"
                          >
                            {item.label}
                          </label>
                          <span className="text-[11px] text-stone-400">
                            Mặc định: {String(item.default_value)}
                            {item.unit ? ` (${item.unit})` : ''}
                          </span>
                        </div>

                        <div className="flex items-center gap-2">
                          {item.allowed_values && item.allowed_values.length > 0 ? (
                            <select
                              id={inputId}
                              name={String(key)}
                              value={Number(currentVal)}
                              onChange={(e) => handleFieldChange(item, e.target.value)}
                              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-brand focus:outline-none"
                            >
                              {item.allowed_values.map((opt) => (
                                <option key={opt} value={opt}>
                                  {opt} {item.unit ?? ''}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              id={inputId}
                              name={String(key)}
                              type={item.value_type === 'integer' ? 'number' : 'text'}
                              min={item.min_value ?? undefined}
                              max={item.max_value ?? undefined}
                              step={item.key === 'deposit_min_per_guest_vnd' ? 1000 : 1}
                              value={String(currentVal)}
                              onChange={(e) => handleFieldChange(item, e.target.value)}
                              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-brand focus:outline-none"
                            />
                          )}
                          {item.unit && (
                            <span className="text-xs font-medium text-stone-500 shrink-0 min-w-[78px] text-right">
                              {item.unit}
                            </span>
                          )}
                        </div>

                        <p className="text-xs text-stone-500">{item.description}</p>
                        {errMsg && (
                          <p className="text-xs font-medium text-cancel-text">{errMsg}</p>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>

          {/* Thanh hành động Lưu / Khôi phục mặc định */}
          <div className="rounded-2xl bg-white border border-stone-200/90 p-6 flex flex-col lg:flex-row lg:items-end justify-between gap-4">
            <div className="flex-1">
              <label
                htmlFor="config-change-reason"
                className="block text-sm font-medium text-stone-800"
              >
                Lý do điều chỉnh tham số (tùy chọn — lưu vào nhật ký kiểm toán)
              </label>
              <input
                id="config-change-reason"
                type="text"
                maxLength={500}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="VD: Điều chỉnh chính sách cọc 40% dịp lễ cuối năm"
                className="mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-brand focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap items-center gap-3 shrink-0">
              {confirmingReset ? (
                <div className="flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2">
                  <span className="text-xs font-medium text-amber-950">
                    Xác nhận khôi phục mặc định SRS?
                  </span>
                  <button
                    type="button"
                    disabled={resetMutation.isPending}
                    onClick={() => resetMutation.mutate(reason.trim() || undefined)}
                    className="rounded-lg bg-amber-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-800 disabled:opacity-60"
                  >
                    {resetMutation.isPending ? 'Đang khôi phục...' : 'Đồng ý khôi phục'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmingReset(false)}
                    className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
                  >
                    Hủy
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmingReset(true)}
                  className="rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-700 hover:bg-stone-50 transition-colors"
                >
                  Khôi phục mặc định SRS
                </button>
              )}

              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-dark disabled:opacity-60 transition-colors"
              >
                {updateMutation.isPending ? 'Đang lưu cấu hình...' : 'Lưu thay đổi'}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Nhật ký thay đổi cấu hình */}
      <section className="rounded-2xl bg-white border border-stone-200/90 p-6 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="font-serif text-xl font-semibold text-stone-900">
              Lịch sử thay đổi tham số nghiệp vụ
            </h2>
            <p className="text-xs text-stone-500 mt-0.5">
              Truy vết đầy đủ người chỉnh sửa, thời điểm (GMT+7), giá trị cũ/mới và lý do áp dụng cho đơn mới.
            </p>
          </div>
          <span className="text-xs font-medium text-stone-500">
            {auditLogs.length} bản ghi gần nhất
          </span>
        </div>

        {auditLogs.length === 0 ? (
          <p className="text-sm text-stone-500 py-3">
            Chưa có lịch sử chỉnh sửa tham số ngoài cấu hình khởi tạo mặc định.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2.5 pr-4 font-medium">Thời điểm (GMT+7)</th>
                  <th className="py-2.5 pr-4 font-medium">Người thực hiện</th>
                  <th className="py-2.5 pr-4 font-medium">Hành động</th>
                  <th className="py-2.5 pr-4 font-medium">Thay đổi (Cũ → Mới)</th>
                  <th className="py-2.5 font-medium">Lý do</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {auditLogs.map((log) => (
                  <tr key={log.id} className="align-top text-stone-700">
                    <td className="py-3 pr-4 whitespace-nowrap font-medium text-stone-800">
                      {formatDateTimeGMT7(log.created_at)}
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      {log.actor_name ?? `Quản lý #${log.actor_id ?? '—'}`}
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      {log.action === 'business_config_reset'
                        ? 'Khôi phục mặc định'
                        : 'Cập nhật tham số'}
                    </td>
                    <td className="py-3 pr-4 space-y-1">
                      <p className="text-stone-500">
                        <span className="font-medium">Cũ:</span>{' '}
                        {formatAuditValueSummary(log.old_value)}
                      </p>
                      <p className="text-brand font-medium">
                        <span>Mới:</span>{' '}
                        {formatAuditValueSummary(log.new_value)}
                      </p>
                    </td>
                    <td className="py-3 text-stone-600">{log.reason ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
