import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "../api/client";
import type { BatchSelection, CreditBatch } from "../creditTypes";
import { formatNumber } from "../utils/format";

interface ImportSummary {
  id: string;
  total: number;
  created_at: string;
}

export function CreditBatchActions({ selected, q, predicted, importRevision }: {
  selected: number[];
  q: string;
  predicted?: boolean;
  importRevision: number;
}) {
  const navigate = useNavigate();
  const [imports, setImports] = useState<ImportSummary[]>([]);
  const [importId, setImportId] = useState("");
  const [mode, setMode] = useState<BatchSelection["mode"]>("cases");
  const [review, setReview] = useState<{ selection: BatchSelection; total: number; key: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void api.get<{ items: ImportSummary[] }>("/api/credit-batches/imports", { signal: controller.signal })
      .then(({ data }) => setImports(data.items))
      .catch((cause) => { if (!controller.signal.aborted) setError(errorMessage(cause)); });
    return () => controller.abort();
  }, [importRevision]);

  async function preview() {
    const selection: BatchSelection = mode === "cases" ? { mode, case_ids: selected }
      : mode === "filter" ? { mode, q, predicted } : { mode, import_id: importId };
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<{ total: number }>("/api/credit-batches/preview", selection);
      if (data.total > 0) setReview({ selection, total: data.total, key: crypto.randomUUID() });
      else setError("Không tìm thấy hồ sơ để đánh giá.");
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!review) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<CreditBatch>("/api/credit-batches", {
        selection: review.selection, expected_total: review.total, request_key: review.key,
      });
      navigate(`/predictions?batch=${data.id}`);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 rounded-lg border border-line p-4">
      <div className="actions">
        <label className="field-label" htmlFor="case-batch-scope">Phạm vi đánh giá</label>
        <select className="input w-full sm:w-auto" id="case-batch-scope" value={mode} disabled={busy || !!review} onChange={(event) => setMode(event.target.value as BatchSelection["mode"])}>
          <option value="cases">Hồ sơ đã chọn ({formatNumber(selected.length)})</option>
          <option value="filter">Tất cả hồ sơ phù hợp bộ lọc</option>
          <option value="import">Tất cả hồ sơ của một lần nhập</option>
        </select>
        {mode === "import" && (
          <select className="input w-full sm:w-auto" aria-label="Lần nhập hồ sơ" value={importId} disabled={busy || !!review} onChange={(event) => setImportId(event.target.value)}>
            <option value="">Chọn lần nhập</option>
            {imports.map((item) => <option value={item.id} key={item.id}>{new Date(item.created_at).toLocaleString("vi-VN")} · {item.total} hồ sơ · {item.id.slice(0, 8)}</option>)}
          </select>
        )}
        <button type="button" className="btn-primary" onClick={() => void preview()} disabled={busy || !!review || (mode === "cases" && !selected.length) || (mode === "import" && !importId)}>
          Đánh giá hàng loạt
        </button>
      </div>
      {review && (
        <div className="info-note space-y-3" role="group" aria-label="Xác nhận đánh giá hàng loạt">
          <p>Đánh giá <strong>{formatNumber(review.total)} hồ sơ</strong> bằng mô hình đang phục vụ khi tạo tác vụ.</p>
          <div className="actions">
            <button className="btn-primary" type="button" disabled={busy} onClick={() => void confirm()}>Xác nhận đánh giá</button>
            <button className="btn-secondary" type="button" disabled={busy} onClick={() => { setReview(null); setError(""); }}>Hủy</button>
          </div>
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
