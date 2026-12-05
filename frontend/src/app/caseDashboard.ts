import type { AssumptionScenarios, CostCalculation } from "./costFlow";

export type Amount = number | null | undefined;

export interface FinancialAmounts {
  billed_paise?: Amount;
  eligible_paise?: Amount;
  primary_payment_paise?: Amount;
  secondary_payment_paise?: Amount;
  patient_responsibility_paise?: Amount;
}

export const financialFields = [
  ["billed_paise", "Billed expenses"],
  ["eligible_paise", "Eligible expenses"],
  ["primary_payment_paise", "Primary payment"],
  ["secondary_payment_paise", "Secondary payment"],
  ["patient_responsibility_paise", "Patient responsibility"],
] as const satisfies readonly (readonly [keyof FinancialAmounts, string])[];

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2,
});

export function formatINR(paise: Amount) {
  return paise == null ? "Cannot be determined" : currency.format(paise / 100);
}

export const label = (value: string) => value.replaceAll("_", " ");

export interface Checkpoint {
  checkpoint_id: string;
  status: string;
  type: string;
  question: string;
  evidence: {
    key?: string;
    source_filename?: string | null;
    candidate_codes?: string[];
    candidate_totals_rupees?: number[];
    ocr_amount_conflicts?: { candidates: { method: string; value_rupees: number }[] }[];
  }[];
}

interface ExtractedField<T> {
  value?: T | null;
  page_number?: number | null;
}

export interface CaseDocument {
  source_filename: string;
  document_type: string;
  extraction_status: string;
  patient_name?: ExtractedField<string>;
  stated_total_rupees?: ExtractedField<number>;
  findings?: ExtractedField<string>[];
  candidate_codes?: { code: ExtractedField<string> }[];
  transcript?: string;
}

export interface DocumentReview {
  human_verified?: boolean;
  human_confirmed_total_rupees?: number;
}

export interface CaseState {
  case_id: string;
  status: string;
  current_node: string;
  documents: CaseDocument[];
  document_reviews?: Record<string, DocumentReview>;
  query_intents: string[];
  plan: { step: string; status: string }[];
  validations: { validation_id: string; check: string; details: string; result: string }[];
  financial_summary: {
    household: FinancialAmounts;
    claims: (FinancialAmounts & CostCalculation & {
      claim_id: string;
      patient: string;
      kind: string;
      missing_fields?: string[];
      payer_order: { primary?: { insurer: string }; secondary?: { insurer: string }; rationale?: string };
      primary?: CostCalculation["primary"] & { deductible_applied_paise: number; copay_paise: number };
      secondary?: CostCalculation["secondary"] & { deductible_applied_paise: number; copay_paise: number };
    })[];
  } | null;
  assumption_scenarios?: AssumptionScenarios | null;
  preauth: {
    insurer: string;
    coverage_designation: string;
    status: string;
    letter_summary: string;
    missing_fields: string[];
    requirements_by_cpt: Record<string, boolean | null>;
    request_id?: string;
  }[];
  human_checkpoints: Checkpoint[];
  audit: { ts: string; node: string; event_type: string; details: string }[];
}
