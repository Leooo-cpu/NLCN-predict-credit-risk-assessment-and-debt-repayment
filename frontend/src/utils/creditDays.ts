export const unknownEmploymentDays = 365243;

export function isDayField(field: string) {
  return field === "DAYS_BIRTH" || field === "DAYS_EMPLOYED";
}

export function dayCountFromApi(field: string, value: unknown): number | null {
  if (value == null || (field === "DAYS_EMPLOYED" && value === unknownEmploymentDays)) return null;
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value > 0 ||
      (field === "DAYS_BIRTH" && value === 0)) return null;
  return value === 0 ? 0 : -value;
}

export function dayCountToApi(field: string, raw: string): number | null {
  if (!raw.trim() && field === "DAYS_EMPLOYED") return null;
  const days = Number(raw);
  if (!/^\d+$/.test(raw.trim()) || !Number.isSafeInteger(days) || (field === "DAYS_BIRTH" && days === 0)) {
    throw new Error(field === "DAYS_BIRTH" ? "Nhập số ngày tuổi là số nguyên lớn hơn 0." : "Nhập số ngày làm việc là số nguyên từ 0 trở lên, hoặc để trống.");
  }
  return days === 0 ? 0 : -days;
}

export function approximateYears(days: number) {
  return (days / 365).toLocaleString("vi-VN", { maximumFractionDigits: 2 });
}
