export type CostFlowStatus = "estimated" | "pending" | "confirmed" | "cannot_determine";

export interface CostFlowStage {
  key: "billed" | "primary" | "secondary" | "patient";
  label: string;
  amountPaise: number | null;
  status: CostFlowStatus;
  detail: string;
}

function amountOrUnknown(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Maps server calculation fields to display stages without doing financial arithmetic. */
export function buildCostFlow(
  calculation: Record<string, any>,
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
