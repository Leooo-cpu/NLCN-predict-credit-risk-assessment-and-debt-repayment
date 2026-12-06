import { useId, useState, type FormEvent } from "react";
import { api, errorMessage } from "../api/client";
import type { CasePrediction } from "../creditTypes";
import { creditLabel, creditValueLabel, homeCreditAmountNote, modelVersionLabel } from "../utils/creditLabels";
import { formatNumber, pct } from "../utils/format";
import { DataTable, FormField } from "./UI";

interface Comparison {
  baseline_probability: number;
  scenario_probability: number;
  difference: number;
  model_version: string;
  deployment_number: number | null;
  algorithm: string;
  fallback_used: boolean;
}

interface Scenario {
  id: string;
  inputs: { AMT_CREDIT: number; AMT_ANNUITY: number | null; NAME_CONTRACT_TYPE: string };
  result: Comparison;
}

export function CaseSimulation({ prediction }: { prediction: CasePrediction }) {
  const id = useId();
  const original = prediction.inputs_snapshot;
  const originalContract = String(original.NAME_CONTRACT_TYPE);
  const [credit, setCredit] = useState(String(original.AMT_CREDIT ?? ""));
  const [annuity, setAnnuity] = useState(String(original.AMT_ANNUITY ?? ""));
  const [contract, setContract] = useState(originalContract);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const contractOptions = [...new Set(["Cash loans", "Revolving loans", originalContract])];

  async function simulate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setError("");
    const inputs = {
      AMT_CREDIT: Number(credit),
      AMT_ANNUITY: annuity === "" ? null : Number(annuity),
      NAME_CONTRACT_TYPE: contract,
    };
    if (!Number.isFinite(inputs.AMT_CREDIT) || inputs.AMT_CREDIT <= 0 ||
        (inputs.AMT_ANNUITY !== null && (!Number.isFinite(inputs.AMT_ANNUITY) || inputs.AMT_ANNUITY <= 0))) {
      setError("Số tiền phải là số hữu hạn và lớn hơn 0.");
      return;
    }
    setPending(true);
    try {
      const { data } = await api.post<Comparison>(
        `/api/credit-cases/${prediction.case_id}/predictions/${prediction.id}/simulation`,
        inputs,
      );
      setScenarios((previous) => [...previous, { id: crypto.randomUUID(), inputs, result: data }]);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="card space-y-5" aria-label="Mô phỏng phương án vay">
      <div>
        <h2>Mô phỏng phương án vay</h2>
        <p className="mt-2 text-sm text-muted">
          Dựa trên đầu vào đã lưu ở lượt đánh giá #{prediction.id}. {homeCreditAmountNote}
        </p>
        <p className="mt-1 text-sm text-muted">
          Số ngày tuổi {creditValueLabel("DAYS_BIRTH", original.DAYS_BIRTH)} · Thời gian làm việc {creditValueLabel("DAYS_EMPLOYED", original.DAYS_EMPLOYED)}.
        </p>
      </div>
      <form onSubmit={simulate} className="space-y-4">
        <fieldset disabled={pending} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <FormField label={creditLabel("AMT_CREDIT")} htmlFor={`${id}-credit`}>
            <input id={`${id}-credit`} type="number" step="any" min="0" required className="input" value={credit} onChange={(event) => setCredit(event.target.value)} />
          </FormField>
          <FormField label={creditLabel("AMT_ANNUITY")} htmlFor={`${id}-annuity`} hint="Để trống nếu chưa biết.">
            <input id={`${id}-annuity`} type="number" step="any" min="0" className="input" value={annuity} aria-describedby={`${id}-annuity-hint`} onChange={(event) => setAnnuity(event.target.value)} />
          </FormField>
          <FormField label={creditLabel("NAME_CONTRACT_TYPE")} htmlFor={`${id}-contract`}>
            <select id={`${id}-contract`} className="input" value={contract} onChange={(event) => setContract(event.target.value)}>
              {contractOptions.map((value) => <option key={value} value={value}>{creditValueLabel("NAME_CONTRACT_TYPE", value)}</option>)}
            </select>
          </FormField>
        </fieldset>
        <div className="actions">
          <button className="btn-primary" disabled={pending}>{pending ? "Đang mô phỏng…" : "Thêm kịch bản mô phỏng"}</button>
          <button type="button" className="btn-secondary" disabled={pending} onClick={() => {
            setCredit(String(original.AMT_CREDIT ?? ""));
            setAnnuity(String(original.AMT_ANNUITY ?? ""));
            setContract(originalContract);
            setError("");
          }}>Khôi phục thông tin ban đầu</button>
        </div>
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
      {scenarios.length > 0 && (
        <DataTable label="So sánh kịch bản mô phỏng">
          <table className="table">
            <caption>So sánh xác suất gặp khó khăn thanh toán</caption>
            <thead>
              <tr>
                {["Phương án vay", "Hồ sơ gốc", "Sau mô phỏng", "Chênh lệch", "Mô hình so sánh", "Thao tác"].map((label) => <th scope="col" key={label}>{label}</th>)}
              </tr>
            </thead>
            <tbody>
              {scenarios.map(({ id, inputs, result }) => (
                <tr key={id}>
                  <td className="min-w-48">
                    {Object.entries(inputs).map(([field, value]) => <p key={field}>{creditLabel(field)} · {creditValueLabel(field, value)}</p>)}
                  </td>
                  <td>{pct(result.baseline_probability)}</td>
                  <td>{pct(result.scenario_probability)}</td>
                  <td>{result.difference > 0 ? "+" : ""}{formatNumber(result.difference * 100, 3)} điểm %</td>
                  <td className="min-w-48">
                    <p>{modelVersionLabel(result.deployment_number, result.algorithm)}</p>
                    <p className="break-all text-xs text-muted">{result.model_version}</p>
                    {result.fallback_used && <p className="text-sm text-amber-900">Phiên bản gốc không còn khả dụng. Cả hai xác suất được tính lại bằng phiên bản đang phục vụ.</p>}
                  </td>
                  <td><button type="button" className="text-link" onClick={() => setScenarios((previous) => previous.filter((row) => row.id !== id))}>Xóa kịch bản</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataTable>
      )}
      <p className="info-note">
        Kết quả chỉ phục vụ phân tích kịch bản. Hồ sơ và kết quả đánh giá chính thức vẫn được giữ nguyên. Kết quả không bảo đảm khoản vay được phê duyệt hoặc rủi ro thực tế giảm.
      </p>
    </section>
  );
}
