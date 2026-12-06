import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "../api/client";
import type { DriftStatus } from "../creditTypes";
import { useReadRequest } from "../hooks/useReadRequest";
import type { Paginated } from "../types";
import { creditLabel, creditValueLabel, driftStatusLabels, modelVersionLabel } from "../utils/creditLabels";
import { formatNumber, pct } from "../utils/format";
import { Loading } from "./Loading";
import { Pager } from "./Pager";
import { DataTable, EmptyState, ErrorState, FormField, Term } from "./UI";

const endpoint = "/api/data-drift";
const sourceLabels: Record<string, string> = {
  real_manual: "Hồ sơ thực tế nhập trực tiếp",
  real_import: "Hồ sơ thực tế nhập từ Excel/CSV",
  dataset: "Hồ sơ từ bộ dữ liệu",
  sample: "Hồ sơ mẫu hoặc dùng để thử nghiệm",
  unverified: "Hồ sơ chưa xác nhận nguồn",
};

interface DriftFeature {
  feature: string;
  kind: "numeric" | "categorical";
  psi: number | null;
  status: DriftStatus;
  training_missing_rate: number;
  observed_missing_rate: number | null;
  bins: { label: string; training_share: number; observed_share: number | null }[];
}

interface DriftRun {
  id: number;
  model_version: string | null;
  status: DriftStatus;
  sample_size: number;
  window_start: string;
  window_end: string;
  created_at: string;
  trigger: "manual" | "scheduled";
}

interface DriftReport extends DriftRun {
  features: DriftFeature[];
  source_counts: Record<string, number>;
  training_size?: number | null;
}

interface DriftSchedule {
  window_days: number;
  interval_hours: number | null;
  next_run_at: string | null;
}

interface DriftOverview {
  active_version: string;
  algorithm: string;
  deployment_number: number | null;
  reference_available: boolean;
  latest: DriftReport | null;
  schedule: DriftSchedule;
  thresholds: { watch: number; alert: number; minimum_sample: number };
}

function time(date: string) {
  return new Date(date).toLocaleString("vi-VN");
}

function share(value: number | null) {
  return value == null ? "Chưa có mẫu" : pct(value);
}

