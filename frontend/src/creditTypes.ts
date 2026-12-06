export type CreditInputs = Record<string, string | number | null>;
export type DataOrigin = "unverified" | "real" | "dataset" | "sample";
export type DriftStatus = "no_reference" | "insufficient_sample" | "stable" | "watch" | "alert" | "error";

export interface ShapExplanation {
  status: "available" | "unavailable";
  baseline_probability: number | null;
  background_size: number | null;
  background_source: "training_sample" | "training_subset" | null;
  contributions: { feature: string; value: number }[];
}

export interface CasePrediction {
  id: number;
  case_id: number;
  input_revision: number;
  inputs_snapshot: CreditInputs;
  model_version: string;
  deployment_number?: number | null;
  algorithm: string;
  data_source: string;
  payment_difficulty_probability: number;
  predicted_payment_difficulty: boolean;
  classification_threshold: number;
  risk_level: string;
  credit_score: number;
  created_at: string;
  response_json: {
    imputed_features: string[];
    disclaimer: string;
    explanation_note: string;
    probability_calibrated?: boolean;
    explanation?: ShapExplanation | null;
  };
  display_name?: string;
  source_application_id?: number | null;
  external_code?: string | null;
}

export interface CreditCase {
  id: number;
  source_application_id: number | null;
  external_code: string | null;
  display_name: string;
  source: string;
  data_origin?: DataOrigin | null;
  inputs_json: CreditInputs;
  input_revision: number;
  reference_target: number | null;
  created_at: string;
  updated_at: string;
  latest_prediction: CasePrediction | null;
}

export type BatchSelection =
  | { mode: "cases"; case_ids: number[] }
  | { mode: "filter"; q: string; predicted?: boolean }
  | { mode: "import"; import_id: string };

export interface CreditBatch {
  id: number;
  parent_id: number | null;
  status: "queued" | "running" | "completed";
  model_version: string;
  algorithm: string;
  deployment_number: number | null;
  classification_threshold: number;
  total: number;
  processed: number;
  succeeded: number;
  failed: number;
  progress: number;
  created_at: string;
  finished_at: string | null;
}

export interface CreditBatchDetail extends CreditBatch {
  errors: { case_id: number; display_name: string; input_revision: number; message: string }[];
}
