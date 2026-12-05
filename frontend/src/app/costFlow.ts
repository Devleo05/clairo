export type CostFlowStatus = "estimated" | "pending" | "confirmed" | "documented" | "cannot_determine";

export interface CostFlowStage {
  key: "billed" | "primary" | "secondary" | "patient";
  label: string;
  amountPaise: number | null;
  status: CostFlowStatus;
  detail: string;
}

export interface CostCalculation {
  status: string;
  billed_paise?: number | null;
  primary?: { insurer?: string; payment_paise?: number | null };
  secondary?: { insurer?: string; payment_paise?: number | null };
  patient_responsibility_paise?: number | null;
}

function amountOrUnknown(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Maps server calculation fields to display stages without doing financial arithmetic. */
export function buildCostFlow(
  calculation: CostCalculation,
  workflowStatus?: string,
): CostFlowStage[] {
  const calculationStatus = calculation.status;
  const knownStatus: CostFlowStatus =
    calculationStatus === "confirmed" || calculationStatus === "estimated"
      ? calculationStatus
      : "cannot_determine";
  const billedStatus: CostFlowStatus =
    workflowStatus === "awaiting_human" && amountOrUnknown(calculation.billed_paise) !== null
      ? "pending"
      : amountOrUnknown(calculation.billed_paise) !== null && knownStatus === "cannot_determine"
        ? "documented"
        : knownStatus;
  const outputStatus: CostFlowStatus =
    calculationStatus === "cannot_determine"
      ? "cannot_determine"
      : workflowStatus === "awaiting_human"
        ? "pending"
        : knownStatus;
  const primary = calculation.primary?.payment_paise;
  const secondary = calculation.secondary?.payment_paise;
  const primaryName = calculation.primary?.insurer || "Primary insurer";
  const secondaryName = calculation.secondary?.insurer || "Secondary insurer";

  return [
    {
      key: "billed",
      label: "Billed amount",
      amountPaise: amountOrUnknown(calculation.billed_paise),
      status: billedStatus,
      detail: "Total submitted expense",
    },
    {
      key: "primary",
      label: `${primaryName} payment (primary)`,
      amountPaise: amountOrUnknown(primary),
      status: amountOrUnknown(primary) === null ? "cannot_determine" : outputStatus,
      detail: "Per configured mock policy",
    },
    {
      key: "secondary",
      label: `${secondaryName} payment (secondary)`,
      amountPaise: amountOrUnknown(secondary),
      status: amountOrUnknown(secondary) === null ? "cannot_determine" : outputStatus,
      detail: "Per configured mock policy",
    },
    {
      key: "patient",
      label: "Patient responsibility",
      amountPaise: amountOrUnknown(calculation.patient_responsibility_paise),
      status:
        amountOrUnknown(calculation.patient_responsibility_paise) === null
          ? "cannot_determine"
          : outputStatus,
      detail: "Estimated out-of-pocket amount",
    },
  ];
}

export interface AssumptionScenarioEntry {
  deductible_model: string;
  label: string;
  priya_pt?: {
    billed_paise?: number | null;
    primary?: { insurer?: string; payment_paise?: number | null };
    secondary?: { insurer?: string; payment_paise?: number | null };
    patient_responsibility_paise?: number | null;
    status?: string;
  };
  household?: {
    billed_paise?: number | null;
    primary_payment_paise?: number | null;
    secondary_payment_paise?: number | null;
    patient_responsibility_paise?: number | null;
    status?: string;
    invariants_passed?: boolean;
  };
}

export interface AssumptionScenarios {
  status: string;
  selected_deductible_model?: string;
  assumptions?: string[];
  scenarios?: Record<string, AssumptionScenarioEntry>;
}

export interface AssumptionScenarioRow {
  key: string;
  label: string;
  primaryInsurer: string;
  primaryPaymentPaise: number | null;
  secondaryInsurer: string;
  secondaryPaymentPaise: number | null;
  priyaOopPaise: number | null;
  householdOopPaise: number | null;
  status: string;
}

/** Maps backend illustrative PT & rollover scenarios without performing frontend arithmetic. */
export function buildAssumptionScenarioRows(
  assumptionScenarios?: AssumptionScenarios | null,
): AssumptionScenarioRow[] {
  const scenarios = assumptionScenarios?.scenarios;
  if (!scenarios) return [];
  const preferredOrder = ["per_member", "family_shared"];
  const keys = [
    ...preferredOrder.filter((key) => key in scenarios),
    ...Object.keys(scenarios).filter((key) => !preferredOrder.includes(key)),
  ];
  return keys.map((key) => {
    const entry = scenarios[key];
    return {
      key,
      label: entry?.label || key,
      primaryInsurer: entry?.priya_pt?.primary?.insurer || "Plan A",
      primaryPaymentPaise: amountOrUnknown(entry?.priya_pt?.primary?.payment_paise),
      secondaryInsurer: entry?.priya_pt?.secondary?.insurer || "Plan B",
      secondaryPaymentPaise: amountOrUnknown(entry?.priya_pt?.secondary?.payment_paise),
      priyaOopPaise: amountOrUnknown(entry?.priya_pt?.patient_responsibility_paise),
      householdOopPaise: amountOrUnknown(entry?.household?.patient_responsibility_paise),
      status: entry?.household?.status || assumptionScenarios?.status || "estimated_with_assumptions",
    };
  });
}
