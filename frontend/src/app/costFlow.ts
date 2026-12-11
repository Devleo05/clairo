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

export type SankeyFlowKey = "primary" | "secondary" | "patient";

export interface SankeyNode {
  key: "billed" | SankeyFlowKey;
  label: string;
  amountPaise: number | null;
  status: CostFlowStatus;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface SankeyLink {
  key: SankeyFlowKey;
  label: string;
  amountPaise: number | null;
  status: CostFlowStatus;
  share: number;
  path: string;
  sourceY0: number;
  sourceY1: number;
  targetY0: number;
  targetY1: number;
}

export interface SankeyData {
  width: number;
  height: number;
  determined: boolean;
  source: SankeyNode;
  targets: SankeyNode[];
  links: SankeyLink[];
}

function roundCoord(value: number): number {
  return Math.round(value * 100) / 100;
}

function cubicRibbonPath(
  x0: number,
  x1: number,
  sy0: number,
  sy1: number,
  ty0: number,
  ty1: number,
): string {
  const mx = roundCoord((x0 + x1) / 2);
  const a0 = roundCoord(sy0);
  const a1 = roundCoord(sy1);
  const b0 = roundCoord(ty0);
  const b1 = roundCoord(ty1);
  return `M ${x0} ${a0} C ${mx} ${a0}, ${mx} ${b0}, ${x1} ${b0} L ${x1} ${b1} C ${mx} ${b1}, ${mx} ${a1}, ${x0} ${a1} Z`;
}

/**
 * Computes proportional SVG Sankey layout geometry from server-provided amounts.
 * Performs visual layout geometry only; never derives or alters financial totals.
 */
export function buildSankeyData(
  calculation: CostCalculation,
  workflowStatus?: string,
): SankeyData {
  const stages = buildCostFlow(calculation, workflowStatus);
  const [billedStage, primaryStage, secondaryStage, patientStage] = stages;
  const targetStages: Array<CostFlowStage & { key: SankeyFlowKey }> = [
    primaryStage as CostFlowStage & { key: SankeyFlowKey },
    secondaryStage as CostFlowStage & { key: SankeyFlowKey },
    patientStage as CostFlowStage & { key: SankeyFlowKey },
  ];

  const width = 640;
  const height = 200;
  const padY = 20;
  const availHeight = height - padY * 2; // 160
  const nodeWidth = 14;
  const sourceX = 16;
  const targetX = 396;
  const targetGap = 14;
  const usableTargetHeight = availHeight - targetGap * (targetStages.length - 1); // 132

  const billed = billedStage.amountPaise;
  const determined =
    calculation.status !== "cannot_determine" &&
    billed !== null &&
    billed > 0 &&
    targetStages.every((stage) => stage.amountPaise !== null && stage.amountPaise >= 0);

  const source: SankeyNode = {
    key: "billed",
    label: billedStage.label,
    amountPaise: billed,
    status: billedStage.status,
    x: sourceX,
    y: padY,
    width: nodeWidth,
    height: availHeight,
  };

  const shares = targetStages.map((stage) => {
    if (!determined || billed === null || billed <= 0 || stage.amountPaise === null) {
      return 0;
    }
    return Math.max(0, Math.min(1, stage.amountPaise / billed));
  });

  const minTargetHeight = 22;
  const flexTargetHeight = usableTargetHeight - minTargetHeight * targetStages.length;

  let sourceCursor = padY;
  let targetCursor = padY;
  const targets: SankeyNode[] = [];
  const links: SankeyLink[] = [];

  targetStages.forEach((stage, index) => {
    const share = shares[index];
    const targetHeight = determined
      ? roundCoord(minTargetHeight + share * flexTargetHeight)
      : roundCoord(usableTargetHeight / targetStages.length);
    const ty0 = roundCoord(targetCursor);
    const ty1 = roundCoord(ty0 + targetHeight);
    targetCursor = ty1 + targetGap;

    targets.push({
      key: stage.key,
      label: stage.label,
      amountPaise: stage.amountPaise,
      status: stage.status,
      x: targetX,
      y: ty0,
      width: nodeWidth,
      height: targetHeight,
    });

    const sourceBand = determined ? share * availHeight : availHeight / targetStages.length;
    const sy0 = roundCoord(sourceCursor);
    const sy1 = roundCoord(determined ? Math.min(padY + availHeight, sourceCursor + sourceBand) : sourceCursor + sourceBand);
    sourceCursor = determined ? sourceCursor + sourceBand : sy1;

    const ribbonTy0 = share > 0 || !determined ? ty0 : roundCoord((ty0 + ty1) / 2);
    const ribbonTy1 = share > 0 || !determined ? ty1 : ribbonTy0;
    const path = cubicRibbonPath(
      sourceX + nodeWidth,
      targetX,
      sy0,
      sy1,
      ribbonTy0,
      ribbonTy1,
    );

    links.push({
      key: stage.key,
      label: stage.label,
      amountPaise: stage.amountPaise,
      status: stage.status,
      share,
      path,
      sourceY0: sy0,
      sourceY1: sy1,
      targetY0: ribbonTy0,
      targetY1: ribbonTy1,
    });
  });

  return {
    width,
    height,
    determined,
    source,
    targets,
    links,
  };
}
