import { useCallback, useEffect } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useReadRequest } from "../hooks/useReadRequest";
import { Loading } from "../components/Loading";
import { PageHeader, ErrorState, EmptyState } from "../components/UI";
import { formatNumber } from "../utils/format";
import { driftStatusLabels } from "../utils/creditLabels";
import type { DriftStatus } from "../creditTypes";
interface Summary {
  total_cases: number;
  total_predictions: number;
  assessed_cases: number;
  source_counts: Record<string, number>;
  batch?: { jobs: number; succeeded: number; failed: number };
  data_drift?: { status: DriftStatus; model_version: string; created_at: string } | null;
}
export function CreditDashboardPage() {
  const { data, loading, error, run } = useReadRequest<Summary>();
  const load = useCallback(
    () =>
      run(
        async (signal) =>
          (await api.get<Summary>("/api/credit-cases/summary", { signal }))
            .data,
      ),
    [run],
  );
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Tổng quan dữ liệu Home Credit"
        description="Theo dõi hồ sơ nguồn và các lượt dự đoán đã lưu trong hệ thống."
      >
        <Link className="btn-primary" to="/customers">
          Xem danh sách khách hàng →
        </Link>
      </PageHeader>
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState message={error} retry={load} />
      ) : (
        data && (
          <>
            <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {[
                ["Tổng số hồ sơ", data.total_cases],
                ["Hồ sơ đã dự đoán", data.assessed_cases],
                ["Lượt dự đoán đã lưu", data.total_predictions],
              ].map(([label, count]) => (
                <section
                  className="card border-t-2 border-t-brand-600"
                  key={label}
                >
                  <h2 className="text-sm font-medium text-muted">{label}</h2>
                  <p className="mt-4 text-4xl font-semibold tabular-nums tracking-tight text-brand-900">
                    {formatNumber(Number(count))}
                  </p>
                </section>
              ))}
            </div>
            {data.total_cases === 0 && (
              <div className="card">
                <EmptyState
                  title="Chưa có hồ sơ nguồn"
                  description="Danh sách hồ sơ hiện chưa có dữ liệu."
                />
              </div>
            )}
            {data.batch && <section className="card space-y-4">
              <h2>Đánh giá hàng loạt</h2>
              <dl className="detail-grid">
                <div><dt>Số tác vụ</dt><dd>{formatNumber(data.batch.jobs)}</dd></div>
                <div><dt>Hồ sơ xử lý thành công</dt><dd>{formatNumber(data.batch.succeeded)}</dd></div>
                <div><dt>Hồ sơ xử lý thất bại</dt><dd>{formatNumber(data.batch.failed)}</dd></div>
              </dl>
              <Link className="text-link" to="/predictions?batch=all">Xem lịch sử tác vụ</Link>
            </section>}
            {data.data_drift !== undefined && <section className="card space-y-3">
              <h2>Giám sát thay đổi dữ liệu</h2>
              {data.data_drift ? <>
                <p className="font-medium">{driftStatusLabels[data.data_drift.status]}</p>
                <p className="text-sm text-muted">Lần kiểm tra gần nhất · {data.data_drift.model_version} · {new Date(data.data_drift.created_at).toLocaleString("vi-VN")}</p>
              </> : <p className="text-sm text-muted">Chưa có kết quả giám sát dữ liệu.</p>}
              <Link className="text-link" to="/models?tab=drift">Mở giám sát thay đổi dữ liệu</Link>
            </section>}
            <section className="card space-y-4">
              <h2>Nguồn và phạm vi dữ liệu</h2>
              <p className="text-sm">
                <span className="font-semibold">Nguồn dữ liệu Home Credit</span>
              </p>
              <p className="text-sm text-muted">Hồ sơ nguồn được tra cứu bằng mã ẩn danh. Hồ sơ nhập từ Excel hoặc CSV: {formatNumber(data.source_counts?.excel_import ?? 0)}.</p>
              <div className="info-note">
                Chi tiết hồ sơ hiển thị kết quả thanh toán ghi nhận trong dữ liệu gốc và các lần dự đoán được lưu trên hệ thống.
              </div>
            </section>
          </>
        )
      )}
    </div>
  );
}
