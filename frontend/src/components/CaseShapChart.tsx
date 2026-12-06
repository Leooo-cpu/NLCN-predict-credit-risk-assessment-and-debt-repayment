import type { CasePrediction } from "../creditTypes";
import { creditLabel, creditValueLabel } from "../utils/creditLabels";
import { formatNumber, pct } from "../utils/format";
import { EmptyState, Term } from "./UI";

export function CaseShapChart({ prediction }: { prediction: CasePrediction }) {
  const explanation = prediction.response_json.explanation;
  if (explanation?.status !== "available" || explanation.baseline_probability == null) {
    return (
      <section className="card" aria-label="Giải thích AI">
        <EmptyState
          title="Chưa có giải thích SHAP"
          description={explanation ? "Không thể tính giải thích cho lượt đánh giá này." : "Lượt đánh giá này chưa lưu giải thích SHAP trên thang xác suất."}
        />
      </section>
    );
  }
  const entries = [...explanation.contributions].sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
  const scale = Math.max(...entries.map(({ value }) => Math.abs(value)), Number.EPSILON);
  return (
    <section className="card space-y-5" aria-label="Giải thích AI">
      <div>
        <h2>Đóng góp <Term help="SHAP ước lượng phần đóng góp của mỗi trường vào kết quả dự đoán so với dữ liệu tham chiếu.">SHAP</Term> vào xác suất gặp khó khăn thanh toán</h2>
        <p className="mt-2 text-sm text-muted">
          Xác suất tham chiếu {pct(explanation.baseline_probability)} · Xác suất hồ sơ {pct(prediction.payment_difficulty_probability)}
        </p>
        <p className="mt-1 text-sm text-muted">
          {explanation.background_source === "training_sample"
            ? "Giá trị tham chiếu lấy từ một hồ sơ huấn luyện của phiên bản này."
            : `Giá trị tham chiếu lấy từ ${explanation.background_size} hồ sơ huấn luyện của phiên bản này.`}
          {" "}Các đóng góp được tính theo điểm phần trăm trên xác suất {prediction.response_json.probability_calibrated ? "đã hiệu chỉnh" : "của mô hình"}.
        </p>
      </div>
      <ul className="space-y-3">
        {entries.map(({ feature, value }) => (
          <li key={feature} className="grid items-center gap-2 sm:grid-cols-[minmax(0,1.3fr)_minmax(5rem,1fr)_auto]">
            <div className="min-w-0">
              <p className="text-sm font-medium">{creditLabel(feature, feature)}</p>
              <p className="break-words text-xs text-muted">{creditValueLabel(feature, prediction.inputs_snapshot[feature])}</p>
            </div>
            <div className="relative h-3 rounded bg-slate-100" aria-hidden="true">
              <div className="absolute inset-y-0 left-1/2 w-px bg-slate-400" />
              <div
                className={`absolute inset-y-0 rounded ${value > 0 ? "left-1/2 bg-rose-600" : "right-1/2 bg-teal-600"}`}
                style={{ width: `${50 * Math.abs(value) / scale}%` }}
              />
            </div>
            <p className="min-w-28 text-sm tabular-nums">
              {value > 0 ? "+" : ""}{formatNumber(value * 100, 3)} điểm %
              <span className="ml-2 text-xs text-muted">{value > 0 ? "Tăng" : value < 0 ? "Giảm" : "Trung tính"}</span>
            </p>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">
        Cộng các đóng góp vào xác suất tham chiếu để khôi phục xác suất của hồ sơ, trước khi làm tròn. Các giá trị mô tả hành vi của mô hình và không xác lập quan hệ nhân quả.
      </p>
    </section>
  );
}
