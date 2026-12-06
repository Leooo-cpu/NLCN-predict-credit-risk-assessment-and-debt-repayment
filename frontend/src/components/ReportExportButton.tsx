import { isAxiosError } from "axios";
import { useState } from "react";
import { api, errorMessage } from "../api/client";

type ExcelScope =
  | { mode: "batch"; batch_id: number }
  | { mode: "case"; case_id: number }
  | { mode: "predictions"; prediction_ids: number[] }
  | { mode: "filter"; q: string };

type Report =
  | { format: "pdf"; predictionId: number }
  | { format: "excel"; scope: ExcelScope };

export function ReportExportButton({ report, label, compact = false, disabled = false }: {
  report: Report;
  label: string;
  compact?: boolean;
  disabled?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const { data } = report.format === "pdf"
        ? await api.get<Blob>(`/api/credit-reports/predictions/${report.predictionId}/pdf`, {
          responseType: "blob",
          headers: { Accept: "application/octet-stream" },
        })
        : await api.post<Blob>("/api/credit-reports/excel", report.scope, { responseType: "blob", timeout: 0 });
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = report.format === "pdf" ? `bao-cao-du-doan-${report.predictionId}.pdf` : "bao-cao-rui-ro-tin-dung.xlsx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause) {
      let message = errorMessage(cause);
      if (isAxiosError(cause) && cause.response?.data instanceof Blob) {
        const body = await cause.response.data.text();
        try {
          const detail = JSON.parse(body).detail;
          if (typeof detail === "string") message = detail;
        } catch { /* The generic message also covers invalid proxy responses. */ }
      }
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-w-0">
      <button type="button" className={compact ? "text-link" : "btn-secondary"} onClick={() => void download()} disabled={busy || disabled}>
        {busy ? "Đang xuất…" : label}
      </button>
      {error && <p className="field-error mt-1" role="alert">{error}</p>}
    </div>
  );
}
