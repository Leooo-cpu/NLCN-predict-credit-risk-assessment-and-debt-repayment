import { useId } from "react";
import type { DataOrigin } from "../creditTypes";
import { dataOriginLabels } from "../utils/creditLabels";
import { FormField } from "./UI";

export function CreditDataOriginField({ value, onChange, disabled }: {
  value: DataOrigin;
  onChange: (value: DataOrigin) => void;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <FormField label="Nguồn dữ liệu hồ sơ" htmlFor={id} hint="Chỉ hồ sơ thực tế phát sinh mới được đưa vào giám sát phân phối.">
      <select className="input" id={id} value={value} disabled={disabled} aria-describedby={id + "-hint"}
        onChange={(event) => onChange(event.target.value as DataOrigin)}>
        {Object.entries(dataOriginLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </FormField>
  );
}
