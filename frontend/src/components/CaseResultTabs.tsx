import { useId, useState } from "react";
import type { CasePrediction } from "../creditTypes";
import { CasePredictionCard } from "./CasePredictionCard";
import { CaseShapChart } from "./CaseShapChart";
import { CaseSimulation } from "./CaseSimulation";

export function CaseResultTabs(props: {
  prediction: CasePrediction;
  revision?: number;
  focusResult?: boolean;
  focusRequest?: number;
  simulate?: boolean;
}) {
  const id = useId();
  const [active, setActive] = useState(0);
  const labels = ["Kết quả dự đoán", "Giải thích AI (SHAP)"];
  if (props.simulate) labels.push("Mô phỏng phương án vay");
  return (
    <div className="space-y-3">
      <div className="actions" role="tablist" aria-label="Thông tin lượt đánh giá">
        {labels.map((label, index) => (
          <button
            key={label}
            id={`${id}-tab-${index}`}
            type="button"
            role="tab"
            aria-selected={index === active}
            aria-controls={`${id}-panel-${index}`}
            tabIndex={index === active ? 0 : -1}
            className={index === active ? "btn-primary" : "btn-secondary"}
            onClick={() => setActive(index)}
            onKeyDown={(event) => {
              const next = {
                ArrowLeft: (index + labels.length - 1) % labels.length,
                ArrowRight: (index + 1) % labels.length,
                Home: 0,
                End: labels.length - 1,
              }[event.key];
              if (next == null) return;
              event.preventDefault();
              setActive(next);
              document.getElementById(`${id}-tab-${next}`)?.focus();
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {labels.map((label, index) => (
        <div key={label} id={`${id}-panel-${index}`} role="tabpanel" aria-labelledby={`${id}-tab-${index}`} hidden={index !== active}>
          {index === 0 && <CasePredictionCard {...props} />}
          {index === 1 && <CaseShapChart prediction={props.prediction} />}
          {index === 2 && <CaseSimulation prediction={props.prediction} />}
        </div>
      ))}
    </div>
  );
}
