import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "../api/client";
import type { CreditBatch, CreditBatchDetail } from "../creditTypes";
import type { Paginated } from "../types";
import { modelVersionLabel } from "../utils/creditLabels";
import { formatNumber } from "../utils/format";
import { Loading } from "./Loading";
import { Pager } from "./Pager";
import { DataTable, EmptyState } from "./UI";
import { ReportExportButton } from "./ReportExportButton";

const endpoint = "/api/credit-batches";
const pageSize = 10;
const statusLabels = { queued: "Đang chờ", running: "Đang xử lý", completed: "Đã hoàn tất" };

function useBatchPolling<T>(path: string, page: number, keepPolling: (data: T) => boolean) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function refresh() {
      let pending = true;
      try {
        const { data } = await api.get<T>(path, { signal: controller.signal, params: { page, page_size: pageSize } });
        if (controller.signal.aborted) return;
        setData(data);
        setError("");
        pending = keepPolling(data);
      } catch (cause) {
        if (!controller.signal.aborted) setError(errorMessage(cause));
      }
      if (pending && !controller.signal.aborted) timer = window.setTimeout(refresh, 2000);
    }
    void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [path, page, keepPolling]);
  return { data, error };
}

const listPending = (value: Paginated<CreditBatch>) => value.items.some((row) => row.status !== "completed");
const detailPending = (value: CreditBatchDetail) => value.status !== "completed";

export function CreditBatchHistory({ jobId }: { jobId?: number }) {
  const [page, setPage] = useState(1);
  const { data, error } = useBatchPolling(endpoint, page, listPending);
  return (
    <section className="space-y-5">
      {jobId != null && <BatchDetail key={jobId} jobId={jobId} />}
      <div className="card space-y-4">
        <h2>Lịch sử tác vụ đánh giá hàng loạt</h2>
        {error && <p className="field-error" role="alert">{error}</p>}
        {!data && !error && <Loading />}
        {data?.items.length === 0 && <EmptyState description="Chưa có tác vụ đánh giá hàng loạt." />}
        {!!data?.items.length && (
          <DataTable label="Tác vụ đánh giá hàng loạt">
            <table className="table">
              <caption>Danh sách tác vụ</caption>
              <thead><tr>{["Tác vụ", "Thời gian tạo", "Trạng thái", "Đã xử lý", "Thành công", "Thất bại"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
              <tbody>{data.items.map((row) => (
                <tr key={row.id}>
                  <td><Link className="text-link" to={`/predictions?batch=${row.id}`}>Tác vụ #{row.id}</Link></td>
                  <td>{new Date(row.created_at).toLocaleString("vi-VN")}</td>
                  <td>{statusLabels[row.status]}</td>
                  <td>{formatNumber(row.processed)} / {formatNumber(row.total)}</td>
                  <td>{formatNumber(row.succeeded)}</td>
                  <td>{formatNumber(row.failed)}</td>
                </tr>
              ))}</tbody>
            </table>
          </DataTable>
        )}
        {data && <Pager page={page} pageSize={pageSize} total={data.total} onPage={setPage} />}
      </div>
    </section>
  );
}

function BatchDetail({ jobId }: { jobId: number }) {
  const [page, setPage] = useState(1);
  const { data, error } = useBatchPolling(`${endpoint}/${jobId}`, page, detailPending);
  const [retryPending, setRetryPending] = useState(false);
  const [retryError, setRetryError] = useState("");
  const [retryJob, setRetryJob] = useState<number>();
  const retryKey = useRef<string>();

  async function retry() {
    if (!data || retryPending) return;
    retryKey.current ??= crypto.randomUUID();
    setRetryError("");
    setRetryPending(true);
    try {
      const response = await api.post<CreditBatch>(`${endpoint}/${jobId}/retry`, {
        request_key: retryKey.current, expected_total: data.failed,
      });
      setRetryJob(response.data.id);
    } catch (cause) {
      setRetryError(errorMessage(cause));
    } finally {
      setRetryPending(false);
    }
  }

  return (
    <section className="card space-y-4" aria-label={`Chi tiết tác vụ #${jobId}`}>
      <h2>Tác vụ #{jobId}</h2>
      {error && <p className="field-error" role="alert">{error}</p>}
      {!data && !error && <Loading />}
      {data && <>
        <p className="text-sm text-muted">{modelVersionLabel(data.deployment_number, data.algorithm)} · {data.model_version} · Ngưỡng {formatNumber(data.classification_threshold, 3)}</p>
        {data.parent_id && <Link className="text-link" to={`/predictions?batch=${data.parent_id}`}>Tác vụ gốc #{data.parent_id}</Link>}
        <p role="status" className="font-medium">{statusLabels[data.status]} · {formatNumber(data.progress, 2)}%</p>
        <progress aria-label="Tiến độ đánh giá" className="h-3 w-full accent-teal-700" value={data.processed} max={data.total} />
        <dl className="detail-grid">
          {[["Tổng số hồ sơ", data.total], ["Đã xử lý", data.processed], ["Thành công", data.succeeded], ["Thất bại", data.failed]].map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd>{formatNumber(Number(value))}</dd></div>
          )}
        </dl>
        {data.succeeded > 0 && <ReportExportButton label="Xuất Excel của tác vụ" report={{ format: "excel", scope: { mode: "batch", batch_id: data.id } }} />}
        {data.failed > 0 && <>
          <DataTable label="Chi tiết lỗi từng hồ sơ">
            <table className="table">
              <caption>Hồ sơ thất bại</caption>
              <thead><tr><th scope="col">Hồ sơ</th><th scope="col">Phiên bản đầu vào</th><th scope="col">Lý do</th></tr></thead>
              <tbody>{data.errors.map((row) => <tr key={row.case_id}>
                <td><Link className="text-link" to={`/customers/${row.case_id}`}>{row.display_name}</Link></td>
                <td>{row.input_revision}</td><td>{row.message}</td>
              </tr>)}</tbody>
            </table>
          </DataTable>
          <Pager page={page} pageSize={pageSize} total={data.failed} onPage={setPage} />
          {data.status === "completed" && (retryJob
            ? <Link className="text-link" to={`/predictions?batch=${retryJob}`}>Theo dõi tác vụ chạy lại #{retryJob}</Link>
            : <div className="space-y-2">
              <button type="button" className="btn-secondary" disabled={retryPending} onClick={() => void retry()}>Chạy lại {data.failed} hồ sơ lỗi</button>
              <p className="text-sm text-muted">Tác vụ mới dùng đầu vào hiện tại của các hồ sơ lỗi và mô hình đang phục vụ.</p>
            </div>)}
          {retryError && <p className="field-error" role="alert">{retryError}</p>}
        </>}
      </>}
    </section>
  );
}