export function DataDriftPanel() {
  const { data, loading, error, run } = useReadRequest<DriftOverview>();
  const history = useReadRequest<Paginated<DriftRun>>();
  const [historyPage, setHistoryPage] = useState(1);
  const [alertsOnly, setAlertsOnly] = useState(true);
  const [selected, setSelected] = useState<DriftReport>();
  const [days, setDays] = useState(30);
  const [interval, setInterval] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [actionError, setActionError] = useState("");
  const load = useCallback(() => run(async (signal) =>
    (await api.get<DriftOverview>(endpoint, { signal })).data), [run]);
  const loadHistory = useCallback(() => history.run(async (signal) =>
    (await api.get<Paginated<DriftRun>>(`${endpoint}/runs`, {
      signal, params: { alerts_only: alertsOnly, page: historyPage },
    })).data), [history.run, alertsOnly, historyPage]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void loadHistory(); }, [loadHistory]);
  const schedule = data?.schedule;
  useEffect(() => {
    if (!schedule) return;
    setDays(schedule.window_days);
    setInterval(schedule.interval_hours == null ? "" : String(schedule.interval_hours));
  }, [schedule?.window_days, schedule?.interval_hours]);

  async function manualCheck() {
    const { data: report } = await api.post<DriftReport>(`${endpoint}/runs`, { window_days: days });
    setSelected(undefined);
    setNotice(`Đã lưu lượt kiểm tra #${report.id}.`);
    await Promise.all([load(), loadHistory()]);
  }

  async function saveSchedule() {
    await api.put<DriftSchedule>(`${endpoint}/schedule`, {
      window_days: days, interval_hours: interval === "" ? null : Number(interval),
    });
    setNotice(interval ? "Đã lưu lịch kiểm tra định kỳ." : "Đã tắt kiểm tra định kỳ.");
    await load();
  }

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setActionError("");
    setNotice("");
    try {
      await action();
    } catch (cause) {
      setActionError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform(saveSchedule);
  }

  const report = selected ?? data?.latest;
  return (
    <div className="space-y-6">
      <section className="card space-y-5" aria-label="Giám sát thay đổi dữ liệu">
        <h2>Giám sát thay đổi dữ liệu</h2>
        {loading && !data && <Loading />}
        {error && <ErrorState message={error} retry={load} />}
        {data && <>
          <p><strong>{modelVersionLabel(data.deployment_number, data.algorithm)}</strong> · {data.active_version}</p>
          {!data.reference_available && <p className="info-note">Phiên bản đang phục vụ chưa có dữ liệu tham chiếu từ tập huấn luyện.</p>}
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label="Khoảng thời gian phân tích (ngày)" htmlFor="drift-days">
                <input id="drift-days" type="number" className="input" min={1} max={365} required value={days || ""}
                  disabled={busy} onChange={(event) => setDays(Number(event.target.value))} />
              </FormField>
              <FormField label="Tần suất kiểm tra (giờ)" htmlFor="drift-interval" hint="Để trống để tắt lịch kiểm tra.">
                <input id="drift-interval" type="number" className="input" min={1} max={720} value={interval}
                  disabled={busy} aria-describedby="drift-interval-hint" onChange={(event) => setInterval(event.target.value)} />
              </FormField>
            </div>
            <div className="actions">
              <button type="button" className="btn-primary" disabled={busy || !Number.isInteger(days) || days < 1 || days > 365}
                onClick={() => void perform(manualCheck)}>Kiểm tra ngay</button>
              <button type="submit" className="btn-secondary" disabled={busy}>Lưu lịch kiểm tra</button>
            </div>
          </form>
          <p className="text-sm text-muted">Lần kiểm tra định kỳ tiếp theo {data.schedule.next_run_at ? time(data.schedule.next_run_at) : "chưa được lên lịch"}.</p>
          <p className="text-sm text-muted">
            <Term help="PSI đo mức chênh lệch phân phối giữa hồ sơ mới và dữ liệu tham chiếu. Chỉ số lớn hơn cho thấy mức thay đổi lớn hơn.">Chỉ số thay đổi dữ liệu (PSI)</Term> từ {formatNumber(data.thresholds.watch, 2)} cần theo dõi và từ {formatNumber(data.thresholds.alert, 2)} là thay đổi đáng kể.
            Cần ít nhất {formatNumber(data.thresholds.minimum_sample)} hồ sơ ở mỗi tập trước khi phân loại thay đổi.
            {" "}<a className="text-link" href="https://www.risk.net/journal-of-risk-model-validation/7725371/statistical-properties-of-the-population-stability-index" target="_blank" rel="noreferrer">Nguồn và giới hạn của PSI</a>
          </p>
          <p className="info-note">PSI đo thay đổi phân phối đầu vào. Khi chưa có nhãn thanh toán thực tế, chưa thể đánh giá độ chính xác của mô hình.</p>
        </>}
        {notice && <p role="status">{notice}</p>}
        {actionError && <ErrorState message={actionError} />}
      </section>
      {report ? <DriftResult report={report} historical={!!selected} onLatest={() => setSelected(undefined)} />
        : data && <section className="card"><EmptyState description="Chưa có lượt kiểm tra cho phiên bản đang phục vụ." /></section>}
      <section className="card space-y-4">
        <h2>Lịch sử cảnh báo</h2>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={alertsOnly} onChange={(event) => {
            setHistoryPage(1);
            setAlertsOnly(event.target.checked);
          }} />
          Chỉ hiển thị lượt cần theo dõi hoặc cảnh báo
        </label>
        {history.error && <ErrorState message={history.error} retry={loadHistory} />}
        {history.loading && !history.data && <Loading />}
        {history.data?.items.length === 0 && <EmptyState description={alertsOnly ? "Chưa có cảnh báo giám sát." : "Chưa có lượt kiểm tra dữ liệu."} />}
        {!!history.data?.items.length && <DataTable label="Lịch sử giám sát dữ liệu">
          <table className="table">
            <caption>Các lượt kiểm tra đã lưu</caption>
            <thead><tr>{["Thời gian kiểm tra", "Phiên bản mô hình", "Số hồ sơ", "Trạng thái", "Chi tiết"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
            <tbody>{history.data.items.map((row) => <tr key={row.id}>
              <td>{time(row.created_at)}<p className="text-xs text-muted">{row.trigger === "scheduled" ? "Định kỳ" : "Thủ công"}</p></td>
              <td>{row.model_version ?? "Chưa xác định"}</td>
              <td>{formatNumber(row.sample_size)}</td>
              <td>{driftStatusLabels[row.status]}</td>
              <td><button type="button" className="text-link" disabled={busy} onClick={() => void perform(async () => {
                const { data: result } = await api.get<DriftReport>(`${endpoint}/runs/${row.id}`);
                setSelected(result);
              })}>Xem lượt #{row.id}</button></td>
            </tr>)}</tbody>
          </table>
        </DataTable>}
        {history.data && <Pager page={historyPage} pageSize={history.data.page_size} total={history.data.total} onPage={setHistoryPage} />}
      </section>
    </div>
  );
}

function DriftResult({ report, historical, onLatest }: { report: DriftReport; historical: boolean; onLatest: () => void }) {
  return (
    <section className="card space-y-4" aria-label="Kết quả giám sát dữ liệu">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2>Kết quả giám sát #{report.id}</h2>
        {historical && <button type="button" className="btn-secondary" onClick={onLatest}>Xem lượt mới nhất</button>}
      </div>
      <p role="status" className="font-semibold">{driftStatusLabels[report.status]}</p>
      <p className="text-sm text-muted">Phiên bản mô hình {report.model_version ?? "chưa xác định"} · {time(report.window_start)} – {time(report.window_end)}</p>
      <dl className="detail-grid">
        <div><dt>Hồ sơ trong tập giám sát</dt><dd>{formatNumber(report.sample_size)}</dd></div>
        <div><dt>Số hồ sơ tham chiếu</dt><dd>{formatNumber(report.training_size)}</dd></div>
        {Object.entries(report.source_counts).map(([key, count]) => <div key={key}><dt>{sourceLabels[key]}</dt><dd>{formatNumber(count)}</dd></div>)}
      </dl>
      <p className="text-sm text-muted">Tập giám sát gồm mỗi hồ sơ thực tế phát sinh mới một lần. Lượt dự đoán lại và mô phỏng What-if không được đưa vào tập này.</p>
      {["watch", "alert"].includes(report.status) && <p className="info-note">
        Kiểm tra nguồn, đơn vị, tỷ lệ thiếu và các nhóm mới. Đánh giá lại mô hình khi có nhãn thanh toán thực tế.
      </p>}
      {report.features.length > 0 && <>
        <DataTable label="Chỉ số thay đổi dữ liệu và tỷ lệ thiếu theo trường">
          <table className="table">
            <caption>So sánh dữ liệu tham chiếu với hồ sơ mới</caption>
            <thead><tr>{["Trường dữ liệu", "Chỉ số thay đổi dữ liệu (PSI)", "Thiếu trong dữ liệu tham chiếu", "Thiếu ở hồ sơ mới", "Trạng thái"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
            <tbody>{report.features.map((field) => <tr key={field.feature}>
              <th scope="row" className="normal-case">{creditLabel(field.feature, field.feature)}</th>
              <td>{formatNumber(field.psi, 4)}</td>
              <td>{share(field.training_missing_rate)}</td>
              <td>{share(field.observed_missing_rate)}</td>
              <td>{driftStatusLabels[field.status]}</td>
            </tr>)}</tbody>
          </table>
        </DataTable>
        {report.features.map((field) => <Distribution key={field.feature} field={field} />)}
      </>}
    </section>
  );
}

function Distribution({ field }: { field: DriftFeature }) {
  return (
    <details className="rounded-lg border border-line p-3">
      <summary className="cursor-pointer font-medium">Phân phối · {creditLabel(field.feature, field.feature)}</summary>
      <div className="mt-3 grid gap-x-4 gap-y-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <p className="text-sm font-semibold sm:col-start-2">Dữ liệu tham chiếu</p>
        <p className="text-sm font-semibold">Hồ sơ mới</p>
        {field.bins.map((bin) => <div key={bin.label} className="grid gap-1 sm:col-span-3 sm:grid-cols-subgrid">
          <p className="break-words text-sm">{field.kind === "categorical" ? creditValueLabel(field.feature, bin.label) : bin.label}</p>
          <Bar value={bin.training_share} training />
          <Bar value={bin.observed_share} />
        </div>)}
      </div>
    </details>
  );
}

function Bar({ value, training = false }: { value: number | null; training?: boolean }) {
  return <div className="flex items-center gap-2 text-sm">
    <span className="sr-only">{training ? "Dữ liệu tham chiếu" : "Hồ sơ mới"}</span>
    <div className="h-2 flex-1 rounded bg-slate-100" aria-hidden="true">
      <div className={`h-2 rounded ${training ? "bg-blue-700" : "bg-teal-700"}`} style={{ width: `${100 * (value ?? 0)}%` }} />
    </div>
    <span className="min-w-14 text-right tabular-nums">{share(value)}</span>
  </div>;
}
